import { useEffect, useRef, useState, type FormEvent } from "react"

import { createProject, joinProject } from "./api"

import type { Project } from "./projectStore"

type Props = {
  email: string

  projects: Project[]


  onCreated: (project: Project) => void

  onOpen: (project: Project) => void

  onProfile: () => void
  onLogout: () => void
}

const primary =
  "rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white shadow-brand hover:bg-brand-hover"

const secondary =
  "rounded-xl border border-line bg-white px-5 py-3 text-sm font-bold text-ink hover:bg-surface"

const input =
  "mt-2 w-full rounded-xl border border-line bg-white p-3 text-sm outline-none focus:border-brand focus:ring-4 focus:ring-brand-soft"

export default function ProjectHome({
  email,
  projects,
  onCreated,
  onOpen,
  onProfile, onLogout,
}: Props) {
  const [mode, setMode] = useState<"create" | "join" | null>(null)

  const [error, setError] = useState("")

  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    if (mode) dialog.current?.showModal()
    else dialog.current?.close()
  }, [mode])

  function open(mode: "create" | "join") {
    setError("")
    setMode(mode)
  }

  const [pending, setPending] = useState(false)
  const sending = useRef(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sending.current) return
    const data = new FormData(event.currentTarget)
    const name = String(data.get("name") || "").trim()
    if (mode === "create" && !name) { setError("프로젝트 이름을 입력해 주세요."); return }
    sending.current = true
    setPending(true)
    setError("")
    try {
      const project = mode === "join" ? await joinProject(String(data.get("code")).trim()) : await createProject(name, String(data.get("description") || "").trim())
      onCreated(project)
      setMode(null)
      onOpen(project)
    } catch (error) { setError(error instanceof Error ? error.message : "처리하지 못했어요. 다시 시도해 주세요.") }
    finally { sending.current = false; setPending(false) }
  }

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <header className="flex min-h-header items-center justify-between gap-4 border-b border-line bg-white px-5 py-4 md:px-10">
        <div className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-logo bg-brand text-xl font-extrabold text-white shadow-brand">
            온
          </span>
          <div>
            <p className="text-lg font-extrabold">팀온</p>
            <p className="text-xs text-muted">Team, always on.</p>
          </div>
        </div>
        <div className="flex min-w-0 items-center gap-4">
          <span className="hidden max-w-64 truncate text-sm text-muted sm:block">
            {email}
          </span>
          <button onClick={onProfile} className="shrink-0 text-sm font-bold text-brand">내 프로필</button>
          <button
            onClick={onLogout}
            className="shrink-0 text-sm font-bold text-muted hover:text-brand"
          >
            로그아웃
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 py-10 md:px-8 md:py-14">
        <p className="text-sm font-extrabold text-brand">MY WORKSPACE</p>
        <div className="mt-3 flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight md:text-4xl">
              함께할 프로젝트를 시작해요
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-muted">
              새 프로젝트를 만들거나 초대 코드로 팀에 합류해 보세요.
            </p>
          </div>
        </div>
        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <button
            onClick={() => open("create")}
            className="rounded-card border border-brand/20 bg-brand-soft p-6 text-left transition hover:border-brand"
          >
            <span className="grid size-11 place-items-center rounded-xl bg-brand text-2xl text-white">
              +
            </span>
            <h2 className="mt-4 text-lg font-extrabold">프로젝트 만들기</h2>
            <p className="mt-2 text-sm text-muted">
              우리 팀만의 공간을 만들고 목표를 정해요.
            </p>
            <p className="mt-5 text-sm font-bold text-brand">
              새 프로젝트 시작 →
            </p>
          </button>
          <button
            onClick={() => open("join")}
            className="rounded-card border border-line bg-white p-6 text-left shadow-card transition hover:border-brand"
          >
            <span className="grid size-11 place-items-center rounded-xl bg-avatar-blue text-xl font-bold text-avatar-blue-text">
              #
            </span>
            <h2 className="mt-4 text-lg font-extrabold">초대 코드로 참여</h2>
            <p className="mt-2 text-sm text-muted">
              팀원에게 받은 코드로 프로젝트를 찾아요.
            </p>
            <p className="mt-5 text-sm font-bold text-brand">코드 입력하기 →</p>
          </button>
        </div>
        <section className="mt-10">
          <h2 className="text-lg font-extrabold">
            내 프로젝트{" "}
            <span className="ml-2 text-brand">{projects.length}</span>
          </h2>
          {projects.length === 0 ? (
            <div className="mt-4 rounded-card border border-dashed border-line bg-white px-6 py-14 text-center">
              <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-surface text-2xl text-muted">
                ＋
              </div>
              <h3 className="mt-5 font-extrabold">
                아직 참여 중인 프로젝트가 없어요
              </h3>
              <p className="mt-2 text-sm text-muted">
                첫 프로젝트를 만들고 팀원들과 함께 시작해 보세요.
              </p>
              <button
                onClick={() => open("create")}
                className={`${primary} mt-6`}
              >
                첫 프로젝트 만들기
              </button>
            </div>
          ) : (
            <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {projects.map((project) => (
                <button
                  key={project.id}
                  onClick={() => onOpen(project)}
                  className="min-w-0 rounded-card border border-line bg-white p-6 text-left shadow-card transition hover:border-brand"
                >
                  <span className="rounded-lg bg-brand-soft px-2.5 py-1 text-xs font-bold text-brand">
                    {project.my_role === "LEADER" ? "내가 만든 프로젝트" : "참여 중"}
                  </span>
                  <h3 className="mt-4 truncate text-lg font-extrabold">
                    {project.name}
                  </h3>
                  <p className="mt-2 line-clamp-2 min-h-10 break-words text-sm text-muted">
                    {project.description ||
                      "함께 목표를 정하고 첫 작업을 시작해요."}
                  </p>
                  <div className="mt-6 flex justify-between text-xs font-bold">
                    <span className="text-muted">
                      팀원 {project.memberCount}명
                    </span>
                    <span className="text-brand">프로젝트 열기 →</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>
      </main>
      <dialog
        aria-labelledby="project-dialog-title"
        ref={dialog}
        onCancel={event => { if (pending) event.preventDefault(); else setMode(null) }}
        onClick={(event) => {
          if (!pending && event.target === event.currentTarget) setMode(null)
        }}
        className="m-auto w-[calc(100%_-_2rem)] max-w-lg rounded-card border border-line bg-white p-7 text-ink shadow-auth backdrop:bg-ink/30"
      >
        {mode && (
          <form key={mode} onSubmit={submit} aria-busy={pending}><fieldset disabled={pending}>
            <div className="flex items-center justify-between">
              <h2 id="project-dialog-title" className="text-xl font-extrabold">
                {mode === "create" ? "프로젝트 만들기" : "초대 코드로 참여"}
              </h2>
              <button
                type="button"
                onClick={() => setMode(null)}
                aria-label="닫기"
                className="rounded-lg px-3 py-2 hover:bg-surface"
              >
                ✕
              </button>
            </div>
            <p className="mt-2 text-sm text-muted">
              {mode === "create"
                ? "프로젝트를 만든 후 팀원을 초대할 수 있어요."
                : "팀원에게 전달받은 초대 코드를 입력해 주세요."}
            </p>
            {mode === "create" ? (
              <>
                <label className="mt-6 block text-sm font-bold">
                  프로젝트 이름 <span className="text-brand">*</span>
                  <input
                    autoFocus
                    name="name"
                    required
                    maxLength={60}
                    placeholder="예: 캡스톤 디자인 프로젝트"
                    className={input}
                  />
                </label>
                <label className="mt-4 block text-sm font-bold">
                  프로젝트 소개{" "}
                  <span className="font-normal text-muted">(선택)</span>
                  <textarea
                    name="description"
                    maxLength={300}
                    rows={3}
                    placeholder="함께 이루고 싶은 목표를 적어 주세요."
                    className={input}
                  />
                </label>
              </>
            ) : (
              <>
                <label className="mt-6 block text-sm font-bold">
                  초대 코드
                  <input
                    autoFocus
                    name="code"
                    required
                    maxLength={128}
                    placeholder="초대 코드를 입력해 주세요"
                    className={`${input} uppercase tracking-widest`}
                  />
                </label>
                <p className="mt-3 text-xs leading-relaxed text-muted">
                  프로젝트에서 공유받은 초대 코드를 입력해 주세요.
                </p>
              </>
            )}
            {error && (
              <p role="alert" className="mt-4 text-sm text-danger">
                {error}
              </p>
            )}
            <div className="mt-7 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setMode(null)}
                className={secondary}
              >
                취소
              </button>
              <button className={primary}>
                {pending ? "처리 중…" : mode === "create" ? "만들고 시작하기" : "프로젝트 참여"}
              </button>
            </div>
          </fieldset></form>
        )}
      </dialog>
    </div>
  )
}
