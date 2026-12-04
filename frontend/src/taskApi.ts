import { personName } from "./people"
import { statusLabel } from "./TaskStatusBadge"
import { parsePeople } from "./people"
import { request, unwrap } from "./api"
import type { Task } from "./TeamPlan"

// Provisional task contract: confirm these endpoints/fields with the backend before deployment.
export function parseTask(value: unknown): Task {
  const t = value as Record<string, unknown>
  if (!t || (typeof t.id !== "number" && typeof t.id !== "string") || typeof t.title !== "string" || typeof t.start_date !== "string" || typeof t.due_at !== "string") throw new Error("작업 응답 형식이 맞지 않아요. 서버 명세를 확인해 주세요.")

  const assignees = parsePeople(t.assignees ?? (typeof t.owner === "string" ? [t.owner] : []))
  const owner = assignees.map(person => personName(person)).join(", ") || "담당자 없음"
  const permissions = (t.permissions || {}) as Record<string, unknown>
  const forms: Record<string, Task["resultType"]> = { TEXT: "글", FILE: "파일", LINK: "링크", PHOTO: "사진" }
  return { unassigned: !t.ai_assignment&&(typeof t.unassigned==="boolean"?t.unassigned:assignees.length===0), aiAssignment: t.ai_assignment as Task["aiAssignment"], commentCount: typeof t.comment_count === "number" ? t.comment_count : 0, flags: Array.isArray(t.flags) ? t.flags.filter((flag): flag is string => typeof flag === "string") : [], permissions: { can_edit: permissions.can_edit === true, can_edit_due_date: permissions.can_edit_due === true, can_delete: permissions.can_delete === true }, id: t.id, title: t.title, progressEligible: t.plan_status !== "PENDING_ACCEPT", assignees, owner, avatar: owner[0], avatarClass: "bg-avatar-blue text-avatar-blue-text", start: t.start_date, due: typeof t.due_date === "string" ? t.due_date : t.due_at.includes("T") ? new Date(t.due_at).toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" }) : t.due_at.slice(0, 10), dday: "", resultType: forms[String(t.deliverable_type)] || "글", status: statusLabel(String(t.status)), uploadedBy: typeof t.created_by === "string" ? t.created_by : owner, checkpointSubmitted: false, conditions: Array.isArray(t.completion_criteria) ? t.completion_criteria.filter((v): v is string => typeof v === "string") : [], gantt: "" }
}
export async function listTasks(projectId: string, signal: AbortSignal) {
  const value = unwrap(await request(`/projects/${encodeURIComponent(projectId)}/tasks`, { signal }))
  if (!Array.isArray(value)) throw new Error("작업 목록 응답 형식이 맞지 않아요.")
  return value.map(parseTask)
}
export type TaskInput = { title: string; assignee_ids: number[]; start_date: string; due_date?: string; deliverable_type: string; completion_criteria: string[] }
export async function saveTask(projectId: string, input: Partial<TaskInput>, taskId?: string | number) {
  return request(`/projects/${encodeURIComponent(projectId)}/tasks${taskId === undefined ? "" : `/${encodeURIComponent(String(taskId))}`}`, { method: taskId === undefined ? "POST" : "PATCH", body: JSON.stringify(input) })
}
export async function deleteTask(projectId: string, taskId: string | number) {
  return request(`/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(String(taskId))}`, { method: "DELETE" })
}
export type TaskPageData = { content: string; version: number; last_saved_at: string | null; last_edited_by?: { name: string; withdrawn?: boolean } }
export type TaskLink = { id: number | string; url: string; title: string }
export type AiCheck = { status: string; criteria_changed: boolean; items: { index: number; criterion: string; verdict: string; quote: string | null; quote_verified: boolean; feedback: string | null }[] }
export type AiAvailability = { available: boolean; message: string | null; reason: string | null; used_today: number; daily_limit: number }
export type CriterionCheck = { index:number; criterion:string; checked:boolean; state:string; source:"MANUAL"|"AI"|null }
export type TaskDetailData = { criteriaChecks:CriterionCheck[]|null; ai?: AiAvailability; aiCheck: AiCheck | null; task: Task; page: TaskPageData; files: {id:number;name:string;size_bytes?:number;created_by?:{name:string;withdrawn?:boolean};readable?:boolean;read_note?:string|null}[]; links: TaskLink[]; canEditBody: boolean; canSubmit: boolean; flags: string[] }
export const taskPath = (projectId: string, taskId: string | number) => `/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(String(taskId))}`
export async function getTaskDetail(projectId: string, taskId: string, signal?: AbortSignal): Promise<TaskDetailData> {
  return parseTaskDetail(await request(taskPath(projectId, taskId), { signal }))
}
export function parseTaskDetail(value: unknown): TaskDetailData {
  const raw = unwrap(value) as Record<string, any>
  return { criteriaChecks: Array.isArray(raw.criteria_checks)?raw.criteria_checks:null, ai: raw.ai, aiCheck: raw.ai_check ?? null, task: parseTask(raw), page: raw.page, files: raw.files || [], links: raw.links || [], canEditBody: raw.permissions?.can_edit_body === true, canSubmit: raw.permissions?.can_submit === true, flags: raw.flags || [] }
}

export async function saveCriterionCheck(projectId:string,taskId:string,index:number,criterion:string,checked:boolean){
 return parseTaskDetail(await request(`${taskPath(projectId,taskId)}/criteria-checks/${index}`,{method:"PUT",body:JSON.stringify({criterion,checked})}))
}
