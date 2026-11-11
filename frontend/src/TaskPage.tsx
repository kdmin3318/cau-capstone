import TaskTimeline from "./TaskTimeline"
import TaskComments from "./TaskComments"
import { downloadFile } from "./api"
import AiPanel from "./AiPanel"
import TaskStatusBadge, { statusLabel } from "./TaskStatusBadge"
import { useEffect, useRef, useState } from "react"
import { EditorContent, useEditor } from "@tiptap/react"
import StarterKit from "@tiptap/starter-kit"
import { Markdown } from "@tiptap/markdown"
import { request, unwrap, ApiError } from "./api"
import { getTaskDetail, parseTaskDetail, taskPath, type AiCheck, type TaskDetailData, type TaskPageData } from "./taskApi"
import { TaskActions } from "./TaskEditor"
import type { Person } from "./people"

const button = "rounded-xl border border-line px-4 py-2 text-sm font-bold disabled:opacity-50"
const drafts = new Map<string, string>()
const time = (value: string | null) => value ? new Date(value).toLocaleTimeString("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hour12: false }) : ""
export default function TaskPage({ projectId, taskId, projectName, people, onBack, onChanged }: { projectId: string; taskId: string; projectName: string; people: Person[]; onBack: () => void; onChanged: () => void }) {
 const [data, setData] = useState<TaskDetailData | null>(null)
 const [error, setError] = useState("")
 const [retry, setRetry] = useState(0)
 useEffect(() => { const controller = new AbortController(); setError(""); getTaskDetail(projectId, taskId, controller.signal).then(setData).catch(e => { if (!controller.signal.aborted) setError(e.message) }); return () => controller.abort() }, [projectId, taskId, retry])
 if (!data) return <div className="p-8">{error ? <><p role="alert">{error}</p><button className={button} onClick={() => setRetry(v => v + 1)}>다시 불러오기</button></> : "작업을 불러오는 중…"}<button className={`${button} ml-3`} onClick={onBack}>팀 홈으로</button></div>
 return <Workspace initial={data} projectId={projectId} taskId={taskId} projectName={projectName} people={people} onBack={onBack} onChanged={onChanged}/>
}
function Workspace({ initial, projectId, taskId, projectName, people, onBack, onChanged }: { initial: TaskDetailData; projectId: string; taskId: string; projectName: string; people: Person[]; onBack: () => void; onChanged: () => void }) {
 const picker=useRef<HTMLInputElement>(null)
 const [dragging,setDragging]=useState(false)
 const [uploadNote,setUploadNote]=useState("")
 const path = taskPath(projectId, taskId)
 const [data, setData] = useState(initial)
 const [checkedConditions, setCheckedConditions] = useState<number[]>([])
 const [commentCount, setCommentCount] = useState(initial.task.commentCount ?? 0)
 const [saveLabel, setSaveLabel] = useState(initial.page.last_saved_at ? `저장됨 ${time(initial.page.last_saved_at)}` : "아직 저장하지 않았어요")
 const [error, setError] = useState("")
 const [conflict, setConflict] = useState(false)
 const [busy, setBusy] = useState(false)
 const content = useRef(drafts.get(path) ?? initial.page.content)
 const saved = useRef(initial.page.content)
 const version = useRef(initial.page.version)
 const inFlight = useRef<Promise<boolean> | null>(null)
 const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
 const blocked = useRef(false)
 const locked = useRef(false)
 const alive = useRef(true)
 const [dirty, setDirty] = useState(content.current !== saved.current)
 const editor = useEditor({ extensions: [StarterKit, Markdown], content: content.current, contentType: "markdown", editable: initial.canEditBody,
  editorProps: { attributes: { class: "task-markdown min-h-72 outline-none", role: "textbox", "aria-label": "작업 본문", "aria-multiline": "true" } },
  onUpdate: ({ editor }) => { content.current = editor.getMarkdown(); drafts.set(path, content.current); setDirty(content.current !== saved.current); setSaveLabel("저장 대기 중…"); clearTimeout(timer.current); if (!blocked.current) timer.current = setTimeout(() => { void save() }, 1500) }
 })
 useEffect(() => { editor?.setEditable(data.canEditBody && !busy, false) }, [editor, data.canEditBody, busy])
 useEffect(() => {
  alive.current = true
  const prevent = (e: BeforeUnloadEvent) => { if (content.current !== saved.current) { e.preventDefault(); e.returnValue = "" } }
  window.addEventListener("beforeunload", prevent)
  if (content.current !== saved.current && data.canEditBody) timer.current = setTimeout(() => { void save() }, 1500)
  return () => { alive.current = false; clearTimeout(timer.current); window.removeEventListener("beforeunload", prevent) }
 }, [])
 async function save(): Promise<boolean> {
  if (inFlight.current) { const ok = await inFlight.current; return ok && content.current !== saved.current ? save() : ok }
  if (content.current === saved.current) return true
  if (blocked.current || !data.canEditBody) return false
  const snapshot = content.current
  setSaveLabel("저장 중…")
  const operation = (async () => {
   try {
    const result = unwrap(await request(`${path}/page`, { method: "PUT", body: JSON.stringify({ content: snapshot, base_version: version.current }) })) as { page: TaskPageData; status: string }
    saved.current = snapshot; version.current = result.page.version
    if (content.current === snapshot) drafts.delete(path)
    if (alive.current) { setDirty(content.current !== snapshot); setSaveLabel(`저장됨 ${time(result.page.last_saved_at)}`); setError(""); setData(old => ({ ...old, page: result.page, task: { ...old.task, status: statusLabel(result.status) } })); onChanged(); try { const latest = await getTaskDetail(projectId, taskId); if (alive.current) setData(latest) } catch { /* Saved content remains safe; next action can refresh availability. */ } }
    return true
   } catch (e) {
    blocked.current = true
    if (alive.current) { setSaveLabel("저장하지 못했어요"); setError(e instanceof Error ? e.message : "저장에 실패했어요. 작성한 내용은 그대로 유지됩니다."); setConflict(e instanceof ApiError && e.body.code === "VERSION_CONFLICT") }
    return false
   }
  })()
  inFlight.current = operation
  const ok = await operation; inFlight.current = null
  if (ok && alive.current && content.current !== saved.current) return save()
  return ok
 }
 async function refresh() { const next = await getTaskDetail(projectId, taskId); setData(next); onChanged() }
 async function act(action: () => Promise<void>) {
  if (locked.current) return
  locked.current = true; setBusy(true); setError(""); clearTimeout(timer.current)
  try { if (!(await save())) return; await action() } catch (e) { setError(e instanceof Error ? e.message : "처리하지 못했어요.") } finally { locked.current = false; setBusy(false) }
 }
 function upload(files: File[]) {
  if (!files.length || !data.canEditBody || locked.current) return
  void act(async()=>{
   const failures:string[]=[]
   for (const [index,file] of files.entries()) {
    setUploadNote(`${index+1}/${files.length} · ${file.name} 업로드 중…`)
    const form=new FormData()
    form.append("file",file)
    try { await request(path+"/files",{method:"POST",body:form}) }
    catch(e) { failures.push(file.name+" · "+(e instanceof Error?e.message:"업로드 실패")) }
   }
   setUploadNote([`${files.length-failures.length}개 업로드됨`,...failures].join("\n"))
   await refresh()
  })
 }
 async function resolveConflict() {
  try {
   const latest = await getTaskDetail(projectId, taskId)
   setLatest(latest.page.content)
   version.current = latest.page.version
   setData(old => ({ ...old, canEditBody: latest.canEditBody, canSubmit: latest.canSubmit }))
  } catch (e) { setError(e instanceof Error ? e.message : "최신 내용을 불러오지 못했어요.") }
 }
 const [latest, setLatest] = useState<string | null>(null)
 const due = Date.parse(`${data.task.due}T00:00:00+09:00`)
 const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" })
 const days = Math.round((due - Date.parse(`${today}T00:00:00+09:00`)) / 86400000)
 const back = () => { if (content.current === saved.current || window.confirm("저장하지 않은 내용이 있어요. 팀 홈으로 이동할까요?")) onBack() }
 return <>
  <TaskActions task={data.task} projectId={projectId} people={people} onSaved={() => { void refresh().catch(e => setError(e.message)) }} onDeleted={() => { drafts.delete(path); onChanged(); onBack() }}/>
  <main className="task-document">
   <button className="text-sm font-bold text-muted" onClick={back}>{projectName} › 작업 {days === 0 ? "D-day" : days > 0 ? `D-${days}` : `D+${-days}`}</button>
   <div className="task-document-grid">
   <div className="task-document-main min-w-0 space-y-6">
   <header className="task-document-heading"><h1>{data.task.title}</h1><dl className="document-properties">
     <div><dt>상태</dt><dd><TaskStatusBadge status={data.task.status} flags={data.flags}/></dd></div>
     <div><dt>담당자</dt><dd className="flex flex-wrap gap-3">{data.task.assignees?.length ? data.task.assignees.map(person => <span key={person.id} className="inline-flex items-center gap-2"><span className="person-initial">{person.name.slice(0,1)}</span>{person.name}</span>) : data.task.owner}</dd></div>
     <div><dt>기간</dt><dd>{data.task.start.replace(/-/g, ".")} → {data.task.due.replace(/-/g, ".")}</dd></div>
     <div><dt>마감</dt><dd className={days <= 1 ? "deadline-near" : ""}>{days === 0 ? "오늘 마감 · D-day" : days === 1 ? "내일 마감 · D-1" : days > 0 ? `D-${days}` : `D+${-days}`}</dd></div>
   </dl></header>
   <TaskTimeline start={data.task.start} due={data.task.due}/>
   <section className="task-note"><div className="mb-5 flex flex-wrap justify-between gap-2"><h2 className="font-extrabold">작업 노트</h2><span role="status" className="text-xs text-muted">{saveLabel}</span></div>{!data.canEditBody && <p className="mb-4 text-sm text-muted">읽기 전용 · 본문 수정 권한이 없어요.</p>}<EditorContent editor={editor}/>{data.canEditBody && <p className="mt-5 text-xs text-muted"># 제목, - 목록, **굵게** 등 마크다운으로 작성할 수 있어요. 입력을 멈추면 자동 저장돼요.</p>}</section>
   {error && <div role="alert" className="rounded-xl bg-danger-soft p-4 text-sm text-danger"><p>{error}</p>{blocked.current && (conflict ? <><p className="mt-2">다른 팀원이 저장했어요. 내 글은 유지됩니다. 최신 내용을 확인하고 합친 뒤 다시 저장해 주세요.</p><button className={`${button} mt-3`} onClick={resolveConflict}>최신 내용 확인</button>{latest !== null && <><pre className="my-3 max-h-64 overflow-auto whitespace-pre-wrap bg-white p-3 text-ink">{latest}</pre><button className={button} onClick={() => { blocked.current = false; setConflict(false); setLatest(null); void save() }}>내 편집 내용으로 다시 저장</button></>}</> : <button className={`${button} mt-3`} onClick={() => { blocked.current = false; void save() }}>저장 다시 시도</button>)}</div>}
   <section className="task-links"><h2 className="font-extrabold">첨부 파일</h2>
    {data.files.map(file=><div key={file.id} className="my-2 border-b border-line pb-2 text-sm">
     <div className="flex flex-wrap items-center gap-3"><button className="break-all text-brand underline" disabled={busy} onClick={()=>void act(()=>downloadFile(path+"/files/"+file.id+"/download",file.name))}>{file.name} 내려받기</button>
      {data.canEditBody && <button className="text-danger" disabled={busy} aria-label={file.name+" 지우기"} onClick={()=>{
       if(window.confirm("‘"+file.name+"’ 파일을 지울까요?")) void act(async()=>{
        await request(path+"/files/"+file.id,{method:"DELETE"})
        setUploadNote("파일을 지웠어요.")
        await refresh()
       })
      }}>지우기</button>}</div>
     <small className="text-muted">{[file.size_bytes == null ? null : file.size_bytes.toLocaleString()+" B",file.created_by?.name].filter(Boolean).join(" · ")}</small>
     {file.readable===false && <p className="text-xs text-muted">AI가 읽을 수 없는 파일{file.read_note && " · "+file.read_note}</p>}
    </div>)}
    {data.canEditBody && <div className={"attachment-drop"+(dragging?" is-over":"")}
     onDragOver={e=>{if(e.dataTransfer.types.includes("Files")){e.preventDefault();setDragging(!busy)}}}
     onDragLeave={e=>{if(!e.currentTarget.contains(e.relatedTarget as Node))setDragging(false)}}
     onDrop={e=>{e.preventDefault();setDragging(false);upload(Array.from(e.dataTransfer.files))}}>
     <input ref={picker} hidden type="file" multiple aria-label="첨부할 파일 선택" disabled={busy} onChange={e=>{const files=Array.from(e.target.files||[]);e.target.value="";upload(files)}}/>
     <button type="button" disabled={busy} onClick={()=>picker.current?.click()} className="font-bold text-brand"><span aria-hidden="true">＋ </span>파일 추가</button>
     <p className="mt-1 text-xs text-muted">파일을 여기로 끌어 놓거나 여러 개를 선택하세요.</p>
    </div>}
    <p role="status" className="whitespace-pre-line text-sm text-muted">{uploadNote}</p></section>
   <section className="task-links"><h2 className="font-extrabold">참고 링크</h2><ul className="mt-4 space-y-3">{data.links.map(link => <li key={link.id} className="flex items-center justify-between gap-3"><a href={/^https?:\/\//i.test(link.url) ? link.url : undefined} target="_blank" rel="noopener noreferrer" className="break-all text-sm text-brand underline">{link.title || link.url}</a>{data.canEditBody && <button disabled={busy} className={button} onClick={() => { void act(async () => { await request(`${path}/links/${encodeURIComponent(String(link.id))}`, { method: "DELETE" }); await refresh() }) }}>삭제</button>}</li>)}</ul>{!data.links.length && <p className="mt-3 text-sm text-muted">등록된 링크가 없어요.</p>}{data.canEditBody && <form className="mt-5 flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); const form = e.currentTarget; const values = new FormData(form); void act(async () => { await request(`${path}/links`, { method: "POST", body: JSON.stringify({ url: values.get("url"), title: values.get("title") }) }); await refresh(); form.reset() }) }}><label htmlFor="reference-title" className="sr-only">링크 제목</label><input id="reference-title" name="title" aria-label="링크 제목" placeholder="링크 제목 (선택)" disabled={busy} className="min-w-0 w-full sm:w-auto rounded-xl border border-line p-3 text-sm"/><label htmlFor="reference-url" className="sr-only">링크 주소</label><input id="reference-url" name="url" type="url" pattern="https?://.*" required aria-label="링크 주소" placeholder="https://" disabled={busy} className="min-w-0 w-full sm:w-auto sm:flex-1 rounded-xl border border-line p-3 text-sm"/><button disabled={busy} className={button}>링크 추가</button></form>}</section>
   <TaskComments path={path} count={commentCount} onCountChange={count => { setCommentCount(count); onChanged() }} />
   </div>
   <aside aria-label="작업 완료 확인" className="task-document-aside min-w-0 space-y-4">
   <section className="document-panel"><div className="flex justify-between"><h2>완료 조건</h2><span className="text-xs text-muted">{checkedConditions.filter(i => i < data.task.conditions.length).length} / {data.task.conditions.length}</span></div><div className="condition-progress"><i style={{width: `${data.task.conditions.length ? checkedConditions.filter(i => i < data.task.conditions.length).length / data.task.conditions.length * 100 : 0}%`}}/></div><ul className="condition-list">{data.task.conditions.map((condition, i) => <li key={i}><label><input type="checkbox" checked={checkedConditions.includes(i)} onChange={e => setCheckedConditions(current => e.target.checked ? [...current,i] : current.filter(value => value !== i))}/>{condition}</label></li>)}</ul>{!data.task.conditions.length && <p className="mt-3 text-sm text-muted">등록된 완료 조건이 없어요.</p>}<p className="mt-3 text-xs text-muted">개인 확인용 · 작업 상태에는 영향을 주지 않아요.</p></section>
   <AiPanel data={data} busy={busy} onRefresh={refresh} onPreview={() => { void act(async () => { const check = unwrap(await request(`${path}/ai-check`, { method: "POST" })) as AiCheck; setData(old => ({ ...old, aiCheck: check })); await refresh() }) }}/>
   </aside>
   </div>
   {data.task.status === "보완 필요" && <div className="flex flex-wrap gap-3">{data.canEditBody && <button disabled={busy} className={button} onClick={() => editor?.commands.focus("end")}>계속 쓰기</button>}{data.canSubmit && <button disabled={busy || conflict} className={button} onClick={() => { void act(async () => { const result = await request(`${path}/finish-as-is`, { method: "POST" }); setData(parseTaskDetail(result)); onChanged() }) }}>이대로 마치기</button>}</div>}
   <div className="flex flex-wrap items-center justify-between gap-4"><p className="text-xs text-muted">{data.page.last_saved_at ? `마지막 본문 저장 · ${data.page.last_edited_by?.name || "팀원"} · ${new Date(data.page.last_saved_at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul" })}` : "아직 본문 저장 기록이 없어요."}</p>{data.canSubmit && ["시작 전", "작성 중", "미제출", "보완 필요"].includes(data.task.status) && <button disabled={busy || conflict} onClick={() => { void act(async () => { const result = await request(`${path}/submit`, { method: "POST" }); setData(parseTaskDetail(result)); onChanged() }) }} className="rounded-xl bg-brand px-6 py-3 font-bold text-white disabled:opacity-50">{busy ? "확인 중…" : "완료하기"}</button>}</div>
  </main>
 </>
}

