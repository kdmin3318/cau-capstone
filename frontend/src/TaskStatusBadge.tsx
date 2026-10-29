export const statusStyles = {
  "시작 전": "bg-surface text-muted",
  "작성 중": "bg-brand-soft text-brand",
  "제출됨": "bg-success-soft text-success",
  "완료": "bg-success-soft text-success",
  "보완 필요": "bg-warning-soft text-warning",
  "제출됨(일부 미충족)": "bg-warning-soft text-warning",
  "미제출": "bg-danger-soft text-danger",
} as const
export type TaskStatus = keyof typeof statusStyles | "상태 확인 필요"
export function statusLabel(value: string): TaskStatus {
  const labels: Record<string, TaskStatus> = { NOT_STARTED: "시작 전", DRAFTING: "작성 중", SUBMITTED: "제출됨", MISSED: "미제출", COMPLETED: "완료", NEEDS_REVISION: "보완 필요", SUBMITTED_PARTIAL: "제출됨(일부 미충족)" }
  return labels[value] || "상태 확인 필요"
}
export default function TaskStatusBadge({status, flags = []}: {status: TaskStatus; flags?: string[]}) {
  return <span className="inline-flex flex-wrap items-center gap-2"><span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-extrabold ${status === "상태 확인 필요" ? "bg-surface text-muted" : statusStyles[status]}`}>{status}</span>{flags.includes("LATE") && <span className="rounded-full bg-warning-soft px-2 py-1 text-xs font-bold text-warning">지각</span>}</span>
}
