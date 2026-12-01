import {preparePlan,mergePreparation} from "./preparePlan"
import AiTeamUsage from "./AiTeamUsage"
import {draftRequest} from "./draftRequest"
import {ConditionRows} from "./TaskEditor"
import { useEffect, useRef, useState } from "react"
import { createProject, request, unwrap, ApiError } from "./api"
import { demoMode } from "./demoApi"
import { dateKey } from "./schedule"
import type { Project } from "./projectStore"
import { PhaseOverview } from "./ProjectPhases"
import type { Person } from "./people"
type PlanTask={id:string;title:string;due:string;start:string;description?:string;owner:string;conditions:string}
type Phase={id:string;name:string;description?:string;start?:string;end?:string;tasks:PlanTask[]}
type Setup={name:string;description:string;due:string;outputs:string[];size:string;style:string}
const appliedPlans=new Map<string,{setup:Setup;phases:Phase[]}>()
type Draft={can_replace?:boolean;memory_refresh?:{changed:boolean;failed:boolean};draft_id?:number;draft_version?:number;setup:Setup;phases:Phase[];loaded?:boolean;note?:string;dropped?:number;remaining?:number}
const plans=new Map<string,Draft>()
const field="mt-2 w-full min-w-0 rounded-lg border border-line bg-white p-3 text-sm"
const primary="rounded-lg bg-brand px-4 py-3 text-sm font-bold text-white disabled:opacity-50"
function samplePlan(setup:Setup):Phase[]{
 const today=dateKey(new Date());const end=setup.due||today
 const make=(title:string,conditions:string):PlanTask=>({id:crypto.randomUUID(),title,start:today,due:end,owner:"",conditions})
 return [{id:crypto.randomUUID(),name:"1 · 목표와 방향 정하기",tasks:[make("프로젝트 목표 정리","목표 3개 정리"),make("요구사항과 평가 기준 확인","요구사항 목록과 출처 정리"),make("참고 자료 조사","참고 자료 3개와 출처 정리")]},{id:crypto.randomUUID(),name:"2 · 자료 조사와 제작",tasks:setup.style==="daily"?[]:[make("핵심 내용 초안 작성","핵심 내용과 근거 정리")]},{id:crypto.randomUUID(),name:"3 · 결과물 정리와 검토",tasks:setup.style==="daily"?[]:setup.outputs.map(o=>make(o+" 최종 검토","누락된 항목 확인 및 수정"))}]
}
type DraftResponse={can_replace?:boolean;draft_id?:number;draft_version?:number;final_due?:string;style?:string;phases:{title:string;description?:string;start_date:string;end_date:string;tasks:{title:string;description?:string;start_date:string;due_date:string;criteria:string[]}[]}[];note:string;dropped:number;remaining_today:number}
type StoredDraft={can_replace?:boolean;id:number;version:number;data:Draft|DraftResponse}
function storedDraft(value:unknown):StoredDraft{return (value&&typeof value==="object"&&"id" in value&&"version" in value?value:unwrap(value)) as StoredDraft}
const planBase=(id:string)=>`/projects/${encodeURIComponent(id)}`
function normalizeDraft(raw:Draft|DraftResponse,setup?:Setup):Draft{
 if("setup" in raw)return {...raw,loaded:raw.loaded!==false}
 const fallback:Setup={name:"",description:"",due:raw.final_due||raw.phases.map(p=>p.end_date).sort().at(-1)||dateKey(new Date()),outputs:[],size:"인원 미정",style:raw.style||"daily"}
 return {can_replace:raw.can_replace,setup:setup??fallback,draft_id:raw.draft_id,draft_version:raw.draft_version,loaded:true,note:raw.note,dropped:raw.dropped,remaining:raw.remaining_today,phases:raw.phases.map(p=>({id:crypto.randomUUID(),name:p.title,description:p.description,start:p.start_date,end:p.end_date,tasks:p.tasks.map(t=>({id:crypto.randomUUID(),title:t.title,description:t.description,start:t.start_date,due:t.due_date,owner:"",conditions:t.criteria.join("\n")}))}))}
}
function draftData(draft:Draft){const {draft_id,draft_version,can_replace,...data}=draft;return data}
function fingerprint(draft:Draft){return JSON.stringify(draftData(draft))}
function demoSequentialPhases(setup:Setup):Phase[]{
 const start=dateKey(new Date()),first=Date.parse(start+"T00:00:00Z"),last=Date.parse((setup.due||start)+"T00:00:00Z")
 const days=Math.max(1,Math.floor((last-first)/86400000)+1),samples=samplePlan(setup),count=Math.min(samples.length,days)
 const day=(offset:number)=>new Date(first+offset*86400000).toISOString().slice(0,10)
 return samples.slice(0,count).map((phase,i)=>{const from=day(Math.floor(i*days/count)),to=day(Math.floor((i+1)*days/count)-1);return {...phase,start:from,end:to,description:"팀이 함께 확인할 큰 단계예요.",tasks:phase.tasks.map(t=>({...t,start:from,due:to}))}})
}
async function receivePlan(projectId:string,setup:Setup):Promise<Draft>{
 if(demoMode){const data:Draft={setup,phases:demoSequentialPhases(setup),loaded:true,note:"테스트용 예시 초안이에요."};const saved=storedDraft(await draftRequest(planBase(projectId)+"/plan/drafts",{method:"POST",body:JSON.stringify({kind:"INITIAL",data})})) as StoredDraft;return {...data,draft_id:saved.id,draft_version:saved.version}}
 const raw=unwrap(await draftRequest(planBase(projectId)+"/plan/draft",{method:"POST",body:JSON.stringify({final_due:setup.due,outputs:setup.outputs,team_size:parseInt(setup.size,10),style:setup.style})})) as DraftResponse
 return normalizeDraft(raw,setup)
}

function planError(e:unknown){
 const code=e instanceof ApiError?String(e.body.code||""):""
 const messages:Record<string,string>={PLAN_CONSENT_REQUIRED:"첫 계획을 받으려면 외부 AI 전송에 동의해 주세요.",PLAN_DAILY_LIMIT:"오늘 팀 AI 사용량을 모두 사용했어요. 내일 다시 시도해 주세요.",PLAN_AI_FAILED:"계획을 만들지 못했어요. 잠시 후 다시 시도해 주세요.",PLAN_AI_OFF:"서버의 AI 설정이 꺼져 있어요.",PLAN_DUE_PAST:"최종 마감이 지났어요.",PLAN_DUE_TOO_FAR:"최종 마감은 오늘부터 1년 이내로 정해 주세요."}
 return messages[code]||(e instanceof Error?e.message:"계획을 받지 못했어요.")
}
export default function ProjectOnboarding({onClose,onCreated}:{onClose:()=>void;onCreated:(p:Project)=>void}){
 const ref=useRef<HTMLDialogElement>(null);const lock=useRef(false)
 const [step,setStep]=useState(1);const [ai,setAi]=useState(true)
 const [setup,setSetup]=useState<Setup>({name:"",description:"",due:"",outputs:[],size:"4명",style:"daily"})
 const [custom,setCustom]=useState("");const [error,setError]=useState("");const [pending,setPending]=useState(false)
 useEffect(()=>{ref.current?.showModal()},[])
 const change=(key:keyof Setup,value:string)=>setSetup(s=>({...s,[key]:value}))
 function close(){if(!pending&&(!setup.name&&!setup.description||confirm("작성 중인 프로젝트 설정이 사라져요. 닫을까요?")))onClose()}
 async function finish(withPlan:boolean){
  if(lock.current)return
  if(withPlan&&(!setup.due||setup.due<dateKey(new Date()))){setError("오늘 이후의 최종 마감을 입력해 주세요.");return}
  if(withPlan&&!setup.outputs.length){setError("결과물을 하나 이상 선택해 주세요.");return}
  lock.current=true;setPending(true);setError("")
  try{const p=await createProject(setup.name.trim(),setup.description.trim());if(withPlan)plans.set(p.id,{setup,phases:[],loaded:false});else if(demoMode)appliedPlans.set(p.id,{setup,phases:[]});onCreated(p)}catch(e){setError(e instanceof Error?e.message:"만들지 못했어요.")}finally{lock.current=false;setPending(false)}
 }
 return <dialog ref={ref} onCancel={e=>{e.preventDefault();close()}} aria-labelledby="onboarding-title" className="project-onboarding"><form onSubmit={e=>{e.preventDefault();setError("");if(step===1&&ai)setStep(2);else void finish(step===2)}}><fieldset disabled={pending}>
 <header><div><p className="text-xs text-muted">{step===1?"새 프로젝트":setup.name+" · 2 / 2"}</p><h2 id="onboarding-title">{step===1?"프로젝트 만들기":"✦ 3가지만 물어볼게요"}</h2></div><button type="button" aria-label="닫기" onClick={close}>✕</button></header>
 {step===1?<div className="onboarding-content"><p className="text-sm text-muted">프로젝트를 만든 후 팀원을 초대할 수 있어요.</p><label>프로젝트 이름 *<input autoFocus required maxLength={60} value={setup.name} onChange={e=>change("name",e.target.value)} className={field} placeholder="예: 마케팅원론 팀플"/></label><label>프로젝트 소개 <span className="text-xs text-brand">AI 팀원이 읽어요</span><textarea rows={3} maxLength={300} value={setup.description} onChange={e=>change("description",e.target.value)} className={field} placeholder="무엇을, 언제까지, 어떤 결과물로 내는지 적어 주세요."/></label><label>최종 마감<input type="date" required={ai} min={dateKey(new Date())} max={dateKey(new Date(new Date().getFullYear()+1,new Date().getMonth(),new Date().getDate()))} value={setup.due} onChange={e=>change("due",e.target.value)} className={field}/></label><label className="onboarding-ai"><input type="checkbox" checked={ai} onChange={e=>setAi(e.target.checked)}/><span><strong>✦ AI 팀원에게 첫 계획 받기</strong><small>{demoMode?"질문 3개를 확인한 뒤 팀 홈에 예시 계획 초안을 만들어 둬요. 마음에 안 들면 넣지 않아도 돼요.":"세 가지 질문을 바탕으로 팀 홈에서 AI 계획 초안을 받아요. 확인하고 고친 뒤 넣을 수 있어요."}</small></span></label>{!demoMode&&<p className="text-xs text-muted">최종 마감은 계획 생성에 사용하며, 프로젝트 설정에는 아직 저장되지 않아요.</p>}</div>:<div className="onboarding-content"><p className="text-sm text-muted">소개: {setup.description||"아직 소개를 적지 않았어요."}<br/>최종 마감: {setup.due||"미정"}</p><fieldset><legend>1. 내야 하는 결과물 <small>(여러 개)</small></legend><div className="mt-3 flex flex-wrap gap-2">{[...new Set(["발표 슬라이드","보고서","앱·사이트","영상",...setup.outputs])].map(o=><label key={o} className="choice-pill"><input type="checkbox" className="sr-only" checked={setup.outputs.includes(o)} disabled={!setup.outputs.includes(o)&&setup.outputs.length>=8} onChange={e=>setSetup(s=>({...s,outputs:e.target.checked?[...s.outputs,o]:s.outputs.filter(v=>v!==o)}))}/>{o}</label>)}</div><div className="mt-2 flex gap-2"><input aria-label="결과물 직접 쓰기" className={field} maxLength={30} value={custom} onChange={e=>setCustom(e.target.value)} placeholder="직접 쓰기"/><button type="button" className="shrink-0 text-sm text-brand" onClick={()=>{if(custom.trim()&&setup.outputs.length<8){setSetup(s=>({...s,outputs:[...new Set([...s.outputs,custom.trim()])]}));setCustom("")}}}>추가</button></div></fieldset><fieldset><legend>2. 팀원 수</legend><div className="mt-3 flex flex-wrap gap-2">{["2명","3명","4명","5명 이상"].map(n=><label className="choice-pill" key={n}><input type="radio" name="teamSize" className="sr-only" checked={setup.size===n} onChange={()=>change("size",n)}/>{n}</label>)}</div></fieldset><fieldset><legend>3. 우리 팀이 일하는 방식</legend><div className="ai-output-options">{[["full","처음에 나누고 각자","전체 단계의 작업을 미리 나눠요."],["daily","매일 보고 다음 일을 정해요","첫 단계는 자세히, 나머지는 큰 단계로 둬요."]].map(([v,title,desc])=><label className="ai-output-option" key={v}><input type="radio" name="workStyle" className="sr-only" checked={setup.style===v} onChange={()=>change("style",v)}/><strong>{title}</strong><span>{desc}</span></label>)}</div></fieldset><p className="text-xs text-muted">{demoMode?"테스트용 예시 초안이에요.":"계획 받기는 채팅·조건 추천 등과 팀 하루 AI 사용량을 공유해요."}</p></div>}
 {error&&<p role="alert" className="px-6 text-sm text-danger">{error}</p>}<footer>{step===2?<><button type="button" onClick={()=>setStep(1)}>이전</button><button type="button" onClick={()=>void finish(false)}>건너뛰고 빈 팀 홈으로</button></>:<button type="button" onClick={close}>취소</button>}<button disabled={pending} className={primary}>{pending?"만드는 중…":step===2?"계획 초안 받기":ai?"만들고 계획 받기":"프로젝트 만들기"}</button></footer>
 </fieldset></form></dialog>
}
export function hasPendingPlan(id:string){return plans.has(id)}
export function InitialPlan({projectId,people,onApplied,onVisibilityChange}:{projectId:string;people:Person[];onApplied:()=>void;onVisibilityChange?:(visible:boolean)=>void}){
 const [draft,setDraft]=useState(()=>plans.get(projectId));const [pending,setPending]=useState(false);const [stage,setStage]=useState("");const lock=useRef(false);const [error,setError]=useState("")
 const [needsConsent,setNeedsConsent]=useState(false);const [checking,setChecking]=useState(true);const [conflict,setConflict]=useState(false);const [savedText,setSavedText]=useState("");const [reload,setReload]=useState(0);const saved=useRef("")
 const base=planBase(projectId)
 function remember(next:Draft){plans.set(projectId,next);setDraft(next)}
 useEffect(()=>{onVisibilityChange?.(checking||!!draft)},[checking,!!draft,onVisibilityChange])
 useEffect(()=>{const c=new AbortController();setChecking(true);setError("");request(base+"/plan/drafts/current?kind=INITIAL",{signal:c.signal}).then(v=>{if(c.signal.aborted)return;const stored=storedDraft(v);const next={...normalizeDraft(stored.data),draft_id:stored.id,draft_version:stored.version,can_replace:stored.can_replace};saved.current=fingerprint(next);remember(next);setConflict(false);setSavedText("서버에 저장됨")}).catch(e=>{if(c.signal.aborted)return;if(e instanceof ApiError&&e.status===404){const local=plans.get(projectId);if(!local?.loaded){setDraft(local)}else{plans.delete(projectId);setDraft(undefined)}}else setError(planError(e))}).finally(()=>{if(!c.signal.aborted)setChecking(false)});return()=>c.abort()},[base,reload])
 async function generate(agree=false){
  if(lock.current||!draft||draft.can_replace===false)return
  lock.current=true;setPending(true);setError("")
  try{
   if(agree)await request("/users/me/llm-consent",{method:"PUT",body:JSON.stringify({agree:true})})
   const next=await receivePlan(projectId,draft.setup);remember(next);saved.current="";await persist(next);setNeedsConsent(false);setConflict(false);setSavedText("서버에 저장됨")
  }catch(e){setError(planError(e));setNeedsConsent(e instanceof ApiError&&e.status===403&&e.body.code==="PLAN_CONSENT_REQUIRED")}
  finally{lock.current=false;setPending(false)}
 }
 useEffect(()=>{if(!checking&&draft&&!draft.loaded&&!error)void generate()},[checking,projectId])
 async function persist(current:Draft):Promise<Draft>{
  if(current.draft_id && fingerprint(current)===saved.current)return current
  const result=storedDraft(await (current.draft_id?request:draftRequest)(base+"/plan/drafts"+(current.draft_id?"/"+current.draft_id:""),{method:current.draft_id?"PUT":"POST",body:JSON.stringify(current.draft_id?{data:draftData(current),base_version:current.draft_version}:{kind:"INITIAL",data:draftData(current)})})) as StoredDraft
  const next={...current,draft_id:result.id,draft_version:result.version,can_replace:result.can_replace??current.can_replace};saved.current=fingerprint(next);remember(next);setSavedText("서버에 저장됨");return next
 }
 useEffect(()=>{if(checking||pending||conflict||error||!draft?.loaded||fingerprint(draft)===saved.current)return;setSavedText("저장 대기 중…");const timer=setTimeout(async()=>{if(lock.current)return;lock.current=true;setPending(true);try{await persist(draft)}catch(e){setError(planError(e));setConflict(e instanceof ApiError&&e.status===409)}finally{lock.current=false;setPending(false)}},900);return()=>clearTimeout(timer)},[draft,checking,pending,conflict,error])
 useEffect(()=>{const warn=(e:BeforeUnloadEvent)=>{if(draft&&fingerprint(draft)!==saved.current){e.preventDefault();e.returnValue=""}};window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn)},[draft])
 async function discard(){if(lock.current||!draft||!confirm("이 계획 초안을 버릴까요?"))return;lock.current=true;setPending(true);try{if(draft.draft_id)await draftRequest(base+"/plan/drafts/"+draft.draft_id,{method:"DELETE"});plans.delete(projectId);setDraft(undefined);setError("")}catch(e){setError(planError(e))}finally{lock.current=false;setPending(false)}}
 async function split(phase:Phase){if(lock.current)return;if(!phase.start||!phase.end){setError("단계의 시작일과 종료일을 먼저 입력해 주세요.");return}lock.current=true;setPending(true);setError("");try{const prepared=await preparePlan(base,setStage);const result=unwrap(await request(base+"/phases/split",{method:"POST",body:JSON.stringify({title:phase.name,description:phase.description||"",start_date:phase.start,end_date:phase.end})})) as {tasks:DraftResponse["phases"][number]["tasks"];remaining_today:number;note:string;memory_refresh?:{changed:boolean;failed:boolean}};const added=result.tasks.filter(t=>!phase.tasks.some(old=>old.title===t.title)).map(t=>({id:crypto.randomUUID(),title:t.title,description:t.description,start:t.start_date,due:t.due_date,owner:"",conditions:t.criteria.join("\n")}));remember({...draft!,memory_refresh:mergePreparation(prepared,result.memory_refresh),remaining:result.remaining_today,note:result.note,phases:draft!.phases.map(p=>p.id===phase.id?{...p,tasks:[...p.tasks,...added]}:p)})}catch(e){setError(planError(e))}finally{lock.current=false;setPending(false);setStage("")}}
 if(checking)return <p role="status" className="mt-5">저장된 계획 초안을 확인하는 중…</p>
 if(!draft)return <>{error&&<p role="alert">{error}<button onClick={()=>setReload(v=>v+1)}>다시 불러오기</button></p>}<PhaseOverview projectId={projectId} people={people} onChanged={onApplied}/></>
 function update(phases:Phase[]){const next={...draft!,phases};plans.set(projectId,next);setDraft(next)}
 function editTask(phaseId:string,id:string,patch:Partial<PlanTask>){update(draft!.phases.map(p=>p.id===phaseId?{...p,tasks:p.tasks.map(t=>t.id===id?{...t,...patch}:t)}:p))}
 const count=draft.phases.reduce((n,p)=>n+p.tasks.length,0)
 async function apply(){
 if(lock.current||conflict)return
 const all=draft!.phases.flatMap(p=>p.tasks)
 if(draft!.phases.some(p=>!p.name.trim()||!p.start||!p.end||p.start>p.end)||all.some(t=>!t.title.trim()||!t.start||!t.due||t.start<dateKey(new Date())||t.start>t.due||t.due>draft!.setup.due||t.conditions.split("\n").filter(v=>v.trim()).length>20||t.conditions.split("\n").some(v=>v.trim().length>200))){setError("단계 이름·기간, 작업명·기간·완료 조건을 확인해 주세요.");return}
 lock.current=true;setPending(true);setError("")
 try{const current=await persist(draft!);await request(base+"/initial-plan",{method:"POST",body:JSON.stringify({...current,phases:current.phases.map(p=>({...p,start_date:p.start,end_date:p.end}))})});plans.delete(projectId);setDraft(undefined);onApplied()}
 catch(e){setError(planError(e));setConflict(e instanceof ApiError&&e.status===409)}finally{lock.current=false;setPending(false)}
 }

 return <section className="initial-plan"><fieldset disabled={pending||conflict}><header><h2>✦ AI 팀원 · 첫 계획 초안</h2><p>{draft.setup.size} · {draft.setup.style==="daily"?"첫 단계는 작업으로, 나머지는 큰 단계로 준비했어요.":"전체 단계에 작업을 나눴어요."} 최종 마감 {draft.setup.due||"미정"}</p><small>{demoMode?"테스트용 예시":"AI가 제안한 초안이에요. 반영 전에 내용을 확인해 주세요."}</small>{draft.note&&<p>{draft.note}</p>}{draft.memory_refresh?.changed&&<p>AI 팀원 기억을 먼저 정리했어요.</p>}{draft.memory_refresh?.failed&&<p>기억을 정리하지 못해 기존 기억으로 추천했어요.</p>}{draft.dropped? <p className="text-xs text-muted">범위 밖·중복 작업 {draft.dropped}개는 제외했어요.</p>:null}<AiTeamUsage projectId={projectId}/>{pending&&<p role="status">{stage||"처리 중이에요…"}</p>}</header>
 {draft.phases.map((phase,index)=><section className="plan-phase-card" key={phase.id}><header className="plan-phase-header"><div className="phase-heading"><b className="phase-number">{index+1}</b><strong>{phase.name.replace(/^\d+\s*[.·]\s*/,"")}</strong><span className="phase-period">{phase.start?phase.start.slice(5).replace("-","/"):"기간 미정"}{phase.end?` → ${phase.end.slice(5).replace("-","/")}`:""}{phase.start&&phase.end&&phase.end>=phase.start?` · ${Math.round((Date.parse(phase.end)-Date.parse(phase.start))/86400000)+1}일`:""}</span><small>작업 {phase.tasks.length}개</small>{phase.tasks.some(t=>!t.owner)&&<small className="phase-unassigned">담당 미정 {phase.tasks.filter(t=>!t.owner).length}</small>}{phase.tasks.some(t=>!t.conditions.trim())&&<small className="phase-unassigned">완료조건 없음 {phase.tasks.filter(t=>!t.conditions.trim()).length}</small>}{phase.description&&<p className="phase-heading-description">{phase.description}</p>}</div><div className="phase-header-actions"><button className="phase-recommend" type="button" onClick={()=>void split(phase)}>✦ AI 작업 추천</button><details className="phase-edit"><summary>이름·기간 고치기</summary><div><label>단계 이름<input value={phase.name} maxLength={80} onChange={e=>update(draft.phases.map(p=>p.id===phase.id?{...p,name:e.target.value}:p))}/></label><label>단계 설명<textarea value={phase.description||""} onChange={e=>update(draft.phases.map(p=>p.id===phase.id?{...p,description:e.target.value}:p))}/></label><label>시작<input type="date" value={phase.start||""} onChange={e=>update(draft.phases.map(p=>p.id===phase.id?{...p,start:e.target.value}:p))}/></label><label>종료<input type="date" value={phase.end||""} onChange={e=>update(draft.phases.map(p=>p.id===phase.id?{...p,end:e.target.value}:p))}/></label></div></details><button type="button" className="phase-delete" onClick={()=>update(draft.phases.filter(p=>p.id!==phase.id))}>단계 삭제</button></div></header>
 
 {phase.tasks.map(t=><div key={t.id} className="plan-task-row"><div className="plan-task-copy"><input aria-label="계획 작업명" required maxLength={100} value={t.title} onChange={e=>editTask(phase.id,t.id,{title:e.target.value})}/><details className="plan-task-description"><summary>작업 설명</summary><textarea aria-label="계획 작업 설명" value={t.description||""} onChange={e=>editTask(phase.id,t.id,{description:e.target.value})}/></details><details className="plan-task-conditions"><summary><b>완료 조건</b><span>{t.conditions.trim().split("\n").join(" · ")||"완료조건 없음"}</span></summary><ConditionRows key={`${draft.draft_id}-${t.id}-${reload}`} initial={t.conditions.split("\n")} projectId={projectId} title={t.title} onRowsChange={rows=>editTask(phase.id,t.id,{conditions:rows.join("\n")})}/></details></div><select onFocus={()=>window.dispatchEvent(new Event("project-members-refresh"))} aria-label="계획 담당자" value={t.owner} onChange={e=>editTask(phase.id,t.id,{owner:e.target.value})}><option value="">담당 미정</option>{people.map(p=><option value={p.id} key={p.id}>{p.name}</option>)}</select><details className="plan-task-dates"><summary>~ {t.due.slice(5).replace("-","/")||"마감 미정"}</summary><label>시작<input type="date" aria-label="계획 시작" value={t.start} min={dateKey(new Date())} max={t.due} onChange={e=>editTask(phase.id,t.id,{start:e.target.value})}/></label><label>마감<input type="date" aria-label="계획 마감" value={t.due} min={t.start} max={draft.setup.due} onChange={e=>editTask(phase.id,t.id,{due:e.target.value})}/></label></details><button type="button" className="plan-remove" aria-label={t.title+" 삭제"} onClick={()=>update(draft.phases.map(p=>p.id===phase.id?{...p,tasks:p.tasks.filter(v=>v.id!==t.id)}:p))}>×</button></div>)}

 <div className="plan-phase-footer"><button type="button" onClick={()=>update(draft.phases.map(p=>p.id===phase.id?{...p,tasks:[...p.tasks,{id:crypto.randomUUID(),title:"새 작업",start:dateKey(new Date()),due:draft.setup.due||dateKey(new Date()),owner:"",conditions:""}]}:p))}>＋ 작업 추가</button></div></section>)}
 <button type="button" onClick={()=>update([...draft.phases,{id:crypto.randomUUID(),name:"새 단계",description:"",start:dateKey(new Date()),end:draft.setup.due,tasks:[]}])}>＋ 단계 추가</button><p className="mt-4 text-xs text-muted">담당은 직접 골라요. 미정인 작업은 담당자를 정하지 않은 채 저장돼요. 나중에 담당자를 지정해 주세요. 조건은 한 줄에 하나씩 적어 주세요.</p>{error&&<p role="alert" className="mt-3 text-sm text-danger">{error}</p>}{needsConsent&&<div className="mt-3 rounded-lg border border-line p-3 text-sm"><p>프로젝트 이름·소개·결과물·일정·기존 작업 정보를 외부 AI에 전송해요. 개인정보는 서버에서 가립니다. 동의 후에는 화면에서 철회할 수 없어요.</p><button type="button" className={primary+" mt-3"} onClick={()=>void generate(true)}>외부 AI 전송에 동의하고 다시 받기</button></div>}<footer>{draft.can_replace!==false&&<><button type="button" onClick={()=>{if(!draft.loaded||confirm("AI에게 다시 요청하면 팀 AI 사용량을 사용해요. 성공하면 수정한 초안을 교체할까요?"))void generate()}}>{draft.loaded?"다시 만들기":"계획 다시 받기"}</button><button type="button" onClick={()=>void discard()}>안 넣을래요</button></>}<button className={primary} disabled={pending||conflict||!draft.phases.length} onClick={()=>void apply()}>{pending?"넣는 중…":`계획 넣기 (작업 ${count}개 · 단계 ${draft.phases.length}개)`}</button></footer></fieldset><p role="status" className="mt-3 text-xs text-muted">{pending?"저장·처리 중…":savedText}</p>{(conflict||error)&&<button type="button" className="mt-3 text-brand" onClick={()=>{if(confirm("수정 중인 초안을 서버의 최신 내용으로 바꿀까요?"))setReload(v=>v+1)}}>최신 초안 다시 불러오기</button>}</section>
}
