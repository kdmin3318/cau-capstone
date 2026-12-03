import { personName } from "./people"
import { demoMode, demoRequest, demoBlob, demoAttention, demoNotifications, dismissDemoAttention, reassignDemoTask } from "./demoApi"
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
    response = await fetch(base + path, { ...init, credentials: "include", headers: { Accept: "application/json", ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}), ...init.headers } })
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
  if (init.method && init.method !== "GET") window.dispatchEvent(new Event("ai-usage-changed"))
  return body
}
// emailVerified: false until the 6-digit code from the signup mail is entered (projects answer 403 EMAIL_NOT_VERIFIED until then)
export type AuthUser = { id: string; email: string; name: string; emailVerified: boolean }
export type Profile = AuthUser & { contactHours: string; bio: string; completedTaskCount: number }
function parseAuthUser(value: unknown): AuthUser {
  const u = unwrap(value) as Record<string, unknown>
  if (!u || (typeof u.id !== "string" && typeof u.id !== "number") || typeof u.email !== "string") throw new Error("회원 정보 응답 형식이 맞지 않아요.")
  // Older servers have no email_verified field: treat as verified so nobody gets locked out
  return { id: String(u.id), email: u.email, name: typeof u.name === "string" ? u.name : u.email, emailVerified: u.email_verified !== false }
}
function parseProfile(value: unknown): Profile {
  const u = unwrap(value) as Record<string, unknown>
  return {
    ...parseAuthUser(u),
    contactHours: typeof u.contact_hours === "string" ? u.contact_hours : "",
    bio: typeof u.bio === "string" ? u.bio : "",
    completedTaskCount: typeof u.completed_task_count === "number" ? u.completed_task_count : 0,
  }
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
export async function fetchProfile(signal?: AbortSignal) {
  return parseProfile(await request("/users/me", { signal }))
}
export async function updateProfile(changes: { name?: string; contact_hours?: string; bio?: string }) {
  return parseProfile(await request("/users/me", { method: "PATCH", body: JSON.stringify(changes) }))
}
// The server answers a new token (other devices are logged out); swap it in so this tab stays logged in
export async function changePassword(currentPassword: string, newPassword: string) {
  const body = unwrap(await request("/users/me/password", { method: "PUT", body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) })) as Record<string, unknown>
  if (body && typeof body.access_token === "string") setAccessToken(body.access_token)
}
export async function withdraw(password: string) {
  await request("/users/me", { method: "DELETE", body: JSON.stringify({ password }) })
  setAccessToken(null)
}
// Logs out every device on the server. The local token is dropped first and the request carries the old token,
// so a quick re-login while the request is still in flight keeps its new token (PR #20 review)
export async function logoutEverywhere() {
  const token = accessToken
  setAccessToken(null)
  if (!token || demoMode) return
  try { await fetch(`${base}/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${token}` } }) } catch { /* offline or expired: the local token is already gone */ }
}
export async function confirmEmail(code: string) {
  return parseAuthUser(await request("/auth/email-verification/confirm", { method: "POST", body: JSON.stringify({ code }) }))
}
export async function resendVerificationCode() {
  const body = unwrap(await request("/auth/email-verification/resend", { method: "POST" })) as Record<string, unknown>
  return typeof body?.message === "string" ? body.message : "인증 코드를 보냈어요."
}
export async function requestPasswordReset(email: string) {
  const body = unwrap(await request("/auth/password-reset/request", { method: "POST", body: JSON.stringify({ email }) })) as Record<string, unknown>
  return typeof body?.message === "string" ? body.message : "가입된 이메일이면 재설정 링크를 보냈어요."
}
export async function confirmPasswordReset(token: string, newPassword: string) {
  await request("/auth/password-reset/confirm", { method: "POST", body: JSON.stringify({ token, new_password: newPassword }) })
}
// 422 answers carry per-field messages; show the first one instead of the generic text
export function errorMessage(error: unknown, fallback: string) {
  const fields = error instanceof ApiError && Array.isArray(error.body.errors) ? error.body.errors as { message?: unknown }[] : []
  const first = fields.find(e => typeof e.message === "string")?.message
  return typeof first === "string" ? first : error instanceof Error ? error.message : fallback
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

// ---- Team management (leader only unless noted) ----
export async function updateProjectInfo(projectId: string, changes: { name?: string; description?: string }) {
  return parseProject(await request(`/projects/${encodeURIComponent(projectId)}`, { method: "PATCH", body: JSON.stringify(changes) }))
}
export async function deleteProject(projectId: string, confirmName: string) {
  await request(`/projects/${encodeURIComponent(projectId)}`, { method: "DELETE", body: JSON.stringify({ confirm_name: confirmName }) })
}
export async function regenerateInviteCode(projectId: string) {
  const body = unwrap(await request(`/projects/${encodeURIComponent(projectId)}/invite-code`, { method: "POST" })) as Record<string, unknown>
  if (typeof body?.invite_code !== "string") throw new Error("초대 코드 응답 형식이 맞지 않아요.")
  return body.invite_code
}
export async function transferLeader(projectId: string, userId: string) {
  return parseProject(await request(`/projects/${encodeURIComponent(projectId)}/leader`, { method: "POST", body: JSON.stringify({ user_id: Number(userId) }) }))
}
export async function removeMember(projectId: string, userId: string) {
  const body = unwrap(await request(`/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`, { method: "DELETE" })) as Record<string, unknown>
  return typeof body?.released_task_count === "number" ? body.released_task_count : 0
}
// Anyone; a leader must hand over the leader role first when others are left
export async function leaveProject(projectId: string) {
  await request(`/projects/${encodeURIComponent(projectId)}/leave`, { method: "POST" })
}

// ---- Team-wide views ----
export type TeamFileItem = { id: number; name: string; sizeBytes: number; mimeType: string; readable: boolean; taskId: number; taskTitle: string; uploader: string; createdAt: string; downloadPath: string }
export async function listTeamFiles(projectId: string, signal?: AbortSignal): Promise<TeamFileItem[]> {
  const value = unwrap(await request(`/projects/${encodeURIComponent(projectId)}/files`, { signal }))
  if (!Array.isArray(value)) throw new Error("파일 목록 응답 형식이 맞지 않아요.")
  return value.map(raw => {
    const f = raw as Record<string, any>
    return { id: Number(f.id), name: String(f.name ?? ""), sizeBytes: Number(f.size_bytes ?? 0), mimeType: String(f.mime_type ?? ""), readable: f.readable === true, taskId: Number(f.task?.id), taskTitle: String(f.task?.title ?? ""), uploader: personName(f.created_by, ""), createdAt: String(f.created_at ?? ""), downloadPath: String(f.download_path ?? "") }
  })
}
export type ActivityItem = { type: string; at: string; actor: string | null; taskId: number | null; taskTitle: string | null; taskDeleted: boolean; detail: Record<string, unknown> }
export async function listActivity(projectId: string, before?: string, signal?: AbortSignal, options: {taskId?: string; limit?: number} = {}): Promise<ActivityItem[]> {
  const query = new URLSearchParams({ limit: String(options.limit ?? 20), ...(options.taskId ? {task_id: options.taskId} : {}), ...(before ? { before } : {}) })
  const value = unwrap(await request(`/projects/${encodeURIComponent(projectId)}/activity?${query}`, { signal }))
  if (!Array.isArray(value)) throw new Error("활동 응답 형식이 맞지 않아요.")
  return value.map(raw => {
    const a = raw as Record<string, any>
    return { type: String(a.type), at: String(a.at), actor: a.actor ? personName(a.actor) : null, taskId: a.task ? Number(a.task.id) : null, taskTitle: a.task?.title ?? null, taskDeleted: a.task?.deleted === true, detail: (a.detail ?? {}) as Record<string, unknown> }
  })
}
// Downloads need the login header, so fetch the file and hand it to the browser as a blob
export async function downloadFile(path: string, filename: string) {
  let blob:Blob
  if(demoMode) blob=demoBlob(path)
  else {
  const response = await fetch(base + path, { headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {} })
  if (!response.ok) throw new Error(response.status === 404 ? "파일을 찾을 수 없어요. 지워졌을 수 있어요." : "파일을 내려받지 못했어요.")
  blob=await response.blob()
  }
  const url=URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

// ---- Notifications & follow-up (check-in, missed, leader alerts, reassign) ----
export type NotificationItem = { id: number; type: string; message: string; projectName: string; projectId: string; taskIds: number[]; taskTitle: string | null; canRespond: boolean; options: string[]; response: string | null; read: boolean; createdAt: string; linkPath: string | null }
function parseNotification(raw: unknown): NotificationItem {
  const n = raw as Record<string, any>
  return { id: Number(n.id), type: String(n.type), message: String(n.message ?? ""), projectName: String(n.project?.name ?? ""), projectId: String(n.project?.id??""), taskIds: Array.isArray(n.task_ids)?n.task_ids.filter((id:unknown)=>typeof id==="number"):[], taskTitle: n.task?.title ?? null, canRespond: n.can_respond === true, options: Array.isArray(n.options)?n.options:["IN_PROGRESS","HELP","EXTEND"], response: n.response ?? null, read: n.read === true, createdAt: String(n.created_at ?? ""), linkPath: typeof n.link_path === "string" ? n.link_path : null }
}
export async function listNotifications(signal?: AbortSignal) {
  if (demoMode) return demoNotifications.map(n=>({...n}))
  const value = unwrap(await request("/notifications?limit=30", { signal }))
  return Array.isArray(value) ? value.map(parseNotification) : []
}
export async function unreadNotificationCount(signal?: AbortSignal) {
  if (demoMode) return demoNotifications.filter(n=>!n.read).length
  const body = unwrap(await request("/notifications/unread-count", { signal })) as Record<string, unknown>
  return typeof body?.unread === "number" ? body.unread : 0
}
export async function markNotificationRead(id: number) { if (demoMode) { const n=demoNotifications.find(n=>n.id===id); if(n)n.read=true; return } if (!demoMode) await request(`/notifications/${id}/read`, { method: "POST" }) }
export async function markAllNotificationsRead() { if (demoMode) { demoNotifications.forEach(n=>n.read=true); return } if (!demoMode) await request("/notifications/read-all", { method: "POST" }) }
export async function respondNotification(id: number, response: "IN_PROGRESS" | "HELP" | "EXTEND", note?: string, requestedDueDate?: string) {
  return parseNotification(await request(`/notifications/${id}/respond`, { method: "POST", body: JSON.stringify({ response, note: note || null, requested_due_date: requestedDueDate || null }) }))
}
export type AttentionItem = { key: string; kind: string; taskId: number; taskTitle: string; userId: string; userName: string; since: string; flagId: number | null; requestedDueDate: string | null; note: string | null }
export async function listAttention(projectId: string, signal?: AbortSignal): Promise<AttentionItem[]> {
  if (demoMode) return projectId==="demo"?demoAttention.map(a=>({...a})):[]
  const value = unwrap(await request(`/projects/${encodeURIComponent(projectId)}/attention`, { signal }))
  return Array.isArray(value) ? value.map(raw => { const a = raw as Record<string, any>; return { key: String(a.key ?? (typeof a.flag_id === "number" ? `FLAG:${a.flag_id}` : "")), kind: String(a.kind), taskId: Number(a.task?.id), taskTitle: String(a.task?.title ?? ""), userId: a.user ? String(a.user.user_id) : "", userName: a.user ? String(a.user.name ?? "") : "", since: String(a.since ?? ""), flagId: typeof a.flag_id === "number" ? a.flag_id : null, requestedDueDate: a.requested_due_date ?? null, note: a.note ?? null } }) : []
}
// Works for every banner item (no response, help, extension, no assignee) — PR #22 review
export async function dismissAttention(projectId: string, key: string) {
  if(demoMode){dismissDemoAttention(projectId,key);return}
  await request(`/projects/${encodeURIComponent(projectId)}/attention/dismiss`, { method: "POST", body: JSON.stringify({ key }) })
}
export async function reassignTask(projectId: string, taskId: number, fromUserId: string, toUserId: string) {
  if(demoMode){reassignDemoTask(projectId,taskId,fromUserId,toUserId);return}
  await request(`/projects/${encodeURIComponent(projectId)}/tasks/${taskId}/reassign`, { method: "POST", body: JSON.stringify({ from_user_id: Number(fromUserId), to_user_id: Number(toUserId) }) })
}
