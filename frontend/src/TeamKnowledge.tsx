import { personName } from "./people"
import KnowledgeMarkdown from "./KnowledgeMarkdown"
import { navigate, useRoute } from "./router"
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
  created_by?: { name: string; withdrawn?: boolean }
  can_delete: boolean
  tasks: {
 id: number | string
 title: string
 deleted: boolean
}[]
}

export type MemorySource = { id: number; title: string; kind: string; deleted: boolean }
export type MemoryLine = { index: number; text: string; section: string; kind: "RECORD" | "CHAT" | "HUMAN"; records: MemorySource[]; chat_message_ids: number[]; author: {name: string; withdrawn?: boolean} | null; needs_check: boolean }
export type MemoryData = {
  body: string
  version: number
  updated_by: { name: string; withdrawn?: boolean } | null
  updated_at: string
  ai_pending: boolean
  ai_available: boolean
  lines?: MemoryLine[]
  pending?: { count: number; records: MemorySource[]; estimated_seconds: number; waiting_consent: number }
  refresh?: { status: "IDLE" | "RUNNING" | "DONE" | "FAILED"; started_at: string | null; finished_at: string | null }
}

export type Revision = {
  version: number
  source: string
  edited_by?: { name: string; withdrawn?: boolean } | null
  summary: string
  body?: string
  created_at: string
  record_ids: number[]
  records?: MemorySource[]
  chat_message_id?: number | null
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
  const route=useRoute()
  const recordId=mode==="records"?route.pathname.split("/records/")[1]:undefined
  if(recordId)return <RecordRoute key={recordId} projectId={projectId} recordId={recordId}/>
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
  const route=useRoute()
  const taskFilter=route.searchParams.get("task_id")
  const [items, setItems] = useState<RecordItem[]>([])

  const [counts, setCounts] = useState<Record<string, number>>({})

  const [kind, setKind] = useState("")

  const [error, setError] = useState("")

  const [loading, setLoading] = useState(false)

  const [revision, setRevision] = useState(0)


  const base = projectApi(projectId)

  useEffect(() => {
    const c = new AbortController()
    setLoading(true)
    setError("")

    request(base + "/records?" + new URLSearchParams({...(kind?{kind}:{}),...(taskFilter?{task_id:taskFilter}:{})}), {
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
  }, [base, kind, revision, taskFilter])

  function open(item: RecordItem) {
    navigate(`/projects/${encodeURIComponent(projectId)}/records/${item.id}`)
  }

  return (
    <>
      {taskFilter && <p className="mb-3 text-sm text-muted">선택한 작업의 관련 기록 <button className="text-brand" onClick={()=>navigate(`/projects/${encodeURIComponent(projectId)}/records`)}>필터 해제</button></p>}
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
        <button className={button} onClick={() => navigate(`/projects/${encodeURIComponent(projectId)}/records/new`)}>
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
              <button onClick={() => void open(item)}>
                <small>
                  {kinds[item.kind]} · {item.occurred_on}
                </small>
                <h2>{item.title}</h2>
                <p>{item.preview}</p>{item.created_by && <small>작성자 · {personName(item.created_by)}</small>}
              </button>
            </li>
          ))}
        </ul>
      )}

    </>
  )
}

function RecordRoute({projectId,recordId}:{projectId:string;recordId:string}){
 const [record,setRecord]=useState<RecordItem|null>(null);const [error,setError]=useState("");const [ready,setReady]=useState(recordId==="new")
 useEffect(()=>{if(recordId==="new")return;const c=new AbortController();request(projectApi(projectId)+"/records/"+encodeURIComponent(recordId),{signal:c.signal}).then(v=>{if(!c.signal.aborted){setRecord(unwrap(v) as RecordItem);setReady(true)}}).catch(e=>{if(!c.signal.aborted)setError(message(e))});return()=>c.abort()},[projectId,recordId])
 const back=()=>navigate(`/projects/${encodeURIComponent(projectId)}/records`)
 return <main className="record-page">{ready?<RecordEditor projectId={projectId} record={record} onClose={back}/>:<><p role="status">{error||"기록을 불러오는 중…"}</p><button onClick={back}>기록 목록으로</button></>}</main>
}

type RecordDraft = {
  kind: string
  title: string
  source: string
  occurred_on: string
  body: string
  task_ids: (number | string)[]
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

  const [importPending,setImportPending]=useState(false)
  const [current, setCurrent] = useState(record)

  const [tasks, setTasks] = useState<Task[]>([])

  const [busy, setBusy] = useState(false)

  const lock = useRef(false)

  const [error, setError] = useState("")

  const [conflict, setConflict] = useState(false)

  const [notice, setNotice] = useState("")

  const [retry, setRetry] = useState(0)

  const saved = useRef(JSON.stringify(draft))


  const base = projectApi(projectId) + "/records"

  const dirty = JSON.stringify(draft) !== saved.current

  useEffect(() => {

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

  async function save(exitAfter=false) {
    if (lock.current || conflict) return
    if(draft.body.length>20000){setError("기록은 20,000자까지 저장할 수 있어요.");return}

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
      setImportPending(false)
      if(exitAfter){onClose();return}
      if(!current)navigate(`/projects/${encodeURIComponent(projectId)}/records/${data.id}`,true)
    } catch (e) {
      setError(message(e))
      if (e instanceof ApiError && e.status === 409) setConflict(true)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  useEffect(() => {
    if (importPending || !dirty || busy || error || conflict || !draft.title.trim())
      return

    const timer = setTimeout(() => void save(), 1500)

    return () => clearTimeout(timer)
  }, [draft, current, dirty, busy, error, conflict, retry, importPending])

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
        message_count?: number
        omitted_count: number
        message_trimmed?: boolean
      }

      setImportPending(true)
      setDraft((old) => ({
        ...old,
        kind: "CHAT",
        title: result.title,
        body: result.body,
        occurred_on: result.occurred_on ?? today(),
      }))

      setNotice(
        `카톡 대화${result.message_count!==undefined?` ${result.message_count}개`:""}를 가져왔어요. 아직 저장 전이에요.${result.omitted_count ? ` 앞부분의 대화 ${result.omitted_count}개가 생략됐어요.` : ""}${result.message_trimmed ? " 긴 메시지의 앞부분이 잘렸어요." : ""} 팀과 상관없는 대화나 개인정보는 지우고 저장해 주세요. AI 팀원이 이 대화를 읽을 수 있어요.`,
      )
    } catch (e) {
      setError(message(e))
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return (
    <section className="record-document" aria-label={record ? "기록 수정" : "기록 추가"}>
      <header className="record-document-top"><button disabled={busy} onClick={close}>← 팀 기록</button><span role="status">{busy?"저장 중…":importPending?"가져온 대화 확인 후 저장해 주세요":dirty?"저장 대기 중…":notice||"제목을 쓰면 저장돼요"}</span></header>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void save(true)
        }}
      >
        <fieldset disabled={busy} className="record-document-fields">
          <aside className="record-metadata">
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
          {current?.created_by && <p className="text-xs text-muted">작성자 · {personName(current.created_by)}</p>}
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
          <fieldset>
            <legend>관련 작업 · 최대 10개</legend>
            <div className="knowledge-task-list">
              {tasks.map((task) => (
                <label key={task.id}>
                  <input
                    type="checkbox"
                    checked={draft.task_ids.some(id=>String(id)===String(task.id))}
                    disabled={
                      !draft.task_ids.some(id=>String(id)===String(task.id)) &&
                      draft.task_ids.length >= 10
                    }
                    onChange={(e) =>
                      setDraft({
                        ...draft,
                        task_ids: e.target.checked
                          ? [...draft.task_ids, task.id]
                          : draft.task_ids.filter(
                              (id) => String(id) !== String(task.id),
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
          </aside>
          <div className="record-main">
          <label className="record-title">
            <span className="sr-only">제목</span>
            <input
              className={field}
              required
              placeholder="제목"
              maxLength={100}
              value={draft.title}
              onChange={(e) => setDraft({ ...draft, title: e.target.value })}
            />
          </label>
          <section className="record-body"><div className="record-body-tools"><span>내용을 적거나 회의록 틀로 시작해요.</span><button type="button" onClick={()=>{if(!draft.body||confirm("작성한 본문을 회의록 틀로 바꿀까요?"))setDraft({...draft,body:"## 회의에서 정한 것\n\n## 다음 할 일\n\n## 확인할 것\n"})}}>회의록 틀</button></div><KnowledgeMarkdown value={draft.body} disabled={busy} label="기록 내용" onChange={body=>setDraft({...draft,body})}/><small>{draft.body.length} / 20,000자 · {importPending?"가져온 대화는 확인 후 저장 버튼을 눌러 주세요.":"입력을 멈추면 자동 저장돼요."}</small></section>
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
              {current ? "저장하고 목록으로" : "기록 만들고 목록으로"}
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
          </div>
        </fieldset>
      </form>
    </section>
  )
}

function MemorySources({records,projectId}:{records:MemorySource[];projectId:string}) {
 return <>{records.map(record=>record.deleted?<span key={record.id} className="text-muted">{record.title} (삭제됨)</span>:<button key={record.id} className="text-brand underline" onClick={()=>navigate(`/projects/${encodeURIComponent(projectId)}/records/${record.id}`)}>{record.title}</button>)}</>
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

  const [reflecting,setReflecting]=useState(false)
  const dirty = !!data && body !== data.body
  const running = reflecting || data?.refresh?.status === "RUNNING"
  const latest = useRef({data,body,dirty})
  latest.current = {data,body,dirty}

  // Keep server status current without replacing unsaved local edits or their base version.
  useEffect(()=>{
    const c=new AbortController(); let timer: ReturnType<typeof setTimeout>; let inFlight=false
    async function poll(){
      if(c.signal.aborted || inFlight)return
      inFlight=true
      try {
        const next=unwrap(await request(base,{signal:c.signal})) as MemoryData
        if(c.signal.aborted)return
        const current=latest.current
        if(!lock.current){
          if(current.dirty){
            setData(previous=>previous?{...previous,pending:next.pending,refresh:next.refresh,ai_pending:next.ai_pending,ai_available:next.ai_available}:previous)
            if(current.data && next.version!==current.data.version){setConflict(true);setNotice("다른 팀원이 메모를 바꿨어요. 작성 중인 내용은 보관했어요. 최신 메모를 확인해 주세요.")}
          }else{
            setData(next);setBody(next.body)
            if(current.data && (next.version!==current.data.version || current.data.refresh?.status!==next.refresh?.status)){
              setRevisions(unwrap(await request(base+"/revisions",{signal:c.signal})) as Revision[])
            }
          }
        }
      }catch(e){if(!c.signal.aborted)setError(message(e))}
      finally{inFlight=false;if(!c.signal.aborted)timer=setTimeout(poll,latest.current.data?.refresh?.status==="RUNNING"?2500:15000)}
    }
    timer=setTimeout(poll,2500)
    const focus=()=>{clearTimeout(timer);void poll()}
    const onMemoryChange=(e:Event)=>{if((e as CustomEvent).detail?.projectId===projectId)focus()}
    window.addEventListener("focus",focus)
    window.addEventListener("team-memory-changed",onMemoryChange)
    return()=>{c.abort();clearTimeout(timer);window.removeEventListener("focus",focus);window.removeEventListener("team-memory-changed",onMemoryChange)}
  },[base])
  useEffect(()=>{const prevent=(e:BeforeUnloadEvent)=>{if(dirty){e.preventDefault();e.returnValue=""}};window.addEventListener("beforeunload",prevent);return()=>window.removeEventListener("beforeunload",prevent)},[dirty])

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
    setReflecting(suffix==="/refresh")
    setError("")

    try {
      const response = unwrap(
        await request(base + suffix, {
          method,
          ...(payload ? { body: JSON.stringify(payload) } : {}),
        }),
      ) as MemoryData
      const next = response
      setData(next)
      setBody(next.body)
      setPreview(null)
      setNotice(
        suffix === "/refresh" ? (next.ai_pending?"반영했어요. 아직 읽을 기록이 남아 있어요.":"AI 팀원 기억 반영을 확인했어요.") : "저장했어요.",
      )

      try {
        setRevisions(unwrap(await request(base + "/revisions")) as Revision[])
      } catch {
        setNotice("저장했어요. 버전 목록을 다시 불러와 주세요.")
      }
    } catch (e) {
      setError(message(e))
      if (e instanceof ApiError && e.status === 409 && suffix !== "/refresh") setConflict(true)
      if(suffix === "/refresh"){
        try { const next=unwrap(await request(base)) as MemoryData; setData(next);setBody(next.body) } catch { /* Keep the original error and retry through polling. */ }
      }
    } finally {
      lock.current = false
      setBusy(false)
      setReflecting(false)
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
              ? "새 기록이 있어요 · 지금 반영"
              : "기록 반영 대기 없음"}
          </span>
          <button
            className={button}
            disabled={busy || running || dirty || conflict || !data.ai_available || !data.ai_pending}
            onClick={() => void mutate("/refresh", "POST")}
          >
            AI 지금 반영
          </button>
        </div>
        <label className="sr-only" htmlFor="team-memory">
          AI 팀원 기억 본문
        </label>
        {running&&<div className="memory-progress" role="status"><span className="memory-spinner"/>AI 팀원이 새 기록{data.pending ? ` ${data.pending.count}개를` : "을"} 읽는 중이에요{data.pending ? ` (${data.pending.estimated_seconds}초 예상 · 재시도하면 더 걸릴 수 있어요)` : ""}</div>}
        {!running && data.refresh?.status === "FAILED" && <p role="alert" className="text-danger">메모 반영을 완료하지 못했어요. 지금 반영을 다시 눌러 주세요.</p>}
        <div className={running?"memory-document is-reflecting":"memory-document"} aria-busy={running}><KnowledgeMarkdown value={body} onChange={setBody} disabled={busy || running || conflict} label="AI 팀원 기억 본문"/></div>
        {!dirty && !!data.lines?.length && <details className="memory-line-sources"><summary>줄별 출처 ({data.lines.length})</summary><ul>{data.lines.map(line=><li key={line.index}>
          <p>{line.needs_check && <strong className="text-warning">확인 필요 · </strong>}{line.text}</p>
          <div className="memory-source-links"><small>{line.section} · </small>{line.kind === "HUMAN" ? <small>{line.author?personName(line.author):"사람"}이 씀</small> : line.kind === "CHAT" ? <small>채팅에서{line.chat_message_ids.map(id=>` · 대화 #${id}`).join("")}</small> : <MemorySources records={line.records} projectId={projectId}/>}</div>
        </li>)}</ul></details>}
        <div className="knowledge-toolbar">
          <small>{body.length} / 10,000자 · 마크다운</small>
          <button
            className={button}
            disabled={busy || running || !dirty || conflict || body.length>10000}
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
        {data.pending && <section className="memory-pending">
          <h2>기록에서 반영</h2>
          <p>읽을 새 기록 {data.pending.count}개</p>
          {data.pending.count>0 && <><small>예상 {data.pending.estimated_seconds}초</small><details><summary>읽을 기록 보기</summary><div className="memory-source-links"><MemorySources records={data.pending.records} projectId={projectId}/></div></details></>}
          {data.pending.waiting_consent>0 && <p className="text-warning">동의를 기다리는 기록 {data.pending.waiting_consent}개 · 작성자가 동의하면 다음 반영 때 읽어요.</p>}
          {dirty && <p>작성 중인 메모를 먼저 저장해 주세요.</p>}
        </section>}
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
                      CHAT: "채팅에서 반영",
                    } as Record<string, string>)[rev.source]
                  }
                </strong>
                {rev.edited_by && <small>{personName(rev.edited_by)}</small>}<p>{rev.summary}</p><time className="text-xs text-muted">{new Date(rev.created_at).toLocaleString("ko-KR")}</time>
              </button>
              {!!rev.records?.length && <div className="memory-source-links"><MemorySources records={rev.records} projectId={projectId}/></div>}
              {rev.chat_message_id != null && <small>채팅에서 반영 · 대화 #{rev.chat_message_id}</small>}
            </li>
          ))}
        </ul>
        {preview && (
          <section className="memory-preview">
            <h3>버전 {preview.version}</h3>
            <KnowledgeMarkdown value={preview.body||""} label="이전 버전 메모"/>
            <button
              className={button}
              disabled={busy || running || conflict}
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
