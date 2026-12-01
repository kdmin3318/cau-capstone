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
    <main className={`knowledge-page ${mode==="records"?"records-redesign":"memory-page-exact"}`}>
      {mode!=="records"&&<header className="memory-page-heading"><div><h1>AI 팀원 기억</h1><p>팀 기록을 정리해, AI 팀원이 일할 때 먼저 확인하는 우리 팀의 메모로 남겨요.</p></div><span>팀 기록 기반 메모</span></header>}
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
  const [query,setQuery]=useState("")
  const [sort,setSort]=useState("newest")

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

  const shown=items.filter(item=>!query.trim()||`${item.title} ${item.body||item.preview}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())).sort((a,b)=>sort==="newest"?b.occurred_on.localeCompare(a.occurred_on)||b.id-a.id:a.occurred_on.localeCompare(b.occurred_on)||a.id-b.id)
  const create=(selected:string)=>navigate(`/projects/${encodeURIComponent(projectId)}/records/new?kind=${selected}`)
  function when(value:string){const date=new Date(value+"T00:00:00Z");if(!Number.isFinite(date.getTime()))return value;const days=Math.round((Date.parse(today()+"T00:00:00Z")-date.getTime())/86400000);const label=`${date.getUTCMonth()+1}/${date.getUTCDate()}(${["일","월","화","수","목","금","토"][date.getUTCDay()]})`;return `${days===0?"오늘 · ":days===1?"어제 · ":days>1&&days<7?`${days}일 전 · `:""}${label}`}
  return <>
    <header className="records-heading"><div><h1>팀 기록</h1><p>회의와 피드백, 팀에서 정한 내용을 남겨요.</p></div><details className="records-add"><summary>＋ 기록 추가</summary><div>{Object.entries(kinds).map(([id,label])=><button key={id} onClick={()=>create(id)}><i data-kind={id}/>{label}{id==="CHAT"?" 가져오기":""}</button>)}</div></details></header>
    {taskFilter&&<p className="mb-3 text-sm text-muted">선택한 작업의 관련 기록 <button className="text-brand" onClick={()=>navigate(`/projects/${encodeURIComponent(projectId)}/records`)}>필터 해제</button></p>}
    <div className="knowledge-toolbar"><div className="knowledge-tabs" role="group" aria-label="기록 종류">{[["","전체"],...Object.entries(kinds)].map(([id,label])=><button key={id} aria-pressed={kind===id} onClick={()=>setKind(id)}>{id&&<i data-kind={id}/>} {label} <small>{counts[id||"ALL"]??0}</small></button>)}</div><div className="records-search"><input aria-label="기록 검색" placeholder="기록 검색" value={query} onChange={e=>setQuery(e.target.value)}/><select aria-label="기록 정렬" value={sort} onChange={e=>setSort(e.target.value)}><option value="newest">최신순</option><option value="oldest">오래된순</option></select></div></div>
    {error&&<p role="alert" className="text-danger">{error} <button onClick={()=>setRevision(v=>v+1)}>다시 불러오기</button></p>}
    {loading?<p role="status">기록을 불러오는 중…</p>:!shown.length?<div className="knowledge-empty"><strong>{query?`“${query}” 검색 결과가 없어요`:`아직 ${kinds[kind]||""} 기록이 없어요`}</strong><p>{query?"다른 단어로 찾아보세요.":"팀에서 나눈 이야기를 남겨 두면 나중에 찾아보기 쉬워요."}</p>{!query&&<button onClick={()=>create(kind||"MEETING")}>＋ {kinds[kind]||"회의록"} 남기기</button>}</div>:<ul className="knowledge-records">{shown.map(item=><li key={item.id}><button onClick={()=>open(item)}><span className="record-card-top"><span className="record-kind" data-kind={item.kind}>{kinds[item.kind]||item.kind}</span><time dateTime={item.occurred_on}>{when(item.occurred_on)}</time></span><h2>{item.title}</h2><p className="record-excerpt">{(item.preview||item.body||"").replace(/^#+\s*/gm,"")}</p>{(item.source||item.tasks?.length>0)&&<span className="record-card-footer">{item.source&&<span>출처 · {item.source}</span>}{item.tasks?.slice(0,3).map(task=><span className="record-task-chip" key={task.id}>{task.title}{task.deleted?" (삭제됨)":""}</span>)}{item.tasks?.length>3&&<span className="record-task-chip">+{item.tasks.length-3}</span>}</span>}</button></li>)}</ul>}
    {!loading&&!error&&(counts.ALL??items.length)<4&&!query&&<section className="record-tips"><h2>이런 걸 남겨 보세요</h2><div>{[["MEETING","회의록 남기기","회의가 끝나면 논의와 결정, 다음 할 일을 남겨요."],["CHAT","카톡 대화 가져오기","내보낸 대화 파일을 올려 내용을 가져와요."],["DECISION","결정 남기기","팀이 정한 내용과 이유를 한 줄로 남겨요."]].map(([id,label,hint])=><button key={id} onClick={()=>create(id)}><strong>{label}</strong><span>{hint}</span></button>)}</div></section>}
  </>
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
  const initialKind=new URLSearchParams(location.search).get("kind")||"MEETING"
  const [draft, setDraft] = useState<RecordDraft>({
    kind: record?.kind ?? (kinds[initialKind]?initialKind:"MEETING"),
    title: record?.title ?? "",
    source: record?.source ?? "",
    occurred_on: record?.occurred_on ?? today(),
    body: record?.body ?? "",
    task_ids: record?.tasks.map((t) => t.id) ?? [],
  })

  const [tasksOpen,setTasksOpen]=useState(false)
  const [taskQuery,setTaskQuery]=useState("")
  const importInput=useRef<HTMLInputElement>(null)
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
    <section className="record-document record-compose" aria-label={record ? "기록 수정" : "기록 추가"}>
      <header className="record-document-top"><button disabled={busy} onClick={close}>← 팀 기록</button><span role="status">{busy?"저장 중…":importPending?"가져온 대화 확인 후 저장해 주세요":dirty?"저장 대기 중…":notice||"제목을 쓰면 저장돼요"}</span></header>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void save(true)
        }}
      >
        <fieldset disabled={busy} className="record-document-fields">
          <aside className="record-compose-side">
          <section className="record-compose-panel"><h2>카톡 대화 가져오기</h2><p>대화방에서 내보낸 텍스트 파일(.txt)을 올려 내용을 가져와요.</p><input hidden ref={importInput} type="file" accept=".txt" onChange={e=>{const file=e.target.files?.[0];e.target.value="";if(file)void importChat(file)}}/><button type="button" className="record-import-drop" onClick={()=>importInput.current?.click()} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();const file=e.dataTransfer.files[0];if(file&&!busy)void importChat(file)}}><span aria-hidden="true">▤</span>파일을 끌어다 놓거나 눌러서 선택</button></section>
          <section className="record-compose-panel"><h2>관련 작업 <small>{draft.task_ids.length?`${draft.task_ids.length}/10 선택`:"최대 10개"}</small></h2><p>기록과 이어지는 작업을 연결해 보세요.</p><button type="button" className="record-link-tasks" aria-expanded={tasksOpen} onClick={()=>setTasksOpen(v=>!v)}>{tasksOpen?"− 선택 목록 닫기":"＋ 관련 작업 연결"}</button><div className="record-selected-tasks">{tasks.filter(t=>draft.task_ids.some(id=>String(id)===String(t.id))).map(t=><span key={t.id}>{t.title}<button type="button" aria-label={`${t.title} 연결 해제`} onClick={()=>setDraft({...draft,task_ids:draft.task_ids.filter(id=>String(id)!==String(t.id))})}>×</button></span>)}</div>{!tasksOpen&&!draft.task_ids.length&&<p className="record-task-hint">프로젝트 목표 정리, 참고 자료 조사 등</p>}
          {tasksOpen&&<div className="record-task-picker"><input className={field} aria-label="작업 검색" placeholder="작업 검색" value={taskQuery} onChange={e=>setTaskQuery(e.target.value)}/>
            <div className="knowledge-task-list">
              {tasks.filter(task=>task.title.toLocaleLowerCase().includes(taskQuery.trim().toLocaleLowerCase())).map((task) => (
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

          {!tasks.some(t=>t.title.toLocaleLowerCase().includes(taskQuery.trim().toLocaleLowerCase()))&&<p>검색 결과가 없어요.</p>}</div>}</section></aside>
          <div className="record-main">
          <div className="record-compose-meta"><div className="record-kind-pills" role="group" aria-label="기록 종류">{Object.entries(kinds).map(([id,label])=><button type="button" key={id} aria-pressed={draft.kind===id} onClick={()=>setDraft({...draft,kind:id})}>{label}</button>)}</div><label className="record-meta-field"><span className="sr-only">날짜</span><input aria-label="기록 날짜" required type="date" value={draft.occurred_on} onChange={e=>setDraft({...draft,occurred_on:e.target.value})}/></label><label className="record-meta-field">출처<input maxLength={50} placeholder="교수님, 팀 회의 등" value={draft.source} onChange={e=>setDraft({...draft,source:e.target.value})}/></label></div>

          <label className="record-title">
            <span className="sr-only">제목</span>
            <input
              className={field}
              required
              placeholder="제목 (예: 킥오프 회의)"
              maxLength={100}
              value={draft.title}
              onChange={(e) => setDraft({ ...draft, title: e.target.value })}
            />
          </label>
          <section className="record-body"><div className="record-body-tools"><span>내용을 적거나 회의록 틀로 시작해요.</span><button type="button" onClick={()=>{if(!draft.body||confirm("작성한 본문을 회의록 틀로 바꿀까요?"))setDraft({...draft,body:"## 회의에서 정한 것\n\n## 다음 할 일\n\n## 확인할 것\n"})}}>＋ 회의록 틀로 시작</button><button type="button" onClick={()=>importInput.current?.click()}>카톡 대화 가져오기</button></div><KnowledgeMarkdown value={draft.body} disabled={busy} label="기록 내용" onChange={body=>setDraft({...draft,body})}/><small>{draft.body.length} / 20,000자 · {importPending?"가져온 대화는 확인 후 저장 버튼을 눌러 주세요.":"입력을 멈추면 자동 저장돼요."}</small></section>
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
          <div className="record-compose-actions">
            <button className={button+" record-save-primary"} disabled={conflict||!draft.title.trim()}>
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

function MemorySections({body,onChange,disabled,highlightBaseline}:{highlightBaseline?:string;body:string;onChange:(value:string)=>void;disabled:boolean}){
 const sections=body.split(/(?=^## )/m)
 if(sections.length<2)return <KnowledgeMarkdown value={body} highlightBaseline={highlightBaseline} onChange={onChange} disabled={disabled} label="AI 팀원 기억 본문"/>
 return <div className="memory-section-grid">{sections.map((section,index)=>{const heading=section.match(/^## (.+)/)?.[1]?.trim();if(!section.trim())return null;const compact=heading==="일정"||heading==="역할";const empty=compact&&!section.replace(/^## [^\n]+/,"").trim();return <div key={index} data-section={heading} className={compact?"memory-mini-section":"memory-full-section"}><KnowledgeMarkdown value={section} highlightBaseline={highlightBaseline===undefined?undefined:(highlightBaseline.split(/(?=^## )/m).find(old=>old.match(/^## (.+)/)?.[1]?.trim()===heading)??"")} disabled={disabled} label={`AI 팀원 기억 ${heading||"본문"}`} onChange={value=>onChange(sections.map((old,i)=>i===index?value:old).join("\n\n"))}/>{empty&&<p className="memory-section-placeholder">아직 정리된 {heading==="일정"?"일정이":"역할이"} 없어요.</p>}</div>})}</div>
}

function Memory({ projectId }: { projectId: string }) {
  const [data, setData] = useState<MemoryData | null>(null)

  const [body, setBody] = useState("")
  const [selectedVersion,setSelectedVersion]=useState<{revision:Revision;baseVersion:number}|null>(null)

  const [revisions, setRevisions] = useState<Revision[]>([])

  const [highlightBaseline, setHighlightBaseline] = useState<string | undefined>(undefined)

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
        setSelectedVersion(null)
        setConflict(false)
        setHighlightBaseline(undefined)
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
      setSelectedVersion(null)
      setHighlightBaseline(suffix==="/refresh"?body:undefined)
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
    <div className="knowledge-memory memory-redesign">
      <section className="memory-sync-banner"><div><h2>{running?"AI 팀원이 기록을 정리하고 있어요":data.ai_pending?"새로 반영할 팀 기록이 있어요":"팀 기록이 모두 반영되어 있어요"}</h2><p>새 기록이 올라오면 AI가 결정 사항과 피드백을 정리해요.</p></div><span className="memory-sync-state">{running?"반영 중":data.ai_pending?"반영 대기":"✓ 최신 상태"}</span><div className="memory-sync-action">          <button
            className={button}
            disabled={!!selectedVersion || busy || running || dirty || conflict || !data.ai_available || !data.ai_pending}
            onClick={() => void mutate("/refresh", "POST")}
          >
            AI 지금 반영
          </button><small>읽을 새 기록 {data.pending?.count??0}개</small></div>        {data.pending && <section className="memory-pending">
          <h2>기록에서 반영</h2>
          <p>읽을 새 기록 {data.pending.count}개</p>
          {data.pending.count>0 && <><small>예상 {data.pending.estimated_seconds}초</small><details><summary>읽을 기록 보기</summary><div className="memory-source-links"><MemorySources records={data.pending.records} projectId={projectId}/></div></details></>}
          {data.pending.waiting_consent>0 && <p className="text-warning">동의를 기다리는 기록 {data.pending.waiting_consent}개 · 작성자가 동의하면 다음 반영 때 읽어요.</p>}
          {dirty && <p>작성 중인 메모를 먼저 저장해 주세요.</p>}
        </section>}</section>
      <section className="memory-editor-card"><header className="memory-editor-heading"><h2>팀 메모 <small>버전 {selectedVersion?.revision.version??data.version}{selectedVersion?" · 미리보기":""}</small></h2>        <button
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
        </button></header><div className="memory-editor-hint"><span>AI 팀원이 일할 때 먼저 확인하는 우리 팀의 메모</span><span>{selectedVersion?"이전 버전 확인 중":"직접 수정할 수 있어요"}</span></div>
        {selectedVersion&&<div className="memory-version-review" role="status"><div><strong>버전 {selectedVersion.revision.version} 확인 중</strong><p>아직 적용하지 않았어요. 내용을 확인한 뒤 적용해 주세요.{dirty?" 적용하면 저장하지 않은 수정 내용은 사라져요.":""}</p>{selectedVersion.baseVersion!==data.version&&<p>현재 메모가 변경됐어요. 취소한 뒤 버전을 다시 선택해 주세요.</p>}</div><div><button className={button} disabled={busy||running||conflict||selectedVersion.baseVersion!==data.version} onClick={()=>void mutate("/revert","POST",{version:selectedVersion.revision.version,base_version:selectedVersion.baseVersion})}>이 버전 적용</button><button className={button} disabled={busy} onClick={()=>setSelectedVersion(null)}>취소</button></div></div>}
        <label className="sr-only" htmlFor="team-memory">
          AI 팀원 기억 본문
        </label>
        {running&&<div className="memory-progress" role="status"><span className="memory-spinner"/>AI 팀원이 새 기록{data.pending ? ` ${data.pending.count}개를` : "을"} 읽는 중이에요{data.pending ? ` (${data.pending.estimated_seconds}초 예상 · 재시도하면 더 걸릴 수 있어요)` : ""}</div>}
        {!running && data.refresh?.status === "FAILED" && <p role="alert" className="text-danger">메모 반영을 완료하지 못했어요. 지금 반영을 다시 눌러 주세요.</p>}
        <div className={running?"memory-document is-reflecting":"memory-document"} aria-busy={running}><MemorySections body={selectedVersion?.revision.body??body} highlightBaseline={selectedVersion?undefined:highlightBaseline} onChange={value=>{setHighlightBaseline(undefined);setBody(value)}} disabled={!!selectedVersion || busy || running || conflict}/></div>
        {!selectedVersion && !dirty && !!data.lines?.length && <details className="memory-line-sources"><summary><strong>줄별 출처</strong><b>{data.lines.length}</b><span>메모의 근거가 된 기록을 확인하세요</span><i aria-hidden="true">⌄</i></summary><ul>{data.lines.map(line=><li key={line.index}>
          <p>{line.needs_check && <strong className="text-warning">확인 필요 · </strong>}{line.text}</p>
          <div className="memory-source-links"><small>{line.section} · </small>{line.kind === "HUMAN" ? <small>{line.author?personName(line.author):"사람"}이 씀</small> : line.kind === "CHAT" ? <small>채팅에서{line.chat_message_ids.map(id=>` · 대화 #${id}`).join("")}</small> : <MemorySources records={line.records} projectId={projectId}/>}</div>
        </li>)}</ul></details>}
        <div className="knowledge-toolbar">
          <small>{(selectedVersion?.revision.body??body).length} / 10,000자 · 마크다운</small>
          {!selectedVersion&&<button
            className={button}
            disabled={busy || running || !dirty || conflict || body.length>10000}
            onClick={() =>
              void mutate("", "PUT", { body, base_version: data.version })
            }
          >
            {busy ? "처리 중…" : "메모 저장"}
          </button>}
        </div>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        {notice && <p role="status">{notice}</p>}

      </section>
      <aside>

        <h2 className="memory-history-heading">버전 기록 <small>{revisions.length}개</small></h2>
        <ul className="knowledge-revisions">
          {revisions.map((rev) => (
            <li key={rev.version} data-current={rev.version===data.version} data-selected={rev.version===selectedVersion?.revision.version}>
              <button
                disabled={busy || running || conflict || rev.version===data.version}
                onClick={async () => {
                  if(lock.current)return
                  lock.current=true;setBusy(true);setError("");setNotice("")
                  try{
                    const revision=unwrap(await request(base+"/revisions/"+rev.version)) as Revision
                    if(typeof revision.body!=="string")throw new Error("버전 내용을 불러오지 못했어요.")
                    setSelectedVersion({revision,baseVersion:data.version})
                  }catch(e){setError(message(e))}finally{lock.current=false;setBusy(false)}
                }}
              >
                <strong>
                  버전 {rev.version} ·{" "}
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
                {rev.version===data.version&&<span className="memory-current-badge">현재</span>}{rev.edited_by && <small>{personName(rev.edited_by)}</small>}<p>{rev.summary}</p><time className="text-xs text-muted">{new Date(rev.created_at).toLocaleString("ko-KR")}</time>
              </button>
              {!!rev.records?.length && <div className="memory-source-links"><MemorySources records={rev.records} projectId={projectId}/></div>}
              {rev.chat_message_id != null && <small>채팅에서 반영 · 대화 #{rev.chat_message_id}</small>}
            </li>
          ))}
        </ul>
        <div className="memory-process-note"><h3>기록이 팀의 기억이 되는 과정</h3><strong>팀 기록 → AI 정리 → 팀 메모</strong><p>정리된 메모는 직접 수정할 수 있어요.</p></div>

      </aside>
    </div>
  )
}
