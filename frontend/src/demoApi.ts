import type {AiCheck} from "./taskApi"
import {demoPlan,checkDemoPlan,applyDemoPlan,demoRevisionPlan} from "./demoPlan"
import { demoAssistant } from "./demoAssistant"
import { dateKey, getWeek } from "./schedule"
export const demoMode = import.meta.env.DEV && new URLSearchParams(location.search).get("demo") === "1"
export const demoEmail = "minjun@example.com"
const people: {id:string;name:string;email:string;withdrawn?:boolean}[] = [{id:"1",name:"김민준",email:demoEmail},{id:"2",name:"이서연",email:"seoyeon@example.com"},{id:"3",name:"박지훈",email:"jihoon@example.com"},{id:"4",name:"최유진",email:"yujin@example.com"}]
const projects = [
 {id:"demo",name:"캡스톤 협업 프로젝트",description:"팀 홈과 작업 상세를 확인하는 테스트 공간",invite_code:"DEMO2026",my_role:"LEADER",members:people,member_count:4},
 {id:"demo-empty",name:"새 프로젝트 연습",description:"탈퇴한 예전 계정과 같은 이름의 현재 팀원을 비교하는 테스트 프로젝트",invite_code:"EMPTY123",my_role:"MEMBER",members:people.slice(0,2),member_count:2},
]
const monday=getWeek(dateKey(new Date()))[0]
const day=(offset:number)=>{const value=new Date(monday);value.setDate(value.getDate()+offset);return dateKey(value)}
// Relative to today so the schedule examples remain useful on any test date.
const relativeDay=(offset:number)=>{const value=new Date();value.setDate(value.getDate()+offset);return dateKey(value)}
type DemoTask = {ai_assignment?:{formats:string[];instructions:string}|null;id:string;title:string;start_date:string;due_at:string;status:string;assignees:typeof people;created_by:string;completion_criteria:string[];deliverable_type?:string}
const demoChecks:Record<string,AiCheck>={}
const demoManualChecks:Record<string,Record<number,{criterion:string;checked:boolean}>>={}
function demoCriteriaChecks(projectId:string,task:DemoTask){
 if(!task.assignees.some(p=>p.email===demoEmail))return null
 const key=`${projectId}/${task.id}`,check=demoChecks[key]
 return task.completion_criteria.map((criterion,index)=>{
  const manual=demoManualChecks[key]?.[index]
  const ai=check?.status==="DONE"?check.items.find(item=>item.index===index&&item.criterion===criterion):undefined
  const verdict=ai?.verdict??(projectId==="demo"&&task.id==="5"?(index===0?"MET":"NOT_MET"):"UNKNOWN")
  const isManual=manual?.criterion===criterion,checked=isManual?manual.checked:verdict==="MET"
  return {index,criterion,checked,state:checked?"CHECKED":isManual||verdict==="NOT_MET"?"FAILED":"UNKNOWN",source:isManual?"MANUAL":ai||projectId==="demo"&&task.id==="5"?"AI":null}
 })
}
function updateDemoCheckStatus(projectId:string,task:DemoTask){
 if(!["SUBMITTED","COMPLETED","SUBMITTED_PARTIAL"].includes(task.status))return
 const checks=demoCriteriaChecks(projectId,task)
 if(!checks?.length)return
 task.status=checks.every(c=>c.checked)?"COMPLETED":checks.some(c=>c.state==="FAILED")?"SUBMITTED_PARTIAL":"SUBMITTED"
}
const demoCheckCounts:Record<string,number>={}
const tasks:Record<string,DemoTask[]> = {demo:[
 {id:"1",title:"프로젝트 목표 정리",start_date:day(0),due_at:day(2),status:"SUBMITTED",assignees:[people[0]],created_by:demoEmail,completion_criteria:["목표 3개 정리","역할 분담 확인"]},
 {id:"2",title:"메인화면 UI 검토",start_date:day(1),due_at:day(4),status:"DRAFTING",assignees:[people[0],people[1]],created_by:demoEmail,completion_criteria:["화면 흐름 확인","모바일 화면 검토"]},
 {id:"3",title:"API 연결 검토",start_date:day(4),due_at:day(9),status:"NOT_STARTED",assignees:[people[2],people[3]],created_by:demoEmail,completion_criteria:["요청 형식 확인","꼼꼼하게 오류 처리 확인하기"]},
 {id:"4",title:"팀원 피드백 반영",start_date:day(2),due_at:day(5),status:"MISSED",assignees:[people[1]],created_by:demoEmail,completion_criteria:["피드백 정리","수정 사항 확인"]},
 {id:"5",title:"모바일 화면 검토 · 일부 미충족 예시",start_date:relativeDay(-5),due_at:relativeDay(2),status:"SUBMITTED_PARTIAL",assignees:[people[0]],created_by:demoEmail,completion_criteria:["주요 화면 흐름 정리","모바일 화면 검토 결과 첨부"]},
 {id:"6",title:"중간 점검 시점 지난 작업",start_date:relativeDay(-6),due_at:relativeDay(2),status:"NOT_STARTED",assignees:[people[0]],created_by:demoEmail,completion_criteria:["검토 결과 정리"]},
 {id:"7",title:"마감 기한 지난 작업",start_date:relativeDay(-10),due_at:relativeDay(-3),status:"MISSED",assignees:[people[0]],created_by:demoEmail,completion_criteria:["최종 결과물 제출"]},
 ],"demo-empty":[{id:"90",title:"탈퇴 계정 표시 확인",start_date:day(0),due_at:day(2),status:"SUBMITTED",assignees:[people[0],{...people[1],id:"90",withdrawn:true}],created_by:demoEmail,completion_criteria:["예전 계정에만 (탈퇴) 표시","현재 계정과 댓글 작성자 구분"]}]}
const quoteDemoText="요청 형식은 작업 ID, 담당자 목록, 시작일과 마감일을 포함하도록 정리했습니다. 필수 값이 비어 있거나 날짜 순서가 잘못된 경우에는 입력 항목 바로 아래에 안내 문구를 표시합니다. 서버가 응답하지 않으면 입력한 내용을 유지하고 다시 시도할 수 있는 버튼을 제공합니다. 권한이 없는 요청은 별도의 안내로 구분하며, 담당자가 여러 명인 경우 기존 담당자를 유지한 상태에서 새 팀원을 추가합니다. 성공 응답을 받으면 작업 목록과 상세 화면을 함께 갱신하고 변경 이력을 최근 활동에 남깁니다. 같은 요청을 중복으로 보내지 않도록 처리 중에는 버튼을 잠시 비활성화합니다."
tasks.demo.push({id:"8",title:"AI 인용 접기 · 중복 인용 예시",start_date:relativeDay(-1),due_at:relativeDay(3),status:"DRAFTING",assignees:[people[0]],created_by:demoEmail,completion_criteria:["요청 형식 정리","오류 처리와 재시도 안내","담당자 변경 이력 표시"]})
demoChecks["demo/8"]={status:"DONE",criteria_changed:false,items:tasks.demo[tasks.demo.length-1].completion_criteria.map((criterion,index)=>({index,criterion,verdict:"MET",quote:index<2?quoteDemoText:"성공 응답을 받으면 작업 목록과 상세 화면을 함께 갱신하고 변경 이력을 최근 활동에 남깁니다.",quote_verified:true,feedback:"인용 표시를 확인하기 위한 데모 결과예요."}))}
const pages: Record<string,{content:string;version:number;last_saved_at:string|null;last_edited_by?:{name:string;withdrawn?:boolean}}> = {"demo-empty/90":{content:"# 탈퇴 계정 표시 테스트\n\n같은 이름인 이서연의 예전 계정과 현재 계정을 비교해 보세요.\n\n- 예전 계정: 이서연 (탈퇴), 사용자 ID 90\n- 현재 계정: 이서연, 사용자 ID 2\n\n아래 댓글과 최근 활동, 관련 기록에서 표시를 확인할 수 있어요.",version:2,last_saved_at:new Date().toISOString(),last_edited_by:{name:"이서연",withdrawn:true}}}
pages["demo/5"]={content:"# 모바일 화면 검토\n\n주요 화면 흐름을 정리했어요.\n\n- 팀 홈 → 작업 목록 → 작업 상세\n- 모바일 검토 결과는 아직 첨부하지 않았어요.\n\n데모용 일부 미충족 예시예요.",version:1,last_saved_at:new Date().toISOString()}
const links: Record<string,{id:string;url:string;title:string}[]> = {}
type DemoComment = { id: string; author: {user_id:number;name:string;withdrawn?:boolean}; body:string|null; deleted:boolean;created_at:string;edited_at:string|null;can_edit:boolean;can_delete:boolean }
const comments:Record<string,DemoComment[]> = {"demo/2":[
 {id:"c1",author:{user_id:2,name:"이서연"},body:"모바일 화면에서도 버튼 간격을 확인해 주세요.",deleted:false,created_at:new Date().toISOString(),edited_at:null,can_edit:false,can_delete:true},
 {id:"c2",author:{user_id:1,name:"김민준"},body:"확인하고 수정 내용을 공유할게요.",deleted:false,created_at:new Date().toISOString(),edited_at:null,can_edit:true,can_delete:true}
]}
comments["demo-empty/90"]=[
 {id:"withdrawn-old",author:{user_id:90,name:"이서연",withdrawn:true},body:"탈퇴 전에 예전 계정으로 남긴 댓글이에요. 작성자 이름에 (탈퇴)가 표시돼요.",deleted:false,created_at:new Date(Date.now()-120000).toISOString(),edited_at:null,can_edit:false,can_delete:false},
 {id:"withdrawn-new",author:{user_id:2,name:"이서연",withdrawn:false},body:"같은 이름의 현재 계정이 남긴 댓글이에요. 이 이름에는 (탈퇴)가 붙지 않아요.",deleted:false,created_at:new Date(Date.now()-60000).toISOString(),edited_at:null,can_edit:false,can_delete:false}
]
const withdrawnActivity=[
 {type:"COMMENT_ADDED",detail:{comment_id:"withdrawn-new",preview:"같은 이름의 현재 계정이 남긴 댓글이에요."},actor:{name:"이서연",withdrawn:false}},
 {type:"BODY_EDITED",detail:{revision_id:90,version:2,summary:"계정 구분 안내 2줄 추가"},actor:{name:"이서연",withdrawn:true}},
 {type:"TASK_EDITED",detail:{field:"TITLE",key:"title",from:"기존 계정 기록",to:"탈퇴 계정 표시 확인"},actor:{name:"김민준",withdrawn:false}},
 {type:"COMMENT_ADDED",detail:{comment_id:"withdrawn-old",preview:"탈퇴 전에 예전 계정으로 남긴 댓글이에요."},actor:{name:"이서연",withdrawn:true}}
].map((a,i)=>({...a,at:new Date(Date.now()-i*60000).toISOString(),task:{id:90,title:"탈퇴 계정 표시 확인",deleted:false}}))
type DemoActivity={type:string;detail:Record<string,unknown>;actor:{name:string};at:string;task:{id:number;title:string;deleted:boolean}}
const demoTaskActivity:DemoActivity[]=[
 {type:"TASK_EDITED",detail:{key:"assignees",from:["이서연","최유진"],to:["박지훈","최유진"]}},
 {type:"TASK_EDITED",detail:{key:"due_date",from:day(7),to:day(9)}},
 {type:"TASK_EDITED",detail:{key:"completion_criteria",from:["요청 형식 확인"],to:["요청 형식 확인","꼼꼼하게 오류 처리 확인하기"]}},
 {type:"TASK_CREATED",detail:{}},
].map((a,i)=>({...a,actor:{name:i===2?"최유진":"김민준"},at:new Date(Date.now()-(i+1)*3600000).toISOString(),task:{id:3,title:"API 연결 검토",deleted:false}}))
// Seed both directions without changing the current checked state of the demo task.
const checkActivityTask=tasks.demo.find(task=>task.id==="8")!
for(const [offset,checked] of [[20,true],[10,false]] as const){
 demoTaskActivity.unshift({type:"TASK_EDITED",detail:{key:"criteria_check",field:"CRITERIA_CHECK",from:{index:2,criterion:checkActivityTask.completion_criteria[2],checked:!checked,source:"MANUAL"},to:{index:2,criterion:checkActivityTask.completion_criteria[2],checked,source:"MANUAL"}},actor:{name:"김민준"},at:new Date(Date.now()-offset*60000).toISOString(),task:{id:8,title:checkActivityTask.title,deleted:false}})
}
demoManualChecks["demo/8"]={2:{criterion:checkActivityTask.completion_criteria[2],checked:false}}
let consentAt: string | null = null
pages["demo/8"]={content:"# AI 인용 표시 테스트\n\n"+quoteDemoText,version:1,last_saved_at:new Date().toISOString()}
const demoProfile: Record<string, unknown> = {id:1,email:demoEmail,name:"김민준",email_verified:true,contact_hours:"평일 10:00 - 22:00",bio:"샘플 데이터예요. 실제 서비스에서는 내가 적은 소개가 보여요.",completed_task_count:3}
let nextFileId=1
const uploads=new Map<string,{id:number;name:string;size_bytes:number;task:{id:string;title:string};created_by:{name:string};created_at:string;download_path:string;file:File}>()
export function demoBlob(path:string){const item=uploads.get(path);if(!item)throw new Error("파일을 찾을 수 없어요.");return item.file}
export async function demoRequest(path:string, init:RequestInit={}):Promise<unknown>{
 if(/^\/projects\/[^/]+\/plan\/prepare$/.test(path)&&init.method==="POST"){
  await new Promise(resolve=>setTimeout(resolve,450))
  return {records:0,chats:0,changed:false,failed:false,skipped:false}
 }

 if(/^\/projects\/[^/]+\/plan\/revise(?:\/apply)?$/.test(path))return demoRevisionPlan(path,init,tasks[path.split("/")[2]]??[],people)
 if(/^\/projects\/[^/]+\/(plan\/drafts|phases)(?:[/?]|$)/.test(path))return demoPlan(path,init)
 if(init.signal?.aborted)throw new DOMException("Aborted","AbortError")
 if(/^\/projects\/[^/]+\/(assistant|criteria|records|memory)(?:[/?]|$)/.test(path))return demoAssistant(path,init,tasks[path.split("/")[2]]??[])
 if(/^\/projects\/[^/]+\/initial-plan$/.test(path)&&init.method==="POST"){
  const id=path.split("/")[2];const input=JSON.parse(String(init.body));const list=input.phases.flatMap((p:any)=>p.tasks)
  if(!tasks[id])throw new Error("프로젝트를 찾을 수 없어요.")
  checkDemoPlan(id,input)
  if((!list.length&&!input.phases.length)||list.some((t:any)=>!t.title?.trim()||!t.due||t.due<dateKey(new Date())))throw new Error("작업명과 오늘 이후 마감일을 확인해 주세요.")
  const created=list.map((t:any)=>({id:crypto.randomUUID(),title:t.title.trim(),start_date:t.start||dateKey(new Date()),due_at:t.due,status:"NOT_STARTED",assignees:t.owner?people.filter(p=>p.id===t.owner):[],created_by:demoEmail,completion_criteria:t.conditions.split("\n").map((v:string)=>v.trim()).filter(Boolean)}))
  applyDemoPlan(id,input)
  tasks[id].push(...created);return {created:created.length}
 }
 if(init.body instanceof FormData && init.method==="POST"){
  const route=path.match(/^\/projects\/([^/]+)\/tasks\/([^/]+)\/files$/)
  const task=route&&tasks[route[1]]?.find(t=>t.id===route[2])
  const file=init.body.get("file")
  if(!task||!(file instanceof File)||!task.assignees.some(p=>p.email===demoEmail))throw new Error("파일을 올릴 수 없어요.")
  const id=nextFileId++,download_path=path+"/"+id+"/download"
  const item={id,readable:false,read_note:"데모에서는 파일 내용을 분석하지 않아요.",name:file.name,size_bytes:file.size,task:{id:task.id,title:task.title},created_by:{name:people[0].name},created_at:new Date().toISOString(),download_path,file}
  uploads.set(download_path,item);return item
 }
 const deletion=path.match(/^\/projects\/([^/]+)\/tasks\/([^/]+)\/files\/\d+$/)
 if(deletion && init.method==="DELETE"){
  const task=tasks[deletion[1]]?.find(t=>t.id===deletion[2])
  if(!task?.assignees.some(p=>p.email===demoEmail))throw new Error("파일을 지울 권한이 없어요.")
  if(!uploads.delete(path+"/download"))throw new Error("파일을 찾을 수 없어요.")
  return null
 }
 const body=init.body?JSON.parse(String(init.body)):{}
 if(path==="/users/me/llm-consent"&&init.method==="PUT"){consentAt=body.agree?new Date().toISOString():null;return {llm_consent_at:consentAt}}
 if(path==="/users/me"&&init.method==="PATCH"){Object.assign(demoProfile,body);return {...demoProfile,llm_consent_at:consentAt}}
 if(path==="/users/me")return {...demoProfile,llm_consent_at:consentAt}
 // Team files and activity are not simulated in the demo: show empty lists instead of an error
 if(/^\/projects\/[^/]+\/files$/.test(path))return [...uploads.values()].filter(f=>f.download_path.startsWith(path.slice(0,-5)+"tasks/")&&tasks[path.split("/")[2]]?.some(t=>t.id===f.task.id))
 if(/^\/projects\/[^/]+\/activity(\?.*)?$/.test(path)){const u=new URL(path,location.origin);const list=u.pathname.includes("/demo-empty/")?withdrawnActivity:u.pathname.includes("/demo/")?demoTaskActivity:[];return structuredClone(list.filter(a=>(!u.searchParams.get("task_id")||String(a.task.id)===u.searchParams.get("task_id"))&&(!u.searchParams.get("before")||a.at<u.searchParams.get("before")!)).sort((a,b)=>b.at.localeCompare(a.at)).slice(0,Number(u.searchParams.get("limit")||20)))}
 if(path==="/projects/demo-empty/tasks/90/page/revisions/90")return {id:90,version:2,summary:"계정 구분 안내 추가",content:pages["demo-empty/90"].content,previous:"# 탈퇴 계정 표시 테스트\n기존 계정 기록이에요."}
 if(path==="/projects" && (!init.method||init.method==="GET"))return structuredClone(projects)
 if(path==="/projects" && init.method==="POST"){
  const project={id:crypto.randomUUID(),name:body.name,description:body.description,invite_code:crypto.randomUUID().slice(0,8).toUpperCase(),my_role:"LEADER",members:[people[0]],member_count:1}
  projects.push(project);tasks[project.id]=[];return structuredClone(project)
 }
 if(path==="/projects/join"){
  const project=projects.find(p=>p.invite_code===String(body.invite_code).trim().toUpperCase())
  if(!project)throw new Error("초대 코드가 올바르지 않아요. 테스트 코드 DEMO2026 또는 EMPTY123을 입력해 주세요.")
  return structuredClone(project)
 }
 const commentMatch=path.match(/^\/projects\/([^/]+)\/tasks\/([^/]+)\/comments(?:\/([^/]+))?$/)
 if(commentMatch){
  const [,pid,tid,cid]=commentMatch
  if(!tasks[pid]?.some(t=>t.id===tid))throw new Error("작업을 찾을 수 없어요.")
  const key=`${pid}/${tid}`;const list=comments[key]??=[]
  if(!init.method||init.method==="GET")return structuredClone(list)
  const item=list.find(c=>c.id===cid)
  if(init.method==="DELETE"){if(!item||item.deleted)throw new Error("댓글을 찾을 수 없어요.");if(!item.can_delete)throw new Error("삭제 권한이 없어요.");Object.assign(item,{deleted:true,body:null,can_edit:false,can_delete:false});return null}
  const text=String(body.body||"").trim()
  if(!text||text.length>2000)throw new Error("댓글은 1~2000자로 입력해 주세요.")
  if(init.method==="POST"){const c:DemoComment={id:crypto.randomUUID(),author:{user_id:1,name:"김민준"},body:text,deleted:false,created_at:new Date().toISOString(),edited_at:null,can_edit:true,can_delete:true};list.push(c);return structuredClone(c)}
  if(init.method==="PATCH"){if(!item||item.deleted)throw new Error("댓글을 찾을 수 없어요.");if(!item.can_edit)throw new Error("수정 권한이 없어요.");item.body=text;item.edited_at=new Date().toISOString();return structuredClone(item)}
 }
 const bodyMatch=path.match(/^\/projects\/([^/]+)\/tasks\/([^/]+)\/(page|links|submit)(?:\/([^/]+))?$/)
 if(bodyMatch){
  const [,projectId,taskId,action,linkId]=bodyMatch
  const task=tasks[projectId]?.find(t=>t.id===taskId)
  if(!task)throw new Error("작업을 찾을 수 없어요.")
  if(!task.assignees.some(p=>p.email===demoEmail))throw new Error("본문 수정 권한이 없어요.")
  const key=`${projectId}/${taskId}`
  pages[key]??={content:"",version:0,last_saved_at:null}
  links[key]??=[]
  if(action==="page"&&init.method==="PUT"){
   if(body.base_version!==pages[key].version)throw new Error("다른 팀원이 저장했어요. 최신 내용을 확인해 주세요.")
   pages[key]={content:body.content,version:pages[key].version+1,last_saved_at:new Date().toISOString(),last_edited_by:{name:people[0].name}}
   task.status="DRAFTING"
   return {page:structuredClone(pages[key]),status:task.status}
  }
  if(action==="links"&&init.method==="POST"){
   if(!/^https?:\/\//i.test(body.url))throw new Error("http 또는 https 주소를 입력해 주세요.")
   const link={id:crypto.randomUUID(),url:body.url,title:body.title};links[key].push(link);task.status="DRAFTING";return structuredClone(link)
  }
  if(action==="links"&&init.method==="DELETE"){links[key]=links[key].filter(l=>l.id!==linkId);return null}
  if(action==="submit"&&init.method==="POST"){
   if(!pages[key].content.trim()&&!links[key].length)throw new Error("본문이나 참고 링크를 먼저 작성해 주세요.")
   task.status="SUBMITTED"
   return demoRequest(`/projects/${projectId}/tasks/${taskId}`)
  }
 }
 const criteriaMatch=path.match(/^\/projects\/([^/]+)\/tasks\/([^/]+)\/criteria-checks\/(\d+)$/)
 if(criteriaMatch&&init.method==="PUT"){
  const projectId=decodeURIComponent(criteriaMatch[1]),taskId=decodeURIComponent(criteriaMatch[2]),index=Number(criteriaMatch[3]),key=`${projectId}/${taskId}`
  const task=tasks[projectId]?.find(t=>t.id===taskId)
  if(!task)throw new Error("작업을 찾을 수 없어요.")
  if(!task.assignees.some(p=>p.email===demoEmail))throw new Error("담당자만 완료 조건을 체크할 수 있어요.")
  if(task.completion_criteria[index]===undefined)throw new Error("완료 조건을 찾을 수 없어요.")
  if(task.completion_criteria[index]!==body.criterion)throw new Error("완료 조건이 변경됐어요. 다시 확인해 주세요.")
  if(typeof body.checked!=="boolean")throw new Error("체크 값이 올바르지 않아요.")
  const previous=demoCriteriaChecks(projectId,task)?.[index]
  if(projectId==="demo"&&previous&&previous.checked!==body.checked){
   demoTaskActivity.unshift({type:"TASK_EDITED",detail:{key:"criteria_check",field:"CRITERIA_CHECK",from:{index,criterion:previous.criterion,checked:previous.checked,source:previous.source},to:{index,criterion:body.criterion,checked:body.checked,source:"MANUAL"}},actor:{name:"김민준"},at:new Date().toISOString(),task:{id:Number(task.id),title:task.title,deleted:false}})
  }
  ;(demoManualChecks[key]??={})[index]={criterion:body.criterion,checked:body.checked}
  updateDemoCheckStatus(projectId,task)
  return demoRequest(`/projects/${projectId}/tasks/${taskId}`)
 }
 const checkMatch=path.match(/^\/projects\/([^/]+)\/tasks\/([^/]+)\/ai-check$/)
 if(checkMatch&&init.method==="POST"){
  const projectId=decodeURIComponent(checkMatch[1]),taskId=decodeURIComponent(checkMatch[2]),key=`${projectId}/${taskId}`
  const task=tasks[projectId]?.find(t=>t.id===taskId)
  if(!task)throw new Error("작업을 찾을 수 없어요.")
  if(!task.completion_criteria.length)throw new Error("완료 조건을 먼저 추가해 주세요.")
  if((demoCheckCounts[key]??0)>=10)throw new Error("오늘 데모 AI 확인 횟수를 모두 사용했어요.")
  const check:AiCheck={status:"DONE",criteria_changed:false,items:task.completion_criteria.map((criterion,index)=>({index,criterion,verdict:index%3===0?"MET":index%3===1?"NOT_MET":"UNKNOWN",quote:null,quote_verified:false,feedback:index%3===0?"이 조건을 충족한 예시예요. 실제 AI 분석 결과는 아닙니다. (데모)":index%3===1?"이 조건을 확인할 수 있는 설명이나 자료를 더 추가해 주세요. (데모 예시)":"현재 자료만으로는 확인하기 어려운 조건의 예시예요. (데모)"}))}
  demoChecks[key]=check;updateDemoCheckStatus(projectId,task);demoCheckCounts[key]=(demoCheckCounts[key]??0)+1
  return check
 }
 const match=path.match(/^\/projects\/([^/]+)\/tasks(?:\/([^/]+))?$/)
 if(match){
  const id=decodeURIComponent(match[1]);const taskId=match[2]?decodeURIComponent(match[2]):undefined
  const project=projects.find(p=>p.id===id)
  if(!project||!tasks[id])throw new Error("프로젝트를 찾을 수 없어요.")
  const permissions=(task:DemoTask)=>({can_edit:project.my_role==="LEADER"||task.created_by===demoEmail||task.assignees.some(p=>p.email===demoEmail),can_edit_body:task.assignees.some(p=>p.email===demoEmail),can_submit:task.assignees.some(p=>p.email===demoEmail),can_edit_due:project.my_role==="LEADER",can_delete:project.my_role==="LEADER"||task.created_by===demoEmail})
  const response=(task:DemoTask)=>({...structuredClone(task),criteria_checks:demoCriteriaChecks(id,task),files:[...uploads.values()].filter(f=>f.download_path.startsWith("/projects/"+id+"/tasks/"+task.id+"/files/")),comment_count:(comments[`${id}/${task.id}`]||[]).filter(c=>!c.deleted).length,deliverable_type:task.deliverable_type||"TEXT",ai:{available:task.completion_criteria.length>0&&(demoCheckCounts[`${id}/${task.id}`]??0)<10,reason:null,message:"실제 AI 호출 없이 예시 결과를 보여줍니다.",used_today:demoCheckCounts[`${id}/${task.id}`]??0,daily_limit:10},ai_check:demoChecks[`${id}/${task.id}`]?{...demoChecks[`${id}/${task.id}`],criteria_changed:JSON.stringify(demoChecks[`${id}/${task.id}`].items.map(item=>item.criterion))!==JSON.stringify(task.completion_criteria)}:id==="demo"&&task.id==="5"&&task.status==="SUBMITTED_PARTIAL"?{status:"DONE",criteria_changed:false,items:[{index:0,criterion:task.completion_criteria[0],verdict:"MET",quote:"팀 홈 → 작업 목록 → 작업 상세",quote_verified:true,feedback:null},{index:1,criterion:task.completion_criteria[1],verdict:"NOT_MET",quote:null,quote_verified:false,feedback:"모바일 화면 검토 결과를 첨부해 주세요. (데모 예시)"}]}:null,permissions:permissions(task),page:pages[`${id}/${task.id}`]||{content:"",version:0,last_saved_at:null},links:links[`${id}/${task.id}`]||[]})
  if(!taskId&&(!init.method||init.method==="GET"))return tasks[id].map(response)
  const existing=tasks[id].find(t=>t.id===taskId)
  if(existing&&(!init.method||init.method==="GET"))return response(existing)
  if(taskId&&!existing)throw new Error("작업을 찾을 수 없어요.")
  if(init.method==="DELETE"&&existing){if(!permissions(existing).can_delete)throw new Error("삭제 권한이 없어요.");tasks[id]=tasks[id].filter(t=>t.id!==taskId);return null}
  if(init.method==="POST"||init.method==="PATCH"){
   if(existing){Object.assign(body,{title:body.title??existing.title,assignee_ids:body.assignee_ids??existing.assignees.map(p=>Number(p.id)),start_date:body.start_date??existing.start_date,deliverable_type:body.deliverable_type??existing.deliverable_type,completion_criteria:body.completion_criteria??existing.completion_criteria})}
   if(existing&&!permissions(existing).can_edit)throw new Error("수정 권한이 없어요.")
   if(existing&&body.due_date!==undefined&&!permissions(existing).can_edit_due)throw new Error("마감일은 조장만 수정할 수 있어요.")
   const due=body.due_date??existing?.due_at
   if(!body.title?.trim())throw new Error("작업명을 입력해 주세요.")
   if(!Array.isArray(body.assignee_ids)||(!body.assignee_ids.length&&!body.ai_assignment))throw new Error("담당자는 최소 한 명이어야 해요.")
   const assignees=project.members.filter(p=>body.assignee_ids.map(String).includes(p.id))
   if(assignees.length!==new Set(body.assignee_ids).size)throw new Error("프로젝트 멤버만 담당자로 선택할 수 있어요.")
   if(body.start_date>due)throw new Error("시작일은 마감일보다 늦을 수 없어요.")
   if(existing){if(id==="demo"&&JSON.stringify(existing.assignees.map(p=>p.id))!==JSON.stringify(assignees.map(p=>p.id)))demoTaskActivity.unshift({type:"TASK_EDITED",detail:{key:"assignees",from:existing.assignees.map(p=>p.name),to:assignees.map(p=>p.name)},actor:{name:"김민준"},at:new Date().toISOString(),task:{id:Number(existing.id),title:existing.title,deleted:false}});Object.assign(existing,{...(body.ai_assignment!==undefined?{ai_assignment:body.ai_assignment}:{}),title:body.title,start_date:body.start_date,due_at:due,assignees,deliverable_type:body.deliverable_type,completion_criteria:body.completion_criteria});return response(existing)}
   const task:DemoTask={ai_assignment:body.ai_assignment,id:crypto.randomUUID(),title:body.title,start_date:body.start_date,due_at:due,status:"NOT_STARTED",assignees,created_by:demoEmail,completion_criteria:body.completion_criteria,deliverable_type:body.deliverable_type}
   tasks[id].push(task);return response(task)
  }
 }

 throw new Error("테스트 모드에서 제공하지 않는 요청이에요.")
}

// Multiple pending reassignments and notification history for the demo project.
export const demoAttention: import("./api").AttentionItem[] = [
 [2,"메인화면 UI 검토","2","이서연","HELP_REQUESTED","화면 검토를 도와줄 팀원이 필요해요."],
 [3,"API 연결 검토","3","박지훈","NO_RESPONSE",null],
 [4,"팀원 피드백 반영","2","이서연","HELP_REQUESTED","피드백 정리를 나눠 맡고 싶어요."],
 [7,"마감 기한 지난 작업","1","김민준","NO_RESPONSE",null],
].map(([id,title,userId,userName,kind,note],i)=>({key:`demo-attention-${i}`,kind:String(kind),taskId:Number(id),taskTitle:String(title),userId:String(userId),userName:String(userName),since:new Date(Date.now()-(25+i)*3600000).toISOString(),flagId:null,requestedDueDate:null,note:note as string|null}))
export const demoNotifications: import("./api").NotificationItem[] = [2,3,4,6,7,1].map((id,i)=>({id:900+i,type:"ASSIGNED",message:`[데모] ${tasks.demo.find(t=>t.id===String(id))!.title} 작업이 재배정되어 담당 작업에 추가됐어요.`,projectName:"캡스톤 협업 프로젝트",projectId:"demo",taskIds:[id],taskTitle:tasks.demo.find(t=>t.id===String(id))!.title,canRespond:false,options:[],response:null,read:i>=4,createdAt:new Date(Date.now()-i*1800000).toISOString(),linkPath:`/projects/demo/tasks/${id}`}))
export function dismissDemoAttention(projectId:string,key:string){if(projectId!=="demo")return;const index=demoAttention.findIndex(a=>a.key===key);if(index>=0)demoAttention.splice(index,1)}
export function reassignDemoTask(projectId:string,taskId:number,fromUserId:string,toUserId:string){
 const task=tasks[projectId]?.find(t=>t.id===String(taskId)),person=people.find(p=>p.id===toUserId)
 if(!task||!person)throw new Error("작업이나 팀원을 찾지 못했어요.")
 const previousAssignees=task.assignees.map(p=>p.name)
 task.assignees=task.assignees.filter(p=>p.id!==fromUserId&&p.id!==toUserId).concat(person)
 if(projectId==="demo")demoTaskActivity.unshift({type:"TASK_EDITED",detail:{key:"assignees",from:previousAssignees,to:task.assignees.map(p=>p.name)},actor:{name:"김민준"},at:new Date().toISOString(),task:{id:taskId,title:task.title,deleted:false}})
 for(let i=demoAttention.length-1;i>=0;i--)if(demoAttention[i].taskId===taskId&&demoAttention[i].userId===fromUserId)demoAttention.splice(i,1)
 if(toUserId==="1")demoNotifications.unshift({id:Date.now(),type:"ASSIGNED",message:`${task.title} 작업이 나에게 재배정됐어요.`,projectName:"캡스톤 협업 프로젝트",projectId,taskIds:[taskId],taskTitle:task.title,canRespond:false,options:[],response:null,read:false,createdAt:new Date().toISOString(),linkPath:`/projects/${projectId}/tasks/${taskId}`})
 window.dispatchEvent(new CustomEvent("team-plan-changed",{detail:{projectId}}))
}
