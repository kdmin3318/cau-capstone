import {criteriaCheckAction} from "./criteriaActivity"
import {request} from "./api"
import ActivityDetail, { activityLabels } from "./ActivityDetail"
import AssistantChat from "./AssistantChat"
import TeamKnowledge from "./TeamKnowledge"
import { request as accountRequest } from "./api"
import { demoMode, demoEmail } from "./demoApi"
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react"

import TeamPlan from "./TeamPlan"

import ProjectHome from "./ProjectHome"

import type { Project } from "./projectStore"
import { unwrap, ApiError, changePassword, deleteProject, dismissAttention, listAttention, listNotifications, markAllNotificationsRead, markNotificationRead, reassignTask, respondNotification, unreadNotificationCount, type AttentionItem, type NotificationItem, downloadFile, leaveProject, listActivity, listTeamFiles, regenerateInviteCode, removeMember, transferLeader, updateProjectInfo, type ActivityItem, type TeamFileItem, confirmEmail, confirmPasswordReset, errorMessage, fetchMe, fetchProfile, getProject, hasAccessToken, listProjects, login, logoutEverywhere, requestPasswordReset, resendVerificationCode, setAccessToken, signup, updateProfile, withdraw, type AuthUser, type Profile } from "./api"
import { navigate, useRoute, returnPath } from "./router"


type Screen = "dashboard" | "plan" | "files" | "profile" | "records" | "memory"

type AuthView = "login" | "signup" | "forgot"

type IconName = "grid" | "users" | "pulse" | "check" | "settings" | "bell" | "search" | "arrow" | "clock" | "warning" | "message" | "chevron" | "plus" | "calendar" | "sparkle" | "menu" | "folder" | "upload" | "user" | "logout" | "mail" | "lock" | "download" | "file"

function Icon({
  name,
  className = "size-5",
}: {
  name: IconName
  className?: string
}) {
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

    sparkle: (
      <path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Zm6 11 .8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8L18 14Z" />
    ),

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

    logout: (
      <path d="M10 17l5-5-5-5m5 5H3m11-8h5a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5" />
    ),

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
  }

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
  )
}

function Sidebar({
  onCollapse,
  collapsed,
  open,

  onClose,

  active,

  onNavigate,

  onLogout,

  projects,
  project,
  onSelect,
  onHome,
}: {
  onCollapse: () => void
  collapsed: boolean
  open: boolean

  onClose: () => void

  active: Screen

  onNavigate: (screen: Screen) => void

  onLogout: () => void

  projects: Project[]

  project: Project

  onSelect: (project: Project) => void

  onHome: () => void
}) {
  const navItems: {
    label: string

    icon: IconName

    screen: Screen

    badge?: string
  }[] = [


    { label: "팀 홈", icon: "calendar", screen: "plan" },
    { label: "팀원·활동", icon: "users", screen: "dashboard" },
    { label: "파일함", icon: "folder", screen: "files" },
    { label: "기록", icon: "file", screen: "records" },
    { label: "AI 팀원 기억", icon: "sparkle", screen: "memory" },
    { label: "내 프로필", icon: "user", screen: "profile" },

  ]

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-ink/20 backdrop-blur-sm lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        id="project-sidebar"
        className={`${collapsed ? "lg:hidden" : "lg:flex"} fixed inset-y-0 left-0 z-40 flex w-sidebar flex-col border-r border-line bg-white px-4 py-6 overflow-y-auto shrink-0 transition-transform lg:static lg:translate-x-0 ${
          open ? "translate-x-0 visible" : "-translate-x-full invisible lg:visible"
        }`}
      >
        <button onClick={onClose} aria-label="메뉴 닫기" className="lg:hidden self-end p-2">✕</button>
        <button onClick={onCollapse} aria-label="사이드바 접기" title="사이드바 접기" className="hidden lg:block self-end rounded-lg p-2 hover:bg-surface"><svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor"><rect x="2" y="3" width="16" height="14" rx="2"/><path d="M8 3v14m6-10-3 3 3 3"/></svg></button>
        <div className="flex items-center gap-3 px-2">
          <div className="grid size-10 place-items-center rounded-logo bg-brand text-white shadow-brand">
            <Icon name="pulse" className="size-6" />
          </div>
          <div>
            <div className="text-lg font-extrabold tracking-tight text-ink">
              팀온
            </div>
            <div className="text-xs font-medium text-muted">
              Team, always on.
            </div>
          </div>
        </div>

        <div className="mt-8 border-b border-line pb-4">
          <button
            onClick={onHome}
            className="w-full rounded-xl px-3 py-3 text-left text-sm font-bold text-muted hover:bg-surface"
          >
            ← 전체 프로젝트
          </button>
          <p className="px-3 py-3 text-xs font-bold text-muted">
            내 프로젝트 · {projects.length}
          </p>
          <div className="max-h-52 space-y-1 overflow-y-auto">
            {projects.map((item) => (
              <button
                key={item.id}
                onClick={() => {
                  onSelect(item)
                  onClose()
                }}
                aria-current={item.id === project.id ? "page" : undefined}
                className={`flex w-full items-center gap-2 rounded-xl px-3 py-3 text-left text-sm font-bold ${
                  item.id === project.id
                    ? "bg-brand-soft text-brand"
                    : "text-muted hover:bg-surface"
                }`}
              >
                <Icon name="folder" className="size-4 shrink-0" />
                <span className="truncate">{item.name}</span>
              </button>
            ))}
          </div>
          <button
            onClick={onHome}
            className="mt-2 w-full rounded-xl border border-dashed border-line px-3 py-3 text-sm font-bold text-brand"
          >
            + 프로젝트 추가
          </button>
        </div>
        <nav className="mt-4 space-y-1.5">
          {navItems.map((item) => (
            <button
              key={item.label}
              onClick={() => {
                onNavigate(item.screen)

                onClose()
              }}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-semibold transition ${
                active === item.screen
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

        <div className="mt-auto" />

        <button
          onClick={onLogout}
          className="mt-4 flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-semibold text-muted hover:bg-danger-soft hover:text-danger"
        >
          <Icon name="logout" className="size-5" />
          로그아웃
        </button>
      </aside>
    </>
  )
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
  icon: IconName

  iconClass: string

  label: string

  value: string

  suffix?: string

  change: string

  changeClass: string
}) {
  return (
    <article className="rounded-card border border-line bg-white p-5 shadow-card">
      <div className="flex items-start justify-between">
        <div
          className={`grid size-10 place-items-center rounded-xl ${iconClass}`}
        >
          <Icon name={icon} className="size-5" />
        </div>
        <span
          className={`rounded-full px-2.5 py-1 text-xs font-bold ${changeClass}`}
        >
          {change}
        </span>
      </div>
      <p className="mt-5 text-sm font-semibold text-muted">{label}</p>
      <p className="mt-1 text-3xl font-extrabold tracking-tight text-ink">
        {value}
        {suffix && (
          <span className="ml-1 text-base font-bold text-muted">{suffix}</span>
        )}
      </p>
    </article>
  )
}

function AuthPage({
  view,

  onChangeView,

  onSuccess,
}: {
  view: AuthView

  onChangeView: (view: AuthView) => void

  onSuccess: (user: AuthUser) => void
}) {
  const isLogin = view === "login"
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState("")
  // A ref blocks a fast double click before the disabled button re-renders
  const submittingRef = useRef(false)

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (submittingRef.current) return

    const data = new FormData(event.currentTarget as HTMLFormElement)
    const email = String(data.get("email")).trim().toLowerCase()
    const password = String(data.get("password"))

    submittingRef.current = true
    setSubmitting(true)
    setFormError("")
    try {
      const user = isLogin
        ? await login(email, password)
        : await signup(String(data.get("name")).trim(), email, password)
      if (!isLogin && data.get("aiConsent")==="on") {
        try {
          await accountRequest("/users/me/llm-consent",{method:"PUT",body:JSON.stringify({agree:true})})
        } catch {
          window.alert("가입은 완료됐어요. AI 동의 저장에 실패했어요. 내 프로필에서 다시 설정해 주세요.")
        }
      }
      onSuccess(user)
    } catch (error) {
      // 422 has per-field messages in body.errors; show the first one
      const fieldErrors = error instanceof ApiError && Array.isArray(error.body.errors) ? error.body.errors as { message?: unknown }[] : []
      const fieldMessage = fieldErrors.find(e => typeof e.message === "string")?.message
      setFormError(typeof fieldMessage === "string" ? fieldMessage : error instanceof Error ? error.message : "로그인하지 못했어요. 다시 시도해 주세요.")
      submittingRef.current = false
      setSubmitting(false)
    }
  }

  const changeView = (next: AuthView) => {
    setFormError("")
    onChangeView(next)
  }

  return (
    <div className="auth-shell">
      <div className="auth-layout">
        <section className="auth-story">
          
          
          <div className="relative flex items-center gap-3">
            <div className="grid size-11 place-items-center rounded-logo bg-brand shadow-brand">
              <Icon name="pulse" className="size-6" />
            </div>
            <div>
              <p className="text-xl font-extrabold tracking-tight">팀온</p>
              <p className="text-xs font-medium text-white/50">
                Team, always on.
              </p>
            </div>
          </div>
          <div className="auth-copy">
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
              작업과 일정을 한곳에서 공유하고 팀 프로젝트를 함께 완성하세요.
            </p>
            <div className="auth-stats">
              {[
                ["한곳에", "작업과 일정"],

                ["4.8점", "팀 만족도"],

                ["-37%", "응답 지연"],
              ].map(([value, label]) => (
                <div
                  key={label}
                  className="auth-stat"
                >
                  <p className="text-xl font-extrabold">{value}</p>
                  <p className="mt-1 text-xs text-white/45">{label}</p>
                </div>
              ))}
            </div>
          </div>
          <p className="relative text-xs text-white/35">
            감시보다 연결을, 독촉보다 이해를.
          </p>
        </section>

        <section className="auth-form-panel">
          <div className="w-full max-w-form">
            <div className="mb-9 flex items-center gap-3 lg:hidden">
              <div className="grid size-10 place-items-center rounded-logo bg-brand text-white shadow-brand">
                <Icon name="pulse" className="size-5" />
              </div>
              <p className="text-xl font-extrabold tracking-tight text-ink">
                팀온
              </p>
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
                  <span className="mb-2 block text-sm font-bold text-ink">
                    이름
                  </span>
                  <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                    <Icon name="user" className="size-5 text-muted" />
                    <input
                      required
                      name="name"
                      maxLength={50}
                      autoComplete="name"
                      className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                      placeholder="이름을 입력해 주세요"
                    />
                  </div>
                </label>
              )}
              <label className="block">
                <span className="mb-2 block text-sm font-bold text-ink">
                  이메일
                </span>
                <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                  <Icon name="mail" className="size-5 text-muted" />
                  <input
                    required
                    name="email"
                    type="email"
                    autoComplete="email"
                    className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                    placeholder="name@example.com"
                  />
                </div>
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-bold text-ink">
                  비밀번호
                </span>
                <div className="flex items-center gap-3 rounded-xl border border-line bg-white px-4 py-3 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand-soft">
                  <Icon name="lock" className="size-5 text-muted" />
                  <input
                    required
                    name="password"
                    type="password"
                    minLength={isLogin ? undefined : 8}
                    autoComplete={isLogin ? "current-password" : "new-password"}
                    className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
                    placeholder={isLogin ? "비밀번호를 입력해 주세요" : "8자 이상 입력해 주세요"}
                  />
                </div>
              </label>
              {!isLogin && <label className="flex items-start gap-2 text-sm"><input required name="aiConsent" type="checkbox" className="mt-1 accent-brand"/><span>외부 AI 전송에 동의해요 (필수)<small className="mt-1 block text-muted">작업 내용을 외부 AI로 보내 완료 조건을 확인해요. 동의 후에는 이 화면에서 철회할 수 없어요.</small></span></label>}
              {isLogin && (
                <div className="flex items-center justify-end text-xs">
                  <button type="button" onClick={() => changeView("forgot")} className="font-bold text-brand">
                    비밀번호 찾기
                  </button>
                </div>
              )}
              {formError && (
                <p role="alert" className="text-sm font-bold text-danger">
                  {formError}
                </p>
              )}
              <button
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-5 py-3.5 text-sm font-extrabold text-white shadow-brand transition hover:bg-brand-hover disabled:opacity-60"
              >
                {submitting ? "처리 중…" : isLogin ? "로그인하기" : "계정 만들기"}
                <Icon name="arrow" className="size-4" />
              </button>
            </form>
            <p className="mt-7 text-center text-sm text-muted">
              {isLogin ? "아직 계정이 없나요?" : "이미 계정이 있나요?"}{" "}
              <button
                onClick={() => changeView(isLogin ? "signup" : "login")}
                className="font-extrabold text-brand"
              >
                {isLogin ? "회원가입" : "로그인"}
              </button>
            </p>
          </div>
        </section>
      </div>
    </div>
  )
}

function formatBytes(n: number) {
  return n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
}
function formatDate(iso: string) {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("ko-KR", { month: "short", day: "numeric" })
}

// All files attached to the team's tasks (server: GET /projects/{id}/files). Files are uploaded on each task page
function FilesPage({ projectId, onOpenTask, onCount }: { projectId: string; onOpenTask: (taskId: number) => void; onCount: (n: number) => void }) {
  const [files, setFiles] = useState<TeamFileItem[] | null>(null)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [reload, setReload] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError("")
    listTeamFiles(projectId, controller.signal)
      .then(list => { if (!controller.signal.aborted) { setFiles(list); onCount(list.length) } })
      .catch(e => { if (!controller.signal.aborted) setError(errorMessage(e, "파일 목록을 불러오지 못했어요.")) })
    return () => controller.abort()
  }, [projectId, reload])
  const download = async (file: TeamFileItem) => {
    setNotice("")
    try { await downloadFile(file.downloadPath, file.name) } catch (e) { setNotice(errorMessage(e, "내려받지 못했어요.")) }
  }
  return (
    <div className="mx-auto max-w-dashboard px-5 py-7 md:px-8 md:py-9">
      <section>
        <p className="mb-2 text-sm font-bold text-brand">TEAM FILES</p>
        <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">팀 파일함</h1>
        <p className="mt-2 text-sm font-medium text-muted md:text-base">팀원들이 작업에 올린 파일을 한곳에서 볼 수 있어요. 파일은 각 작업 페이지의 "+ 링크·파일"에서 올려요.</p>
      </section>

      <section className="mt-7 overflow-hidden rounded-card border border-line bg-white shadow-card">
        <div className="flex items-center justify-between border-b border-line px-5 py-4 md:px-6">
          <div>
            <h2 className="text-lg font-extrabold text-ink">최근 파일</h2>
            <p className="mt-1 text-xs text-muted">{files ? `총 ${files.length}개의 파일` : "불러오는 중…"}</p>
          </div>
        </div>
        {notice && <p role="alert" className="border-b border-line px-6 py-3 text-sm font-bold text-danger">{notice}</p>}
        {error && <div className="p-8 text-center"><p role="alert" className="text-sm text-danger">{error}</p><button onClick={() => setReload(v => v + 1)} className="mt-3 text-sm font-bold text-brand">다시 시도</button></div>}
        {files && files.length > 0 && (
          <div className="hidden grid-cols-files border-b border-line bg-surface/70 px-6 py-3 text-xs font-bold text-muted md:grid">
            <span>파일명</span><span>올린 사람</span><span>날짜</span><span>크기</span><span />
          </div>
        )}
        {files && files.length === 0 && <p className="p-8 text-center text-sm text-muted">아직 올린 파일이 없어요. 작업 페이지에서 파일을 올리면 여기에 모여요.</p>}
        {files?.map(file => (
          <div key={file.id} className="grid gap-3 border-b border-line px-5 py-4 last:border-0 hover:bg-surface/40 md:grid-cols-files md:items-center md:px-6">
            <div className="flex min-w-0 items-center gap-3">
              <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand"><Icon name="file" className="size-5" /></div>
              <div className="min-w-0">
                <p className="truncate text-sm font-extrabold text-ink">{file.name}</p>
                <button onClick={() => onOpenTask(file.taskId)} className="mt-0.5 block max-w-full truncate text-left text-xs font-bold text-brand hover:underline">작업: {file.taskTitle}</button>
              </div>
            </div>
            <p className="text-sm font-semibold text-muted">{file.uploader}</p>
            <p className="text-sm text-muted">{formatDate(file.createdAt)}</p>
            <p className="text-sm text-muted">{formatBytes(file.sizeBytes)}</p>
            <button onClick={() => download(file)} aria-label={`${file.name} 내려받기`} className="grid size-9 place-items-center rounded-lg text-muted hover:bg-brand-soft hover:text-brand">
              <Icon name="download" className="size-4" />
            </button>
          </div>
        ))}
      </section>
    </div>
  )
}

// ---- Bell: my notifications, with answer buttons for check-in / missed ----
function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [unread, setUnread] = useState(0)
  const [items, setItems] = useState<NotificationItem[] | null>(null)
  const [error, setError] = useState("")
  // The note/date belong to one notification only, so another notification's button can never send them (PR #22 review)
  const [answering, setAnswering] = useState<{ id: number; mode: "HELP" | "EXTEND"; note: string; due: string } | null>(null)
  const refreshCount = () => { unreadNotificationCount().then(setUnread).catch(() => { /* keep last count */ }) }
  useEffect(() => { refreshCount(); const timer = window.setInterval(refreshCount, 60_000); return () => window.clearInterval(timer) }, [])
  const load = () => { setError(""); listNotifications().then(setItems).catch(e => setError(errorMessage(e, "알림을 불러오지 못했어요."))) }
  const toggle = () => { const next = !open; setOpen(next); if (next) load() }
  const go = async (n: NotificationItem) => {
    if (!n.read) { await markNotificationRead(n.id).catch(() => undefined); refreshCount() }
    if (n.linkPath) { setOpen(false); navigate(n.linkPath) } else load()
  }
  const answer = async (n: NotificationItem, response: "IN_PROGRESS" | "HELP" | "EXTEND") => {
    setError("")
    const draft = response !== "IN_PROGRESS" && answering?.id === n.id ? answering : null
    try {
      const updated = await respondNotification(n.id, response, draft?.note.trim(), response === "EXTEND" ? draft?.due : undefined)
      setItems(list => list?.map(x => x.id === n.id ? updated : x) ?? null)
      if (answering?.id === n.id) setAnswering(null)
      refreshCount()
    } catch (e) { setError(errorMessage(e, "답하지 못했어요.")) }
  }
  const ANSWERED: Record<string, string> = { IN_PROGRESS: "진행 중이라고 답했어요", HELP: "도움을 요청했어요", EXTEND: "연장을 요청했어요" }
  return (
    <div className="relative">
      <button onClick={toggle} aria-label={unread ? `알림 ${unread}개` : "알림"} aria-expanded={open} className="relative grid size-9 place-items-center rounded-full text-muted hover:bg-surface">
        <Icon name="bell" className="size-5" />
        {unread > 0 && <span className="absolute -right-0.5 -top-0.5 grid min-w-[18px] place-items-center rounded-full bg-danger px-1 text-[11px] font-bold leading-[18px] text-white">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div role="dialog" aria-label="알림" className="absolute right-0 top-11 z-50 w-[min(380px,calc(100vw-2rem))] rounded-card border border-line bg-white p-4 text-left shadow-card">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-extrabold">알림</h2>
            <button onClick={async () => { await markAllNotificationsRead().catch(() => undefined); setUnread(0); load() }} className="text-xs font-bold text-brand">모두 읽음</button>
          </div>
          {error && <p role="alert" className="mt-2 text-xs font-bold text-danger">{error}</p>}
          {!items && !error && <p className="mt-3 text-sm text-muted">불러오는 중…</p>}
          {items?.length === 0 && <p className="mt-3 text-sm text-muted">새 알림이 없어요.</p>}
          <ul className="mt-2 max-h-[60vh] divide-y divide-line overflow-y-auto">
            {items?.map(n => (
              <li key={n.id} className={`py-3 ${n.read ? "" : "bg-brand-soft/30"}`}>
                <button onClick={() => go(n)} className="block w-full text-left">
                  <p className="text-xs text-muted">{n.projectName} · {new Date(n.createdAt).toLocaleString("ko-KR", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</p>
                  <p className="mt-1 text-sm leading-relaxed text-ink">{n.message}</p>
                </button>
                {["ASSIGNED","ASSIGNEE_REMOVED"].includes(n.type)&&n.taskIds.length>0&&n.projectId&&<details className="mt-2 text-xs"><summary className="cursor-pointer text-brand">작업 {n.taskIds.length}개 보기</summary><div className="mt-2 flex flex-wrap gap-2">{n.taskIds.map(id=><button key={id} onClick={()=>go({...n,linkPath:`/projects/${encodeURIComponent(n.projectId)}/tasks/${id}`})} className="rounded border border-line px-2 py-1 text-brand">작업 #{id}</button>)}</div></details>}
                {n.response && <p className="mt-1 text-xs font-bold text-success">{ANSWERED[n.response] ?? "답했어요"}</p>}
                {n.canRespond && (
                  <div className="mt-2 grid gap-2">
                    <div className="flex flex-wrap gap-2">
                      {n.options.includes("IN_PROGRESS")&&<button onClick={() => answer(n, "IN_PROGRESS")} className="rounded-lg border border-line px-3 py-1.5 text-xs font-bold hover:bg-surface">진행 중이에요</button>}
                      {n.options.includes("HELP")&&<button onClick={() => setAnswering({ id: n.id, mode: "HELP", note: "", due: "" })} className="rounded-lg border border-line px-3 py-1.5 text-xs font-bold hover:bg-surface">도움이 필요해요</button>}
                      {n.options.includes("EXTEND")&&<button onClick={() => setAnswering({ id: n.id, mode: "EXTEND", note: "", due: "" })} className="rounded-lg border border-line px-3 py-1.5 text-xs font-bold hover:bg-surface">{n.options.includes("HELP")?"연장 요청":"마감 바꾸기"}</button>}
                    </div>
                    {answering?.id === n.id && (
                      <form className="grid gap-2" onSubmit={e => { e.preventDefault(); void answer(n, answering.mode) }}>
                        {answering.mode === "EXTEND" && <input required type="date" min={new Date().toISOString().slice(0, 10)} value={answering.due} onChange={e => setAnswering({ ...answering, due: e.target.value })} aria-label="원하는 마감일" className={`${fieldClass} py-2`} />}
                        <input maxLength={300} value={answering.note} onChange={e => setAnswering({ ...answering, note: e.target.value })} placeholder={answering.mode === "HELP" ? "어떤 도움이 필요한지 (선택)" : "조장에게 남길 말 (선택)"} aria-label="메모" className={`${fieldClass} py-2`} />
                        <button className="rounded-lg bg-brand px-3 py-2 text-xs font-bold text-white">{answering.mode === "HELP" ? "조장에게 도움 요청" : "조장에게 연장 요청"}</button>
                      </form>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

// ---- Leader banner: no response for 24h, help / extension requests. Reassign right here ----
const ATTENTION_LABEL: Record<string, string> = { NO_RESPONSE: "24시간 응답 없음", HELP_REQUESTED: "도움 요청", EXTENSION_REQUESTED: "연장 요청", NO_ASSIGNEE: "담당자 없음" }
function AttentionBanner({ project, onOpenTask }: { project: Project; onOpenTask: (taskId: number) => void }) {
  const [items, setItems] = useState<AttentionItem[]>([])
  const [reload, setReload] = useState(0)
  const [message, setMessage] = useState("")
  const [filter,setFilter]=useState("ALL"),[collapsed,setCollapsed]=useState(false),[picker,setPicker]=useState<string|null>(null),[busy,setBusy]=useState(false)
  const [assigned,setAssigned]=useState<string[]>([])
  const [pending,setPending]=useState<{key:string;text:string;timer:ReturnType<typeof setTimeout>;unload:(e:BeforeUnloadEvent)=>void}|null>(null)
  function queueAction(key:string,text:string,job:()=>Promise<void>){
    if(busy||pending)return
    setPicker(null);setMessage("");setBusy(true)
    const unload=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""}
    window.addEventListener("beforeunload",unload)
    const timer=setTimeout(async()=>{
      setPending(null)
      try{await job();setMessage(text);setReload(v=>v+1)}catch(e){setMessage(errorMessage(e,"처리하지 못했어요. 다시 시도해 주세요."))}finally{window.removeEventListener("beforeunload",unload);setBusy(false)}
    },6000)
    setPending({key,text,timer,unload})
  }
  function undoAction(){if(!pending)return;clearTimeout(pending.timer);window.removeEventListener("beforeunload",pending.unload);setPending(null);setBusy(false);setMessage("처리를 취소했어요.")}

  async function openPicker(a:AttentionItem,key:string){setBusy(true);setMessage("");try{const raw=unwrap(await request(`/projects/${encodeURIComponent(project.id)}/tasks/${a.taskId}`)) as {assignees?:{id?:string|number;user_id?:string|number}[]};setAssigned((raw.assignees??[]).map(p=>String(p.user_id??p.id)));setPicker(key)}catch(e){setMessage(errorMessage(e,"담당자를 불러오지 못했어요."))}finally{setBusy(false)}}
  async function assign(a:AttentionItem,to:string){
    if(a.kind!=="HELP_REQUESTED"){await reassignTask(project.id,a.taskId,a.userId,to)}else{
      const path=`/projects/${encodeURIComponent(project.id)}/tasks/${a.taskId}`
      const raw=unwrap(await request(path)) as {assignees?:{id?:string|number;user_id?:string|number}[]}
      const ids=(raw.assignees??[]).map(p=>Number(p.user_id??p.id))
      await request(path,{method:"PATCH",body:JSON.stringify({assignee_ids:[...new Set([...ids,Number(to)])]})})
      window.dispatchEvent(new CustomEvent("team-plan-changed",{detail:{projectId:project.id}}))
      if(a.key)try{await dismissAttention(project.id,a.key)}catch{throw new Error("팀원은 추가됐지만 요청 확인 처리가 실패했어요. ‘확인했어요’를 눌러 주세요.")}
    }
    window.dispatchEvent(new CustomEvent("team-plan-changed",{detail:{projectId:project.id}}));setPicker(null)
  }
  useEffect(() => {
    if (project.my_role !== "LEADER") return
    const controller = new AbortController()
    // Leaders only (members never call this). If the server says no (403/404: removed from the team, role changed,
    // project deleted while the page is open), stop asking instead of failing every minute (PR #22 review)
    const stop = () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", onFocus) }
    const load = () => {
      listAttention(project.id, controller.signal).then(setItems).catch(e => {
        if (e instanceof ApiError && e.status >= 400 && e.status < 500) { setItems([]); stop() }
      })
    }
    // A new help request should show up without a refresh: same 1-minute rhythm as the bell, plus when the tab comes back
    const timer = window.setInterval(load, 60_000)
    const onFocus = () => { if (document.visibilityState === "visible") load() }
    document.addEventListener("visibilitychange", onFocus)
    load()
    return () => { controller.abort(); stop() }
  }, [project.id, project.my_role, reload])
  if(project.my_role!=="LEADER"||items.length===0)return message?<p role="status" className="attention-message">{message}</p>:null
  async function run(job:()=>Promise<void>,done:string){if(busy)return;setBusy(true);setMessage("");try{await job();setMessage(done);setReload(v=>v+1)}catch(e){setMessage(errorMessage(e,"처리하지 못했어요."))}finally{setBusy(false)}}
  const groups=[["ALL","전체"],["HELP_REQUESTED","도움 요청"],["NO_RESPONSE","응답 없음"],["EXTENSION_REQUESTED","연장 요청"],["NO_ASSIGNEE","담당자 없음"]]
  return <section aria-label="조장 확인 필요" className="attention-shell mx-auto mt-4 max-w-dashboard px-5 md:px-8"><div className="attention-card"><header><h2>확인이 필요한 작업 <b>{items.length}</b></h2>{!collapsed&&<div className="attention-filters">{groups.filter(([kind])=>kind==="ALL"||items.some(a=>a.kind===kind)).map(([kind,label])=><button key={kind} aria-pressed={filter===kind} onClick={()=>setFilter(kind)}>{label} {kind==="ALL"?items.length:items.filter(a=>a.kind===kind).length}</button>)}</div>}<button aria-label={collapsed?"확인이 필요한 작업 펼치기":"확인이 필요한 작업 접기"} aria-expanded={!collapsed} onClick={()=>setCollapsed(v=>!v)}>{collapsed?"▸":"▾"}</button></header>
  {!collapsed&&<ul className="attention-list">{items.filter(a=>filter==="ALL"||a.kind===filter).map((a,i)=>{const key=a.key||`${a.kind}-${a.taskId}-${i}`,help=a.kind==="HELP_REQUESTED",hours=Math.max(0,Math.floor((Date.now()-Date.parse(a.since))/3600000));if(pending?.key===key)return <li className="attention-undo" key={key} role="status"><span>✓ {pending.text}<small>6초 후 반영돼요.</small></span><button type="button" onClick={undoAction}>되돌리기</button></li>;return <li className="attention-item" key={key}><span className="attention-avatar">{a.userName?.[0]||"?"}</span><div className="attention-content"><div className="attention-title"><button onClick={()=>onOpenTask(a.taskId)}>{a.taskTitle}</button><span className={help?"help":""}>{ATTENTION_LABEL[a.kind]??a.kind}</span></div><p><b>{a.userName||"담당자 없음"}</b>{Number.isFinite(hours)&&` · ${hours<1?"방금":`${hours}시간 전`} ${help?"요청":"확인 필요"}`}{a.requestedDueDate&&` · ${a.requestedDueDate}까지 원함`}</p>{a.note&&<blockquote>“{a.note}”</blockquote>}</div>
  <div className="attention-actions">{(help||a.kind==="NO_RESPONSE")&&<button className="primary" disabled={busy} onClick={()=>picker===key?setPicker(null):void openPicker(a,key)}>{help?"팀원 추가":"재배정"}</button>}{a.kind==="NO_ASSIGNEE"&&<button disabled={busy} onClick={()=>onOpenTask(a.taskId)}>담당자 정하기</button>}{a.kind==="EXTENSION_REQUESTED"&&<>{a.key&&a.requestedDueDate&&<button disabled={busy} onClick={()=>{if(confirm(`${a.requestedDueDate}까지 마감을 연장할까요?`))void run(async()=>{await request(`/projects/${encodeURIComponent(project.id)}/attention/extension/approve`,{method:"POST",body:JSON.stringify({key:a.key})});window.dispatchEvent(new CustomEvent("team-plan-changed",{detail:{projectId:project.id}}))},"연장 요청을 승인했어요.")}}>요청 날짜로 승인</button>}<button onClick={()=>onOpenTask(a.taskId)}>날짜 변경</button></>}{a.key&&<button disabled={busy} onClick={()=>queueAction(key,`“${a.taskTitle}” 확인 처리했어요.`,()=>dismissAttention(project.id,a.key))}>확인했어요</button>}</div>
  {picker===key&&<div className="attention-picker"><span>{help?"함께 도와줄 팀원은?":"누구에게 맡길까요?"}</span>{project.people.filter(p=>!assigned.includes(p.id)).map(p=><button disabled={busy} key={p.id} onClick={()=>queueAction(key,help?`“${a.taskTitle}”에 ${p.name}님을 추가했어요.`:`“${a.taskTitle}”을(를) ${p.name}님에게 재배정했어요.`,()=>assign(a,p.id))}><i>{p.name[0]}</i>{p.name}</button>)}{project.people.every(p=>assigned.includes(p.id))&&<span>추가할 수 있는 팀원이 없어요.</span>}<button disabled={busy} onClick={()=>setPicker(null)}>취소</button></div>}</li>})}{!items.some(a=>filter==="ALL"||a.kind===filter)&&<li className="attention-empty">이 종류는 확인할 작업이 없어요.</li>}</ul>}{message&&<p role="status" className="attention-message">{message}</p>}</div></section>
}

const ACTIVITY_TEXT: Record<string, (a: ActivityItem) => string> = {
  TASK_CREATED: a => `작업 "${a.taskTitle}"을(를) 추가했어요`,
  STATUS_CHANGED: a => `"${a.taskTitle}" 상태가 ${STATUS_LABEL[String(a.detail.to)] || String(a.detail.to)}(으)로 바뀌었어요`,
  TASK_EDITED: a => criteriaCheckAction(a) ?? `"${a.taskTitle}"의 ${FIELD_LABEL[String(a.detail.field)] || "정보"}을(를) 바꿨어요`,
  TASK_DELETED: a => `작업 "${a.taskTitle}"을(를) 지웠어요`,
  COMMENT_ADDED: a => `"${a.taskTitle}"에 댓글: ${String(a.detail.preview ?? "")}`,
  FILE_UPLOADED: a => `"${a.taskTitle}"에 파일 ${String(a.detail.name ?? "")}을(를) 올렸어요`,
  LINK_ADDED: a => `"${a.taskTitle}"에 링크를 붙였어요`,
  MEMBER_JOINED: () => "프로젝트에 들어왔어요",
  MEMBER_LEFT: () => "프로젝트에서 나갔어요",
}
const STATUS_LABEL: Record<string, string> = { NOT_STARTED: "시작 전", DRAFTING: "작성 중", NEEDS_REVISION: "보완 필요", COMPLETED: "완료", SUBMITTED: "제출됨", SUBMITTED_PARTIAL: "제출됨(일부 미충족)", MISSED: "미제출" }
const FIELD_LABEL: Record<string, string> = { TITLE: "작업명", DESCRIPTION: "설명", ASSIGNEES: "담당자", START_DATE: "시작일", DUE_AT: "마감", DELIVERABLE_TYPE: "결과물 형태", COMPLETION_CRITERIA: "완료 조건" }

function ActivitySection({ projectId, onOpenTask }: { projectId: string; onOpenTask: (taskId: number) => void }) {
  const [items, setItems] = useState<ActivityItem[] | null>(null)
  const [error, setError] = useState("")
  const [more, setMore] = useState(true)
  useEffect(() => {
    const controller = new AbortController()
    listActivity(projectId, undefined, controller.signal)
      .then(list => { if (!controller.signal.aborted) { setItems(list); setMore(list.length === 20) } })
      .catch(e => { if (!controller.signal.aborted) setError(errorMessage(e, "최근 활동을 불러오지 못했어요.")) })
    return () => controller.abort()
  }, [projectId])
  const loadMore = async () => {
    if (!items?.length) return
    try { const next = await listActivity(projectId, items[items.length - 1].at); setItems([...items, ...next]); setMore(next.length === 20) }
    catch (e) { setError(errorMessage(e, "더 불러오지 못했어요.")) }
  }
  return (
    <section className="mt-6 rounded-card border border-line bg-white p-6 shadow-card">
      <h2 className="text-lg font-extrabold">최근 활동</h2>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      {!items && !error && <p className="mt-3 text-sm text-muted">불러오는 중…</p>}
      {items && items.length === 0 && <p className="mt-3 text-sm text-muted">아직 활동이 없어요.</p>}
      <ul className="mt-4 divide-y divide-line">
        {items?.map((a, i) => (
          <li key={`${a.type}-${a.at}-${i}`} className="flex items-start justify-between gap-4 py-3 text-sm">
            <div className="min-w-0">
              <b className="text-ink">{a.actor ?? "팀온"}</b>{" "}
              {a.taskId && !a.taskDeleted && a.type !== "TASK_DELETED"
                ? <button onClick={() => onOpenTask(a.taskId as number)} className="text-left text-muted hover:text-brand hover:underline">{(ACTIVITY_TEXT[a.type] ?? (() => activityLabels[a.type] ?? "작업 활동"))(a)}</button>
                : <span className="text-muted">{(ACTIVITY_TEXT[a.type] ?? (() => activityLabels[a.type] ?? "작업 활동"))(a)}</span>}
              {!criteriaCheckAction(a)&&<ActivityDetail item={a} projectId={projectId}/>}
            </div>
            <time className="shrink-0 text-xs text-muted">{new Date(a.at).toLocaleString("ko-KR", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</time>
          </li>
        ))}
      </ul>
      {items && more && <button onClick={loadMore} className="mt-3 text-sm font-bold text-brand">더 보기</button>}
    </section>
  )
}

// Leader: edit/delete project, hand over leader, remove members. Everyone: leave
function TeamManageSection({ project, userId, onChanged, onGone }: { project: Project; userId: string; onChanged: (p: Project) => void; onGone: () => void }) {
  const isLeader = project.my_role === "LEADER"
  const [name, setName] = useState(project.name)
  const [description, setDescription] = useState(project.description)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const [confirmName, setConfirmName] = useState("")
  const [dangerOpen, setDangerOpen] = useState(false)
  useEffect(() => { setName(project.name); setDescription(project.description) }, [project.name, project.description])
  const run = async (job: () => Promise<void>) => {
    if (busy) return
    setBusy(true); setError(""); setMessage("")
    try { await job() } catch (e) { setError(errorMessage(e, "처리하지 못했어요.")) }
    setBusy(false)
  }
  const others = project.people.filter(p => p.id !== userId)
  return (
    <section className="mt-6 rounded-card border border-line bg-white p-6 shadow-card">
      <h2 className="text-lg font-extrabold">팀 관리</h2>
      {isLeader && (
        <form className="mt-4 grid gap-3 md:grid-cols-[1fr_2fr_auto]" onSubmit={e => { e.preventDefault(); void run(async () => { onChanged(await updateProjectInfo(project.id, { name: name.trim(), description: description.trim() })); setMessage("프로젝트 정보를 저장했어요.") }) }}>
          <input required maxLength={60} value={name} onChange={e => setName(e.target.value)} aria-label="프로젝트 이름" className={fieldClass} />
          <input maxLength={300} value={description} onChange={e => setDescription(e.target.value)} placeholder="소개 (선택)" aria-label="프로젝트 소개" className={fieldClass} />
          <button disabled={busy || (name.trim() === project.name && description.trim() === project.description)} className="rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white disabled:opacity-50">저장</button>
        </form>
      )}
      {isLeader && others.length > 0 && (
        <ul className="mt-5 divide-y divide-line rounded-xl border border-line">
          {others.map(person => (
            <li key={person.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
              <span className="font-bold">{person.name}</span>
              <span className="flex gap-2">
                <button disabled={busy} onClick={() => { if (window.confirm(`${person.name}님에게 조장을 넘길까요? 나는 팀원이 돼요.`)) void run(async () => { onChanged(await transferLeader(project.id, person.id)); setMessage(`${person.name}님이 조장이 됐어요.`) }) }} className="rounded-lg border border-line px-3 py-1.5 text-xs font-bold hover:bg-surface">조장 넘기기</button>
                <button disabled={busy} onClick={() => { if (window.confirm(`${person.name}님을 내보낼까요? 맡던 끝나지 않은 작업에서 담당이 빠져요.`)) void run(async () => { const n = await removeMember(project.id, person.id); setMessage(n ? `${person.name}님을 내보냈어요. 담당자가 빠진 작업 ${n}개의 담당을 다시 정해 주세요.` : `${person.name}님을 내보냈어요.`); onChanged({ ...project, people: project.people.filter(p => p.id !== person.id), memberCount: project.memberCount - 1 }) }) }} className="rounded-lg border border-danger/30 px-3 py-1.5 text-xs font-bold text-danger hover:bg-danger-soft">내보내기</button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {message && <p role="status" className="mt-3 text-sm font-bold text-success">{message}</p>}
      {error && <p role="alert" className="mt-3 text-sm font-bold text-danger">{error}</p>}
      <div className="mt-5 border-t border-line pt-4">
        {!dangerOpen ? (
          <button onClick={() => setDangerOpen(true)} className="text-sm font-bold text-danger">{isLeader ? "나가기·삭제…" : "프로젝트 나가기…"}</button>
        ) : (
          <div className="grid gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <button disabled={busy} onClick={() => { if (window.confirm("이 프로젝트에서 나갈까요? 맡던 끝나지 않은 작업에서 담당이 빠져요.")) void run(async () => { await leaveProject(project.id); onGone() }) }} className="rounded-xl border border-danger/30 px-4 py-2.5 text-sm font-bold text-danger hover:bg-danger-soft">프로젝트 나가기</button>
              {isLeader && others.length > 0 && <span className="text-xs text-muted">조장은 먼저 다른 팀원에게 조장을 넘겨야 나갈 수 있어요.</span>}
            </div>
            {isLeader && (
              <form className="flex flex-wrap items-center gap-3" onSubmit={e => { e.preventDefault(); void run(async () => { await deleteProject(project.id, confirmName); onGone() }) }}>
                <input value={confirmName} onChange={e => setConfirmName(e.target.value)} placeholder={`삭제하려면 "${project.name}" 입력`} aria-label="삭제 확인용 프로젝트 이름" className={`${fieldClass} max-w-xs`} />
                <button disabled={busy || confirmName.trim() !== project.name} className="rounded-xl bg-danger px-4 py-2.5 text-sm font-bold text-white disabled:opacity-40">프로젝트 삭제</button>
              </form>
            )}
            <button onClick={() => { setDangerOpen(false); setConfirmName("") }} className="w-fit text-xs text-muted">닫기</button>
          </div>
        )}
      </div>
    </section>
  )
}

// Small centered card for the account screens that are not the main login form
function AccountCard({ title, eyebrow, children }: { title: string; eyebrow: string; children: ReactNode }) {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas p-4 text-ink">
      <section className="w-full max-w-form rounded-card border border-line bg-white p-7 shadow-card md:p-9">
        <div className="mb-6 flex items-center gap-3">
          <div className="grid size-10 place-items-center rounded-logo bg-brand text-white shadow-brand"><Icon name="pulse" className="size-5" /></div>
          <p className="text-xl font-extrabold tracking-tight">팀온</p>
        </div>
        <p className="text-sm font-extrabold text-brand">{eyebrow}</p>
        <h1 className="mt-2 text-2xl font-extrabold tracking-tight">{title}</h1>
        {children}
      </section>
    </main>
  )
}

const fieldClass = "w-full rounded-xl border border-line bg-white px-4 py-3 text-sm text-ink outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft"
const primaryButton = "flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-5 py-3.5 text-sm font-extrabold text-white shadow-brand hover:bg-brand-hover disabled:opacity-60"

// After signup (or login with an unverified account): enter the 6-digit code from the mail
function VerifyEmailPage({ email, onVerified, onLogout }: { email: string; onVerified: () => void; onLogout: () => void }) {
  const [code, setCode] = useState("")
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError(""); setMessage("")
    try { await confirmEmail(code.trim()); onVerified() }
    catch (e) { setError(errorMessage(e, "인증하지 못했어요. 다시 시도해 주세요.")); setBusy(false) }
  }
  const resend = async () => {
    setError(""); setMessage("")
    try { setMessage(`${await resendVerificationCode()} 스팸함도 확인해 주세요.`) } catch (e) { setError(errorMessage(e, "코드를 보내지 못했어요.")) }
  }
  return (
    <AccountCard eyebrow="거의 다 됐어요" title="이메일 인증">
      <p className="mt-2 text-sm leading-relaxed text-muted"><b className="text-ink">{email}</b>로 보낸 6자리 코드를 입력해 주세요. 메일이 안 보이면 스팸함도 확인해 주세요.</p>
      <form className="mt-6 space-y-4" onSubmit={submit}>
        <input value={code} onChange={e => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" placeholder="123456" aria-label="인증 코드 6자리" className={`${fieldClass} text-center text-2xl font-extrabold tracking-[0.5em]`} />
        {error && <p role="alert" className="text-sm font-bold text-danger">{error}</p>}
        {message && <p role="status" className="text-sm font-bold text-success">{message}</p>}
        <button disabled={busy || code.length !== 6} className={primaryButton}>{busy ? "확인 중…" : "인증하기"}</button>
      </form>
      <div className="mt-6 flex items-center justify-between text-sm">
        <button type="button" onClick={resend} className="font-bold text-brand">코드 다시 받기</button>
        <button type="button" onClick={onLogout} className="text-muted">다른 계정으로 로그인</button>
      </div>
    </AccountCard>
  )
}

function ForgotPasswordPage({ onBack }: { onBack: () => void }) {
  const [email, setEmail] = useState("")
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError(""); setMessage("")
    try { setMessage(`${await requestPasswordReset(email.trim().toLowerCase())} 메일이 안 보이면 스팸함도 확인해 주세요.`) }
    catch (e) { setError(errorMessage(e, "메일을 보내지 못했어요. 잠시 후 다시 시도해 주세요.")) }
    setBusy(false)
  }
  return (
    <AccountCard eyebrow="비밀번호 찾기" title="재설정 링크 받기">
      <p className="mt-2 text-sm leading-relaxed text-muted">가입한 이메일을 적으면 새 비밀번호를 정하는 링크를 보내 드려요.</p>
      <form className="mt-6 space-y-4" onSubmit={submit}>
        <input required type="email" value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" placeholder="name@example.com" aria-label="이메일" className={fieldClass} />
        {error && <p role="alert" className="text-sm font-bold text-danger">{error}</p>}
        {message && <p role="status" className="text-sm font-bold text-success">{message}</p>}
        <button disabled={busy} className={primaryButton}>{busy ? "보내는 중…" : "링크 보내기"}</button>
      </form>
      <button type="button" onClick={onBack} className="mt-6 text-sm font-bold text-brand">로그인으로 돌아가기</button>
    </AccountCard>
  )
}

// The page the reset mail links to: /reset-password?token=...
function ResetPasswordPage({ token, onDone }: { token: string; onDone: () => void }) {
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState("")
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError("")
    try { await confirmPasswordReset(token, password); setDone(true) }
    catch (e) { setError(errorMessage(e, "비밀번호를 바꾸지 못했어요.")); setBusy(false) }
  }
  return (
    <AccountCard eyebrow="비밀번호 재설정" title={done ? "비밀번호를 바꿨어요" : "새 비밀번호 정하기"}>
      {done ? (
        <>
          <p className="mt-2 text-sm text-muted">새 비밀번호로 로그인해 주세요. 다른 기기의 로그인은 모두 풀렸어요.</p>
          <button onClick={onDone} className={`${primaryButton} mt-6`}>로그인하러 가기</button>
        </>
      ) : !token ? (
        <>
          <p role="alert" className="mt-2 text-sm font-bold text-danger">링크가 올바르지 않아요. 메일의 링크를 다시 눌러 주세요.</p>
          <button onClick={onDone} className={`${primaryButton} mt-6`}>로그인으로</button>
        </>
      ) : (
        <form className="mt-6 space-y-4" onSubmit={submit}>
          <input required type="password" minLength={8} value={password} onChange={e => setPassword(e.target.value)} autoComplete="new-password" placeholder="8자 이상 입력해 주세요" aria-label="새 비밀번호" className={fieldClass} />
          {error && <p role="alert" className="text-sm font-bold text-danger">{error}</p>}
          <button disabled={busy} className={primaryButton}>{busy ? "바꾸는 중…" : "비밀번호 바꾸기"}</button>
        </form>
      )}
    </AccountCard>
  )
}

function ProfilePage({ onNameChange, onWithdrawn }: { onNameChange: (name: string) => void; onWithdrawn: () => void }) {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [loadError, setLoadError] = useState("")
  const [reload, setReload] = useState(0)
  const [form, setForm] = useState({ name: "", contactHours: "", bio: "" })
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState("")
  useEffect(() => {
    const controller = new AbortController()
    setLoadError("")
    fetchProfile(controller.signal)
      .then(p => { if (controller.signal.aborted) return; setProfile(p); setForm({ name: p.name, contactHours: p.contactHours, bio: p.bio }) })
      .catch(e => { if (!controller.signal.aborted) setLoadError(errorMessage(e, "프로필을 불러오지 못했어요.")) })
    return () => controller.abort()
  }, [reload])
  if (!profile) return (
    <div className="mx-auto max-w-profile px-5 py-9">
      <p role={loadError ? "alert" : "status"} className="text-sm text-muted">{loadError || "프로필을 불러오는 중이에요…"}</p>
      {loadError && <button onClick={() => setReload(v => v + 1)} className="mt-4 rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white">다시 시도</button>}
    </div>
  )
  const changed = form.name.trim() !== profile.name || form.contactHours.trim() !== profile.contactHours || form.bio.trim() !== profile.bio
  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (saving || !changed) return
    setSaving(true); setSaveError("")
    try {
      const next = await updateProfile({ name: form.name.trim(), contact_hours: form.contactHours.trim(), bio: form.bio.trim() })
      setProfile(next); setForm({ name: next.name, contactHours: next.contactHours, bio: next.bio })
      onNameChange(next.name)
      setSaved(true); window.setTimeout(() => setSaved(false), 2000)
    } catch (e) { setSaveError(errorMessage(e, "저장하지 못했어요. 다시 시도해 주세요.")) }
    setSaving(false)
  }
  return (
    <div className="mx-auto max-w-profile px-5 py-7 md:px-8 md:py-9">
      <div>
        <p className="mb-2 text-sm font-bold text-brand">MY PROFILE</p>
        <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">내 프로필</h1>
        <p className="mt-2 text-sm font-medium text-muted md:text-base">팀원에게 보여지는 정보와 나의 협업 방식을 관리하세요.</p>
      </div>

      <div className="mt-7 grid gap-5 lg:grid-cols-profile">
        <aside className="rounded-card border border-line bg-white p-6 text-center shadow-card lg:self-start">
          <div className="mx-auto grid size-profile-avatar place-items-center rounded-profile bg-avatar-blue text-3xl font-extrabold text-avatar-blue-text">
            {profile.name.slice(0, 1) || "나"}
          </div>
          <h2 className="mt-5 text-xl font-extrabold text-ink">{profile.name}</h2>
          <p className="mt-1 text-sm text-muted">{profile.email}</p>
          {profile.contactHours && <p className="mt-3 text-xs font-bold text-muted">연락 가능: {profile.contactHours}</p>}
          <div className="mt-6 border-t border-line pt-5">
            <p className="text-xl font-extrabold text-ink">{profile.completedTaskCount}</p>
            <p className="mt-1 text-xs text-muted">완료한 작업</p>
          </div>
        </aside>

        <div className="grid gap-5">
          <section className="rounded-card border border-line bg-white p-5 shadow-card md:p-7">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-extrabold text-ink">기본 정보</h2>
                <p className="mt-1 text-sm text-muted">팀원들이 나를 이해하는 데 도움이 돼요.</p>
              </div>
              {saved && <span role="status" className="rounded-full bg-success-soft px-3 py-1.5 text-xs font-bold text-success">저장 완료</span>}
            </div>
            <form className="mt-6 grid gap-5 md:grid-cols-2" onSubmit={save}>
              <label className="block">
                <span className="mb-2 block text-sm font-bold text-ink">이름</span>
                <input required maxLength={50} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} className={fieldClass} />
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-bold text-ink">이메일</span>
                <input readOnly value={profile.email} className={`${fieldClass} bg-surface text-muted`} />
              </label>
              <label className="block md:col-span-2">
                <span className="mb-2 block text-sm font-bold text-ink">연락 가능 시간</span>
                <input maxLength={50} value={form.contactHours} onChange={e => setForm({ ...form, contactHours: e.target.value })} placeholder="예: 평일 10:00 - 22:00" className={fieldClass} />
              </label>
              <label className="block md:col-span-2">
                <span className="mb-2 block text-sm font-bold text-ink">한 줄 소개</span>
                <textarea maxLength={200} rows={3} value={form.bio} onChange={e => setForm({ ...form, bio: e.target.value })} placeholder="예: 빠른 공유와 솔직한 피드백을 좋아해요." className={`${fieldClass} resize-none leading-relaxed`} />
              </label>
              {saveError && <p role="alert" className="text-sm font-bold text-danger md:col-span-2">{saveError}</p>}
              <div className="flex justify-end md:col-span-2">
                <button disabled={saving || !changed} className="flex items-center gap-2 rounded-xl bg-brand px-5 py-3 text-sm font-extrabold text-white hover:bg-brand-hover disabled:opacity-50">
                  <Icon name="check" className="size-4" /> {saving ? "저장 중…" : "변경사항 저장"}
                </button>
              </div>
            </form>
          </section>

          <PasswordSection />
          <WithdrawSection onWithdrawn={onWithdrawn} />
        </div>
      </div>
    </div>
  )
}

function PasswordSection() {
  const [current, setCurrent] = useState("")
  const [next, setNext] = useState("")
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError(""); setMessage("")
    try { await changePassword(current, next); setCurrent(""); setNext(""); setMessage("비밀번호를 바꿨어요. 다른 기기는 로그아웃됐어요.") }
    catch (e) { setError(errorMessage(e, "비밀번호를 바꾸지 못했어요.")) }
    setBusy(false)
  }
  return (
    <section className="rounded-card border border-line bg-white p-5 shadow-card md:p-7">
      <h2 className="text-lg font-extrabold text-ink">비밀번호 바꾸기</h2>
      <form className="mt-5 grid gap-4 md:grid-cols-2" onSubmit={submit}>
        <input required type="password" value={current} onChange={e => setCurrent(e.target.value)} autoComplete="current-password" placeholder="지금 비밀번호" aria-label="지금 비밀번호" className={fieldClass} />
        <input required type="password" minLength={8} value={next} onChange={e => setNext(e.target.value)} autoComplete="new-password" placeholder="새 비밀번호 (8자 이상)" aria-label="새 비밀번호" className={fieldClass} />
        {error && <p role="alert" className="text-sm font-bold text-danger md:col-span-2">{error}</p>}
        {message && <p role="status" className="text-sm font-bold text-success md:col-span-2">{message}</p>}
        <div className="flex justify-end md:col-span-2">
          <button disabled={busy} className="rounded-xl border border-line px-5 py-3 text-sm font-extrabold text-ink hover:bg-surface disabled:opacity-50">{busy ? "바꾸는 중…" : "비밀번호 바꾸기"}</button>
        </div>
      </form>
    </section>
  )
}

function WithdrawSection({ onWithdrawn }: { onWithdrawn: () => void }) {
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError("")
    try { await withdraw(password); onWithdrawn() }
    catch (e) { setError(errorMessage(e, "탈퇴하지 못했어요.")); setBusy(false) }
  }
  return (
    <section className="rounded-card border border-line bg-white p-5 shadow-card md:p-7">
      <h2 className="text-lg font-extrabold text-ink">회원 탈퇴</h2>
      <p className="mt-1 text-sm text-muted">모든 프로젝트에서 나가고 다시 로그인할 수 없어요. 내가 쓴 작업·댓글 기록은 팀에 남아요. 조장이면 먼저 조장을 넘겨야 해요.</p>
      {!open ? (
        <button onClick={() => setOpen(true)} className="mt-4 text-sm font-bold text-danger">탈퇴하기…</button>
      ) : (
        <form className="mt-4 flex flex-wrap items-start gap-3" onSubmit={submit}>
          <input required type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" placeholder="비밀번호 확인" aria-label="탈퇴 비밀번호 확인" className={`${fieldClass} max-w-xs`} />
          <button disabled={busy} className="rounded-xl bg-danger px-5 py-3 text-sm font-extrabold text-white disabled:opacity-50">{busy ? "처리 중…" : "탈퇴"}</button>
          <button type="button" onClick={() => { setOpen(false); setPassword(""); setError("") }} className="px-2 py-3 text-sm text-muted">취소</button>
          {error && <p role="alert" className="w-full text-sm font-bold text-danger">{error}</p>}
        </form>
      )}
    </section>
  )
}

function ProjectWorkspace({
  email,
  userName,
  userId,
  project,
  projects,
  onSelect,
  onHome,
  onLogout,
  onNameChange,
  onProjectChanged,
  onProjectGone,
  screen, setScreen, taskId,
}: {
  screen: Screen
  setScreen: (screen: Screen) => void
  taskId?: string
  email: string
  userName: string
  userId: string
  project: Project
  projects: Project[]
  onSelect: (project: Project) => void
  onHome: () => void
  onLogout: () => void
  onNameChange: (name: string) => void
  onProjectChanged: (project: Project) => void
  onProjectGone: () => void
}) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [firstPlanPending,setFirstPlanPending]=useState(true)
  const [panelWidth,setPanelWidth]=useState(()=>{
    try {
      const width=Number(localStorage.getItem("teamon.sidebar.width"))
      return Number.isFinite(width) && width>=180 && width<=400 ? width : 220
    } catch { return 220 }
  })
  useEffect(()=>{
    try { localStorage.setItem("teamon.sidebar.width",String(panelWidth)) } catch { /* Storage can be disabled. */ }
  },[panelWidth])
  const resizePanel=(width:number)=>setPanelWidth(Math.min(400,Math.max(180,width)))
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [inviteOpen, setInviteOpen] = useState(false)

  const [copyStatus, setCopyStatus] = useState("")



  
  

  // Number of team files for the dashboard card (the files page refreshes it too)
  const [fileCount, setFileCount] = useState<number | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    listTeamFiles(project.id, controller.signal).then(list => { if (!controller.signal.aborted) setFileCount(list.length) }).catch(() => { /* card shows "-" */ })
    return () => controller.abort()
  }, [project.id])
  const openTask = (id: number) => navigate(`/projects/${encodeURIComponent(project.id)}/tasks/${encodeURIComponent(String(id))}`)

  return (
    <div style={{"--workspace-sidebar-width":panelWidth+"px"} as React.CSSProperties} className={`workspace-with-sidebar flex min-h-screen bg-canvas text-ink ${sidebarCollapsed ? "sidebar-is-collapsed" : ""}`}>
      <Sidebar collapsed={sidebarCollapsed} open={sidebarOpen} onClose={() => setSidebarOpen(false)} onCollapse={()=>setSidebarCollapsed(true)} active={screen} onNavigate={setScreen} onLogout={onLogout} project={project} projects={projects} onSelect={onSelect} onHome={onHome}/>
      {!sidebarCollapsed&&<div role="separator" aria-label="사이드바 너비" aria-orientation="vertical" aria-controls="project-sidebar" aria-valuemin={180} aria-valuemax={400} aria-valuenow={panelWidth} tabIndex={0} className="sidebar-resizer"
        onPointerDown={e=>{e.preventDefault();e.currentTarget.focus();e.currentTarget.setPointerCapture(e.pointerId)}}
        onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId)){const left=e.currentTarget.parentElement!.getBoundingClientRect().left;resizePanel(e.clientX-left)}}}
        onKeyDown={e=>{if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();resizePanel(panelWidth+(e.key==="ArrowRight"?10:-10))}}}/>}
      <main className="workspace-main min-w-0 flex-1">
        <header className="document-nav">
          <button className="sidebar-toggle desktop-sidebar-toggle" aria-label={sidebarCollapsed ? "사이드바 펼치기" : "사이드바 접기"} aria-expanded={!sidebarCollapsed} aria-controls="project-sidebar" onClick={() => setSidebarCollapsed(value => !value)}><Icon name="menu"/></button>
          <button className="sidebar-toggle mobile-sidebar-toggle" aria-label="메뉴 열기" aria-expanded={sidebarOpen} aria-controls="project-sidebar" onClick={() => setSidebarOpen(true)}><Icon name="menu"/></button>
          <button className="document-logo" onClick={onHome} aria-label="팀온 전체 프로젝트"><span><Icon name="pulse" /></span>팀온</button>
          <span className="workspace-project-name">{project.name}</span>
          <div className="document-nav-tools">
            <label className="document-search"><span className="sr-only">팀원 또는 작업 검색</span><Icon name="search" className="size-4"/><input placeholder="팀원 또는 작업 검색" /></label>
            <NotificationBell />
            <button className="document-invite" onClick={() => { setCopyStatus(""); setInviteOpen(true) }}>팀원 초대</button>
            <button className="document-avatar" aria-label="내 프로필 열기" onClick={() => setScreen("profile")}>{userName.slice(0, 1) || "나"}</button>
          </div>
        </header>
        <AttentionBanner project={project} onOpenTask={openTask} />
        {screen === "dashboard" && (
          <div className="mx-auto max-w-dashboard px-5 py-7 md:px-8 md:py-9">
            <p className="text-sm font-bold text-brand">PROJECT HOME</p>
            <h1 className="mt-2 break-words text-3xl font-extrabold">
              {project.name}
            </h1>
            <p className="mt-3 whitespace-pre-wrap break-words text-muted">
              {project.description ||
                "함께 목표를 정하고 첫 작업을 시작해 보세요."}
            </p>
            <div className="mt-7 grid gap-4 sm:grid-cols-2">
              <StatCard
                icon="users"
                iconClass="bg-brand-soft text-brand"
                label="참여 중인 팀원"
                value={String(project.memberCount)}
                suffix="명"
                change="함께해요"
                changeClass="bg-brand-soft text-brand"
              />
              <StatCard
                icon="folder"
                iconClass="bg-success-soft text-success"
                label="공유한 파일"
                value={fileCount === null ? "-" : String(fileCount)}
                suffix="개"
                change="팀 파일함"
                changeClass="bg-success-soft text-success"
              />

            </div>
            <section className="mt-6 rounded-card border border-line bg-white p-6 shadow-card">
              <h2 className="text-lg font-extrabold">참여 중인 팀원 <span className="text-brand">{project.memberCount}</span></h2>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {project.people.map(person => {
                  const isMe = person.id === userId || (!!person.email && person.email === email)
                  const roleLabel = person.role === "LEADER" ? "조장" : person.role === "MEMBER" ? "팀원" : "참여자"
                  return <div key={person.id} className="flex min-w-0 items-center gap-3 rounded-xl bg-surface p-3">
                    <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-soft text-sm font-bold text-brand">{person.name.slice(0, 1).toUpperCase()}</span>
                    <div className="min-w-0">
                      <p className="flex min-w-0 items-center gap-1.5 text-sm font-bold"><span className="truncate">{person.name}</span>{person.role === "LEADER" && <span className="shrink-0 rounded-full bg-warning-soft px-2 py-0.5 text-xs font-bold text-warning">조장</span>}</p>
                      <p className="mt-1 text-xs text-muted">{isMe ? `${roleLabel} · 나` : roleLabel}{person.contactHours ? ` · 연락 ${person.contactHours}` : ""}</p>
                      {person.bio && <p className="mt-1 line-clamp-2 text-xs text-muted">{person.bio}</p>}
                    </div>
                  </div>
                })}
              </div>
            </section>
            <ActivitySection projectId={project.id} onOpenTask={openTask} />
            <TeamManageSection project={project} userId={userId} onChanged={onProjectChanged} onGone={onProjectGone} />
            <section className="mt-6 rounded-card border border-line bg-white p-6 shadow-card md:p-8">
              <h2 className="text-xl font-extrabold">
                우리 프로젝트, 여기서 시작해요
              </h2>
              <p className="mt-2 text-sm text-muted">
                팀원을 초대하고 해야 할 일을 하나씩 계획해 보세요.
              </p>
              <div className="mt-6 grid gap-4 md:grid-cols-3">
                {[
                  {
                    title: "팀원 초대",
                    copy: "초대 코드를 확인하고 팀원에게 전달해요.",
                    action: () => setInviteOpen(true),
                  },
                  {
                    title: "첫 작업 계획하기",
                    copy: "팀 계획표에서 작업과 마감을 정해요.",
                    action: () => setScreen("plan"),
                  },
                  {
                    title: "자료 공유하기",
                    copy: "프로젝트에 필요한 파일을 모아보세요.",
                    action: () => setScreen("files"),
                  },
                ].map((item) => (
                  <button
                    key={item.title}
                    onClick={item.action}
                    className="rounded-2xl border border-line p-5 text-left transition hover:border-brand hover:bg-brand-soft"
                  >
                    <p className="font-bold text-brand">{item.title} →</p>
                    <p className="mt-2 text-sm leading-relaxed text-muted">
                      {item.copy}
                    </p>
                  </button>
                ))}
              </div>
            </section>
          </div>
        )}
        {inviteOpen && (
          <InviteDialog
            project={project}
            status={copyStatus}
            onClose={() => setInviteOpen(false)}
            onRegenerate={project.my_role === "LEADER" ? async () => {
              if (!window.confirm("초대 코드를 새로 만들까요? 예전 코드로는 더 이상 들어올 수 없어요.")) return
              try { const code = await regenerateInviteCode(project.id); onProjectChanged({ ...project, code }); setCopyStatus("새 초대 코드를 만들었어요.") }
              catch (e) { setCopyStatus(errorMessage(e, "새 코드를 만들지 못했어요.")) }
            } : undefined}
            onCopy={async () => {
              try {
                await navigator.clipboard.writeText(project.code)
                setCopyStatus("초대 코드를 복사했어요.")
              } catch {
                setCopyStatus(
                  "복사하지 못했어요. 아래 코드를 직접 선택해 복사해 주세요.",
                )
              }
            }}
          />
        )}
        {screen === "plan" && <div>
          <TeamPlan
            projectId={project.id}
            projectName={project.name}
            onPlanningChange={setFirstPlanPending}
            people={project.people}
            onInvite={() => { setCopyStatus(""); setInviteOpen(true) }}
            members={project.members}
            email={email}
            isOwner={project.my_role === "LEADER"}
            initialTaskId={taskId}
            onOpenTask={id => navigate(`/projects/${encodeURIComponent(project.id)}/tasks/${encodeURIComponent(String(id))}`)}
            onBack={() => navigate(`/projects/${encodeURIComponent(project.id)}`)}
          />
        </div>}
        {screen === "files" && (
          <FilesPage projectId={project.id} onOpenTask={openTask} onCount={setFileCount} />
        )}
        {(screen === "records" || screen === "memory") && <TeamKnowledge projectId={project.id} mode={screen}/>}
        {!(screen==="plan"&&!taskId&&firstPlanPending)&&<AssistantChat key={project.id} projectId={project.id} people={project.people}/>}
        {screen === "profile" && <ProfilePage onNameChange={onNameChange} onWithdrawn={onLogout} />}
      </main>
    </div>
  )
}

function InviteDialog({
  project,
  status,
  onClose,
  onCopy,
  onRegenerate,
}: {
  project: Project
  status: string
  onClose: () => void
  onCopy: () => void
  onRegenerate?: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    ref.current?.showModal()
  }, [])

  return (
    <dialog
      aria-labelledby="invite-title"
      ref={ref}
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
      className="m-auto w-[calc(100%_-_2rem)] max-w-lg rounded-card border border-line bg-white p-7 text-ink shadow-auth backdrop:bg-ink/30"
    >
      <div className="flex items-center justify-between gap-4">
        <h2 id="invite-title" className="text-xl font-extrabold">
          팀원 초대
        </h2>
        <button
          onClick={onClose}
          aria-label="닫기"
          className="rounded-lg px-3 py-2 hover:bg-surface"
        >
          ✕
        </button>
      </div>
      <p className="mt-3 break-words text-sm text-muted">
        {project.name}에 함께할 팀원에게 코드를 전달해 주세요.
      </p>
      <label className="mt-6 block text-sm font-bold">
        초대 코드
        <input
          readOnly
          value={project.code}
          onFocus={(event) => event.target.select()}
          className="mt-2 w-full rounded-xl border border-line bg-brand-soft p-4 text-center text-2xl font-extrabold tracking-widest text-brand"
        />
      </label>
      <button
        onClick={onCopy}
        disabled={!project.code}
        className="mt-4 w-full rounded-xl bg-brand py-3 text-sm font-bold text-white hover:bg-brand-hover"
      >
        초대 코드 복사
      </button>
      {onRegenerate && <button onClick={onRegenerate} className="mt-2 w-full rounded-xl border border-line py-3 text-sm font-bold text-ink hover:bg-surface">새 코드 만들기 (예전 코드 무효)</button>}
      <p role="status" className="mt-3 text-sm text-brand">
        {status}
      </p>
      <p className="mt-4 text-xs leading-relaxed text-muted">
        {project.code ? "팀원에게 이 코드를 전달해 주세요." : "서버에서 초대 코드를 제공하지 않았어요."}
      </p>
    </dialog>
  )
}

function App() {
  const [email, setEmail] = useState(demoMode ? demoEmail : "")
  const [userName, setUserName] = useState(demoMode ? "김민준" : "")
  const [userId, setUserId] = useState(demoMode ? "1" : "")
  // false right after signup until the mailed code is entered; the server blocks projects until then
  const [verified, setVerified] = useState(true)
  const [authView, setAuthView] = useState<AuthView>("login")
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [retry, setRetry] = useState(0)
  // A token saved from an earlier visit: check it with /users/me before showing the login page
  const [restoring, setRestoring] = useState(!demoMode && hasAccessToken())
  const [restoreError, setRestoreError] = useState("")
  const [restoreAttempt, setRestoreAttempt] = useState(0)
  // Detail of the opened project: loading or failed (null when loaded or not needed)
  const [detailStatus, setDetailStatus] = useState<{ id: string; state: "loading" | "error"; message?: string } | null>(null)
  const [detailRetry, setDetailRetry] = useState(0)
  const route = useRoute()
  const path = route.pathname.replace(/\/$/, "") || "/"
  useEffect(() => {
    if (!restoring) return
    const controller = new AbortController()
    setRestoreError("")
    fetchMe(controller.signal)
      .then(me => {
        if (controller.signal.aborted) return
        setEmail(me.email); setUserName(me.name); setUserId(me.id); setVerified(me.emailVerified)
        setRestoring(false)
      })
      .catch(error => {
        if (controller.signal.aborted) return
        // Only a 401 means the saved token is no longer valid. On a network or server error keep it so the user can retry
        if (error instanceof ApiError && error.status === 401) { setAccessToken(null); setRestoring(false) }
        else setRestoreError(error instanceof Error ? error.message : "로그인 정보를 확인하지 못했어요.")
      })
    return () => controller.abort()
  }, [restoring, restoreAttempt])
  useEffect(() => {
    if (restoring) return
    if (!email && path !== "/login" && path !== "/reset-password") navigate(`/login?returnTo=${encodeURIComponent(path === "/" ? "/projects" : path + route.search)}`, true)
    if (email && (path === "/" || path === "/login")) navigate(returnPath(route.searchParams.get("returnTo")), true)
  }, [email, path, route.search, restoring])
  useEffect(() => {
    const expired = () => { setEmail(""); setUserName(""); setUserId(""); setProjects([]); setAccessToken(null) }
    window.addEventListener("auth-expired", expired)
    return () => window.removeEventListener("auth-expired", expired)
  }, [])
  useEffect(() => {
    if (!email || !verified) return
    const controller = new AbortController()
    setLoading(true); setError("")
    listProjects(controller.signal).then(value => { if (!controller.signal.aborted) setProjects(value) }).catch(error => { if (!controller.signal.aborted) setError(error.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [email, verified, retry])
  // The project list has no members or invite code, so load the detail of the opened project and merge it in
  const routeProjectId = (() => { const m = path.match(/^\/projects\/([^/]+)/); try { return m ? decodeURIComponent(m[1]) : "" } catch { return "" } })()
  useEffect(() => {
    if (demoMode || !email || loading || !routeProjectId) { setDetailStatus(null); return }
    const controller = new AbortController()
    setDetailStatus({ id: routeProjectId, state: "loading" })
    getProject(routeProjectId, controller.signal)
      .then(detail => {
        if (controller.signal.aborted) return
        setProjects(current => current.map(p => p.id === detail.id ? detail : p))
        setDetailStatus(null)
      })
      .catch(error => {
        // Without the detail the page would show no members or invite code as if there were none, so say so
        if (!controller.signal.aborted) setDetailStatus({ id: routeProjectId, state: "error", message: error instanceof Error ? error.message : "" })
      })
    return () => controller.abort()
  }, [email, loading, routeProjectId, retry, detailRetry])
  useEffect(()=>{
    if(demoMode||!email||!routeProjectId)return
    const c=new AbortController();let inFlight=false
    const refreshMembers=async()=>{if(inFlight||document.visibilityState!=="visible")return;inFlight=true;try{const detail=await getProject(routeProjectId,c.signal);if(!c.signal.aborted)setProjects(list=>list.map(p=>p.id===detail.id?detail:p))}catch{/* Keep the loaded project if background refresh fails. */}finally{inFlight=false}}
    const timer=window.setInterval(refreshMembers,15000)
    window.addEventListener("project-members-refresh",refreshMembers);window.addEventListener("focus",refreshMembers);document.addEventListener("visibilitychange",refreshMembers)
    return()=>{c.abort();clearInterval(timer);window.removeEventListener("project-members-refresh",refreshMembers);window.removeEventListener("focus",refreshMembers);document.removeEventListener("visibilitychange",refreshMembers)}
  },[email,routeProjectId])
  if (restoring) return (
    <main className="min-h-screen bg-canvas p-8 text-ink">
      <div className="mx-auto max-w-lg rounded-card border border-line bg-white p-8">
        <p role={restoreError ? "alert" : "status"}>{restoreError ? `로그인 정보를 확인하지 못했어요. ${restoreError}` : "로그인 정보를 확인하는 중이에요…"}</p>
        {restoreError && <>
          <button onClick={() => setRestoreAttempt(value => value + 1)} className="mt-4 rounded-xl bg-brand px-5 py-3 text-white">다시 시도</button>
          <button onClick={() => { setAccessToken(null); setRestoring(false) }} className="ml-4 text-sm text-muted">로그아웃</button>
        </>}
      </div>
    </main>
  )
  const clearSession = () => { setEmail(""); setUserName(""); setUserId(""); setProjects([]); setVerified(true); setAccessToken(null); setAuthView("login"); navigate("/login", true) }
  // Server logout ends every device's session; the local state is cleared right away either way
  const logout = () => { void logoutEverywhere(); clearSession() }
  if (path === "/reset-password") return <ResetPasswordPage token={route.searchParams.get("token") || ""} onDone={() => { if (email) logout(); else navigate("/login", true) }} />
  if (!email && authView === "forgot") return <ForgotPasswordPage onBack={() => setAuthView("login")} />
  if (!email) return <AuthPage view={authView} onChangeView={setAuthView} onSuccess={user => { setLoading(true); setEmail(user.email); setUserName(user.name); setUserId(user.id); setVerified(user.emailVerified) }} />
  if (!verified) return <VerifyEmailPage email={email} onVerified={() => setVerified(true)} onLogout={logout} />
  const open = (project: Project) => navigate(`/projects/${encodeURIComponent(project.id)}`)
  const home = () => navigate("/projects")
  if(path==="/profile")return <main><button onClick={home} className="m-5 text-sm font-bold text-brand">← 전체 프로젝트</button><ProfilePage onNameChange={setUserName} onWithdrawn={clearSession}/></main>
  if (loading || error) return <main className="min-h-screen bg-canvas p-8 text-ink"><div className="mx-auto max-w-lg rounded-card border border-line bg-white p-8"><p role={error ? "alert" : "status"}>{error || "프로젝트를 불러오는 중이에요…"}</p>{error && <button onClick={() => setRetry(value => value + 1)} className="mt-4 rounded-xl bg-brand px-5 py-3 text-white">다시 시도</button>}<button onClick={logout} className="ml-4 text-sm text-muted">로그아웃</button></div></main>
  if (path === "/projects") return <ProjectHome onProfile={()=>navigate("/profile")} email={email} projects={projects} onCreated={project => setProjects(current => [...current.filter(p => p.id !== project.id), project])} onOpen={open} onLogout={logout} />
  const match = path.match(/^\/projects\/([^/]+)(?:\/(tasks|files|team|profile|records|memory)(?:\/([^/]+))?)?$/)
  let id = ""
  try { id = match ? decodeURIComponent(match[1]) : "" } catch { /* Invalid URL. */ }
  const project = projects.find(p => p.id === id)
  if (!match || !project || (match[3] && match[2] !== "tasks" && match[2] !== "records")) return <main className="min-h-screen bg-canvas p-8"><h1 className="text-xl font-bold">페이지를 찾을 수 없거나 접근 권한이 없어요.</h1><button onClick={home} className="mt-5 rounded-xl bg-brand px-5 py-3 text-white">내 프로젝트로 돌아가기</button></main>
  const screen: Screen = match[2] === "records" ? "records" : match[2] === "memory" ? "memory" : match[2] === "profile" ? "profile" : match[2] === "files" ? "files" : match[2] === "team" ? "dashboard" : "plan"
  const detail = detailStatus?.id === project.id ? detailStatus : null
  // Show "loading" only before members are known, so moving between screens doesn't flash it
  const detailNotice = detail && (detail.state === "error" || !project.people.length) && (
    <div role={detail.state === "error" ? "alert" : "status"} className="fixed bottom-5 left-1/2 z-50 flex w-max max-w-[calc(100vw-2rem)] -translate-x-1/2 items-center gap-4 rounded-card border border-line bg-white px-5 py-3 text-sm text-ink shadow-card">
      {detail.state === "error"
        ? <><span>팀원·초대 코드를 불러오지 못했어요.{detail.message ? ` ${detail.message}` : ""}</span><button onClick={() => setDetailRetry(value => value + 1)} className="shrink-0 font-bold text-brand">다시 시도</button></>
        : <span>팀원·초대 코드를 불러오는 중이에요…</span>}
    </div>
  )
  return <>{detailNotice}<ProjectWorkspace key={project.id} email={email} userName={userName} userId={userId} project={project} projects={projects} onSelect={open} onHome={home} onLogout={logout} onNameChange={setUserName} onProjectChanged={next => setProjects(current => current.map(p => p.id === next.id ? next : p))} onProjectGone={() => { setProjects(current => current.filter(p => p.id !== project.id)); navigate("/projects") }} screen={screen} taskId={match[3]} setScreen={screen => navigate(`/projects/${encodeURIComponent(project.id)}${screen === "dashboard" ? "/team" : screen === "plan" ? "" : `/${screen}`}`)} /></>
}

export default App
