import { useState, type FormEvent, type ReactNode } from "react";

type TaskStatus = "진행 중" | "완료" | "보완 필요" | "시작 전" | "판정 중";
type ResultType = "글" | "파일" | "링크" | "사진";

type Task = {
  id: number;
  title: string;
  owner: string;
  avatar: string;
  avatarClass: string;
  start: string;
  due: string;
  dday: string;
  resultType: ResultType;
  status: TaskStatus;
  proposed?: boolean;
  confirmed?: boolean;
  uploadedBy: string;
  checkpointSubmitted: boolean;
  conditions: string[];
  gantt: string;
};

const initialTasks: Task[] = [
  {
    id: 1,
    title: "경쟁 서비스 시장 조사",
    owner: "김민준",
    avatar: "민",
    avatarClass: "bg-avatar-blue text-avatar-blue-text",
    start: "3월 17일",
    due: "3월 21일",
    dday: "D-3",
    resultType: "글",
    status: "진행 중",
    uploadedBy: "최유진",
    checkpointSubmitted: false,
    conditions: ["경쟁 서비스 3개 이상 조사", "핵심 기능 비교표 포함", "인사이트 3가지 정리"],
    gantt: "col-start-1 col-span-3",
  },
  {
    id: 2,
    title: "사용자 인터뷰 결과 정리",
    owner: "최유진",
    avatar: "유",
    avatarClass: "bg-avatar-orange text-avatar-orange-text",
    start: "3월 17일",
    due: "3월 19일",
    dday: "D-1",
    resultType: "파일",
    status: "보완 필요",
    uploadedBy: "최유진",
    checkpointSubmitted: true,
    conditions: ["인터뷰 5명 이상 포함", "공통 불편 사항 분류", "원본 녹취 파일 첨부"],
    gantt: "col-start-1 col-span-2",
  },
  {
    id: 3,
    title: "온보딩 와이어프레임",
    owner: "이서연",
    avatar: "서",
    avatarClass: "bg-avatar-purple text-avatar-purple-text",
    start: "3월 18일",
    due: "3월 22일",
    dday: "D-4",
    resultType: "링크",
    status: "진행 중",
    uploadedBy: "이서연",
    checkpointSubmitted: true,
    conditions: ["핵심 화면 5개 이상", "화면 간 플로우 연결", "Figma 링크 공유"],
    gantt: "col-start-2 col-span-4",
  },
  {
    id: 4,
    title: "알림 API 명세 작성",
    owner: "박지훈",
    avatar: "지",
    avatarClass: "bg-avatar-green text-avatar-green-text",
    start: "3월 20일",
    due: "3월 23일",
    dday: "D-5",
    resultType: "파일",
    status: "시작 전",
    proposed: true,
    uploadedBy: "박지훈",
    checkpointSubmitted: false,
    conditions: ["요청·응답 예시 포함", "에러 코드 정의", "Swagger 문서 첨부"],
    gantt: "col-start-3 col-span-4",
  },
  {
    id: 5,
    title: "랜딩 페이지 시안",
    owner: "이서연",
    avatar: "서",
    avatarClass: "bg-avatar-purple text-avatar-purple-text",
    start: "3월 14일",
    due: "3월 18일",
    dday: "D-Day",
    resultType: "사진",
    status: "완료",
    uploadedBy: "최유진",
    checkpointSubmitted: true,
    conditions: ["데스크톱·모바일 시안", "컴포넌트 가이드 포함", "PNG 미리보기 첨부"],
    gantt: "col-start-1 col-span-2",
  },
  {
    id: 6,
    title: "주간 데모 영상 촬영",
    owner: "김민준",
    avatar: "민",
    avatarClass: "bg-avatar-blue text-avatar-blue-text",
    start: "3월 20일",
    due: "3월 22일",
    dday: "D-4",
    resultType: "링크",
    status: "시작 전",
    proposed: true,
    uploadedBy: "김민준",
    checkpointSubmitted: false,
    conditions: ["3분 이내 영상", "핵심 기능 3개 시연", "팀 드라이브 링크 공유"],
    gantt: "col-start-5 col-span-3",
  },
];

function PlanIcon({
  children,
  className = "size-5",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <svg
      aria-hidden="true"
      className={className}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  );
}

const statusStyle: Record<TaskStatus, string> = {
  "진행 중": "bg-brand-soft text-brand",
  완료: "bg-success-soft text-success",
  "보완 필요": "bg-danger-soft text-danger",
  "시작 전": "bg-surface text-muted",
  "판정 중": "bg-warning-soft text-warning",
};

const ganttStyle: Record<TaskStatus, string> = {
  "진행 중": "bg-brand",
  완료: "bg-success",
  "보완 필요": "bg-danger",
  "시작 전": "bg-muted/45",
  "판정 중": "bg-warning",
};

function StatusBadge({ status }: { status: TaskStatus }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-extrabold ${statusStyle[status]}`}>
      {status}
    </span>
  );
}

function ModalShell({
  title,
  description,
  onClose,
  children,
}: {
  title: string;
  description: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/30 p-4 backdrop-blur-sm">
      <div className="max-h-modal w-full max-w-modal overflow-y-auto rounded-card border border-line bg-white shadow-auth">
        <div className="flex items-start justify-between border-b border-line px-6 py-5">
          <div>
            <h2 className="text-xl font-extrabold text-ink">{title}</h2>
            <p className="mt-1 text-sm text-muted">{description}</p>
          </div>
          <button
            aria-label="닫기"
            onClick={onClose}
            className="grid size-9 place-items-center rounded-xl text-muted hover:bg-surface"
          >
            <PlanIcon className="size-5">
              <path d="m6 6 12 12M18 6 6 18" />
            </PlanIcon>
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function AddTaskModal({
  onClose,
  onAdd,
}: {
  onClose: () => void;
  onAdd: (task: Task) => void;
}) {
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const resultType = (data.get("resultType") as ResultType) || "글";
    onAdd({
      id: Date.now(),
      title: String(data.get("title")),
      owner: String(data.get("owner")),
      avatar: String(data.get("owner")).slice(0, 1),
      avatarClass: "bg-avatar-blue text-avatar-blue-text",
      start: String(data.get("start") || "오늘"),
      due: String(data.get("due")),
      dday: "새 작업",
      resultType,
      status: "시작 전",
      proposed: true,
      uploadedBy: "김민준",
      checkpointSubmitted: false,
      conditions: String(data.get("conditions"))
        .split(",")
        .map((condition) => condition.trim())
        .filter(Boolean),
      gantt: "col-start-2 col-span-3",
    });
  };

  const fieldClass =
    "mt-2 w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft";

  return (
    <ModalShell
      title="새 작업 추가"
      description="명확한 완료 조건이 팀의 기대치를 맞춰줘요."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="space-y-5 p-6">
        <label className="block text-sm font-bold text-ink">
          작업명
          <input name="title" required placeholder="작업 이름을 입력하세요" className={fieldClass} />
        </label>
        <label className="block text-sm font-bold text-ink">
          담당자
          <select name="owner" required className={fieldClass} defaultValue="">
            <option value="" disabled>담당자를 선택하세요</option>
            <option>김민준</option>
            <option>이서연</option>
            <option>박지훈</option>
            <option>최유진</option>
          </select>
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-sm font-bold text-ink">
            시작일 <span className="font-medium text-muted">(선택)</span>
            <input name="start" type="date" className={fieldClass} />
            <span className="mt-1.5 block text-xs font-medium text-muted">비우면 오늘로 설정돼요.</span>
          </label>
          <label className="block text-sm font-bold text-ink">
            마감
            <input name="due" required type="date" className={fieldClass} />
          </label>
        </div>
        <label className="block text-sm font-bold text-ink">
          결과물 형태 <span className="font-medium text-muted">(선택)</span>
          <select name="resultType" className={fieldClass} defaultValue="글">
            <option>글</option>
            <option>파일</option>
            <option>링크</option>
            <option>사진</option>
          </select>
        </label>
        <label className="block text-sm font-bold text-ink">
          완료 조건
          <textarea
            name="conditions"
            required
            rows={3}
            placeholder="예: 시장 조사 3건 이상 포함, A4 2장 이상"
            className={`${fieldClass} resize-none leading-relaxed`}
          />
          <span className="mt-1.5 block text-xs font-medium text-muted">여러 조건은 쉼표로 구분해 주세요.</span>
        </label>
        <div className="flex justify-end gap-2 border-t border-line pt-5">
          <button type="button" onClick={onClose} className="rounded-xl border border-line px-5 py-3 text-sm font-bold text-muted hover:bg-surface">
            취소
          </button>
          <button className="rounded-xl bg-brand px-5 py-3 text-sm font-extrabold text-white hover:bg-brand-hover">
            작업 제안하기
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

function ReviewRequestModal({ onClose }: { onClose: () => void }) {
  const [sent, setSent] = useState(false);
  return (
    <ModalShell
      title="다시 봐주세요"
      description="작업자에게 재검토가 필요한 이유를 알려주세요."
      onClose={onClose}
    >
      {sent ? (
        <div className="p-8 text-center">
          <div className="mx-auto grid size-12 place-items-center rounded-full bg-success-soft text-success">
            <PlanIcon className="size-6"><path d="m5 12 4 4L19 6" /></PlanIcon>
          </div>
          <h3 className="mt-4 text-lg font-extrabold text-ink">요청을 보냈어요</h3>
          <p className="mt-2 text-sm text-muted">김민준님에게 알림이 전달되었습니다.</p>
          <button onClick={onClose} className="mt-6 rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white">확인</button>
        </div>
      ) : (
        <form
          className="p-6"
          onSubmit={(event) => {
            event.preventDefault();
            setSent(true);
          }}
        >
          <label className="text-sm font-bold text-ink">
            요청 사유
            <textarea
              required
              rows={5}
              placeholder="어떤 부분을 다시 확인하면 좋을지 구체적으로 적어주세요."
              className="mt-2 w-full resize-none rounded-xl border border-line px-4 py-3 text-sm leading-relaxed outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft"
            />
          </label>
          <p className="mt-2 text-xs text-muted">작성한 내용은 작업자와 조장에게 보여요.</p>
          <div className="mt-6 flex justify-end gap-2">
            <button type="button" onClick={onClose} className="rounded-xl border border-line px-5 py-3 text-sm font-bold text-muted">취소</button>
            <button className="rounded-xl bg-brand px-5 py-3 text-sm font-extrabold text-white">요청 보내기</button>
          </div>
        </form>
      )}
    </ModalShell>
  );
}

function SubmissionStates() {
  return (
    <section className="mt-6">
      <div className="mb-4">
        <h2 className="text-lg font-extrabold text-ink">제출 후 상태</h2>
        <p className="mt-1 text-sm text-muted">판정 결과에 따라 다음 행동이 명확하게 안내돼요.</p>
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <article className="rounded-card border border-success/20 bg-white p-5 shadow-card">
          <span className="grid size-10 place-items-center rounded-full bg-success-soft text-success">
            <PlanIcon><path d="m5 12 4 4L19 6" /></PlanIcon>
          </span>
          <h3 className="mt-5 text-lg font-extrabold text-ink">완료</h3>
          <p className="mt-1 text-sm text-muted">모든 완료 조건을 충족했어요.</p>
          <div className="mt-5 space-y-2.5">
            {["경쟁 서비스 3개 이상", "기능 비교표", "인사이트 3가지"].map((item) => (
              <p key={item} className="flex items-center gap-2 text-sm font-semibold text-ink">
                <span className="grid size-5 place-items-center rounded-full bg-success-soft text-success">
                  <PlanIcon className="size-3"><path d="m5 12 4 4L19 6" /></PlanIcon>
                </span>
                {item}
              </p>
            ))}
          </div>
        </article>

        <article className="rounded-card border border-danger/20 bg-white p-5 shadow-card">
          <span className="grid size-10 place-items-center rounded-full bg-danger-soft text-danger">
            <PlanIcon><path d="M12 8v5m0 3h.01" /><circle cx="12" cy="12" r="9" /></PlanIcon>
          </span>
          <h3 className="mt-5 text-lg font-extrabold text-ink">보완 필요</h3>
          <p className="mt-1 text-sm text-muted">빠진 항목을 확인해 주세요.</p>
          <div className="mt-4 space-y-2">
            {[
              ["경쟁 서비스 3개 이상", true],
              ["핵심 기능 비교표", true],
              ["인사이트 3가지", false],
            ].map(([item, complete]) => (
              <p key={String(item)} className="flex items-center gap-2 text-sm font-semibold text-ink">
                <span className={complete ? "text-success" : "text-danger"}>
                  {complete ? "✓" : "✕"}
                </span>
                {item}
              </p>
            ))}
          </div>
          <div className="mt-4 rounded-xl bg-danger-soft/60 p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-extrabold text-danger">빠진 항목 피드백</p>
              <span className="rounded-full bg-white px-2 py-1 text-xs font-bold text-muted">나에게만 보여요</span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-ink">조사 결과에서 발견한 인사이트를 한 가지 더 추가해 주세요.</p>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2">
            <button className="rounded-xl bg-brand px-3 py-2.5 text-xs font-extrabold text-white">고쳐서 다시 제출</button>
            <button className="rounded-xl border border-line px-3 py-2.5 text-xs font-extrabold text-muted">그대로 제출</button>
          </div>
        </article>

        <article className="rounded-card border border-warning/20 bg-white p-5 shadow-card">
          <span className="grid size-10 place-items-center rounded-full bg-warning-soft text-warning">
            <span className="size-5 animate-spin rounded-full border-2 border-warning/30 border-t-warning" />
          </span>
          <h3 className="mt-5 text-lg font-extrabold text-ink">확인 중…</h3>
          <p className="mt-1 text-sm leading-relaxed text-muted">완료 조건을 하나씩 확인하고 있어요. 잠시만 기다려 주세요.</p>
          <div className="mt-6 space-y-3">
            <div className="h-2 w-full overflow-hidden rounded-full bg-warning-soft">
              <div className="h-full w-review-progress rounded-full bg-warning" />
            </div>
            <p className="text-xs font-semibold text-warning">2 / 3 조건 확인 중</p>
          </div>
        </article>
      </div>
    </section>
  );
}

function TaskDetail({ task, onBack }: { task: Task; onBack: () => void }) {
  const [viewer, setViewer] = useState<"mine" | "team">("mine");
  const [saved, setSaved] = useState(true);
  const [submitted, setSubmitted] = useState(false);
  const [attachment, setAttachment] = useState("시장조사_초안.pdf");
  const [requestOpen, setRequestOpen] = useState(false);
  const [aiChecked, setAiChecked] = useState(false);
  const [commentText, setCommentText] = useState("");
  const [comments, setComments] = useState([
    { id: 1, author: "이서연", avatar: "서", body: "비교표에서 사용자 온보딩 단계도 함께 보면 좋을 것 같아요.", time: "1시간 전" },
  ]);
  const readonly = viewer === "team";

  return (
    <div className="mx-auto max-w-dashboard px-5 py-7 md:px-8 md:py-9">
      <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <button onClick={onBack} className="flex items-center gap-2 text-sm font-bold text-muted hover:text-ink">
          <PlanIcon className="size-4"><path d="m15 18-6-6 6-6" /></PlanIcon>
          팀 계획표로 돌아가기
        </button>
        <div className="flex w-fit rounded-xl bg-surface p-1">
          <button onClick={() => setViewer("mine")} className={`rounded-lg px-3 py-2 text-xs font-bold ${viewer === "mine" ? "bg-white text-ink shadow-sm" : "text-muted"}`}>내 작업 화면</button>
          <button onClick={() => setViewer("team")} className={`rounded-lg px-3 py-2 text-xs font-bold ${viewer === "team" ? "bg-white text-ink shadow-sm" : "text-muted"}`}>팀원이 보는 화면</button>
        </div>
      </div>

      <section className="rounded-card border border-line bg-white p-5 shadow-card md:p-7">
        <div className="flex flex-col justify-between gap-4 border-b border-line pb-6 md:flex-row md:items-start">
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <StatusBadge status={submitted ? "판정 중" : task.status} />
              <span className="rounded-full bg-danger-soft px-2.5 py-1 text-xs font-extrabold text-danger">{task.dday}</span>
              {readonly && <span className="rounded-full bg-surface px-2.5 py-1 text-xs font-extrabold text-muted">읽기 전용</span>}
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight text-ink md:text-3xl">{task.title}</h1>
            <div className="mt-4 flex flex-wrap items-center gap-4 text-sm text-muted">
              <span className="flex items-center gap-2">
                <span className={`grid size-7 place-items-center rounded-lg text-xs font-extrabold ${task.avatarClass}`}>{task.avatar}</span>
                담당자 <strong className="text-ink">{task.owner}</strong>
              </span>
              <span className="flex items-center gap-1.5">
                <PlanIcon className="size-4"><rect x="3" y="5" width="18" height="16" rx="3" /><path d="M8 3v4M16 3v4M3 10h18" /></PlanIcon>
                마감 {task.due}
              </span>
            </div>
          </div>
          <span className={`flex items-center gap-1.5 text-xs font-bold ${saved ? "text-success" : "text-warning"}`}>
            <span className={`size-2 rounded-full ${saved ? "bg-success" : "bg-warning"}`} />
            {saved ? "저장됨" : "저장 중…"}
          </span>
        </div>

        <div className="border-b border-line py-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-extrabold text-ink">일정 진행 위치</h2>
              <p className="mt-1 text-xs text-muted">{task.start}부터 {task.due}까지</p>
            </div>
            <span className="text-sm font-extrabold text-brand">현재 57%</span>
          </div>
          <div className="relative mt-5">
            <div className="h-2 rounded-full bg-surface">
              <div className="h-2 w-task-timeline rounded-full bg-brand" />
            </div>
            <span className="checkpoint-timeline-marker absolute -top-1 grid size-4 place-items-center rounded-full border-2 border-white bg-warning shadow-sm" />
            <span className="task-timeline-marker absolute -top-1.5 grid size-5 place-items-center rounded-full border-4 border-white bg-brand shadow-sm">
              <span className="absolute -top-7 whitespace-nowrap rounded-full bg-brand px-2 py-1 text-tiny font-extrabold text-white">오늘</span>
            </span>
            <div className="mt-3 flex justify-between text-xs font-semibold text-muted">
              <span>시작</span>
              <span className="text-warning">중간점검</span>
              <span>마감</span>
            </div>
          </div>
          {!task.checkpointSubmitted && (
            <div className="mt-5 flex items-start gap-3 rounded-xl border border-danger-line bg-danger-soft p-4">
              <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-white text-danger">
                <PlanIcon className="size-4"><path d="M12 8v5m0 3h.01" /><circle cx="12" cy="12" r="9" /></PlanIcon>
              </span>
              <div>
                <p className="text-sm font-extrabold text-danger">중간 점검 미제출</p>
                <p className="mt-1 text-xs leading-relaxed text-muted">예정된 중간 점검 결과가 아직 제출되지 않았어요. 현재 진행 상황을 간단히 공유해 주세요.</p>
              </div>
            </div>
          )}
        </div>

        <div className="grid gap-7 pt-6 lg:grid-cols-task-detail">
          <div>
            <h2 className="text-sm font-extrabold text-ink">작업 내용</h2>
            <div className="mt-3 overflow-hidden rounded-xl border border-line">
              <div className="flex items-center gap-1 border-b border-line bg-surface/60 px-3 py-2 text-xs font-bold text-muted">
                {["B", "I", "U", "H1", "• 목록"].map((tool) => (
                  <button key={tool} disabled={readonly} className="rounded-md px-2 py-1.5 hover:bg-white disabled:cursor-default">{tool}</button>
                ))}
              </div>
              <textarea
                readOnly={readonly}
                defaultValue="경쟁 서비스의 주요 기능과 사용자 흐름을 조사하고 있습니다.\n\n현재 3개 서비스의 가입·체크인·리포트 기능을 비교했으며, 팀온에 적용할 수 있는 인사이트를 정리하는 중입니다."
                onChange={() => setSaved(false)}
                onBlur={() => setSaved(true)}
                rows={9}
                className="w-full resize-none px-4 py-4 text-sm leading-loose text-ink outline-none read-only:bg-surface/30"
              />
            </div>

            <h2 className="mt-6 text-sm font-extrabold text-ink">참고 링크</h2>
            <div className="mt-3 flex rounded-xl border border-line p-1.5 focus-within:border-brand">
              <input readOnly={readonly} defaultValue="https://docs.teamon.kr/research" className="min-w-0 flex-1 bg-transparent px-3 text-sm text-brand outline-none" />
              {!readonly && <button className="rounded-lg bg-surface px-3 py-2 text-xs font-bold text-muted">링크 붙이기</button>}
            </div>

            <h2 className="mt-6 text-sm font-extrabold text-ink">파일 첨부</h2>
            <label className={`mt-3 flex items-center justify-between rounded-xl border border-dashed border-line p-4 ${readonly ? "bg-surface/30" : "cursor-pointer hover:border-brand/40 hover:bg-brand-soft/20"}`}>
              <span className="flex min-w-0 items-center gap-3">
                <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-brand-soft text-brand">
                  <PlanIcon className="size-4"><path d="M6 2h8l4 4v16H6Z" /><path d="M14 2v5h5" /></PlanIcon>
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-bold text-ink">{attachment}</span>
                  <span className="mt-0.5 block text-xs text-muted">4.8 MB</span>
                </span>
              </span>
              {!readonly && <span className="text-xs font-bold text-brand">파일 바꾸기</span>}
              {!readonly && <input type="file" className="hidden" onChange={(event) => event.target.files?.[0] && setAttachment(event.target.files[0].name)} />}
            </label>

            {!readonly ? (
              <div className="mt-7 flex justify-end">
                <button
                  onClick={() => setSubmitted(true)}
                  className="flex items-center gap-2 rounded-xl bg-brand px-7 py-3.5 text-sm font-extrabold text-white shadow-brand hover:bg-brand-hover"
                >
                  <PlanIcon className="size-4"><path d="m5 12 4 4L19 6" /></PlanIcon>
                  {submitted ? "제출 완료" : "제출"}
                </button>
              </div>
            ) : submitted || task.status === "완료" || task.status === "보완 필요" ? (
              <div className="mt-7 flex items-center justify-between rounded-xl bg-surface p-4">
                <p className="text-sm font-semibold text-muted">제출된 결과물에 의견이 있나요?</p>
                <button onClick={() => setRequestOpen(true)} className="rounded-xl border border-brand/20 bg-white px-4 py-2.5 text-sm font-extrabold text-brand">
                  다시 봐주세요
                </button>
              </div>
            ) : (
              <p className="mt-7 rounded-xl bg-surface p-4 text-center text-sm font-semibold text-muted">아직 제출되지 않은 작업이에요.</p>
            )}
          </div>

          <aside>
            <div className="rounded-2xl bg-surface/70 p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-extrabold text-ink">완료 조건</h2>
                <span className="text-xs font-bold text-muted">2 / {task.conditions.length}</span>
              </div>
              <div className="mt-4 space-y-3">
                {task.conditions.map((condition, index) => (
                  <label key={condition} className="flex items-start gap-2.5 text-sm leading-relaxed text-ink">
                    <input type="checkbox" defaultChecked={index < 2} disabled={readonly} className="mt-0.5 size-4 shrink-0 accent-brand" />
                    {condition}
                  </label>
                ))}
              </div>
              <div className="mt-5 border-t border-line pt-4">
                {!aiChecked ? (
                  <button
                    onClick={() => setAiChecked(true)}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-ink px-4 py-3 text-xs font-extrabold text-white hover:bg-ink/90"
                  >
                    <PlanIcon className="size-4"><path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Zm6 11 .8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8L18 14Z" /></PlanIcon>
                    AI로 미리 확인
                  </button>
                ) : (
                  <div className="rounded-xl border border-brand/15 bg-brand-soft/60 p-4">
                    <div className="flex items-center gap-2 text-xs font-extrabold text-brand">
                      <PlanIcon className="size-4"><path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Z" /></PlanIcon>
                      AI 사전 확인 결과
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-ink">3개 조건 중 2개는 충분해 보여요. 마지막 인사이트를 구체적인 근거와 함께 한 가지 더 작성해 주세요.</p>
                    <p className="mt-2 text-xs font-bold text-warning">예상 판정 · 보완 필요</p>
                  </div>
                )}
              </div>
            </div>
            <div className="mt-4 rounded-2xl border border-brand/15 bg-brand-soft/40 p-5">
              <p className="text-sm font-extrabold text-brand">제출 전 확인해 주세요</p>
              <p className="mt-2 text-xs leading-relaxed text-muted">완료 조건을 모두 충족하면 작업을 한 번에 승인받을 가능성이 높아져요.</p>
            </div>
          </aside>
        </div>
      </section>

      <section className="mt-6 rounded-card border border-line bg-white p-5 shadow-card md:p-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-extrabold text-ink">댓글</h2>
            <p className="mt-1 text-sm text-muted">작업에 관한 질문과 피드백을 남겨주세요.</p>
          </div>
          <span className="rounded-full bg-surface px-3 py-1 text-xs font-bold text-muted">{comments.length}개</span>
        </div>
        <div className="mt-5 space-y-4">
          {comments.map((comment) => (
            <div key={comment.id} className="flex gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-avatar-purple text-xs font-extrabold text-avatar-purple-text">{comment.avatar}</span>
              <div className="min-w-0 flex-1 rounded-2xl bg-surface/70 px-4 py-3">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm font-extrabold text-ink">{comment.author}</p>
                  <p className="text-xs text-muted">{comment.time}</p>
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-ink">{comment.body}</p>
              </div>
            </div>
          ))}
        </div>
        <form
          className="mt-5 flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (!commentText.trim()) return;
            setComments((current) => [...current, { id: Date.now(), author: "김민준", avatar: "민", body: commentText.trim(), time: "방금 전" }]);
            setCommentText("");
          }}
        >
          <input
            value={commentText}
            onChange={(event) => setCommentText(event.target.value)}
            placeholder="댓글을 입력하세요"
            className="min-w-0 flex-1 rounded-xl border border-line px-4 py-3 text-sm outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft"
          />
          <button className="rounded-xl bg-brand px-5 py-3 text-sm font-extrabold text-white hover:bg-brand-hover">등록</button>
        </form>
      </section>

      {!readonly && <SubmissionStates />}
      {requestOpen && <ReviewRequestModal onClose={() => setRequestOpen(false)} />}
    </div>
  );
}

function TeamPlan({ initialTaskId }: { initialTaskId?: number }) {
  const [tab, setTab] = useState<"list" | "calendar" | "gantt">("calendar");
  const [tasks, setTasks] = useState(initialTasks);
  const [selectedTask, setSelectedTask] = useState<Task | null>(
    initialTasks.find((task) => task.id === initialTaskId) ?? null,
  );
  const [addOpen, setAddOpen] = useState(false);
  const [uploader, setUploader] = useState("전체");

  if (selectedTask) {
    return <TaskDetail task={selectedTask} onBack={() => setSelectedTask(null)} />;
  }

  return (
    <div className="mx-auto max-w-dashboard px-5 py-7 md:px-8 md:py-9">
      <section className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <div className="mb-2 flex items-center gap-2">
            <p className="text-sm font-bold text-brand">TEAM PLAN</p>
            <span className="rounded-full bg-brand-soft px-2 py-1 text-xs font-extrabold text-brand">조장 권한</span>
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">이번 주 프로젝트 일정</h1>
          <p className="mt-2 text-sm font-medium text-muted md:text-base">달력과 간트를 오가며 해야 할 일과 마감을 확인해요.</p>
        </div>
        <button onClick={() => setAddOpen(true)} className="flex items-center justify-center gap-2 rounded-xl bg-brand px-5 py-3 text-sm font-extrabold text-white shadow-brand hover:bg-brand-hover">
          <PlanIcon className="size-4"><path d="M12 5v14M5 12h14" /></PlanIcon>
          작업 추가
        </button>
      </section>

      <section className="mt-7 overflow-hidden rounded-card border border-line bg-white shadow-card">
        <div className="flex items-center justify-between border-b border-line p-4 md:px-6">
          <div className="flex rounded-xl bg-surface p-1">
            {(["list", "calendar", "gantt"] as const).map((item) => (
              <button key={item} onClick={() => setTab(item)} className={`rounded-lg px-5 py-2 text-sm font-bold ${tab === item ? "bg-white text-ink shadow-sm" : "text-muted"}`}>
                {item === "list" ? "목록" : item === "calendar" ? "달력" : "간트"}
              </button>
            ))}
          </div>
          <div className="hidden items-center gap-4 text-xs font-semibold text-muted sm:flex">
            <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-success" />완료</span>
            <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-brand" />진행 중</span>
            <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-danger" />보완 필요</span>
          </div>
        </div>

        {tab === "list" ? (
          <div className="overflow-x-auto">
            <div className="min-w-plan-table">
              <div className="grid grid-cols-plan-table border-b border-line bg-surface/70 px-6 py-3 text-xs font-bold text-muted">
                <span>작업명</span><span>담당자</span><span>시작일</span><span>마감</span><span>결과물</span><span>상태</span><span />
              </div>
              {[...tasks].sort((a, b) => a.due.localeCompare(b.due)).map((task) => (
                <div key={task.id} className="grid grid-cols-plan-table items-center border-b border-line px-6 py-4 last:border-0 hover:bg-surface/40">
                  <button onClick={() => setSelectedTask(task)} className="min-w-0 pr-4 text-left">
                    <span className="flex items-center gap-2">
                      <span className="truncate text-sm font-extrabold text-ink">{task.title}</span>
                      {task.proposed && !task.confirmed && <span className="shrink-0 rounded-full bg-warning-soft px-2 py-1 text-xs font-extrabold text-warning">제안됨</span>}
                    </span>
                    <span className="mt-1 block text-xs text-muted">{task.dday}</span>
                  </button>
                  <span className="flex items-center gap-2 text-sm font-semibold text-ink">
                    <span className={`grid size-8 place-items-center rounded-lg text-xs font-extrabold ${task.avatarClass}`}>{task.avatar}</span>{task.owner}
                  </span>
                  <span className="text-sm text-muted">{task.start}</span>
                  <span className="text-sm font-semibold text-ink">{task.due}</span>
                  <span className="text-sm text-muted">{task.resultType}</span>
                  <StatusBadge status={task.status} />
                  <span className="text-right">
                    {task.proposed && !task.confirmed ? (
                      <button
                        onClick={() => setTasks((current) => current.map((item) => item.id === task.id ? { ...item, confirmed: true } : item))}
                        className="rounded-lg bg-ink px-3 py-2 text-xs font-extrabold text-white"
                      >
                        확정
                      </button>
                    ) : (
                      <button onClick={() => setSelectedTask(task)} aria-label={`${task.title} 열기`} className="text-muted hover:text-brand">
                        <PlanIcon className="size-4"><path d="m9 18 6-6-6-6" /></PlanIcon>
                      </button>
                    )}
                  </span>
                </div>
              ))}
            </div>
          </div>
        ) : tab === "calendar" ? (
          <div>
            <div className="flex flex-col gap-3 border-b border-line px-5 py-4 md:flex-row md:items-center md:justify-between md:px-6">
              <div>
                <p className="text-sm font-extrabold text-ink">3월 17일 – 23일</p>
                <p className="mt-1 text-xs text-muted">일정을 누르면 상세 정보로 이동해요.</p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-xs font-bold text-muted">등록자</span>
                {["전체", "김민준", "이서연", "박지훈", "최유진"].map((name) => (
                  <button
                    key={name}
                    onClick={() => setUploader(name)}
                    className={`rounded-full px-3 py-1.5 text-xs font-bold ${
                      uploader === name ? "bg-ink text-white" : "bg-surface text-muted hover:text-ink"
                    }`}
                  >
                    {name}
                  </button>
                ))}
              </div>
            </div>
            <div className="overflow-x-auto">
              <div className="grid min-w-calendar grid-cols-7">
                {[
                  ["월", "17"],
                  ["화", "18"],
                  ["수", "19"],
                  ["목", "20"],
                  ["금", "21"],
                  ["토", "22"],
                  ["일", "23"],
                ].map(([day, date], dayIndex) => {
                  const dayTasks = tasks.filter((task) => {
                    const matchesUploader = uploader === "전체" || task.uploadedBy === uploader;
                    const dueDate = Number(task.due.match(/\d+(?=일)/)?.[0]);
                    const startDate = Number(task.start.match(/\d+(?=일)/)?.[0]);
                    return matchesUploader && (dueDate === Number(date) || startDate === Number(date));
                  });
                  return (
                    <div
                      key={date}
                      className={`min-h-calendar-day border-r border-line p-3 last:border-r-0 ${
                        dayIndex === 1 ? "bg-brand-soft/30" : ""
                      }`}
                    >
                      <div className="mb-3 flex items-center justify-between">
                        <span className={`text-xs font-bold ${dayIndex >= 5 ? "text-danger" : "text-muted"}`}>{day}</span>
                        <span className={`grid size-7 place-items-center rounded-full text-sm font-extrabold ${
                          dayIndex === 1 ? "bg-brand text-white" : "text-ink"
                        }`}>{date}</span>
                      </div>
                      <div className="space-y-2">
                        {dayTasks.map((task) => (
                          <button
                            key={`${date}-${task.id}`}
                            onClick={() => setSelectedTask(task)}
                            className={`w-full rounded-xl border p-2.5 text-left transition hover:-translate-y-0.5 hover:shadow-sm ${
                              task.status === "완료"
                                ? "border-success/15 bg-success-soft/70"
                                : task.status === "보완 필요"
                                  ? "border-danger/15 bg-danger-soft/70"
                                  : "border-brand/15 bg-brand-soft/70"
                            }`}
                          >
                            <span className="block truncate text-xs font-extrabold text-ink">{task.title}</span>
                            <span className="mt-2 flex items-center justify-between gap-1">
                              <span className="flex min-w-0 items-center gap-1 text-xs font-semibold text-muted">
                                <span className={`grid size-5 shrink-0 place-items-center rounded-md text-tiny font-extrabold ${task.avatarClass}`}>{task.avatar}</span>
                                <span className="truncate">등록 {task.uploadedBy}</span>
                              </span>
                              <span className="shrink-0 text-tiny font-extrabold text-muted">
                                {task.start.includes(date) ? "시작" : "마감"}
                              </span>
                            </span>
                          </button>
                        ))}
                        {dayTasks.length === 0 && <p className="py-5 text-center text-xs text-muted/60">일정 없음</p>}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center justify-between border-t border-line bg-surface/40 px-5 py-3 md:px-6">
              <p className="text-xs font-semibold text-muted">등록자 필터로 팀원별 일정을 따로 확인할 수 있어요.</p>
              <button onClick={() => setTab("gantt")} className="flex items-center gap-1 text-xs font-extrabold text-brand">
                간트로 보기
                <PlanIcon className="size-3.5"><path d="m9 18 6-6-6-6" /></PlanIcon>
              </button>
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <div className="min-w-plan-gantt">
              <div className="grid grid-cols-plan-gantt border-b border-line bg-surface/70">
                <div className="border-r border-line px-6 py-4 text-xs font-bold text-muted">작업</div>
                <div className="grid grid-cols-7">
                  {["3/17 월", "3/18 화", "3/19 수", "3/20 목", "3/21 금", "3/22 토", "3/23 일"].map((date, index) => (
                    <div key={date} className={`border-r border-line py-4 text-center text-xs font-bold last:border-0 ${index === 1 ? "bg-brand-soft text-brand" : "text-muted"}`}>{date}</div>
                  ))}
                </div>
              </div>
              {tasks.map((task) => (
                <div key={task.id} className="grid grid-cols-plan-gantt border-b border-line last:border-0">
                  <button onClick={() => setSelectedTask(task)} className="flex items-center gap-3 border-r border-line px-6 py-3 text-left">
                    <span className={`grid size-8 shrink-0 place-items-center rounded-lg text-xs font-extrabold ${task.avatarClass}`}>{task.avatar}</span>
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-bold text-ink">{task.title}</span>
                      <span className="mt-0.5 block text-xs text-muted">{task.owner}</span>
                    </span>
                  </button>
                  <div className="relative grid grid-cols-7 items-center">
                    {Array.from({ length: 7 }).map((_, index) => <span key={index} className={`h-full border-r border-line/70 last:border-0 ${index === 1 ? "bg-brand-soft/30" : ""}`} />)}
                    <div className={`plan-gantt-bar z-10 mx-2 flex h-8 items-center rounded-lg px-3 text-xs font-extrabold text-white shadow-sm ${task.gantt} ${ganttStyle[task.status]}`}>
                      <span className="truncate">{task.status}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <p className="border-t border-line bg-surface/40 px-6 py-3 text-xs font-semibold text-muted">일정 수정은 목록에서 작업을 선택해 진행해 주세요.</p>
          </div>
        )}
      </section>

      {addOpen && <AddTaskModal onClose={() => setAddOpen(false)} onAdd={(task) => { setTasks((current) => [...current, task]); setAddOpen(false); }} />}
    </div>
  );
}

export default TeamPlan;
