import { useEffect, useRef, useState } from "react"

import { request, unwrap, ApiError } from "./api"

import { projectApi } from "./AssistantChat"

import { listTasks } from "./taskApi"

import type { Task } from "./TeamPlan"

export type RecordItem = {
  id: number
  kind: string
  title: string
  source: string | null
  occurred_on: string
  body: string
  preview: string
  version: number
  can_delete: boolean
  tasks: {
 id: number
 title: string
 deleted: boolean
}[]
}

export type MemoryData = {
  body: string
  version: number
  updated_by: { name: string } | null
  updated_at: string
  ai_pending: boolean
  ai_available: boolean
}

export type Revision = {
  version: number
  source: string
  summary: string
  body?: string
  created_at: string
  record_ids: number[]
}

const kinds: Record<string, string> = {
  FEEDBACK: "피드백",
  MEETING: "회의록",
  CHAT: "카톡 대화",
  DECISION: "결정",
  MATERIAL: "자료",
}

const field = "w-full rounded-lg border border-line bg-white p-2 text-sm"

const button =
  "rounded-lg border border-line px-3 py-2 text-sm disabled:opacity-50"

const message = (e: unknown) =>
  e instanceof Error ? e.message : "처리하지 못했어요."

const today = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" })

export default function TeamKnowledge({
  projectId,
  mode,
}: {
  projectId: string
  mode: "records" | "memory"
}) {
  return (
    <main className="knowledge-page">
      <header>
        <h1>{mode === "records" ? "팀 기록" : "AI 팀원 기억"}</h1>
        <p>
          {mode === "records"
            ? "회의와 피드백, 팀에서 정한 내용을 남겨요."
            : "AI 팀원이 답할 때 먼저 확인하는 우리 팀의 메모예요."}
        </p>
      </header>
      {mode === "records" ? (
        <Records key={projectId} projectId={projectId} />
      ) : (
        <Memory key={projectId} projectId={projectId} />
      )}
    </main>
  )
}

function Records({ projectId }: { projectId: string }) {
  const [items, setItems] = useState<RecordItem[]>([])

  const [counts, setCounts] = useState<Record<string, number>>({})

  const [kind, setKind] = useState("")

  const [selected, setSelected] = useState<RecordItem | null | undefined>(
    undefined,
  )

  const [error, setError] = useState("")

  const [loading, setLoading] = useState(false)

  const [revision, setRevision] = useState(0)

  const [opening, setOpening] = useState(false)

  const base = projectApi(projectId)

  useEffect(() => {
    const c = new AbortController()
    setLoading(true)
    setError("")

    request(base + "/records" + (kind ? "?kind=" + kind : ""), {
      signal: c.signal,
    })
      .then((value) => {
        if (c.signal.aborted) return

        const data = unwrap(value) as {
          items: RecordItem[]
          counts: Record<string, number>
        }

        setItems(data.items)
        setCounts(data.counts)
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(message(e))
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false)
      })

    return () => c.abort()
  }, [base, kind, revision])

  async function open(item: RecordItem) {
    if (opening) return

    setOpening(true)
    setError("")

    try {
      setSelected(
        unwrap(await request(base + "/records/" + item.id)) as RecordItem,
      )
    } catch (e) {
      setError(message(e))
    } finally {
      setOpening(false)
    }
  }

  return (
    <>
      <div className="knowledge-toolbar">
        <div className="knowledge-tabs">
          {[["", "전체"], ...Object.entries(kinds)].map(([id, label]) => (
            <button
              key={id}
              aria-pressed={kind === id}
              onClick={() => setKind(id)}
            >
              {label} <small>{counts[id || "ALL"] ?? 0}</small>
            </button>
          ))}
        </div>
        <button className={button} onClick={() => setSelected(null)}>
          ＋ 기록 추가
        </button>
      </div>
      {error && (
        <p role="alert" className="text-danger">
          {error}{" "}
          <button onClick={() => setRevision((v) => v + 1)}>
            다시 불러오기
          </button>
        </p>
      )}
      {loading ? (
        <p role="status">기록을 불러오는 중…</p>
      ) : !items.length ? (
        <p className="knowledge-empty">
          아직 기록이 없어요. 첫 회의록이나 피드백을 남겨 보세요.
        </p>
      ) : (
        <ul className="knowledge-records">
          {items.map((item) => (
            <li key={item.id}>
              <button disabled={opening} onClick={() => void open(item)}>
                <small>
                  {kinds[item.kind]} · {item.occurred_on}
                </small>
                <h2>{item.title}</h2>
                <p>{item.preview}</p>
              </button>
            </li>
          ))}
        </ul>
      )}
      {selected !== undefined && (
        <RecordEditor
          projectId={projectId}
          record={selected}
          onClose={() => {
            setSelected(undefined)
            setRevision((v) => v + 1)
          }}
        />
      )}
    </>
  )
}

type RecordDraft = {
  kind: string
  title: string
  source: string
  occurred_on: string
  body: string
  task_ids: number[]
}

function RecordEditor({
  projectId,
  record,
  onClose,
}: {
  projectId: string
  record: RecordItem | null
  onClose: () => void
}) {
  const [draft, setDraft] = useState<RecordDraft>({
    kind: record?.kind ?? "MEETING",
    title: record?.title ?? "",
    source: record?.source ?? "",
    occurred_on: record?.occurred_on ?? today(),
    body: record?.body ?? "",
    task_ids: record?.tasks.map((t) => t.id) ?? [],
  })

  const [current, setCurrent] = useState(record)

  const [tasks, setTasks] = useState<Task[]>([])

  const [busy, setBusy] = useState(false)

  const lock = useRef(false)

  const [error, setError] = useState("")

  const [conflict, setConflict] = useState(false)

  const [notice, setNotice] = useState("")

  const [retry, setRetry] = useState(0)

  const saved = useRef(JSON.stringify(draft))

  const dialog = useRef<HTMLDialogElement>(null)

  const base = projectApi(projectId) + "/records"

  const dirty = JSON.stringify(draft) !== saved.current

  useEffect(() => {
    dialog.current?.showModal()
    const c = new AbortController()
    listTasks(projectId, c.signal)
      .then(setTasks)
      .catch((e) => {
        if (!c.signal.aborted) setError(message(e))
      })
    return () => c.abort()
  }, [projectId])

  function close() {
    if (
      !lock.current &&
      (!dirty || window.confirm("저장하지 않은 내용이 사라져요. 닫을까요?"))
    )
      onClose()
  }

  async function save() {
    if (lock.current || conflict) return

    lock.current = true
    setBusy(true)
    setError("")

    try {
      const data = unwrap(
        await request(base + (current ? "/" + current.id : ""), {
          method: current ? "PATCH" : "POST",
          body: JSON.stringify({
            ...draft,
            source: draft.source || null,
            ...(current ? { base_version: current.version } : {}),
          }),
        }),
      ) as RecordItem

      saved.current = JSON.stringify(draft)
      setCurrent(data)
      setNotice("저장됨")
    } catch (e) {
      setError(message(e))
      if (e instanceof ApiError && e.status === 409) setConflict(true)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!current || !dirty || busy || error || conflict || !draft.title.trim())
      return

    const timer = setTimeout(() => void save(), 1500)

    return () => clearTimeout(timer)
  }, [draft, current, dirty, busy, error, conflict, retry])

  async function reload() {
    if (!current || !window.confirm("입력한 내용을 최신 기록으로 바꿀까요?"))
      return

    try {
      const data = unwrap(await request(base + "/" + current.id)) as RecordItem

      const next = {
        kind: data.kind,
        title: data.title,
        source: data.source ?? "",
        occurred_on: data.occurred_on,
        body: data.body,
        task_ids: data.tasks.map((t) => t.id),
      }

      saved.current = JSON.stringify(next)
      setDraft(next)
      setCurrent(data)
      setConflict(false)
      setError("")
    } catch (e) {
      setError(message(e))
    }
  }

  async function importChat(file: File) {
    if (lock.current) return

    if (file.size > 2 * 1024 * 1024) {
      setError("카톡 파일은 2MB까지 올릴 수 있어요.")
      return
    }

    if (
      draft.body &&
      !window.confirm("작성 중인 본문을 가져온 대화로 바꿀까요?")
    )
      return

    lock.current = true
    setBusy(true)
    setError("")

    try {
      const body = new FormData()
      body.append("file", file)

      const result = unwrap(
        await request(base + "/import-kakao", { method: "POST", body }),
      ) as {
        title: string
        body: string
        occurred_on: string | null
        omitted_count: number
        message_trimmed?: boolean
      }

      setDraft((old) => ({
        ...old,
        kind: "CHAT",
        title: result.title,
        body: result.body,
        occurred_on: result.occurred_on ?? today(),
      }))

      setNotice(
        result.omitted_count || result.message_trimmed
          ? "긴 대화의 앞부분이 생략됐어요. 내용을 확인한 뒤 저장해 주세요."
          : "가져온 대화를 확인한 뒤 저장해 주세요.",
      )
    } catch (e) {
      setError(message(e))
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      className="knowledge-dialog"
      aria-label={record ? "기록 수정" : "기록 추가"}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
    >
      <header>
        <h2>{record ? "기록 수정" : "기록 추가"}</h2>
        <button disabled={busy} onClick={close} aria-label="기록 창 닫기">
          ✕
        </button>
      </header>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void save()
        }}
      >
        <fieldset disabled={busy} className="grid min-w-0 gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <label>
              종류
              <select
                className={field}
                value={draft.kind}
                onChange={(e) => setDraft({ ...draft, kind: e.target.value })}
              >
                {Object.entries(kinds).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              날짜
              <input
                className={field}
                type="date"
                required
                value={draft.occurred_on}
                onChange={(e) =>
                  setDraft({ ...draft, occurred_on: e.target.value })
                }
              />
            </label>
          </div>
          <label>
            제목
            <input
              className={field}
              required
              maxLength={100}
              value={draft.title}
              onChange={(e) => setDraft({ ...draft, title: e.target.value })}
            />
          </label>
          <label>
            출처
            <input
              className={field}
              maxLength={50}
              placeholder="교수님, 팀 회의 등"
              value={draft.source}
              onChange={(e) => setDraft({ ...draft, source: e.target.value })}
            />
          </label>
          {!current && (
            <label className="text-brand text-sm">
              카톡 대화 가져오기
              <input
                className="block text-muted"
                type="file"
                accept=".txt"
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ""
                  if (file) void importChat(file)
                }}
              />
            </label>
          )}
          <label>
            내용
            <textarea
              aria-label="내용"
 className={field + " knowledge-body"}
              maxLength={20000}
              value={draft.body}
              onChange={(e) => setDraft({ ...draft, body: e.target.value })}
              placeholder="회의 내용과 결정 사항을 적어 주세요. 마크다운을 사용할 수 있어요."
            />
          </label>
          <fieldset>
            <legend>관련 작업 · 최대 10개</legend>
            <div className="knowledge-task-list">
              {tasks.map((task) => (
                <label key={task.id}>
                  <input
                    type="checkbox"
                    checked={draft.task_ids.includes(Number(task.id))}
                    disabled={
                      !draft.task_ids.includes(Number(task.id)) &&
                      draft.task_ids.length >= 10
                    }
                    onChange={(e) =>
                      setDraft({
                        ...draft,
                        task_ids: e.target.checked
                          ? [...draft.task_ids, Number(task.id)]
                          : draft.task_ids.filter(
                              (id) => id !== Number(task.id),
                            ),
                      })
                    }
                  />
                  {task.title}
                </label>
              ))}
            </div>
            {current?.tasks
              .filter((t) => t.deleted)
              .map((t) => (
                <p key={t.id} className="text-muted text-xs">
                  {t.title} · 삭제된 작업
                </p>
              ))}
          </fieldset>
          <p role="status" className="text-xs text-muted">
            {busy ? "저장 중…" : notice}
            {current && dirty && !error ? " · 입력을 멈추면 자동 저장돼요" : ""}
          </p>
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
          {conflict && (
            <button type="button" onClick={() => void reload()}>
              최신 기록 불러오기 (입력 내용 교체)
            </button>
          )}
          <div className="flex flex-wrap gap-2">
            <button className={button} disabled={conflict}>
              {current ? "저장" : "기록 만들기"}
            </button>
            <button type="button" className={button} onClick={close}>
              닫기
            </button>
            {current?.can_delete && (
              <button
                type="button"
                className={button + " text-danger"}
                onClick={async () => {
                  if (lock.current || !window.confirm("이 기록을 삭제할까요?"))
                    return

                  lock.current = true
                  setBusy(true)

                  try {
                    await request(base + "/" + current.id, { method: "DELETE" })
                    onClose()
                  } catch (e) {
                    setError(message(e))
                  } finally {
                    lock.current = false
                    setBusy(false)
                  }
                }}
              >
                삭제
              </button>
            )}
            {error && !conflict && (
              <button
                type="button"
                onClick={() => {
                  setError("")
                  setRetry((v) => v + 1)
                }}
              >
                자동 저장 다시 시도
              </button>
            )}
          </div>
        </fieldset>
      </form>
    </dialog>
  )
}

function Memory({ projectId }: { projectId: string }) {
  const [data, setData] = useState<MemoryData | null>(null)

  const [body, setBody] = useState("")

  const [revisions, setRevisions] = useState<Revision[]>([])

  const [preview, setPreview] = useState<Revision | null>(null)

  const [error, setError] = useState("")

  const [notice, setNotice] = useState("")

  const [busy, setBusy] = useState(false)

  const [conflict, setConflict] = useState(false)

  const [retry, setRetry] = useState(0)

  const lock = useRef(false)

  const base = projectApi(projectId) + "/memory"

  const dirty = !!data && body !== data.body

  useEffect(() => {
    const c = new AbortController()

    Promise.all([
      request(base, { signal: c.signal }),
      request(base + "/revisions", { signal: c.signal }),
    ])
      .then(([value, history]) => {
        if (c.signal.aborted) return

        const next = unwrap(value) as MemoryData
        setData(next)
        setBody(next.body)
        setRevisions(unwrap(history) as Revision[])
        setError("")
        setConflict(false)
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(message(e))
      })

    return () => c.abort()
  }, [base, retry])

  async function mutate(suffix: string, method: string, payload?: object) {
    if (lock.current) return

    lock.current = true
    setBusy(true)
    setError("")

    try {
      const next = unwrap(
        await request(base + suffix, {
          method,
          ...(payload ? { body: JSON.stringify(payload) } : {}),
        }),
      ) as MemoryData

      setData(next)
      setBody(next.body)
      setPreview(null)
      setNotice(
        suffix === "/refresh" ? "AI 팀원 기억 반영을 확인했어요." : "저장했어요.",
      )

      try {
        setRevisions(unwrap(await request(base + "/revisions")) as Revision[])
      } catch {
        setNotice("저장했어요. 버전 목록을 다시 불러와 주세요.")
      }
    } catch (e) {
      setError(message(e))
      if (e instanceof ApiError && e.status === 409) setConflict(true)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  if (!data)
    return (
      <p role="status">
        {error || "메모를 불러오는 중…"}
        {error && (
          <button onClick={() => setRetry((v) => v + 1)}>다시 불러오기</button>
        )}
      </p>
    )

  return (
    <div className="knowledge-memory">
      <section>
        <div className="knowledge-toolbar">
          <span className="text-sm text-muted">
            버전 {data.version} ·{" "}
            {data.ai_pending
              ? "AI 팀원이 곧 메모에 반영해요"
              : "기록 반영 대기 없음"}
          </span>
          <button
            className={button}
            disabled={busy || dirty || !data.ai_available || !data.ai_pending}
            onClick={() => void mutate("/refresh", "POST")}
          >
            AI 지금 반영
          </button>
        </div>
        <label className="sr-only" htmlFor="team-memory">
          AI 팀원 기억 본문
        </label>
        <textarea
          id="team-memory"
          className={field + " knowledge-memory-body"}
          maxLength={10000}
          disabled={busy}
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />
        <div className="knowledge-toolbar">
          <small>{body.length} / 10,000자 · 마크다운</small>
          <button
            className={button}
            disabled={busy || !dirty || conflict}
            onClick={() =>
              void mutate("", "PUT", { body, base_version: data.version })
            }
          >
            {busy ? "처리 중…" : "메모 저장"}
          </button>
        </div>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        {notice && <p role="status">{notice}</p>}
        <button
          className="mt-3 text-sm text-brand"
          disabled={busy}
          onClick={() => {
            if (
              !dirty ||
              window.confirm("작성 중인 내용을 최신 메모로 바꿀까요?")
            )
              setRetry((v) => v + 1)
          }}
        >
          최신 메모 불러오기
        </button>
      </section>
      <aside>
        <h2>버전 기록</h2>
        <ul className="knowledge-revisions">
          {revisions.map((rev) => (
            <li key={rev.version}>
              <button
                disabled={busy}
                onClick={async () => {
                  setError("")
                  try {
                    setPreview(
                      unwrap(
                        await request(base + "/revisions/" + rev.version),
                      ) as Revision,
                    )
                  } catch (e) {
                    setError(message(e))
                  }
                }}
              >
                <strong>
                  {rev.version} ·{" "}
                  {
                    ({
                      INIT: "처음 만든 메모",
                      AI: "AI 팀원",
                      HUMAN: "팀원 수정",
                      REVERT: "되돌리기",
                    } as Record<string, string>)[rev.source]
                  }
                </strong>
                <p>{rev.summary}</p>
              </button>
            </li>
          ))}
        </ul>
        {preview && (
          <section className="memory-preview">
            <h3>버전 {preview.version}</h3>
            <pre>{preview.body}</pre>
            <button
              className={button}
              disabled={busy || conflict}
              onClick={() => {
                if (window.confirm("현재 메모를 이 버전으로 되돌릴까요?"))
                  void mutate("/revert", "POST", {
                    version: preview.version,
                    base_version: data.version,
                  })
              }}
            >
              이 버전으로 되돌리기
            </button>
            <button className={button} onClick={() => setPreview(null)}>
              닫기
            </button>
          </section>
        )}
      </aside>
    </div>
  )
}
