import AiTeamUsage from "./AiTeamUsage"
import { personName } from "./people"
import { demoMode } from "./demoApi"
import { request, unwrap } from "./api"
import { useEffect, useRef, useState, type FormEvent } from "react"
import type { Person } from "./people"
import type { Task } from "./TeamPlan"
import { dateKey } from "./schedule"
import { saveTask, deleteTask } from "./taskApi"
const field="mt-2 w-full rounded-xl border border-line bg-white p-3 text-sm outline-none focus:border-brand disabled:bg-surface disabled:text-muted"
const primary="rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white hover:bg-brand-hover disabled:opacity-50"
const secondary="rounded-xl border border-line px-5 py-3 text-sm font-bold text-muted hover:bg-surface disabled:opacity-50"
export default function TaskEditor({projectId,people,task,defaultDue="",defaultStart="",onClose,onSaved}:{projectId:string;people:Person[];task?:Task;defaultDue?:string;defaultStart?:string;onClose:()=>void;onSaved:()=>void}) {
 const dialog=useRef<HTMLDialogElement>(null)
 const busy=useRef(false)
 const [pending,setPending]=useState(false)
 const [error,setError]=useState("")
 const [selected,setSelected]=useState<string[]>(task?.assignees?.map(person=>person.id)||[])
 const [aiSelected,setAiSelected]=useState(!!task?.aiAssignment)
 const [aiFormats,setAiFormats]=useState<string[]>(task?.aiAssignment?.formats||[])

 const canEditDue=!task || task.permissions?.can_edit_due_date===true
 const formRef=useRef<HTMLFormElement>(null)
 const initialFields=useRef("")
 function fieldSnapshot(){
  return formRef.current ? JSON.stringify(Array.from(new FormData(formRef.current).entries()).filter(([name,value])=>name!=="conditions" || String(value).trim())) : ""
 }
 useEffect(()=>{initialFields.current=fieldSnapshot();dialog.current?.showModal()},[])
 const close=()=>{
  if(busy.current)return
  if(fieldSnapshot()===initialFields.current || window.confirm("작성 중인 내용이 사라져요. 닫을까요?"))onClose()
 }
 async function submit(event:FormEvent<HTMLFormElement>){
  event.preventDefault();if(busy.current)return
  if(task && !task.permissions?.can_edit){setError("이 작업을 수정할 권한이 없어요.");return}
  const data=new FormData(event.currentTarget)
  const title=String(data.get("title")||"").trim()
  if(!title){setError("작업명을 입력해 주세요.");return}
  if(!selected.length&&!aiSelected){setError("담당자를 한 명 이상 선택해 주세요.");return}
  if(selected.some(id=>!people.some(person=>person.id===id))){setError("현재 프로젝트에 없는 담당자가 있어요. 담당자를 다시 선택해 주세요.");return}
  if(aiSelected&&!aiFormats.length){setError("PPT 또는 보고서를 하나 이상 선택해 주세요.");return}
  const sources=data.getAll("ai_source").map(value=>JSON.parse(String(value)) as {kind:string;id:string;title:string})
  if(aiSelected&&!sources.length){setError("결과물을 만들 때 사용할 자료를 하나 이상 선택해 주세요.");return}
  const payload={...(aiSelected?{ai_assignment:{formats:aiFormats,instructions:"",sources:demoMode?sources:sources.map(s=>({kind:s.kind,id:Number(s.id)}))}}:{}),title,assignee_ids:selected.map(Number),start_date:String(data.get("start")||dateKey(new Date())),...(canEditDue?{due_date:aiSelected?(task?.due||dateKey(new Date())):String(data.get("due"))}:{}),completion_criteria:(aiSelected?[]:data.getAll("conditions")).map(line=>String(line).trim()).filter(Boolean)}
  busy.current=true;setPending(true);setError("")
  try{
   if(payload.completion_criteria.length>20||payload.completion_criteria.some(line=>line.length>200))throw new Error("완료 조건은 최대 20줄, 한 줄당 200자까지 입력해 주세요.")
   const before=task?{title:task.title,assignee_ids:task.assignees?.map(p=>Number(p.id))||[],start_date:task.start,due_date:task.due,completion_criteria:task.conditions}:null
   const changed=Object.fromEntries(Object.entries(payload).filter(([key,value])=>!before||JSON.stringify(value)!==JSON.stringify(before[key as keyof typeof before])))
   if(Object.keys(changed).length)await saveTask(projectId,changed,task?.id);onSaved()
  }
  catch(error){setError(error instanceof Error?error.message:"작업을 저장하지 못했어요.")}
  finally{busy.current=false;setPending(false)}
 }
 return <dialog ref={dialog} aria-labelledby="task-editor-title" onCancel={event=>{event.preventDefault();close()}} className="m-auto max-h-[90vh] w-[calc(100%_-_2rem)] max-w-xl overflow-y-auto rounded-card border border-line bg-white p-6 text-ink shadow-auth backdrop:bg-ink/30">
  <div className="flex items-center justify-between"><h2 id="task-editor-title" className="text-xl font-extrabold">{task?"작업 수정":"작업 추가"}</h2><button disabled={pending} onClick={close} aria-label="닫기" className="rounded-lg p-2 hover:bg-surface">✕</button></div>
  <form ref={formRef} onSubmit={submit} aria-busy={pending}><fieldset disabled={pending} className="mt-5 space-y-5">
   <label className="block text-sm font-bold">작업명<input autoFocus name="title" required maxLength={100} defaultValue={task?.title} placeholder="작업 이름을 입력하세요" className={field}/></label>
   <fieldset><legend className="text-sm font-bold">담당자 <span className="font-normal text-muted">(한 명 이상)</span></legend><div className="mt-2 flex flex-wrap gap-2">{people.map(person=><label key={person.id} className="choice-pill"><input type="checkbox" name="assignee" value={person.id} checked={selected.includes(person.id)} onChange={event=>{setAiSelected(false);setSelected(current=>event.target.checked?[...current,person.id]:current.filter(id=>id!==person.id))}} className="sr-only"/><span aria-hidden="true" className="choice-avatar">{person.name.slice(0,1)}</span>{person.name}</label>)}<label className="choice-pill"><input type="checkbox" name="ai_assignee" checked={aiSelected} onChange={e=>{setAiSelected(e.target.checked);if(e.target.checked)setSelected([])}} className="sr-only"/><span aria-hidden="true" className="choice-avatar">✦</span>AI 팀원</label>{!people.length&&<p className="text-sm text-muted">선택 가능한 프로젝트 멤버가 없어요.</p>}</div></fieldset>
   {aiSelected&&<section className="ai-delegation"><p className="mb-4 text-xs text-violet-700">AI 팀원은 혼자 맡아요 · 사람과 같이 고를 수 없어요</p><fieldset><legend className="text-sm font-bold">만들 결과물</legend><p className="mt-1 text-xs text-muted">하나 또는 둘 다 선택할 수 있어요.</p><div className="ai-output-options">{["보고서","PPT"].map(format=><label key={format} className="ai-output-option"><input className="sr-only" type="checkbox" name="ai_format" value={format} checked={aiFormats.includes(format)} onChange={e=>setAiFormats(old=>e.target.checked?[...old,format]:old.filter(v=>v!==format))}/><strong>{format==="PPT"?"발표 초안 (pptx)":"보고서 취합본"}</strong><span>{format==="PPT"?"기본 슬라이드 구성과 발표 대본을 준비해요":"선택한 작업을 한 문서로 모아 정리해요"}</span></label>)}</div></fieldset><AiSourcePicker projectId={projectId} taskId={task?.id} initial={task?.aiAssignment?.sources||[]}/><p className="mt-2 text-xs text-muted">{demoMode?"테스트에서는 선택한 형식과 자료만 저장돼요. 실제 파일은 생성되지 않아요.":"작업을 추가한 뒤 결과물 화면에서 보고서·PPT를 생성할 수 있어요."}</p></section>}
   <fieldset hidden={aiSelected} disabled={aiSelected} className="space-y-5"><div className="grid gap-4 sm:grid-cols-2"><label className="block text-sm font-bold">시작일 <span className="font-normal text-muted">(선택)</span><input type="date" name="start" defaultValue={task?.start||defaultStart} className={field}/><span className="mt-1 block text-xs font-normal text-muted">비우면 오늘로 설정돼요.</span></label><label className="block text-sm font-bold">마감<input type="date" name="due" required disabled={!canEditDue} defaultValue={task?.due||defaultDue} className={field}/>{!canEditDue&&<span className="mt-1 block text-xs font-normal text-muted">마감일은 조장만 수정할 수 있어요.</span>}</label></div>
   <fieldset><legend className="text-sm font-bold">완료 조건 <span className="font-normal text-muted">(선택)</span></legend>
    <p className="mt-1 text-xs text-muted">결과물에서 확인할 수 있는 조건을 한 줄에 하나씩 적어 주세요.</p>
    <ConditionRows initial={task?.conditions??["","",""]} projectId={projectId} taskId={task?.id}/>
   </fieldset>
   </fieldset>
   {error&&<p role="alert" className="rounded-xl bg-danger-soft p-3 text-sm text-danger">{error}</p>}
   <div className="flex justify-end gap-2"><button type="button" onClick={close} className={secondary}>취소</button><button className={primary} disabled={!people.length&&!aiSelected}>{pending?"저장 중…":task?"저장하기":aiSelected?"AI 팀원에게 맡기기":"추가하기"}</button></div>
  </fieldset></form>
 </dialog>
}
function DeleteDialog({task,projectId,onClose,onDeleted}:{task:Task;projectId:string;onClose:()=>void;onDeleted:()=>void}){
 const ref=useRef<HTMLDialogElement>(null);const busy=useRef(false);const [pending,setPending]=useState(false);const [error,setError]=useState("")
 useEffect(()=>{ref.current?.showModal()},[])
 async function remove(){if(busy.current||!task.permissions?.can_delete)return;busy.current=true;setPending(true);setError("");try{await deleteTask(projectId,task.id);onDeleted()}catch(e){setError(e instanceof Error?e.message:"삭제하지 못했어요.")}finally{busy.current=false;setPending(false)}}
 return <dialog ref={ref} aria-labelledby="delete-title" onCancel={e=>{e.preventDefault();if(!pending)onClose()}} className="m-auto w-[calc(100%_-_2rem)] max-w-md rounded-card bg-white p-6 text-ink shadow-auth backdrop:bg-ink/30"><h2 id="delete-title" className="text-xl font-extrabold">정말 삭제할까요?</h2><p className="mt-3 break-words text-sm text-muted">‘{task.title}’ 작업을 삭제합니다.</p>{error&&<p role="alert" className="mt-3 text-sm text-danger">{error}</p>}<div className="mt-6 flex justify-end gap-2"><button disabled={pending} onClick={onClose} className={secondary}>취소</button><button disabled={pending} onClick={remove} className="rounded-xl bg-danger px-5 py-3 text-sm font-bold text-white disabled:opacity-50">{pending?"삭제 중…":"삭제하기"}</button></div></dialog>
}
export function TaskActions({task,projectId,onDeleted}:{task:Task;projectId:string;onDeleted:()=>void}){
 const [menu,setMenu]=useState(false);const [remove,setRemove]=useState(false)
 if(!task.permissions?.can_delete)return null
 return <div className="task-actions relative mx-auto flex justify-end"><div onKeyDown={e=>{if(e.key==="Escape")setMenu(false)}}><button aria-label="작업 메뉴" aria-expanded={menu} onClick={()=>setMenu(!menu)} className="rounded-xl border border-line bg-white px-4 py-2 text-xl">⋯</button>{menu&&<div className="absolute right-5 z-20 mt-2 min-w-32 rounded-xl border border-line bg-white p-2 shadow-card md:right-8">{task.permissions.can_delete&&<button onClick={()=>{setMenu(false);setRemove(true)}} className="block w-full rounded-lg px-4 py-2 text-left text-sm text-danger hover:bg-danger-soft">삭제</button>}</div>}</div>{remove&&<DeleteDialog task={task} projectId={projectId} onClose={()=>setRemove(false)} onDeleted={()=>{setRemove(false);onDeleted()}}/>}</div>
}


type CriteriaResult = {ok_count?:number;suggestions:string[];reviews:{index:number;text:string;checked?:boolean;checkable:boolean;reason:string;rewrite:string[]}[];note:string;remaining_today:number}
export function ConditionRows({initial,projectId,taskId,title,onRowsChange}:{initial:string[];projectId?:string;taskId?:string|number;title?:string;onRowsChange?:(rows:string[])=>void}) {
 const [rows,setRows]=useState(()=>initial.map((value,id)=>({value,id})))
 const rowsChanged=useRef(onRowsChange)
 rowsChanged.current=onRowsChange
 const firstRows=useRef(true)
 useEffect(()=>{if(firstRows.current){firstRows.current=false;return}rowsChanged.current?.(rows.map(row=>row.value))},[rows])
 const nextRow=useRef(rows.length)
 const container=useRef<HTMLDivElement>(null)
 const [result,setResult]=useState<CriteriaResult|null>(null)
 const [snapshot,setSnapshot]=useState<{id:number;value:string}[]>([])
 const [resolved,setResolved]=useState<number[]>([])
 const [pending,setPending]=useState(false)
 const lock=useRef(false)
 const [error,setError]=useState("")
 function invalidate(){setResult(null);setResolved([])}
 async function assist(){
  if(lock.current)return
  const name=title??String(new FormData(container.current!.closest("form")!).get("title")??"").trim()
  if(!name){setError("작업명을 먼저 입력해 주세요.");return}
  const sent=rows.filter(row=>row.value.trim()).map(row=>({...row,value:row.value.trim()}))
  setSnapshot(sent);setPending(true);lock.current=true;setError("");invalidate()
  try {
   const response=unwrap(await request("/projects/"+encodeURIComponent(projectId!)+"/criteria/assist",{method:"POST",body:JSON.stringify({title:name,criteria:sent.map(r=>r.value),...(taskId!==undefined?{task_id:Number(taskId)}:{})})})) as CriteriaResult
   const currentTitle=title??String(new FormData(container.current!.closest("form")!).get("title")??"").trim()
   if(currentTitle!==name){setError("작업명이 바뀌었어요. 새 작업명으로 다시 받아 주세요.");return}
   setResult(response)
  }
  catch(e){setError(e instanceof Error?e.message:"조건을 받지 못했어요.")}
  finally{setPending(false);lock.current=false}
 }
 function accept(index:number,rewrite:string[]){
  const original=snapshot[index]
  if(!original)return
  const position=rows.findIndex(row=>row.id===original.id&&row.value.trim()===original.value)
  if(position<0){setError("조건이 바뀌었어요. 다시 점검해 주세요.");return}
  if(rows.length-1+rewrite.length>20){setError("완료 조건은 최대 20개예요.");return}
  setRows(old=>[...old.slice(0,position),...rewrite.map(value=>({id:nextRow.current++,value})),...old.slice(position+1)])
  setResolved(old=>[...old,index])
 }
 return <div ref={container} className="criteria-editor">
  <div className="criteria-editor-heading"><p>직접 쓰거나 AI 팀원에게 받아 보세요.</p>{projectId&&<button type="button" disabled={pending} onClick={()=>void assist()} className="criteria-ai-button"><span>AI</span>{pending?"확인하는 중…":"AI 팀원에게 받기"}</button>}</div>

  <fieldset aria-busy={pending}>
   {rows.map((row,i)=>{const review=result?.reviews.find(r=>snapshot[r.index]?.id===row.id&&!resolved.includes(r.index));return <div key={row.id} className="criteria-item"><div className="criteria-input-row"><span>{i+1}</span><input name="conditions" aria-label={`완료 조건 ${i+1}`} maxLength={200} readOnly={pending} value={row.value} onChange={e=>{setRows(old=>old.map(r=>r.id===row.id?{...r,value:e.target.value}:r));invalidate()}} placeholder={i===0?"예: 비슷한 브랜드 5개":i===1?"예: 브랜드마다 가격대와 주 고객층":"예: 출처 링크"}/><button type="button" disabled={pending} aria-label={`완료 조건 ${i+1} 삭제`} onClick={()=>{setRows(old=>old.filter(r=>r.id!==row.id));invalidate()}}>−</button></div>
   {review&&!(review.checked!==false&&review.checkable)&&<div className="criteria-inline-review"><p><strong>AI 팀원</strong> · {review.checked===false?"점검하지 못했어요. 다시 받아 보세요.":review.checkable?"확인할 수 있는 조건이에요.":review.reason}</p>{review.checked!==false&&!review.checkable&&review.rewrite.length>0&&<><ul>{review.rewrite.map((text,j)=><li key={j}>“{text}”</li>)}</ul><button type="button" className="criteria-accept" onClick={()=>accept(review.index,review.rewrite)}>바꾸기</button></>}<button type="button" onClick={()=>setResolved(old=>[...old,review.index])}>그대로 두기{!review.checkable?" (사람이 확인)":""}</button></div>}</div>})}
   <button type="button" disabled={pending||rows.length>=20} className="criteria-add" onClick={()=>{setRows(old=>[...old,{id:nextRow.current++,value:""}]);invalidate()}}>＋ 조건 추가</button>
  </fieldset>
  {error&&<p role="alert" className="mt-2 text-xs text-danger">{error}</p>}
  {result&&<div className="criteria-result-footer">{result.reviews.length===0&&(result.ok_count??0)>0&&<p role="status" className="text-success">조건 {result.ok_count}개 모두 확인할 수 있어요.</p>}{result.suggestions.length>0&&<div className="criteria-inline-review"><ul>{result.suggestions.map((text,i)=><li key={i}>{text}</li>)}</ul><button type="button" className="criteria-accept" onClick={()=>{setRows(result.suggestions.map(value=>({id:nextRow.current++,value})));invalidate()}}>추천 조건 넣기</button></div>}{result.note&&<p>{result.note}</p>}{projectId&&<AiTeamUsage projectId={projectId}/>}</div>}
 </div>
}


type AiSource = {kind:string;id:string;title:string;confirmed?:boolean;owner?:string}
function AiSourcePicker({projectId,taskId,initial}:{projectId:string;taskId?:string|number;initial:AiSource[]}){
 const [items,setItems]=useState<AiSource[]>([])
 const initialized=useRef(false)
 const [selected,setSelected]=useState(initial.map(s=>s.kind+":"+s.id))
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState("")
 const [retry,setRetry]=useState(0)
 const [tab,setTab]=useState("TASK")
 useEffect(()=>{
  const controller=new AbortController();setLoading(true);setError("")
  const base="/projects/"+encodeURIComponent(projectId)
  Promise.all([request(base+"/tasks",{signal:controller.signal}),request(base+"/files",{signal:controller.signal})]).then(([tasks,files])=>{
   if(controller.signal.aborted)return
   const work=unwrap(tasks) as {id:string|number;title:string;ai_assignment?:unknown;status:string;confirmed?:boolean;assignees?:{name:string}[]}[]
   const documents=unwrap(files) as {id:string|number;name:string}[]
   setItems([...work.filter(t=>String(t.id)!==String(taskId)&&!t.ai_assignment).map(t=>({kind:"TASK",id:String(t.id),title:t.title,confirmed:t.confirmed??t.status==="COMPLETED",owner:t.assignees?.map(p=>personName(p)).join(" · ")})),...documents.filter(f=>/\.(pdf|docx?|pptx|hwp|hwpx|txt|md)$/i.test(f.name)).map(f=>({kind:"FILE",id:String(f.id),title:f.name}))])
   if(!initialized.current){initialized.current=true;if(taskId===undefined&&!initial.length)setSelected(work.filter(t=>!t.ai_assignment&&(t.confirmed??t.status==="COMPLETED")).slice(0,30).map(t=>"TASK:"+t.id))}
  }).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:"자료를 불러오지 못했어요.")}).finally(()=>{if(!controller.signal.aborted)setLoading(false)})
  return()=>controller.abort()
 },[projectId,taskId,retry])
 const visible=items.filter(item=>item.kind===tab)
 return <fieldset className="mt-5 min-w-0"><legend className="text-sm font-bold">합칠 작업·자료</legend><p className="mt-1 text-xs text-muted">현재 작업·일정과 등록된 보고서에서 사용할 자료를 골라 주세요. 여러 개를 함께 선택할 수 있어요.</p>
 <div className="mt-3 flex gap-2">{[["TASK","현재 작업·일정"],["FILE","등록된 보고서"]].map(([key,label])=><button key={key} type="button" aria-pressed={tab===key} onClick={()=>setTab(key)} className={"rounded-lg border px-3 py-2 text-sm "+(tab===key?"border-brand bg-white font-bold text-brand":"border-line text-muted")}>{label}</button>)}</div>
 <div className="mt-3 max-h-48 space-y-1 overflow-y-auto rounded-lg border border-line bg-white p-2">
 {loading?<p role="status" className="p-2 text-sm text-muted">자료를 불러오는 중…</p>:error?<div role="alert" className="p-2 text-sm">{error}<button type="button" onClick={()=>setRetry(v=>v+1)} className="ml-2 text-brand">다시 시도</button></div>:!visible.length?<p className="p-2 text-sm text-muted">{tab==="FILE"?"등록된 보고서가 없어요. 작업의 첨부 파일에 보고서를 올리면 여기에 표시돼요.":"선택할 작업·일정이 없어요."}</p>:visible.map(item=>{const key=item.kind+":"+item.id;return <label key={key} className="flex items-start gap-2 rounded-md p-2 text-sm hover:bg-surface"><input type="checkbox" checked={selected.includes(key)} onChange={e=>setSelected(old=>e.target.checked?[...old,key]:old.filter(v=>v!==key))} className="mt-1 shrink-0"/><span className="min-w-0 flex-1 break-words">{item.title}{item.owner&&<small className="mt-1 block text-muted">{item.owner}</small>}</span><span className={"source-state "+(item.confirmed?"is-confirmed":"")}>{item.kind==="FILE"?"첨부 자료":item.confirmed?"확인됨":"진행 중"}</span></label>})}
 </div>
 {!loading&&!error&&items.filter(item=>selected.includes(item.kind+":"+item.id)).map(item=><input key={item.kind+item.id} type="hidden" name="ai_source" value={JSON.stringify(item)}/>)}
 <p className="mt-2 text-xs text-muted">확인됨 {items.filter(item=>selected.includes(item.kind+":"+item.id)&&item.confirmed).length} / 선택 {items.filter(item=>selected.includes(item.kind+":"+item.id)).length}개</p><p className="mt-2 text-xs text-muted">완료된 작업을 먼저 선택했어요. 진행 중인 작업도 직접 선택할 수 있어요.</p></fieldset>
}
