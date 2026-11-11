import { useEffect, useRef, useState, type FormEvent } from "react"
import type { Person } from "./people"
import type { Task } from "./TeamPlan"
import { dateKey } from "./schedule"
import { saveTask, deleteTask } from "./taskApi"
const field="mt-2 w-full rounded-xl border border-line bg-white p-3 text-sm outline-none focus:border-brand disabled:bg-surface disabled:text-muted"
const primary="rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white hover:bg-brand-hover disabled:opacity-50"
const secondary="rounded-xl border border-line px-5 py-3 text-sm font-bold text-muted hover:bg-surface disabled:opacity-50"
export default function TaskEditor({projectId,people,task,defaultDue="",onClose,onSaved}:{projectId:string;people:Person[];task?:Task;defaultDue?:string;onClose:()=>void;onSaved:()=>void}) {
 const dialog=useRef<HTMLDialogElement>(null)
 const busy=useRef(false)
 const [pending,setPending]=useState(false)
 const [error,setError]=useState("")
 const [selected,setSelected]=useState<string[]>(task?.assignees?.map(person=>person.id)||[])
 const [rows,setRows]=useState(()=>(task ? task.conditions : ["","",""]).map((value,id)=>({value,id})))
 const nextRow=useRef(rows.length)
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
  if(!selected.length){setError("담당자를 한 명 이상 선택해 주세요.");return}
  if(selected.some(id=>!people.some(person=>person.id===id))){setError("현재 프로젝트에 없는 담당자가 있어요. 담당자를 다시 선택해 주세요.");return}
  const payload={title,assignee_ids:selected.map(Number),start_date:String(data.get("start")||dateKey(new Date())),...(canEditDue?{due_date:String(data.get("due"))}:{}),deliverable_type:String(data.get("resultType")),completion_criteria:data.getAll("conditions").map(line=>String(line).trim()).filter(Boolean)}
  busy.current=true;setPending(true);setError("")
  try{
   if(payload.completion_criteria.length>20||payload.completion_criteria.some(line=>line.length>200))throw new Error("완료 조건은 최대 20줄, 한 줄당 200자까지 입력해 주세요.")
   const before=task?{title:task.title,assignee_ids:task.assignees?.map(p=>Number(p.id))||[],start_date:task.start,due_date:task.due,deliverable_type:values[task.resultType],completion_criteria:task.conditions}:null
   const changed=Object.fromEntries(Object.entries(payload).filter(([key,value])=>!before||JSON.stringify(value)!==JSON.stringify(before[key as keyof typeof before])))
   if(Object.keys(changed).length)await saveTask(projectId,changed,task?.id);onSaved()
  }
  catch(error){setError(error instanceof Error?error.message:"작업을 저장하지 못했어요.")}
  finally{busy.current=false;setPending(false)}
 }
 const values:Record<string,string>={글:"TEXT",파일:"FILE",링크:"LINK",사진:"PHOTO"}
 return <dialog ref={dialog} aria-labelledby="task-editor-title" onCancel={event=>{event.preventDefault();close()}} className="m-auto max-h-[90vh] w-[calc(100%_-_2rem)] max-w-xl overflow-y-auto rounded-card border border-line bg-white p-6 text-ink shadow-auth backdrop:bg-ink/30">
  <div className="flex items-center justify-between"><h2 id="task-editor-title" className="text-xl font-extrabold">{task?"작업 수정":"작업 추가"}</h2><button disabled={pending} onClick={close} aria-label="닫기" className="rounded-lg p-2 hover:bg-surface">✕</button></div>
  <form ref={formRef} onSubmit={submit} aria-busy={pending}><fieldset disabled={pending} className="mt-5 space-y-5">
   <label className="block text-sm font-bold">작업명<input autoFocus name="title" required maxLength={100} defaultValue={task?.title} placeholder="작업 이름을 입력하세요" className={field}/></label>
   <fieldset><legend className="text-sm font-bold">담당자 <span className="font-normal text-muted">(한 명 이상)</span></legend><div className="mt-2 flex flex-wrap gap-2">{people.map(person=><label key={person.id} className="choice-pill"><input type="checkbox" name="assignee" value={person.id} checked={selected.includes(person.id)} onChange={event=>setSelected(current=>event.target.checked?[...current,person.id]:current.filter(id=>id!==person.id))} className="sr-only"/><span aria-hidden="true" className="choice-avatar">{person.name.slice(0,1)}</span>{person.name}</label>)}{!people.length&&<p className="text-sm text-muted">선택 가능한 프로젝트 멤버가 없어요.</p>}</div></fieldset>
   <div className="grid gap-4 sm:grid-cols-2"><label className="block text-sm font-bold">시작일 <span className="font-normal text-muted">(선택)</span><input type="date" name="start" defaultValue={task?.start} className={field}/><span className="mt-1 block text-xs font-normal text-muted">비우면 오늘로 설정돼요.</span></label><label className="block text-sm font-bold">마감<input type="date" name="due" required disabled={!canEditDue} defaultValue={task?.due||defaultDue} className={field}/>{!canEditDue&&<span className="mt-1 block text-xs font-normal text-muted">마감일은 조장만 수정할 수 있어요.</span>}</label></div>
   <fieldset><legend className="text-sm font-bold">결과물 형태</legend>
    <div className="mt-2 grid grid-cols-4 gap-2">{Object.entries(values).map(([label,value])=><label key={value} className="choice-type"><input className="sr-only" type="radio" name="resultType" value={value} defaultChecked={value===values[task?.resultType||"글"]}/>{label}</label>)}</div>
   </fieldset>
   <fieldset><legend className="text-sm font-bold">완료 조건 <span className="font-normal text-muted">(선택)</span></legend>
    <p className="mt-1 text-xs text-muted">결과물에서 확인할 수 있는 조건을 한 줄에 하나씩 적어 주세요.</p>
    {rows.map((row,i)=><div key={row.id} className="mt-2 flex items-center gap-2"><span className="w-5 text-center text-sm text-muted">{i+1}</span><input name="conditions" aria-label={`완료 조건 ${i+1}`} maxLength={200} defaultValue={row.value} placeholder={["예: 비슷한 브랜드 5개","예: 브랜드마다 가격대와 주 고객층","예: 출처 링크"][i]||"완료 조건 입력"} className="min-w-0 flex-1 rounded-lg border border-line p-2 text-sm"/><button type="button" aria-label={`완료 조건 ${i+1} 삭제`} className="rounded-lg border border-line px-3 py-2" onClick={()=>setRows(old=>old.filter(r=>r.id!==row.id))}>−</button></div>)}
    <button type="button" disabled={rows.length>=20} className="mt-3 rounded-lg border border-dashed border-line px-3 py-2 text-sm font-bold text-brand disabled:opacity-50" onClick={()=>{const id=nextRow.current++;setRows(old=>[...old,{id,value:""}])}}>＋ 조건 추가</button>
   </fieldset>
   {error&&<p role="alert" className="rounded-xl bg-danger-soft p-3 text-sm text-danger">{error}</p>}
   <div className="flex justify-end gap-2"><button type="button" onClick={close} className={secondary}>취소</button><button className={primary} disabled={!people.length}>{pending?"저장 중…":task?"저장하기":"추가하기"}</button></div>
  </fieldset></form>
 </dialog>
}
function DeleteDialog({task,projectId,onClose,onDeleted}:{task:Task;projectId:string;onClose:()=>void;onDeleted:()=>void}){
 const ref=useRef<HTMLDialogElement>(null);const busy=useRef(false);const [pending,setPending]=useState(false);const [error,setError]=useState("")
 useEffect(()=>{ref.current?.showModal()},[])
 async function remove(){if(busy.current||!task.permissions?.can_delete)return;busy.current=true;setPending(true);setError("");try{await deleteTask(projectId,task.id);onDeleted()}catch(e){setError(e instanceof Error?e.message:"삭제하지 못했어요.")}finally{busy.current=false;setPending(false)}}
 return <dialog ref={ref} aria-labelledby="delete-title" onCancel={e=>{e.preventDefault();if(!pending)onClose()}} className="m-auto w-[calc(100%_-_2rem)] max-w-md rounded-card bg-white p-6 text-ink shadow-auth backdrop:bg-ink/30"><h2 id="delete-title" className="text-xl font-extrabold">정말 삭제할까요?</h2><p className="mt-3 break-words text-sm text-muted">‘{task.title}’ 작업을 삭제합니다.</p>{error&&<p role="alert" className="mt-3 text-sm text-danger">{error}</p>}<div className="mt-6 flex justify-end gap-2"><button disabled={pending} onClick={onClose} className={secondary}>취소</button><button disabled={pending} onClick={remove} className="rounded-xl bg-danger px-5 py-3 text-sm font-bold text-white disabled:opacity-50">{pending?"삭제 중…":"삭제하기"}</button></div></dialog>
}
export function TaskActions({task,projectId,people,onSaved,onDeleted}:{task:Task;projectId:string;people:Person[];onSaved:()=>void;onDeleted:()=>void}){
 const [menu,setMenu]=useState(false);const [edit,setEdit]=useState(false);const [remove,setRemove]=useState(false)
 if(!task.permissions?.can_edit&&!task.permissions?.can_delete)return null
 return <div className="task-actions relative mx-auto flex justify-end"><div onKeyDown={e=>{if(e.key==="Escape")setMenu(false)}}><button aria-label="작업 메뉴" aria-expanded={menu} onClick={()=>setMenu(!menu)} className="rounded-xl border border-line bg-white px-4 py-2 text-xl">⋯</button>{menu&&<div className="absolute right-5 z-20 mt-2 min-w-32 rounded-xl border border-line bg-white p-2 shadow-card md:right-8">{task.permissions.can_edit&&<button onClick={()=>{setMenu(false);setEdit(true)}} className="block w-full rounded-lg px-4 py-2 text-left text-sm hover:bg-surface">수정</button>}{task.permissions.can_delete&&<button onClick={()=>{setMenu(false);setRemove(true)}} className="block w-full rounded-lg px-4 py-2 text-left text-sm text-danger hover:bg-danger-soft">삭제</button>}</div>}</div>{edit&&<TaskEditor task={task} projectId={projectId} people={people} onClose={()=>setEdit(false)} onSaved={()=>{setEdit(false);onSaved()}}/>}{remove&&<DeleteDialog task={task} projectId={projectId} onClose={()=>setRemove(false)} onDeleted={()=>{setRemove(false);onDeleted()}}/>}</div>
}
