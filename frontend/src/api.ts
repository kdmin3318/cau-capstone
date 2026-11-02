import { demoMode, demoRequest } from "./demoApi"
import { parsePeople } from "./people"
import type { Project } from "./projectStore"

// Set VITE_API_BASE_URL to the backend URL/prefix. Same-origin /api is the development default.
const configuredBase = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "")
const base = configuredBase.endsWith("/api") ? configuredBase : `${configuredBase}/api`
// Keep the login token in localStorage so a page refresh does not log the user out.
const TOKEN_KEY = "teamon.access_token"
function readStoredToken() { try { return localStorage.getItem(TOKEN_KEY) } catch { return null } }
let accessToken: string | null = readStoredToken()
export function setAccessToken(token: string | null) {
  accessToken = token
  try { if (token) localStorage.setItem(TOKEN_KEY, token); else localStorage.removeItem(TOKEN_KEY) } catch { /* storage blocked: token stays in memory only */ }
}
export function hasAccessToken() { return accessToken !== null }
export class ApiError extends Error {
  constructor(public status: number, public body: Record<string, unknown>) {
    super(typeof body.message === "string" && status >= 400 && status < 500 ? body.message : status === 401 ? "로그인이 필요해요. 다시 로그인해 주세요." : status === 403 ? "이 프로젝트에 접근할 권한이 없어요." : status === 404 ? "요청한 정보를 찾을 수 없어요." : status >= 500 ? "서버에서 처리하지 못했어요. 잠시 후 다시 시도해 주세요." : "요청을 처리하지 못했어요. 입력 내용을 확인해 주세요.")
  }
}
export async function request(path: string, init: RequestInit = {}): Promise<unknown> {
  if (demoMode) return demoRequest(path, init)
  let response: Response
  try {
    response = await fetch(base + path, { ...init, credentials: "include", headers: { Accept: "application/json", ...(init.body ? { "Content-Type": "application/json" } : {}), ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}), ...init.headers } })
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error
    throw new Error("서버에 연결할 수 없어요. 연결 상태를 확인하고 다시 시도해 주세요.")
  }
  if (response.status === 204 && response.ok) return null
  let body: unknown
  try { body = await response.json() } catch { throw new Error("서버 응답 형식을 확인할 수 없어요. API 주소를 확인해 주세요.") }
  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login" && path !== "/auth/signup") { accessToken = null; window.dispatchEvent(new Event("auth-expired")) }
    throw new ApiError(response.status, typeof body === "object" && body !== null ? body as Record<string, unknown> : {})
  }
  return body
}
export type AuthUser = { id: string; email: string; name: string }
function parseAuthUser(value: unknown): AuthUser {
  const u = unwrap(value) as Record<string, unknown>
  if (!u || (typeof u.id !== "string" && typeof u.id !== "number") || typeof u.email !== "string") throw new Error("회원 정보 응답 형식이 맞지 않아요.")
  return { id: String(u.id), email: u.email, name: typeof u.name === "string" ? u.name : u.email }
}
async function authenticate(path: string, payload: Record<string, string>) {
  const body = unwrap(await request(path, { method: "POST", body: JSON.stringify(payload) })) as Record<string, unknown>
  if (!body || typeof body.access_token !== "string") throw new Error("로그인 응답 형식이 맞지 않아요.")
  setAccessToken(body.access_token)
  return parseAuthUser(body.user)
}
export function login(email: string, password: string) {
  return authenticate("/auth/login", { email, password })
}
export function signup(name: string, email: string, password: string) {
  return authenticate("/auth/signup", { name, email, password })
}
export async function fetchMe(signal?: AbortSignal) {
  return parseAuthUser(await request("/users/me", { signal }))
}
export function unwrap(value: unknown): unknown {
  return value && typeof value === "object" && "data" in value ? (value as { data: unknown }).data : value
}
export function parseProject(value: unknown): Project {
  const p = unwrap(value) as Record<string, unknown>
  if (!p || (typeof p.id !== "string" && typeof p.id !== "number") || typeof p.name !== "string" || !["LEADER", "MEMBER"].includes(String(p.my_role))) throw new Error("프로젝트 응답 형식이 맞지 않아요. 서버의 id, name, my_role 항목을 확인해 주세요.")
  const people = parsePeople(p.members)
  const members = people.map(person => person.email || person.id)
  return { id: String(p.id), name: p.name, description: typeof p.description === "string" ? p.description : "", code: typeof p.invite_code === "string" ? p.invite_code : "", my_role: p.my_role as Project["my_role"], people, members, memberCount: typeof p.member_count === "number" ? p.member_count : members.length }
}
export async function listProjects(signal?: AbortSignal) {
  const value = unwrap(await request("/projects", { signal }))
  if (!Array.isArray(value)) throw new Error("프로젝트 목록 응답 형식이 맞지 않아요.")
  return value.map(parseProject)
}
// The list (/projects) has no members or invite code; the detail (/projects/{id}) has both
export async function getProject(projectId: string, signal?: AbortSignal) {
  return parseProject(await request(`/projects/${encodeURIComponent(projectId)}`, { signal }))
}
export async function createProject(name: string, description: string) {
  return parseProject(await request("/projects", { method: "POST", body: JSON.stringify({ name, description }) }))
}
export async function joinProject(code: string) {
  try {
    // Backend answers { project, joined } (joined: false when already a member); demo mode answers the project itself
    const value = unwrap(await request("/projects/join", { method: "POST", body: JSON.stringify({ invite_code: code }) }))
    return parseProject(value && typeof value === "object" && "project" in value ? (value as { project: unknown }).project : value)
  }
  catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 409 && error.body.code === "ALREADY_MEMBER") {
        const projects = await listProjects()
        const project = projects.find(p => p.id === String(error.body.project_id) || p.code === code)
        if (project) return project
        throw new Error("이미 참여 중이지만 프로젝트를 찾지 못했어요. 목록을 새로 불러와 주세요.")
      }
      if ([400, 404, 422].includes(error.status)) throw new Error("초대 코드가 올바르지 않거나 만료됐어요. 코드를 확인해 주세요.")
    }
    throw error
  }
}
