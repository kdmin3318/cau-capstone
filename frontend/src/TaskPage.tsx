import {demoMode} from "./demoApi"
import { TaskRecentActivity, RelatedRecords } from "./ActivityDetail"
import { personName } from "./people"
import AiDeliverablePreview from "./AiDeliverablePreview"
import TaskTimeline from "./TaskTimeline"
import TaskComments from "./TaskComments"
import { downloadFile } from "./api"
import AiPanel, {ConditionCheckResult} from "./AiPanel"
import TaskStatusBadge, { statusLabel } from "./TaskStatusBadge"
import { useEffect, useRef, useState } from "react"
import { EditorContent, useEditor } from "@tiptap/react"
import StarterKit from "@tiptap/starter-kit"
import { Markdown } from "@tiptap/markdown"
import { request, unwrap, ApiError } from "./api"
import { saveCriterionCheck, saveTask, type TaskInput, getTaskDetail, parseTaskDetail, taskPath, type AiCheck, type TaskDetailData, type TaskPageData } from "./taskApi"
import { ConditionRows, TaskActions } from "./TaskEditor"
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
 if(data.task.aiAssignment)return <AiDeliverablePreview task={data.task} projectId={projectId} projectName={projectName} onBack={onBack}/>
 return <Workspace initial={data} projectId={projectId} taskId={taskId} projectName={projectName} people={people} onBack={onBack} onChanged={onChanged}/>
}
function Workspace({ initial, projectId, taskId, projectName, people, onBack, onChanged }: { initial: TaskDetailData; projectId: string; taskId: string; projectName: string; people: Person[]; onBack: () => void; onChanged: () => void }) {
 const picker=useRef<HTMLInputElement>(null)
 const [dragging,setDragging]=useState(false)
 const [uploadNote,setUploadNote]=useState("")
 const path = taskPath(projectId, taskId)
 const [data, setData] = useState(initial)
 const [editing,setEditing]=useState<"people"|"dates"|"conditions"|null>(null)
 const [checkSaving,setCheckSaving]=useState(false)
 const checkLock=useRef(false)
 const [checkMessage,setCheckMessage]=useState("")
 const matchingCheck=(index:number)=>data.criteriaChecks?.find(item=>item.index===index&&item.criterion===data.task.conditions[index])
 const checkedConditions=data.task.conditions.flatMap((_,index)=>matchingCheck(index)?.checked?[index]:[])
 async function setManual(index:number,checked:boolean){
  if(checkLock.current||locked.current||!matchingCheck(index))return
  checkLock.current=true;setCheckSaving(true);setCheckMessage("")
  try{
   const next=await saveCriterionCheck(projectId,taskId,index,data.task.conditions[index],checked)
   if(alive.current){setData(next);setCheckMessage("체크를 저장했어요.");onChanged();window.dispatchEvent(new CustomEvent("team-plan-changed",{detail:{projectId}}))}
  }catch(e){
   if(alive.current){setCheckMessage(e instanceof ApiError&&e.body.code==="CRITERIA_CHANGED"?"완료 조건이 변경됐어요. 최신 조건을 확인하고 다시 체크해 주세요.":e instanceof ApiError&&e.status===403?"담당자만 완료 조건을 체크할 수 있어요.":e instanceof Error?e.message:"체크를 저장하지 못했어요. 다시 시도해 주세요.")
    if(e instanceof ApiError&&(e.status===403||e.status===404||e.status===409)){try{const next=await getTaskDetail(projectId,taskId);if(alive.current)setData(next)}catch{}}
   }
  }finally{checkLock.current=false;if(alive.current)setCheckSaving(false)}
 }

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
 useEffect(()=>{
  if(editing!=="dates" && editing!=="people")return
  function dismiss(event:PointerEvent){
   if(event.target instanceof Element && !event.target.closest(".task-property"))setEditing(null)
  }
  document.addEventListener("pointerdown",dismiss)
  return ()=>document.removeEventListener("pointerdown",dismiss)
 },[editing])
 function editForm(kind:NonNullable<typeof editing>) {
  return <form className={kind==="conditions"?"my-2 grid gap-2 text-sm":"property-popover"} onKeyDown={e=>{if(e.key==="Escape"){e.preventDefault();setEditing(null)}}} onSubmit={event=>{
   event.preventDefault()
   const form=new FormData(event.currentTarget)
   const patch:Partial<TaskInput>={}
   if(kind==="people"){
    patch.assignee_ids=form.getAll("person").map(Number)
    if(!patch.assignee_ids.length){setError("담당자를 한 명 이상 선택해 주세요.");return}
   } else if(kind==="dates"){
    const start=String(form.get("start")), due=String(form.get("due")??data.task.due)
    if(start>due){setError("시작일은 마감일보다 늦을 수 없어요.");return}
    if(start!==data.task.start)patch.start_date=start
    if(data.task.permissions?.can_edit_due_date && due!==data.task.due)patch.due_date=due
   } else {
    patch.completion_criteria=form.getAll("conditions").map(line=>String(line).trim()).filter(Boolean)
    if(patch.completion_criteria.length>20 || patch.completion_criteria.some(line=>line.length>200)){setError("완료 조건은 최대 20개, 각 200자까지 입력해 주세요.");return}
   }
   void act(async()=>{
    if(Object.keys(patch).length)await saveTask(projectId,patch,taskId)

    await refresh()
    setEditing(null)
   })
  }}><fieldset disabled={busy} className="grid gap-2">
   {kind==="people" && people.map(person=><label key={person.id}><input type="checkbox" name="person" value={person.id} defaultChecked={data.task.assignees?.some(p=>p.id===person.id)}/> {personName(person)}</label>)}
   {kind==="dates" && <><label>시작일 <input required type="date" name="start" defaultValue={data.task.start}/></label><label>마감일 <input required type="date" name="due" defaultValue={data.task.due} disabled={!data.task.permissions?.can_edit_due_date}/></label></>}
   {kind==="conditions" && <ConditionRows initial={data.task.conditions} projectId={projectId} taskId={taskId} title={data.task.title}/>}
   <div className="flex gap-3"><button className="font-bold text-brand">저장</button><button type="button" onClick={()=>setEditing(null)}>취소</button></div>
  </fieldset></form>
 }
 async function refresh() { const next = await getTaskDetail(projectId, taskId); setData(next); onChanged() }
 async function act(action: () => Promise<void>) {
  if (locked.current||checkLock.current) return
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
  <TaskActions task={data.task} projectId={projectId} onDeleted={() => { drafts.delete(path); onChanged(); onBack() }}/>
  <main className="task-document">
   <button className="text-sm font-bold text-muted" onClick={back}>{projectName} › 작업 {days === 0 ? "D-day" : days > 0 ? `D-${days}` : `D+${-days}`}</button>
   <div className="task-document-grid">
   <div className="task-document-main min-w-0 space-y-6">
   <header className="task-document-heading"><h1>{data.task.title}</h1>{data.task.unassigned&&<div className="task-unassigned-notice"><span className="unassigned-badge">담당 미정</span><span>아직 담당자가 정해지지 않았어요.</span>{data.task.permissions?.can_edit&&<button type="button" disabled={busy} className="font-bold underline" onClick={()=>setEditing("people")}>담당자 지정</button>}</div>}<dl className="document-properties">
     <div><dt>상태</dt><dd><TaskStatusBadge status={data.task.status} flags={data.flags}/></dd></div>
     <div className="task-property"><dt>담당자</dt><dd className="flex flex-wrap gap-3">{data.task.permissions?.can_edit ? <button disabled={busy} className="property-value" aria-expanded={editing==="people"} aria-label="담당자 수정" onClick={()=>setEditing(editing==="people" ? null : "people")}> {data.task.assignees?.length ? data.task.assignees.map(person => <span key={person.id} className="inline-flex items-center gap-2"><span className="person-initial">{person.name.slice(0,1)}</span>{personName(person)}</span>) : data.task.owner}</button> : <>{data.task.assignees?.length ? data.task.assignees.map(person => <span key={person.id} className="inline-flex items-center gap-2"><span className="person-initial">{person.name.slice(0,1)}</span>{personName(person)}</span>) : data.task.owner}</>}{data.task.aiAssignment&&<span className="inline-flex items-center gap-2 text-brand">✦ AI 팀원</span>}{editing==="people" && editForm("people")}</dd></div>
     <div className="task-property"><dt>기간</dt><dd>{data.task.permissions?.can_edit ? <button disabled={busy} className="property-value" aria-expanded={editing==="dates"} aria-label="기간 수정" onClick={()=>setEditing(editing==="dates" ? null : "dates")}> {data.task.start.replace(/-/g, ".")} → {data.task.due.replace(/-/g, ".")}</button> : <>{data.task.start.replace(/-/g, ".")} → {data.task.due.replace(/-/g, ".")}</>}{editing==="dates" && editForm("dates")}</dd></div>
     <div><dt>마감</dt><dd className={days <= 1 ? "deadline-near" : ""}>{days === 0 ? "오늘 마감 · D-day" : days === 1 ? "내일 마감 · D-1" : days > 0 ? `D-${days}` : `D+${-days}`}</dd></div>
   </dl></header>
   <TaskTimeline start={data.task.start} due={data.task.due}/>
   {data.task.aiAssignment&&<section className="mb-6 rounded-xl border border-line bg-brand-soft/40 p-4"><h2 className="text-sm font-bold text-brand">✦ AI 팀원 작성 요청</h2><p className="mt-2 text-sm">{data.task.aiAssignment.formats.join(" · ")}</p><ul className="mt-2 space-y-1 text-sm">{data.task.aiAssignment.sources?.map(source=><li key={source.kind+source.id}>{source.kind==="TASK"?"작업·일정":"보고서"} · {source.title}</li>)}</ul>{data.task.aiAssignment.instructions&&<p className="mt-2 whitespace-pre-wrap break-words text-sm">{data.task.aiAssignment.instructions}</p>}<p className="mt-2 text-xs text-muted">테스트 요청이에요. 실제 파일 생성은 서버 연결 후 사용할 수 있어요.</p></section>}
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
     <small className="text-muted">{[file.size_bytes == null ? null : file.size_bytes.toLocaleString()+" B",personName(file.created_by, "")].filter(Boolean).join(" · ")}</small>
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
   <RelatedRecords projectId={projectId} taskId={taskId}/>
   <TaskComments path={path} count={commentCount} onCountChange={count => { setCommentCount(count); onChanged() }} />
   </div>
   <aside aria-label="작업 완료 확인" className="task-document-aside min-w-0 space-y-4">
   <section className="document-panel compact-conditions"><div className="flex justify-between"><h2>완료 조건 {data.task.permissions?.can_edit && <button disabled={busy} className="ml-1 text-xs font-normal text-brand" onClick={()=>setEditing("conditions")}>수정</button>}</h2><span className="text-xs text-muted">{checkedConditions.filter(i => i < data.task.conditions.length).length} / {data.task.conditions.length}</span></div>{data.ai && <p className="mt-2 text-xs text-muted">오늘 AI 확인 {data.ai.used_today} / {data.ai.daily_limit}회</p>}{editing==="conditions" ? editForm("conditions") : <><div className="condition-progress"><i style={{width: `${data.task.conditions.length ? checkedConditions.filter(i => i < data.task.conditions.length).length / data.task.conditions.length * 100 : 0}%`}}/></div><ul className="condition-list">{data.task.conditions.map((condition, i) => <li key={i}><label><input type="checkbox" checked={checkedConditions.includes(i)} disabled={busy||checkSaving||!matchingCheck(i)} onChange={e => void setManual(i,e.target.checked)}/>{condition}</label>{matchingCheck(i)?.source==="MANUAL"?<div className="condition-manual-notice"><strong>{matchingCheck(i)?.checked?"직접 체크함":"직접 체크 해제함"}</strong><p>직접 변경한 체크가 AI 판정보다 우선해요.</p></div>:data.aiCheck?.status==="DONE"&&!data.aiCheck.criteria_changed&&data.aiCheck.items.filter(item=>item.index===i&&item.criterion===condition).map((item,index)=><ConditionCheckResult key={index} item={item} previousItems={data.aiCheck!.items.filter(previous=>previous.index<i&&previous.criterion===data.task.conditions[previous.index]&&matchingCheck(previous.index)?.source!=="MANUAL")}/>)}</li>)}</ul>{!data.task.conditions.length && <p className="mt-3 text-sm text-muted">등록된 완료 조건이 없어요.</p>}</>}
   <p role="status" className="text-xs text-muted mt-2">{checkSaving?"체크 저장 중…":checkMessage||(data.criteriaChecks===null?"담당자만 완료 조건을 체크할 수 있어요.":demoMode?"데모 체크는 새로고침하면 초기화돼요. AI 재확인 시에는 유지돼요.":"체크는 서버에 저장돼요. 직접 변경한 체크는 AI 재확인 후에도 유지돼요.")}</p>
   <AiPanel inlineResults data={data} busy={busy||checkSaving} onPreview={() => { void act(async () => { const check = unwrap(await request(`${path}/ai-check`, { method: "POST" })) as AiCheck; setData(old => ({ ...old, aiCheck: check })); await refresh() }) }}/></section>
   <TaskRecentActivity projectId={projectId} taskId={taskId} refreshKey={data.page.last_saved_at+":"+commentCount+":"+JSON.stringify(data.task)+":"+JSON.stringify(data.criteriaChecks)}/>
   </aside>
   </div>
   {data.task.status === "보완 필요" && <div className="flex flex-wrap gap-3">{data.canEditBody && <button disabled={busy} className={button} onClick={() => editor?.commands.focus("end")}>계속 쓰기</button>}{data.canSubmit && <button disabled={busy || conflict} className={button} onClick={() => { void act(async () => { const result = await request(`${path}/finish-as-is`, { method: "POST" }); setData(parseTaskDetail(result)); onChanged() }) }}>이대로 마치기</button>}</div>}
   <div className="flex flex-wrap items-center justify-between gap-4"><p className="text-xs text-muted">{data.page.last_saved_at ? `마지막 본문 저장 · ${personName(data.page.last_edited_by)} · ${new Date(data.page.last_saved_at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul" })}` : "아직 본문 저장 기록이 없어요."}</p>{data.canSubmit && ["시작 전", "작성 중", "미제출", "보완 필요"].includes(data.task.status) && <button disabled={busy || conflict} onClick={() => { void act(async () => { const result = await request(`${path}/submit`, { method: "POST" }); setData(parseTaskDetail(result)); onChanged() }) }} className="rounded-xl bg-brand px-6 py-3 font-bold text-white disabled:opacity-50">{busy ? "확인 중…" : "완료하기"}</button>}</div>
  </main>
 </>
}
