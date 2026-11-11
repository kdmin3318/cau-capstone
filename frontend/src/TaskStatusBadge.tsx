export const statusStyles = {
  "시작 전": "status-not-started",
  "제출됨": "status-submitted",
  "제출됨(일부 미충족)": "status-partial",
  "미제출": "status-missed",
} as const
export type TaskStatus = keyof typeof statusStyles | "작성 중" | "보완 필요" | "상태 확인 필요"
export function displayStatus(status: TaskStatus) {
  if (status === "작성 중") return "시작 전"
  if (status === "보완 필요") return "제출됨(일부 미충족)"
  return status
}
export function statusColor(status: TaskStatus) {
  const label = displayStatus(status)
  return label === "상태 확인 필요" ? "bg-surface text-muted border-line" : statusStyles[label]
}
export function statusLabel(value: string): TaskStatus {
  const labels: Record<string, TaskStatus> = { NOT_STARTED: "시작 전", DRAFTING: "작성 중", SUBMITTED: "제출됨", MISSED: "미제출", COMPLETED: "제출됨", NEEDS_REVISION: "보완 필요", SUBMITTED_PARTIAL: "제출됨(일부 미충족)" }
  return labels[value] || "상태 확인 필요"
}
export default function TaskStatusBadge({status, flags = []}: {status: TaskStatus; flags?: string[]}) {
  return <span className="inline-flex flex-wrap items-center gap-2"><span className={`inline-flex rounded-md px-2.5 py-1 text-xs font-extrabold ${statusColor(status)}`}>{displayStatus(status)}</span>{flags.includes("LATE") && <span className="rounded-md bg-warning-soft px-2 py-1 text-xs font-bold text-warning">지각</span>}</span>
}
