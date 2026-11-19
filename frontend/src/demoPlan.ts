import { ApiError } from "./api"
type Stored={id:number;version:number;status:string;kind:string;data:any}
const drafts=new Map<string,Stored>();const phases=new Map<string,any[]>();let nextId=1
export function demoPlan(path:string,init:RequestInit){
 const url=new URL(path,location.origin),parts=url.pathname.split("/"),project=parts[2],body=init.body?JSON.parse(String(init.body)):{};const method=init.method||"GET"
 if(parts[3]==="plan"&&parts[4]==="drafts"){
 const key=project+":"+(body.kind||url.searchParams.get("kind")||"INITIAL"),stored=drafts.get(key)
 if(method==="GET"){if(!stored||stored.status!=="OPEN")throw new ApiError(404,{code:"PLAN_DRAFT_NOT_FOUND",message:"열린 초안이 없어요."});return structuredClone(stored)}
 if(method==="POST"){const value={id:nextId++,version:1,status:"OPEN",kind:body.kind,data:body.data};drafts.set(key,value);return structuredClone(value)}
 const current=[...drafts.values()].find(d=>String(d.id)===parts[5]);if(!current)throw new ApiError(404,{message:"초안이 없어요."})
 if(current.status!=="OPEN")throw new ApiError(409,{code:"PLAN_ALREADY_APPLIED",message:"이미 반영되었거나 닫힌 초안이에요."})
 if(method==="DELETE"){current.status="DISCARDED";return null}
 if(current.version!==body.base_version)throw new ApiError(409,{code:"VERSION_CONFLICT",message:"다른 팀원이 초안을 수정했어요."})
 current.data=body.data;current.version++;return structuredClone(current)
 }
 const list=phases.get(project)||[]
 if(parts[3]==="phases"){
 if(parts[4]==="split"){
 const phase=body.phase_id?list.find(p=>p.id===body.phase_id):body;if(!phase)throw new ApiError(404,{message:"단계가 없어요."})
 return {phase,tasks:["자료 조사","내용 정리"].map(title=>({title:phase.title+" · "+title,description:"테스트용 작업 제안",start_date:phase.start_date,due_date:phase.end_date,criteria:["근거와 결과 정리"]})),note:"테스트용 작업 쪼개기 제안이에요.",remaining_today:49}
 }
 if(method==="GET")return structuredClone(list)
 if(parts[4]==="order"){phases.set(project,body.ids.map((id:number,i:number)=>({...list.find(p=>p.id===id),position:i})));return null}
 if(method==="POST"){const phase={...body,id:nextId++,position:list.length,task_count:0,done_count:0,current:false};phases.set(project,[...list,phase]);return phase}
 if(method==="DELETE"){phases.set(project,list.filter(p=>String(p.id)!==parts[4]));return null}
 const phase=list.find(p=>String(p.id)===parts[4]);if(!phase)throw new ApiError(404,{message:"단계가 없어요."});Object.assign(phase,body);return structuredClone(phase)
 }
}
export function checkDemoPlan(project:string,body:any){const draft=drafts.get(project+":INITIAL");if(body.draft_id){if(!draft||draft.id!==body.draft_id||draft.status!=="OPEN")throw new ApiError(409,{code:"PLAN_ALREADY_APPLIED",message:"이미 반영된 초안이에요."});if(draft.version!==body.draft_version)throw new ApiError(409,{code:"VERSION_CONFLICT",message:"초안이 바뀌었어요."})}}
export function applyDemoPlan(project:string,body:any){const list=phases.get(project)||[];phases.set(project,[...list,...body.phases.map((p:any,i:number)=>({id:nextId++,title:p.name,description:p.description||"",start_date:p.start_date,end_date:p.end_date,position:list.length+i,task_count:p.tasks.length,done_count:0,current:false}))]);const draft=drafts.get(project+":INITIAL");if(draft&&body.draft_id)draft.status="APPLIED"}

export function demoRevisionPlan(path:string,init:RequestInit,tasks:any[],people:any[]){
 const project=path.split("/")[2],body=JSON.parse(String(init.body||"{}")),key=project+":REVISION"
 if(!path.endsWith("/apply")){
 const task=tasks.find(t=>!["COMPLETED","SUBMITTED","SUBMITTED_PARTIAL"].includes(t.status)&&Number.isFinite(Number(t.id)))
 const date=task?.due_at?.slice(0,10)||new Date().toLocaleDateString("sv-SE")
 const changes:any[]=[{key:"demo-add",op:"add",target:"task",id:null,before:null,after:{title:"추가 점검",description:body.request,start_date:date,due_date:date,criteria:["점검 결과 정리"]},reason:"대화 후 추가할 작업 예시예요."}]
 if(task)changes.unshift({key:"demo-update",op:"update",target:"task",id:Number(task.id),before:{title:task.title,start_date:task.start_date,due_date:date,criteria:task.completion_criteria,owner_ids:task.assignees.map((p:any)=>Number(p.id))},after:{criteria:[...task.completion_criteria,"대화에서 정한 내용 반영"]},reason:"기존 작업 조건을 보완하는 예시예요."})
 const data={note:"데모 수정 제안이에요. 실제 AI 분석은 하지 않아요.",changes,remaining_today:49,request:body.request}
 const draft={id:nextId++,version:1,status:"OPEN",kind:"REVISION",data};drafts.set(key,draft)
 return {...structuredClone(data),draft_id:draft.id,draft_version:draft.version}
 }
 const draft=drafts.get(key)
 if(!draft||draft.id!==body.draft_id||draft.status!=="OPEN")throw new ApiError(409,{code:"PLAN_ALREADY_APPLIED",message:"이미 반영되었거나 닫힌 초안이에요."})
 if(draft.version!==body.draft_version)throw new ApiError(409,{code:"VERSION_CONFLICT",message:"초안이 바뀌었어요."})
 const nextTasks=structuredClone(tasks),nextPhases=structuredClone(phases.get(project)||[])
 const result:any={created_task_ids:[],updated_task_ids:[],deleted_task_ids:[],created_phase_ids:[],updated_phase_ids:[],deleted_phase_ids:[]}
 const sorted=[...body.changes].sort((a,b)=>(a.target==="phase"?(a.op==="add"?0:1):2)-(b.target==="phase"?(b.op==="add"?0:1):2))
 for(const c of sorted){
 const list=c.target==="phase"?nextPhases:nextTasks,index=list.findIndex((t:any)=>String(t.id)===String(c.id))
 if(c.op!=="add"&&index<0)throw new ApiError(422,{message:"변경할 항목이 없어요."})
 if(c.op==="delete"){list.splice(index,1);result[`deleted_${c.target}_ids`].push(c.id);continue}
 const old=index>=0?list[index]:null
 if(!(c.title??old?.title)?.trim()||!(c.due_date??old?.due_at??old?.end_date))throw new ApiError(422,{message:"이름과 마감일을 확인해 주세요."})
 const id=old?.id??10000+nextId++
 if(c.target==="phase"){
 const phase={...old,id,title:c.title??old?.title,description:c.description??old?.description??"",start_date:c.start_date??old?.start_date,end_date:c.due_date??old?.end_date,position:old?.position??list.length,task_count:old?.task_count??0,done_count:old?.done_count??0,current:false};if(old)list[index]=phase;else list.push(phase)
 }else{
 const phaseId=c.phase_title?nextPhases.find((p:any)=>p.title===c.phase_title)?.id:c.phase_id??old?.phase_id
 if(c.phase_title&&!phaseId)throw new ApiError(422,{message:"새 단계 이름을 확인해 주세요."})
 const task={...old,id:String(id),title:c.title??old?.title,start_date:c.start_date??old?.start_date??c.due_date,due_at:c.due_date??old?.due_at,description:c.description??old?.description??"",completion_criteria:c.criteria??old?.completion_criteria??[],assignees:c.owner_ids?.length?people.filter(p=>c.owner_ids.includes(Number(p.id))):old?.assignees??[people[0]],phase_id:phaseId,created_by:old?.created_by??people[0].email,status:old?.status??"NOT_STARTED"};if(old)list[index]=task;else list.push(task)
 }
 result[`${c.op==="add"?"created":"updated"}_${c.target}_ids`].push(id)
 }
 tasks.splice(0,tasks.length,...nextTasks);phases.set(project,nextPhases);draft.status="APPLIED";return result
}
