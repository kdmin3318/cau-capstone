import { useEffect, useRef, useState } from "react"

import { request, unwrap } from "./api"

import { navigate } from "./router"

export type AssistantOverview = {
  available: boolean
  subtitle: string
  remaining_today: number
  suggestions: string[]
  unavailable_message?: string
  notice: string
}

type Source = {
 type: string
 label: string
 task_id?: number
}

export type AssistantMessage = {
  id: number
  question: string
  answer: {
    answer: string
    quote?: {
 text: string
 source: Source
} | null
    sources: Source[]
    tasks: {
      id: number
      title: string
      due_label: string
      assignees: { name: string }[]
    }[]
  } | null
}

export const projectApi = (id: string) => "/projects/" + encodeURIComponent(id)

export default function AssistantChat({ projectId }: { projectId: string }) {
  const [open, setOpen] = useState(false)

  const [overview, setOverview] = useState<AssistantOverview | null>(null)

  const [messages, setMessages] = useState<AssistantMessage[]>([])

  const [question, setQuestion] = useState("")

  const [error, setError] = useState("")

  const [busy, setBusy] = useState(false)

  const lock = useRef(false)

  const bottom = useRef<HTMLDivElement>(null)

  const base = projectApi(projectId)

  useEffect(() => {
    if (!open) return

    const controller = new AbortController()

    setError("")

    Promise.all([
      request(base + "/assistant", { signal: controller.signal }),
      request(base + "/assistant/messages", { signal: controller.signal }),
    ])
      .then(([info, history]) => {
        if (controller.signal.aborted) return

        setOverview(unwrap(info) as AssistantOverview)

        setMessages(unwrap(history) as AssistantMessage[])
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message)
      })

    return () => controller.abort()
  }, [base, open])

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" })
  }, [messages, busy])

  async function ask() {
    const text = question.trim()

    if (!text || lock.current || !overview?.available) return

    lock.current = true
    setBusy(true)
    setError("")

    try {
      const message = unwrap(
        await request(base + "/assistant/ask", {
          method: "POST",
          body: JSON.stringify({ question: text }),
        }),
      ) as AssistantMessage

      setMessages((old) => [...old, message])
      setQuestion("")

      setOverview((old) =>
        old
          ? {
              ...old,
              remaining_today: Math.max(0, old.remaining_today - 1),
              available: old.remaining_today > 1,
            }
          : old,
      )

      try {
        setOverview(
          unwrap(await request(base + "/assistant")) as AssistantOverview,
        )
      } catch {
        /* The answer remains visible if usage refresh fails. */
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "답변을 받지 못했어요.")
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  function sourceLink(source: Source) {
    const suffix = source.task_id
      ? "/tasks/" + source.task_id
      : source.type === "MEMORY"
        ? "/memory"
        : ""

    navigate(base + suffix)
    setOpen(false)
  }

  return (
    <>
      <button
        className="assistant-launch"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        ✦ AI 팀원에게 물어보기
      </button>
      {open && (
        <aside
          className="assistant-chat"
          role="dialog"
          aria-label="AI 팀원에게 물어보기"
          onKeyDown={(e) => {
            if (e.key === "Escape") setOpen(false)
          }}
        >
          <header>
            <div>
              <h2>AI 팀원에게 물어보기</h2>
              <p>{overview?.subtitle || "팀의 기록을 확인해요"}</p>
            </div>
            <button aria-label="AI 질문창 닫기" onClick={() => setOpen(false)}>
              ✕
            </button>
          </header>
          <div className="assistant-messages">
            {!overview && !error && <p role="status">불러오는 중…</p>}
            {!messages.length && overview && (
              <p className="text-muted text-sm">
                AI 팀원에게 궁금한 내용을 물어보세요.
              </p>
            )}
            {messages.map((message) => (
              <article key={message.id}>
                <p className="assistant-question">{message.question}</p>
                {message.answer ? (
                  <div className="assistant-answer">
                    <p className="whitespace-pre-wrap">
                      {message.answer.answer}
                    </p>
                    {message.answer.quote && (
                      <blockquote>{message.answer.quote.text}</blockquote>
                    )}
                    {message.answer.tasks.map((task) => (
                      <button
                        key={task.id}
                        className="assistant-task"
                        onClick={() =>
                          sourceLink({
                            type: "TASK",
                            label: task.title,
                            task_id: task.id,
                          })
                        }
                      >
                        <strong>{task.title}</strong>
                        <small>
                          {task.assignees.map((p) => p.name).join(" · ")} ·{" "}
                          {task.due_label}
                        </small>
                      </button>
                    ))}
                    <div className="assistant-sources">
                      {message.answer.sources.map((source, i) => (
                        <button key={i} onClick={() => sourceLink(source)}>
                          출처 · {source.label}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <p className="text-muted text-sm">
                    답변을 만들지 못한 질문이에요.
                  </p>
                )}
              </article>
            ))}
            {busy && <p role="status">팀 기록을 확인하고 있어요…</p>}
            <div ref={bottom} />
          </div>
          <footer>
            <div className="assistant-suggestions">
              {overview?.suggestions.map((text) => (
                <button
                  key={text}
                  disabled={busy}
                  onClick={() => setQuestion(text)}
                >
                  {text}
                </button>
              ))}
            </div>
            {error && (
              <p role="alert" className="text-danger text-sm">
                {error}
              </p>
            )}
            {overview && !overview.available && (
              <p className="text-sm text-muted">
                {overview.unavailable_message ||
                  "오늘 질문 횟수를 모두 사용했어요."}{" "}
                <button
                  className="text-brand"
                  onClick={() => {
                    navigate("/profile")
                    setOpen(false)
                  }}
                >
                  내 프로필
                </button>
              </p>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void ask()
              }}
            >
              <label className="sr-only" htmlFor="assistant-question">
                AI 팀원에게 질문
              </label>
              <textarea
                autoFocus
                id="assistant-question"
                maxLength={300}
                rows={2}
                value={question}
                disabled={busy}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="AI 팀원에게 궁금한 내용을 물어보세요"
              />
              <button
                disabled={busy || !overview?.available || !question.trim()}
              >
                보내기
              </button>
            </form>
            <small>오늘 남은 질문 {overview?.remaining_today ?? "—"}회</small>
          </footer>
        </aside>
      )}
    </>
  )
}
