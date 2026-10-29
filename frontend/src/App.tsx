import { useRef, useState, type FormEvent, type ReactNode } from "react";
import TeamPlan from "./pages/TeamPlan";

type Screen = "dashboard" | "plan" | "files" | "profile";
type AuthView = "login" | "signup";

type IconName =
  | "grid"
  | "users"
  | "pulse"
  | "check"
  | "settings"
  | "bell"
  | "search"
  | "arrow"
  | "clock"
  | "warning"
  | "message"
  | "chevron"
  | "plus"
  | "calendar"
  | "sparkle"
  | "menu"
  | "folder"
  | "upload"
  | "user"
  | "logout"
  | "mail"
  | "lock"
  | "download"
  | "file";

function Icon({ name, className = "size-5" }: { name: IconName; className?: string }) {
  const paths: Record<IconName, ReactNode> = {
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="2" />
        <rect x="14" y="3" width="7" height="7" rx="2" />
        <rect x="3" y="14" width="7" height="7" rx="2" />
        <rect x="14" y="14" width="7" height="7" rx="2" />
      </>
    ),
    users: (
      <>
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
        <circle cx="9" cy="7" r="4" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
      </>
    ),
    pulse: <path d="M3 12h4l2.5-7 5 14 2.5-7h4" />,
    check: <path d="m5 12 4 4L19 6" />,
    settings: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.83 2.83-.06-.06A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 .6 1.7 1.7 0 0 0-.4 1.1V21H9.6v-.1A1.7 1.7 0 0 0 8.5 19.4a1.7 1.7 0 0 0-1.88.34l-.06.06-2.83-2.83.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-.6-1 1.7 1.7 0 0 0-1.1-.4H3V9.6h.1A1.7 1.7 0 0 0 4.6 8.5a1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.83-2.83.06.06A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-.6 1.7 1.7 0 0 0 .4-1.1V3h4v.1A1.7 1.7 0 0 0 15.5 4.6a1.7 1.7 0 0 0 1.88-.34l.06-.06 2.83 2.83-.06.06A1.7 1.7 0 0 0 19.4 9c.12.37.34.71.63.98.3.27.68.42 1.07.42h.1v4h-.1A1.7 1.7 0 0 0 19.4 15Z" />
      </>
    ),
    bell: (
      <>
        <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
        <path d="M13.7 21a2 2 0 0 1-3.4 0" />
      </>
    ),
    search: (
      <>
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-4-4" />
      </>
    ),
    arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
    clock: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </>
    ),
    warning: (
      <>
        <path d="M10.3 3.8 2.4 18a2 2 0 0 0 1.8 3h15.6a2 2 0 0 0 1.8-3L13.7 3.8a2 2 0 0 0-3.4 0Z" />
        <path d="M12 9v4m0 4h.01" />
      </>
    ),
    message: (
      <>
        <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4Z" />
        <path d="M8 9h8M8 13h5" />
      </>
    ),
    chevron: <path d="m9 18 6-6-6-6" />,
    plus: <path d="M12 5v14M5 12h14" />,
    calendar: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="3" />
        <path d="M16 3v4M8 3v4M3 10h18" />
      </>
    ),
    sparkle: <path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Zm6 11 .8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8L18 14Z" />,
    menu: <path d="M4 7h16M4 12h16M4 17h16" />,
    folder: (
      <path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
    ),
    upload: (
      <>
        <path d="M12 16V4m-4 4 4-4 4 4" />
        <path d="M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" />
      </>
    ),
    user: (
      <>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 21a8 8 0 0 1 16 0" />
      </>
    ),
    logout: <path d="M10 17l5-5-5-5m5 5H3m11-8h5a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5" />,
    mail: (
      <>
        <rect x="3" y="5" width="18" height="14" rx="2" />
        <path d="m3 7 9 6 9-6" />
      </>
    ),
    lock: (
      <>
        <rect x="4" y="10" width="16" height="11" rx="2" />
        <path d="M8 10V7a4 4 0 0 1 8 0v3" />
      </>
    ),
    download: (
      <>
        <path d="M12 4v12m-4-4 4 4 4-4" />
        <path d="M4 20h16" />
      </>
    ),
    file: (
      <>
        <path d="M6 2h8l4 4v16H6Z" />
        <path d="M14 2v5h5M9 13h6M9 17h4" />
      </>
    ),
  };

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
      {paths[name]}
    </svg>
  );
}

const teamMembers = [
  {
    name: "김민준",
    role: "프론트엔드",
    avatar: "민",
    avatarClass: "bg-avatar-blue text-avatar-blue-text",
    status: "순항",
    statusClass: "bg-success-soft text-success",
    task: "대시보드 UI 구현",
    activity: "12분 전",
    progress: 82,
    progressClass: "w-progress-82",
    bar: "bg-brand",
  },
  {
    name: "이서연",
    role: "프로덕트 디자인",
    avatar: "서",
    avatarClass: "bg-avatar-purple text-avatar-purple-text",
    status: "확인 필요",
    statusClass: "bg-warning-soft text-warning",
    task: "온보딩 플로우",
    activity: "1일 전",
    progress: 45,
    progressClass: "w-progress-45",
    bar: "bg-warning",
  },
  {
    name: "박지훈",
    role: "백엔드",
    avatar: "지",
    avatarClass: "bg-avatar-green text-avatar-green-text",
    status: "순항",
    statusClass: "bg-success-soft text-success",
    task: "알림 API 연동",
    activity: "38분 전",
    progress: 68,
    progressClass: "w-progress-68",
    bar: "bg-brand",
  },
  {
    name: "최유진",
    role: "기획 · PM",
    avatar: "유",
    avatarClass: "bg-avatar-orange text-avatar-orange-text",
    status: "지연",
    statusClass: "bg-danger-soft text-danger",
    task: "사용자 인터뷰 정리",
    activity: "3일 전",
    progress: 24,
    progressClass: "w-progress-24",
    bar: "bg-danger",
  },
];

function Sidebar({
  open,
  onClose,
  active,
  onNavigate,
  onLogout,
}: {
  open: boolean;
  onClose: () => void;
  active: Screen;
  onNavigate: (screen: Screen) => void;
  onLogout: () => void;
}) {
  const navItems: {
    label: string;
    icon: IconName;
    screen: Screen;
    badge?: string;
  }[] = [
    { label: "대시보드", icon: "grid", screen: "dashboard" },
    { label: "팀 계획표", icon: "calendar", screen: "plan" },
    { label: "팀 파일함", icon: "folder", screen: "files" },
    { label: "내 프로필", icon: "user", screen: "profile" },
    { label: "체크인", icon: "check", screen: "dashboard", badge: "3" },
  ];

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-ink/20 backdrop-blur-sm lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-sidebar flex-col border-r border-line bg-white px-4 py-6 transition-transform lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center gap-3 px-2">
          <div className="grid size-10 place-items-center rounded-logo bg-brand text-white shadow-brand">
            <Icon name="pulse" className="size-6" />
          </div>
          <div>
            <div className="text-lg font-extrabold tracking-tight text-ink">팀온</div>
            <div className="text-xs font-medium text-muted">Team, always on.</div>
          </div>
        </div>

        <nav className="mt-10 space-y-1.5">
          {navItems.map((item) => (
            <button
              key={item.label}
              onClick={() => {
                onNavigate(item.screen);
                onClose();
              }}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-semibold transition ${
                active === item.screen && item.label !== "체크인"
                  ? "bg-brand-soft text-brand"
                  : "text-muted hover:bg-surface hover:text-ink"
              }`}
            >
              <Icon name={item.icon} className="size-5" />
              <span>{item.label}</span>
              {item.badge && (
                <span className="ml-auto grid size-5 place-items-center rounded-full bg-brand text-xs text-white">
                  {item.badge}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="mt-auto rounded-2xl bg-ink p-4 text-white">
          <div className="mb-3 grid size-8 place-items-center rounded-lg bg-white/10 text-brand-light">
            <Icon name="sparkle" className="size-4" />
          </div>
          <p className="text-sm font-bold">이번 주 팀 리포트</p>
          <p className="mt-1 text-xs leading-relaxed text-white/55">
            팀의 협업 흐름과 위험 신호를 확인해 보세요.
          </p>
          <button className="mt-3 flex items-center gap-1 text-xs font-bold text-brand-light">
            리포트 보기 <Icon name="arrow" className="size-3.5" />
          </button>
        </div>

        <button
          onClick={onLogout}
          className="mt-4 flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-semibold text-muted hover:bg-danger-soft hover:text-danger"
        >
          <Icon name="logout" className="size-5" />
          로그아웃
        </button>
      </aside>
    </>
  );
}

function StatCard({
  icon,
  iconClass,
  label,
  value,
  suffix,
  change,
  changeClass,
}: {
  icon: IconName;
  iconClass: string;
  label: string;
  value: string;
  suffix?: string;
  change: string;
  changeClass: string;
}) {
  return (
    <article className="rounded-card border border-line bg-white p-5 shadow-card">
      <div className="flex items-start justify-between">
        <div className={`grid size-10 place-items-center rounded-xl ${iconClass}`}>
          <Icon name={icon} className="size-5" />
        </div>
        <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${changeClass}`}>
          {change}
        </span>
      </div>
      <p className="mt-5 text-sm font-semibold text-muted">{label}</p>
      <p className="mt-1 text-3xl font-extrabold tracking-tight text-ink">
        {value}
        {suffix && <span className="ml-1 text-base font-bold text-muted">{suffix}</span>}
      </p>
    </article>
  );
}

function AuthPage({
  view,
  onChangeView,
  onSuccess,
}: {
  view: AuthView;
  onChangeView: (view: AuthView) => void;
  onSuccess: () => void;
}) {
  const isLogin = view === "login";
  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    onSuccess();
  };

  return (
    <div className="min-h-screen bg-canvas p-4 md:p-6">
      <div className="mx-auto grid min-h-auth max-w-auth overflow-hidden rounded-auth border border-line bg-white shadow-auth lg:grid-cols-auth">
        <section className="relative hidden overflow-hidden bg-ink p-12 text-white lg:flex lg:flex-col">
          <div className="absolute -right-24 -top-24 size-auth-orb rounded-full bg-brand/30 blur-auth" />
          <div className="absolute -bottom-32 -left-20 size-auth-orb rounded-full bg-brand/20 blur-auth" />
          <div className="relative flex items-center gap-3">
            <div className="grid size-11 place-items-center rounded-logo bg-brand shadow-brand">
              <Icon name="pulse" className="size-6" />
            </div>
            <div>
              <p className="text-xl font-extrabold tracking-tight">팀온</p>
              <p className="text-xs font-medium text-white/50">Team, always on.</p>
            </div>
          </div>
          <div className="relative my-auto max-w-auth-copy">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-xs font-bold text-brand-light">
              <Icon name="sparkle" className="size-3.5" />
              건강한 팀워크의 시작
            </span>
            <h1 className="mt-6 text-4xl font-extrabold leading-tight tracking-tight">
              서로의 진행을 알고,
              <br />
              끝까지 함께해요.
            </h1>
            <p className="mt-5 text-base leading-relaxed text-white/60">
              부담 없는 체크인과 위험 신호로 팀 프로젝트의 갑작스러운 이탈을 예방하세요.
            </p>
            <div className="mt-10 grid grid-cols-3 gap-3">
              {[
                ["92%", "체크인 참여율"],
                ["4.8점", "팀 만족도"],
                ["-37%", "응답 지연"],
              ].map(([value, label]) => (
                <div key={label} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                  <p className="text-xl font-extrabold">{value}</p>
                  <p className="mt-1 text-xs text-white/45">{label}</p>
                </div>
              ))}
            </div>
          </div>
          <p className="relative text-xs text-white/35">감시보다 연결을, 독촉보다 이해를.</p>
        </section>

        <section className="flex items-center justify-center px-6 py-10 md:px-14">
          <div className="w-full max-w-form">
            <div className="mb-9 flex items-center gap-3 lg:hidden">
              <div className="grid size-10 place-items-center rounded-logo bg-brand text-white shadow-brand">
                <Icon name="pulse" className="size-5" />
              </div>
              <p className="text-xl font-extrabold tracking-tight text-ink">팀온</p>
            </div>
            <div>
              <p className="text-sm font-extrabold text-brand">
                {isLogin ? "다시 만나서 반가워요" : "팀온과 함께 시작해요"}
              </p>
              <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
                {isLogin ? "로그인" : "회원가입"}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-muted">
                {isLogin
                  ? "팀의 오늘을 확인하러 가볼까요?"
                  : "계정을 만들고 팀원을 초대해 보세요."}
              </p>
            </div>

            <form className="mt-8 space-y-4" onSubmit={handleSubmit}>
              {!isLogin && (
                <label className="block">
                  <span className="mb-2 block text-sm font-bold text-ink">이름</span>
                  <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                    <Icon name="user" className="size-5 text-muted" />
                    <input
                      required
                      className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                      placeholder="이름을 입력해 주세요"
                    />
                  </div>
                </label>
              )}
              <label className="block">
                <span className="mb-2 block text-sm font-bold text-ink">이메일</span>
                <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                  <Icon name="mail" className="size-5 text-muted" />
                  <input
                    required
                    type="email"
                    className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                    placeholder="name@example.com"
                  />
                </div>
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-bold text-ink">비밀번호</span>
                <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                  <Icon name="lock" className="size-5 text-muted" />
                  <input
                    required
                    type="password"
                    minLength={6}
                    className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                    placeholder="6자 이상 입력해 주세요"
                  />
                </div>
              </label>
              {!isLogin && (
                <label className="block">
                  <span className="mb-2 block text-sm font-bold text-ink">팀 이름</span>
                  <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                    <Icon name="users" className="size-5 text-muted" />
                    <input
                      required
                      className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                      placeholder="예: 사이드 프로젝트 팀"
                    />
                  </div>
                </label>
              )}
              {isLogin && (
                <div className="flex items-center justify-between text-xs">
                  <label className="flex items-center gap-2 font-semibold text-muted">
                    <input type="checkbox" className="size-4 accent-brand" />
                    로그인 유지
                  </label>
                  <button type="button" className="font-bold text-brand">
                    비밀번호 찾기
                  </button>
                </div>
              )}
              <button className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-5 py-3.5 text-sm font-extrabold text-white shadow-brand transition hover:bg-brand-hover">
                {isLogin ? "로그인하기" : "계정 만들기"}
                <Icon name="arrow" className="size-4" />
              </button>
            </form>
            <p className="mt-7 text-center text-sm text-muted">
              {isLogin ? "아직 계정이 없나요?" : "이미 계정이 있나요?"}{" "}
              <button
                onClick={() => onChangeView(isLogin ? "signup" : "login")}
                className="font-extrabold text-brand"
              >
                {isLogin ? "회원가입" : "로그인"}
              </button>
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}

type TeamFile = {
  id: number;
  name: string;
  size: string;
  owner: string;
  date: string;
  type: string;
};

function FilesPage({
  files,
  onUpload,
}: {
  files: TeamFile[];
  onUpload: (files: FileList | null) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <div className="mx-auto max-w-dashboard px-5 py-7 md:px-8 md:py-9">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="mb-2 text-sm font-bold text-brand">TEAM FILES</p>
          <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">팀 파일함</h1>
          <p className="mt-2 text-sm font-medium text-muted md:text-base">
            팀에 필요한 자료를 한곳에서 안전하게 공유하세요.
          </p>
        </div>
        <input
          ref={inputRef}
          type="file"
          multiple
          className="hidden"
          onChange={(event) => {
            onUpload(event.target.files);
            event.target.value = "";
          }}
        />
        <button
          onClick={() => inputRef.current?.click()}
          className="flex items-center justify-center gap-2 rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white shadow-brand hover:bg-brand-hover"
        >
          <Icon name="upload" className="size-4" /> 파일 업로드
        </button>
      </section>

      <section
        onClick={() => inputRef.current?.click()}
        className="mt-7 cursor-pointer rounded-card border-2 border-dashed border-brand/25 bg-brand-soft/40 p-8 text-center transition hover:border-brand/50 hover:bg-brand-soft/70"
      >
        <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-white text-brand shadow-sm">
          <Icon name="upload" className="size-6" />
        </div>
        <h2 className="mt-4 text-base font-extrabold text-ink">파일을 선택해 업로드하세요</h2>
        <p className="mt-1 text-sm text-muted">문서, 이미지, 압축 파일 등 여러 파일을 한 번에 추가할 수 있어요.</p>
      </section>

      <section className="mt-5 overflow-hidden rounded-card border border-line bg-white shadow-card">
        <div className="flex items-center justify-between border-b border-line px-5 py-4 md:px-6">
          <div>
            <h2 className="text-lg font-extrabold text-ink">최근 파일</h2>
            <p className="mt-1 text-xs text-muted">총 {files.length}개의 파일</p>
          </div>
          <div className="rounded-full bg-success-soft px-3 py-1.5 text-xs font-bold text-success">
            1.2 GB 여유
          </div>
        </div>
        <div className="hidden grid-cols-files border-b border-line bg-surface/70 px-6 py-3 text-xs font-bold text-muted md:grid">
          <span>파일명</span>
          <span>업로드한 사람</span>
          <span>날짜</span>
          <span>크기</span>
          <span />
        </div>
        {files.map((file) => (
          <div
            key={file.id}
            className="grid gap-3 border-b border-line px-5 py-4 last:border-0 hover:bg-surface/40 md:grid-cols-files md:items-center md:px-6"
          >
            <div className="flex min-w-0 items-center gap-3">
              <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
                <Icon name="file" className="size-5" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-extrabold text-ink">{file.name}</p>
                <p className="mt-0.5 text-xs font-bold uppercase text-muted">{file.type}</p>
              </div>
            </div>
            <p className="text-sm font-semibold text-muted">{file.owner}</p>
            <p className="text-sm text-muted">{file.date}</p>
            <p className="text-sm text-muted">{file.size}</p>
            <button aria-label={`${file.name} 다운로드`} className="grid size-9 place-items-center rounded-lg text-muted hover:bg-brand-soft hover:text-brand">
              <Icon name="download" className="size-4" />
            </button>
          </div>
        ))}
      </section>
    </div>
  );
}

function ProfilePage() {
  const [saved, setSaved] = useState(false);

  return (
    <div className="mx-auto max-w-profile px-5 py-7 md:px-8 md:py-9">
      <div>
        <p className="mb-2 text-sm font-bold text-brand">MY PROFILE</p>
        <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">내 프로필</h1>
        <p className="mt-2 text-sm font-medium text-muted md:text-base">
          팀원에게 보여지는 정보와 나의 협업 방식을 관리하세요.
        </p>
      </div>

      <div className="mt-7 grid gap-5 lg:grid-cols-profile">
        <aside className="rounded-card border border-line bg-white p-6 text-center shadow-card">
          <div className="relative mx-auto w-fit">
            <div className="grid size-profile-avatar place-items-center rounded-profile bg-avatar-blue text-3xl font-extrabold text-avatar-blue-text">
              민
            </div>
            <button className="absolute -bottom-1 -right-1 grid size-9 place-items-center rounded-xl border-4 border-white bg-brand text-white">
              <Icon name="upload" className="size-3.5" />
            </button>
          </div>
          <h2 className="mt-5 text-xl font-extrabold text-ink">김민준</h2>
          <p className="mt-1 text-sm text-muted">프론트엔드 개발자</p>
          <span className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-success-soft px-3 py-1.5 text-xs font-bold text-success">
            <span className="size-2 rounded-full bg-success" /> 활동 중
          </span>
          <div className="mt-6 grid grid-cols-2 border-t border-line pt-5">
            <div className="border-r border-line">
              <p className="text-xl font-extrabold text-ink">24</p>
              <p className="mt-1 text-xs text-muted">완료한 작업</p>
            </div>
            <div>
              <p className="text-xl font-extrabold text-ink">92%</p>
              <p className="mt-1 text-xs text-muted">체크인 참여</p>
            </div>
          </div>
        </aside>

        <section className="rounded-card border border-line bg-white p-5 shadow-card md:p-7">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-extrabold text-ink">기본 정보</h2>
              <p className="mt-1 text-sm text-muted">팀원들이 나를 이해하는 데 도움이 돼요.</p>
            </div>
            {saved && (
              <span className="rounded-full bg-success-soft px-3 py-1.5 text-xs font-bold text-success">
                저장 완료
              </span>
            )}
          </div>
          <form
            className="mt-6 grid gap-5 md:grid-cols-2"
            onSubmit={(event) => {
              event.preventDefault();
              setSaved(true);
              window.setTimeout(() => setSaved(false), 2000);
            }}
          >
            {[
              ["이름", "김민준"],
              ["직무", "프론트엔드 개발자"],
              ["이메일", "minjun@teamon.kr"],
              ["연락 가능 시간", "평일 10:00 - 22:00"],
            ].map(([label, value]) => (
              <label key={label} className="block">
                <span className="mb-2 block text-sm font-bold text-ink">{label}</span>
                <input
                  defaultValue={value}
                  className="w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft"
                />
              </label>
            ))}
            <label className="block md:col-span-2">
              <span className="mb-2 block text-sm font-bold text-ink">한 줄 소개</span>
              <textarea
                defaultValue="빠른 공유와 솔직한 피드백을 좋아해요. 막히는 일이 있다면 편하게 알려주세요!"
                rows={3}
                className="w-full resize-none rounded-xl border border-line bg-white px-4 py-3 text-sm leading-relaxed text-ink outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft"
              />
            </label>
            <div className="flex justify-end md:col-span-2">
              <button className="flex items-center gap-2 rounded-xl bg-brand px-5 py-3 text-sm font-extrabold text-white hover:bg-brand-hover">
                <Icon name="check" className="size-4" /> 변경사항 저장
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}

function DashboardSchedule({ onOpenTask }: { onOpenTask: (taskId?: number) => void }) {
  const [view, setView] = useState<"calendar" | "gantt">("calendar");
  const weeks = [
    {
      label: "전주",
      range: "3월 10일 – 16일",
      dates: ["10", "11", "12", "13", "14", "15", "16"],
      events: [
        { id: 2, date: "12", title: "인터뷰 질문지 작성", owner: "최유진", color: "bg-success-soft text-success" },
        { id: 5, date: "14", title: "랜딩 페이지 시안", owner: "이서연", color: "bg-brand-soft text-brand" },
      ],
    },
    {
      label: "이번 주",
      range: "3월 17일 – 23일",
      dates: ["17", "18", "19", "20", "21", "22", "23"],
      events: [
        { id: 2, date: "19", title: "사용자 인터뷰 정리", owner: "최유진", color: "bg-danger-soft text-danger" },
        { id: 1, date: "21", title: "경쟁 서비스 조사", owner: "김민준", color: "bg-brand-soft text-brand" },
        { id: 3, date: "22", title: "온보딩 와이어프레임", owner: "이서연", color: "bg-brand-soft text-brand" },
        { id: 4, date: "23", title: "알림 API 명세", owner: "박지훈", color: "bg-surface text-muted" },
      ],
    },
    {
      label: "다음 주",
      range: "3월 24일 – 30일",
      dates: ["24", "25", "26", "27", "28", "29", "30"],
      events: [
        { id: 6, date: "25", title: "주간 데모 영상", owner: "김민준", color: "bg-brand-soft text-brand" },
        { id: 4, date: "27", title: "알림 기능 QA", owner: "박지훈", color: "bg-warning-soft text-warning" },
      ],
    },
  ];
  const days = ["월", "화", "수", "목", "금", "토", "일"];
  const allDates = weeks.flatMap((item) => item.dates);
  const ganttRows = [
    { id: 2, title: "인터뷰 질문지 작성", owner: "최유진", status: "완료", bar: "dashboard-bar-a bg-success" },
    { id: 5, title: "랜딩 페이지 시안", owner: "이서연", status: "완료", bar: "dashboard-bar-b bg-success" },
    { id: 2, title: "사용자 인터뷰 정리", owner: "최유진", status: "보완 필요", bar: "dashboard-bar-c bg-danger" },
    { id: 1, title: "경쟁 서비스 시장 조사", owner: "김민준", status: "진행 중 · 82%", bar: "dashboard-bar-d bg-brand" },
    { id: 3, title: "온보딩 와이어프레임", owner: "이서연", status: "진행 중 · 45%", bar: "dashboard-bar-e bg-warning" },
    { id: 4, title: "알림 API 명세", owner: "박지훈", status: "시작 전", bar: "dashboard-bar-f bg-muted" },
  ];

  return (
    <section className="mt-4 overflow-hidden rounded-card border border-line bg-white shadow-card">
      <div className="flex flex-col gap-4 border-b border-line p-5 md:flex-row md:items-center md:justify-between md:px-6">
        <div>
          <div className="flex items-center gap-2">
            <span className="grid size-8 place-items-center rounded-lg bg-brand-soft text-brand">
              <Icon name="calendar" className="size-4" />
            </span>
            <h2 className="text-lg font-extrabold text-ink">프로젝트 일정</h2>
          </div>
          <p className="mt-2 text-sm text-muted">전주부터 다음 주까지 일정과 작업 흐름을 확인하세요.</p>
        </div>
        <div className="flex w-fit rounded-xl bg-surface p-1">
          {(["calendar", "gantt"] as const).map((item) => (
            <button
              key={item}
              onClick={() => setView(item)}
              className={`rounded-lg px-4 py-2 text-xs font-extrabold ${
                view === item ? "bg-white text-ink shadow-sm" : "text-muted"
              }`}
            >
              {item === "calendar" ? "달력" : "간트"}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-3 border-b border-line px-5 py-3 md:flex-row md:items-center md:justify-between md:px-6">
        <div>
          <p className="text-sm font-extrabold text-ink">3월 10일 – 30일</p>
          <p className="mt-1 text-xs text-muted">전주부터 다음 주까지 한 번에 표시하고 있어요.</p>
        </div>
        <span className="w-fit rounded-full bg-brand-soft px-3 py-1.5 text-xs font-extrabold text-brand">3주 전체</span>
      </div>

      {view === "calendar" ? (
        <div className="overflow-x-auto">
          <div className="min-w-dashboard-calendar">
            {weeks.map((calendarWeek) => (
              <div key={calendarWeek.label} className="border-b border-line last:border-b-0">
                <div className="border-b border-line bg-surface/40 px-4 py-2">
                  <span className="text-xs font-extrabold text-ink">{calendarWeek.label}</span>
                  <span className="ml-2 text-xs font-semibold text-muted">{calendarWeek.range}</span>
                </div>
                <div className="grid grid-cols-7">
                  {calendarWeek.dates.map((date, index) => {
                    const events = calendarWeek.events.filter((event) => event.date === date);
                    const isToday = calendarWeek.label === "이번 주" && date === "18";
                    return (
                      <div key={`${calendarWeek.label}-${date}`} className={`min-h-dashboard-day border-r border-line p-2.5 last:border-0 ${isToday ? "bg-brand-soft/30" : ""}`}>
                        <div className="mb-2 flex items-center justify-between">
                          <span className={`text-xs font-semibold ${index >= 5 ? "text-danger" : "text-muted"}`}>{days[index]}</span>
                          <span className={`grid size-7 place-items-center rounded-full text-xs font-extrabold ${isToday ? "bg-brand text-white" : "text-ink"}`}>{date}</span>
                        </div>
                        <div className="space-y-1.5">
                          {events.map((event) => (
                            <button
                              key={`${date}-${event.id}`}
                              onClick={() => onOpenTask(event.id)}
                              className={`w-full rounded-lg p-2 text-left ${event.color}`}
                            >
                              <span className="block truncate text-xs font-extrabold">{event.title}</span>
                              <span className="mt-1 block truncate text-tiny font-semibold opacity-70">{event.owner}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <div className="min-w-dashboard-gantt">
            <div className="grid grid-cols-dashboard-gantt border-b border-line bg-surface/70">
              <div className="row-span-2 flex items-center border-r border-line px-5 text-xs font-bold text-muted">작업</div>
              {weeks.map((item) => (
                <div key={item.label} className="col-span-7 border-b border-r border-line py-2 text-center last:border-r-0">
                  <span className="text-xs font-extrabold text-ink">{item.label}</span>
                  <span className="ml-2 text-tiny font-semibold text-muted">{item.range}</span>
                </div>
              ))}
              {allDates.map((date, index) => (
                <div
                  key={`${date}-${index}`}
                  className={`border-r border-line py-2 text-center text-xs font-bold last:border-r-0 ${
                    date === "18" ? "bg-brand-soft text-brand" : index % 7 >= 5 ? "text-danger" : "text-muted"
                  }`}
                >
                  <span className="mr-1 text-tiny font-semibold">{days[index % 7]}</span>{date}
                </div>
              ))}
            </div>
            {ganttRows.map((item) => (
              <button
                key={`${item.id}-${item.title}`}
                onClick={() => onOpenTask(item.id)}
                className="grid w-full grid-cols-dashboard-gantt border-b border-line text-left last:border-0 hover:bg-surface/30"
              >
                <span className="border-r border-line px-5 py-3">
                  <span className="block truncate text-sm font-bold text-ink">{item.title}</span>
                  <span className="mt-1 block text-xs text-muted">{item.owner}</span>
                </span>
                <span className="relative col-span-21 grid grid-cols-21 items-center">
                  {allDates.map((date, index) => (
                    <span key={`${date}-${index}`} className={`h-full border-r border-line/70 last:border-0 ${date === "18" ? "bg-brand-soft/35" : ""}`} />
                  ))}
                  <span className={`dashboard-gantt-bar z-10 mx-1 flex h-8 min-w-0 items-center gap-2 rounded-lg px-3 text-white shadow-sm ${item.bar}`}>
                    <span className="truncate text-xs font-extrabold">{item.title}</span>
                    <span className="ml-auto shrink-0 text-tiny font-bold text-white/75">{item.owner} · {item.status}</span>
                  </span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="flex items-center justify-between border-t border-line bg-surface/40 px-5 py-3 md:px-6">
        <p className="text-xs font-semibold text-muted">
          3주 전체 일정 · 오늘 3월 18일
        </p>
        <button onClick={() => onOpenTask()} className="flex items-center gap-1 text-xs font-extrabold text-brand">
          전체 일정 보기 <Icon name="chevron" className="size-3.5" />
        </button>
      </div>
    </section>
  );
}

function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [authView, setAuthView] = useState<AuthView>("login");
  const [screen, setScreen] = useState<Screen>("dashboard");
  const [planTaskId, setPlanTaskId] = useState<number | undefined>();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [checkedIn, setCheckedIn] = useState(false);
  const [filter, setFilter] = useState("전체");
  const [files, setFiles] = useState<TeamFile[]>([
    { id: 1, name: "팀온_서비스기획서_v3.pdf", size: "4.8 MB", owner: "최유진", date: "오늘 10:24", type: "PDF" },
    { id: 2, name: "온보딩_와이어프레임.fig", size: "18.2 MB", owner: "이서연", date: "어제 18:42", type: "FIG" },
    { id: 3, name: "API_명세서.docx", size: "1.3 MB", owner: "박지훈", date: "3월 16일", type: "DOCX" },
    { id: 4, name: "사용자_인터뷰_결과.zip", size: "32.6 MB", owner: "최유진", date: "3월 15일", type: "ZIP" },
  ]);

  const visibleMembers = teamMembers.filter((member) => {
    if (filter === "전체") return true;
    if (filter === "주의 필요") return member.status !== "순항";
    return member.status === "순항";
  });

  const handleUpload = (selectedFiles: FileList | null) => {
    if (!selectedFiles?.length) return;
    const uploaded = Array.from(selectedFiles).map((file, index) => {
      const extension = file.name.split(".").pop()?.toUpperCase() || "FILE";
      const size =
        file.size >= 1024 * 1024
          ? `${(file.size / 1024 / 1024).toFixed(1)} MB`
          : `${Math.max(1, Math.round(file.size / 1024))} KB`;
      return {
        id: Date.now() + index,
        name: file.name,
        size,
        owner: "김민준",
        date: "방금 전",
        type: extension,
      };
    });
    setFiles((current) => [...uploaded, ...current]);
  };

  if (!authenticated) {
    return (
      <AuthPage
        view={authView}
        onChangeView={setAuthView}
        onSuccess={() => {
          setAuthenticated(true);
          setScreen("dashboard");
        }}
      />
    );
  }

  return (
    <div className="flex min-h-screen bg-canvas text-ink">
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        active={screen}
        onNavigate={(nextScreen) => {
          setPlanTaskId(undefined);
          setScreen(nextScreen);
        }}
        onLogout={() => {
          setAuthenticated(false);
          setAuthView("login");
        }}
      />

      <main className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex h-header items-center border-b border-line bg-white/90 px-5 backdrop-blur-xl md:px-8">
          <button
            aria-label="메뉴 열기"
            className="mr-3 grid size-10 place-items-center rounded-xl text-muted hover:bg-surface lg:hidden"
            onClick={() => setSidebarOpen(true)}
          >
            <Icon name="menu" />
          </button>
          <div>
            <p className="text-sm font-bold text-ink">
              {screen === "dashboard" ? "사이드 프로젝트 팀" : screen === "plan" ? "팀 계획표" : screen === "files" ? "팀 파일함" : "내 프로필"}
            </p>
            <p className="hidden text-xs text-muted sm:block">
              {screen === "dashboard" ? "오늘도 함께, 한 걸음씩" : screen === "plan" ? "작업과 마감을 함께 관리해요" : screen === "files" ? "자료를 한곳에서 공유해요" : "나의 협업 정보를 관리해요"}
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <label className="hidden items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2 md:flex">
              <Icon name="search" className="size-4 text-muted" />
              <input
                className="w-search bg-transparent text-sm text-ink outline-none placeholder:text-muted"
                placeholder="팀원 또는 작업 검색"
              />
            </label>
            <button
              aria-label="알림"
              className="relative grid size-10 place-items-center rounded-xl border border-line bg-white text-muted hover:bg-surface"
            >
              <Icon name="bell" className="size-5" />
              <span className="absolute right-2 top-2 size-2 rounded-full border-2 border-white bg-danger" />
            </button>
            <button
              onClick={() => setScreen("profile")}
              aria-label="내 프로필 열기"
              className="ml-1 grid size-10 place-items-center rounded-xl bg-avatar-blue text-sm font-extrabold text-avatar-blue-text"
            >
              민
            </button>
          </div>
        </header>

        <div className={`mx-auto max-w-dashboard px-5 py-7 md:px-8 md:py-9 ${screen === "dashboard" ? "" : "hidden"}`}>
          <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
              <p className="mb-2 flex items-center gap-2 text-sm font-bold text-brand">
                <span className="inline-block size-2 rounded-full bg-success" />
                팀은 지금 연결되어 있어요
              </p>
              <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">
                좋은 아침이에요, 민준님
              </h1>
              <p className="mt-2 text-sm font-medium text-muted md:text-base">
                3월 18일 화요일 · 오늘 확인할 신호가 2개 있어요.
              </p>
            </div>
            <button
              onClick={() => setCheckedIn(!checkedIn)}
              className={`flex items-center justify-center gap-2 rounded-xl px-5 py-3 text-sm font-bold shadow-sm transition ${
                checkedIn
                  ? "bg-success-soft text-success"
                  : "bg-brand text-white hover:bg-brand-hover"
              }`}
            >
              <Icon name={checkedIn ? "check" : "plus"} className="size-4" />
              {checkedIn ? "체크인 완료" : "오늘 체크인"}
            </button>
          </section>

          <section className="mt-7 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              icon="users"
              iconClass="bg-brand-soft text-brand"
              label="활동 중인 팀원"
              value="4"
              suffix="/ 5명"
              change="80%"
              changeClass="bg-success-soft text-success"
            />
            <StatCard
              icon="check"
              iconClass="bg-success-soft text-success"
              label="이번 주 체크인"
              value="17"
              suffix="회"
              change="+12%"
              changeClass="bg-success-soft text-success"
            />
            <StatCard
              icon="clock"
              iconClass="bg-warning-soft text-warning"
              label="응답 대기"
              value="2"
              suffix="건"
              change="확인 필요"
              changeClass="bg-warning-soft text-warning"
            />
            <StatCard
              icon="pulse"
              iconClass="bg-avatar-purple text-avatar-purple-text"
              label="팀 건강도"
              value="78"
              suffix="점"
              change="+5점"
              changeClass="bg-success-soft text-success"
            />
          </section>

          <section className="mt-4 grid gap-4 xl:grid-cols-dashboard">
            <article className="rounded-card border border-line bg-white p-5 shadow-card md:p-6">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-lg font-extrabold text-ink">팀 건강도</h2>
                  <p className="mt-1 text-sm text-muted">최근 7일간 팀의 협업 신호예요.</p>
                </div>
                <button className="flex items-center gap-1 text-sm font-bold text-brand">
                  자세히 <Icon name="chevron" className="size-4" />
                </button>
              </div>
              <div className="mt-7 flex flex-col gap-8 md:flex-row md:items-center">
                <div className="relative mx-auto grid size-health shrink-0 place-items-center rounded-full bg-health-ring">
                  <div className="grid size-health-inner place-items-center rounded-full bg-white text-center shadow-inner">
                    <div>
                      <p className="text-4xl font-extrabold tracking-tight">78</p>
                      <p className="text-xs font-bold text-muted">안정적이에요</p>
                    </div>
                  </div>
                </div>
                <div className="w-full space-y-5">
                  {[
                    ["체크인 참여율", "88%", "w-health-high", "bg-brand"],
                    ["작업 진행률", "72%", "w-health-mid", "bg-success"],
                    ["평균 응답 속도", "65%", "w-health-low", "bg-warning"],
                  ].map(([label, value, width, color]) => (
                    <div key={label}>
                      <div className="mb-2 flex justify-between text-sm">
                        <span className="font-semibold text-muted">{label}</span>
                        <span className="font-extrabold text-ink">{value}</span>
                      </div>
                      <div className="h-2 rounded-full bg-surface">
                        <div className={`h-2 rounded-full ${width} ${color}`} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </article>

            <article className="rounded-card border border-line bg-white p-5 shadow-card md:p-6">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-lg font-extrabold text-ink">주의가 필요해요</h2>
                  <p className="mt-1 text-sm text-muted">놓치기 전에 먼저 다가가 보세요.</p>
                </div>
                <span className="grid size-8 place-items-center rounded-lg bg-danger-soft text-danger">
                  <Icon name="warning" className="size-4" />
                </span>
              </div>
              <div className="mt-5 space-y-3">
                <div className="rounded-2xl border border-danger-line bg-danger-soft/40 p-4">
                  <div className="flex gap-3">
                    <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-avatar-orange text-sm font-extrabold text-avatar-orange-text">
                      유
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-sm font-extrabold">최유진님 응답 지연</p>
                        <span className="shrink-0 text-xs font-bold text-danger">3일째</span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-muted">
                        체크인과 메시지 응답이 없어요.
                      </p>
                      <button className="mt-3 flex items-center gap-1.5 text-xs font-extrabold text-danger">
                        <Icon name="message" className="size-3.5" /> 안부 메시지 보내기
                      </button>
                    </div>
                  </div>
                </div>
                <div className="rounded-2xl border border-warning-line bg-warning-soft/40 p-4">
                  <div className="flex gap-3">
                    <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-avatar-purple text-sm font-extrabold text-avatar-purple-text">
                      서
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-sm font-extrabold">온보딩 작업 지연</p>
                        <span className="shrink-0 text-xs font-bold text-warning">D+1</span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-muted">
                        예정 완료일이 하루 지났어요.
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </article>
          </section>

          <DashboardSchedule
            onOpenTask={(taskId) => {
              setPlanTaskId(taskId);
              setScreen("plan");
            }}
          />

          <section className="mt-4 overflow-hidden rounded-card border border-line bg-white shadow-card">
            <div className="flex flex-col gap-4 border-b border-line p-5 md:flex-row md:items-center md:justify-between md:px-6">
              <div>
                <h2 className="text-lg font-extrabold text-ink">팀원 진행 상황</h2>
                <p className="mt-1 text-sm text-muted">마지막 활동과 현재 작업을 확인하세요.</p>
              </div>
              <div className="flex rounded-xl bg-surface p-1">
                {["전체", "순항", "주의 필요"].map((item) => (
                  <button
                    key={item}
                    onClick={() => setFilter(item)}
                    className={`rounded-lg px-3 py-2 text-xs font-bold transition ${
                      filter === item ? "bg-white text-ink shadow-sm" : "text-muted"
                    }`}
                  >
                    {item}
                  </button>
                ))}
              </div>
            </div>

            <div className="hidden grid-cols-team border-b border-line bg-surface/70 px-6 py-3 text-xs font-bold text-muted md:grid">
              <span>팀원</span>
              <span>현재 작업</span>
              <span>진행률</span>
              <span>마지막 활동</span>
              <span>상태</span>
            </div>
            <div>
              {visibleMembers.map((member) => (
                <div
                  key={member.name}
                  className="grid gap-4 border-b border-line px-5 py-4 last:border-b-0 hover:bg-surface/40 md:grid-cols-team md:items-center md:px-6"
                >
                  <div className="flex items-center gap-3">
                    <div
                      className={`grid size-10 shrink-0 place-items-center rounded-xl text-sm font-extrabold ${member.avatarClass}`}
                    >
                      {member.avatar}
                    </div>
                    <div>
                      <p className="text-sm font-extrabold text-ink">{member.name}</p>
                      <p className="mt-0.5 text-xs text-muted">{member.role}</p>
                    </div>
                  </div>
                  <p className="text-sm font-semibold text-ink">{member.task}</p>
                  <div className="flex items-center gap-3">
                    <div className="h-1.5 flex-1 rounded-full bg-surface">
                      <div
                        className={`h-1.5 rounded-full ${member.progressClass} ${member.bar}`}
                      />
                    </div>
                    <span className="w-progress-value text-xs font-bold text-muted">
                      {member.progress}%
                    </span>
                  </div>
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-muted">
                    <Icon name="clock" className="size-3.5" /> {member.activity}
                  </p>
                  <div>
                    <span
                      className={`inline-flex rounded-full px-2.5 py-1 text-xs font-bold ${member.statusClass}`}
                    >
                      {member.status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <footer className="mt-5 flex flex-col gap-2 pb-4 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
            <p>팀온은 팀원의 감시가 아닌, 건강한 협업을 돕습니다.</p>
            <p className="flex items-center gap-1.5">
              <Icon name="calendar" className="size-3.5" /> 다음 리포트: 3월 24일
            </p>
          </footer>
        </div>
        {screen === "plan" && <TeamPlan initialTaskId={planTaskId} />}
        {screen === "files" && <FilesPage files={files} onUpload={handleUpload} />}
        {screen === "profile" && <ProfilePage />}
      </main>
    </div>
  );
}

export default App;
