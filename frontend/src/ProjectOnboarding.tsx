import { useEffect, useRef, useState } from "react"
import { createProject, request, unwrap, ApiError } from "./api"
import { demoMode } from "./demoApi"
import { dateKey } from "./schedule"
import type { Project } from "./projectStore"
import type { Person } from "./people"
type PlanTask={id:string;title:string;due:string;start:string;description?:string;owner:string;conditions:string}
type Phase={id:string;name:string;start?:string;end?:string;tasks:PlanTask[]}
type Setup={name:string;description:string;due:string;outputs:string[];size:string;style:string}
const appliedPlans=new Map<string,{setup:Setup;phases:Phase[]}>()
type Draft={setup:Setup;phases:Phase[];loaded?:boolean;note?:string;dropped?:number;remaining?:number}
const plans=new Map<string,Draft>()
const field="mt-2 w-full min-w-0 rounded-lg border border-line bg-white p-3 text-sm"
const primary="rounded-lg bg-brand px-4 py-3 text-sm font-bold text-white disabled:opacity-50"
function samplePlan(setup:Setup):Phase[]{
 const today=dateKey(new Date());const end=setup.due||today
 const make=(title:string,conditions:string):PlanTask=>({id:crypto.randomUUID(),title,start:today,due:end,owner:"",conditions})
 return [{id:crypto.randomUUID(),name:"1 · 목표와 방향 정하기",tasks:[make("프로젝트 목표 정리","목표 3개 정리"),make("요구사항과 평가 기준 확인","요구사항 목록과 출처 정리"),make("참고 자료 조사","참고 자료 3개와 출처 정리")]},{id:crypto.randomUUID(),name:"2 · 자료 조사와 제작",tasks:setup.style==="daily"?[]:[make("핵심 내용 초안 작성","핵심 내용과 근거 정리")]},{id:crypto.randomUUID(),name:"3 · 결과물 정리와 검토",tasks:setup.style==="daily"?[]:setup.outputs.map(o=>make(o+" 최종 검토","누락된 항목 확인 및 수정"))}]
}
type DraftResponse={phases:{title:string;start_date:string;end_date:string;tasks:{title:string;description?:string;start_date:string;due_date:string;criteria:string[]}[]}[];note:string;dropped:number;remaining_today:number}
async function receivePlan(projectId:string,setup:Setup):Promise<Draft>{
 if(demoMode)return {setup,phases:samplePlan(setup),loaded:true,note:"테스트용 예시 초안이에요."}
 const raw=unwrap(await request(`/projects/${encodeURIComponent(projectId)}/plan/draft`,{method:"POST",body:JSON.stringify({final_due:setup.due,outputs:setup.outputs,team_size:parseInt(setup.size,10),style:setup.style})})) as DraftResponse
 return {setup,loaded:true,note:raw.note,dropped:raw.dropped,remaining:raw.remaining_today,phases:raw.phases.map(p=>({id:crypto.randomUUID(),name:p.title,start:p.start_date,end:p.end_date,tasks:p.tasks.map(t=>({id:crypto.randomUUID(),title:t.title,description:t.description,start:t.start_date,due:t.due_date,owner:"",conditions:t.criteria.join("\n")}))}))}
}
function planError(e:unknown){
 const code=e instanceof ApiError?String(e.body.code||""):""
 const messages:Record<string,string>={PLAN_CONSENT_REQUIRED:"첫 계획을 받으려면 외부 AI 전송에 동의해 주세요.",PLAN_DAILY_LIMIT:"오늘 계획·조건 추천 횟수를 모두 사용했어요. 내일 다시 시도해 주세요.",PLAN_AI_FAILED:"계획을 만들지 못했어요. 횟수는 차감되지 않았으니 다시 시도해 주세요.",PLAN_AI_OFF:"서버의 AI 설정이 꺼져 있어요.",PLAN_DUE_PAST:"최종 마감이 지났어요.",PLAN_DUE_TOO_FAR:"최종 마감은 오늘부터 1년 이내로 정해 주세요."}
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
 {step===1?<div className="onboarding-content"><p className="text-sm text-muted">프로젝트를 만든 후 팀원을 초대할 수 있어요.</p><label>프로젝트 이름 *<input autoFocus required maxLength={60} value={setup.name} onChange={e=>change("name",e.target.value)} className={field} placeholder="예: 마케팅원론 팀플"/></label><label>프로젝트 소개 <span className="text-xs text-brand">AI 팀원이 읽어요</span><textarea rows={3} maxLength={300} value={setup.description} onChange={e=>change("description",e.target.value)} className={field} placeholder="무엇을, 언제까지, 어떤 결과물로 내는지 적어 주세요."/></label><label>최종 마감<input type="date" required={ai} min={dateKey(new Date())} max={dateKey(new Date(new Date().getFullYear()+1,new Date().getMonth(),new Date().getDate()))} value={setup.due} onChange={e=>change("due",e.target.value)} className={field}/></label><label className="onboarding-ai"><input type="checkbox" checked={ai} onChange={e=>setAi(e.target.checked)}/><span><strong>✦ AI 팀원에게 첫 계획 받기</strong><small>{demoMode?"질문 3개를 확인한 뒤 팀 홈에 예시 계획 초안을 만들어 둬요. 마음에 안 들면 넣지 않아도 돼요.":"세 가지 질문을 바탕으로 팀 홈에서 AI 계획 초안을 받아요. 확인하고 고친 뒤 넣을 수 있어요."}</small></span></label>{!demoMode&&<p className="text-xs text-muted">최종 마감은 계획 생성에 사용하며, 프로젝트 설정에는 아직 저장되지 않아요.</p>}</div>:<div className="onboarding-content"><p className="text-sm text-muted">소개: {setup.description||"아직 소개를 적지 않았어요."}<br/>최종 마감: {setup.due||"미정"}</p><fieldset><legend>1. 내야 하는 결과물 <small>(여러 개)</small></legend><div className="mt-3 flex flex-wrap gap-2">{[...new Set(["발표 슬라이드","보고서","앱·사이트","영상",...setup.outputs])].map(o=><label key={o} className="choice-pill"><input type="checkbox" className="sr-only" checked={setup.outputs.includes(o)} disabled={!setup.outputs.includes(o)&&setup.outputs.length>=8} onChange={e=>setSetup(s=>({...s,outputs:e.target.checked?[...s.outputs,o]:s.outputs.filter(v=>v!==o)}))}/>{o}</label>)}</div><div className="mt-2 flex gap-2"><input aria-label="결과물 직접 쓰기" className={field} maxLength={30} value={custom} onChange={e=>setCustom(e.target.value)} placeholder="직접 쓰기"/><button type="button" className="shrink-0 text-sm text-brand" onClick={()=>{if(custom.trim()&&setup.outputs.length<8){setSetup(s=>({...s,outputs:[...new Set([...s.outputs,custom.trim()])]}));setCustom("")}}}>추가</button></div></fieldset><fieldset><legend>2. 팀원 수</legend><div className="mt-3 flex flex-wrap gap-2">{["2명","3명","4명","5명 이상"].map(n=><label className="choice-pill" key={n}><input type="radio" name="teamSize" className="sr-only" checked={setup.size===n} onChange={()=>change("size",n)}/>{n}</label>)}</div></fieldset><fieldset><legend>3. 우리 팀이 일하는 방식</legend><div className="ai-output-options">{[["full","처음에 나누고 각자","전체 단계의 작업을 미리 나눠요."],["daily","매일 보고 다음 일을 정해요","첫 단계는 자세히, 나머지는 큰 단계로 둬요."]].map(([v,title,desc])=><label className="ai-output-option" key={v}><input type="radio" name="workStyle" className="sr-only" checked={setup.style===v} onChange={()=>change("style",v)}/><strong>{title}</strong><span>{desc}</span></label>)}</div></fieldset><p className="text-xs text-muted">{demoMode?"테스트용 예시 초안이에요.":"계획 받기는 완료 조건 추천과 하루 사용 횟수를 공유해요."}</p></div>}
 {error&&<p role="alert" className="px-6 text-sm text-danger">{error}</p>}<footer>{step===2?<><button type="button" onClick={()=>setStep(1)}>이전</button><button type="button" onClick={()=>void finish(false)}>건너뛰고 빈 팀 홈으로</button></>:<button type="button" onClick={close}>취소</button>}<button disabled={pending} className={primary}>{pending?"만드는 중…":step===2?"계획 초안 받기":ai?"만들고 계획 받기":"프로젝트 만들기"}</button></footer>
 </fieldset></form></dialog>
}
export function InitialPlan({projectId,people,onApplied}:{projectId:string;people:Person[];onApplied:()=>void}){
 const [draft,setDraft]=useState(()=>plans.get(projectId));const [pending,setPending]=useState(false);const lock=useRef(false);const [error,setError]=useState("")
 const [needsConsent,setNeedsConsent]=useState(false)
 async function generate(agree=false){
  if(lock.current||!draft)return
  lock.current=true;setPending(true);setError("")
  try{
   if(agree)await request("/users/me/llm-consent",{method:"PUT",body:JSON.stringify({agree:true})})
   const next=await receivePlan(projectId,draft.setup);plans.set(projectId,next);setDraft(next);setNeedsConsent(false)
  }catch(e){setError(planError(e));setNeedsConsent(e instanceof ApiError&&e.status===403&&e.body.code==="PLAN_CONSENT_REQUIRED")}
  finally{lock.current=false;setPending(false)}
 }
 useEffect(()=>{if(draft&&!draft.loaded)void generate()},[projectId])

 if(!draft){const applied=appliedPlans.get(projectId);return applied?<section className="mt-6 rounded-xl border border-line p-4 text-sm"><strong>프로젝트 계획</strong><p className="mt-2 text-xs text-muted">최종 마감 {applied.setup.due||"미정"} · {applied.setup.size} · {applied.setup.style==="daily"?"매일 보고 다음 일 정하기":"처음에 나누고 각자"}</p><div className="mt-3 flex flex-wrap gap-2">{applied.phases.map(p=><span key={p.id} className="rounded-lg bg-brand-soft px-3 py-2 text-xs text-brand">{p.name} · {p.tasks.length?`작업 ${p.tasks.length}개`:"큰 단계"}</span>)}</div></section>:null}
 function update(phases:Phase[]){const next={...draft!,phases};plans.set(projectId,next);setDraft(next)}
 function editTask(phaseId:string,id:string,patch:Partial<PlanTask>){update(draft!.phases.map(p=>p.id===phaseId?{...p,tasks:p.tasks.map(t=>t.id===id?{...t,...patch}:t)}:p))}
 const count=draft.phases.reduce((n,p)=>n+p.tasks.length,0)
 async function apply(){if(lock.current)return;const all=draft!.phases.flatMap(p=>p.tasks);if(all.some(t=>!t.title.trim()||!t.start||!t.due||t.start<dateKey(new Date())||t.start>t.due||t.due>draft!.setup.due||t.conditions.split("\n").filter(v=>v.trim()).length>20||t.conditions.split("\n").some(v=>v.trim().length>200))){setError("작업명·기간·완료 조건을 확인해 주세요. 조건은 최대 20줄, 한 줄 200자예요.");return}lock.current=true;setPending(true);setError("");try{await request(`/projects/${encodeURIComponent(projectId)}/initial-plan`,{method:"POST",body:JSON.stringify(draft)});appliedPlans.set(projectId,draft!);plans.delete(projectId);setDraft(undefined);onApplied()}catch(e){setError(e instanceof Error?e.message:"계획을 넣지 못했어요.")}finally{lock.current=false;setPending(false)}}
 return <section className="initial-plan"><fieldset disabled={pending}><header><h2>✦ AI 팀원 · 첫 계획 초안</h2><p>{draft.setup.size} · {draft.setup.style==="daily"?"첫 단계는 작업으로, 나머지는 큰 단계로 준비했어요.":"전체 단계에 작업을 나눴어요."} 최종 마감 {draft.setup.due||"미정"}</p><small>{demoMode?"테스트용 예시":"AI가 제안한 초안이에요. 반영 전에 내용을 확인해 주세요."}</small>{draft.note&&<p>{draft.note}</p>}{draft.dropped? <p className="text-xs text-muted">범위 밖·중복 작업 {draft.dropped}개는 제외했어요.</p>:null}{draft.remaining!==undefined&&<p className="text-xs text-muted">오늘 계획·조건 추천 {draft.remaining}회 남음</p>}{pending&&<p role="status">처리 중이에요…</p>}</header>
 {draft.phases.map(phase=><section className="initial-phase" key={phase.id}><div className="flex items-center gap-3"><input aria-label="단계 이름" className="min-w-0 flex-1 font-bold" maxLength={80} value={phase.name} onChange={e=>update(draft.phases.map(p=>p.id===phase.id?{...p,name:e.target.value}:p))}/><button type="button" aria-label={phase.name+" 삭제"} onClick={()=>update(draft.phases.filter(p=>p.id!==phase.id))}>단계 삭제</button></div>{!phase.tasks.length&&<p className="my-4 text-sm text-muted">큰 단계 · 구체적인 작업은 나중에 추가해요.</p>}{phase.tasks.map(t=><div key={t.id} className="initial-task"><div><input aria-label="계획 작업명" required maxLength={100} value={t.title} onChange={e=>editTask(phase.id,t.id,{title:e.target.value})}/><textarea aria-label="계획 완료 조건" rows={3} maxLength={4020} value={t.conditions} onChange={e=>editTask(phase.id,t.id,{conditions:e.target.value})}/></div><select aria-label="계획 담당자" value={t.owner} onChange={e=>editTask(phase.id,t.id,{owner:e.target.value})}><option value="">미정</option>{people.map(p=><option value={p.id} key={p.id}>{p.name}</option>)}</select><div><label className="text-xs text-muted">시작<input type="date" aria-label="계획 시작" value={t.start} min={dateKey(new Date())} max={t.due} onChange={e=>editTask(phase.id,t.id,{start:e.target.value})}/></label><label className="text-xs text-muted">마감<input type="date" aria-label="계획 마감" value={t.due} min={dateKey(new Date())} max={draft.setup.due} onChange={e=>editTask(phase.id,t.id,{due:e.target.value})}/></label></div><button type="button" aria-label={t.title+" 삭제"} onClick={()=>update(draft.phases.map(p=>p.id===phase.id?{...p,tasks:p.tasks.filter(v=>v.id!==t.id)}:p))}>✕</button></div>)}<button type="button" onClick={()=>update(draft.phases.map(p=>p.id===phase.id?{...p,tasks:[...p.tasks,{id:crypto.randomUUID(),title:"새 작업",start:dateKey(new Date()),due:draft.setup.due||dateKey(new Date()),owner:"",conditions:""}]}:p))}>＋ 작업 추가</button></section>)}
 <button type="button" onClick={()=>update([...draft.phases,{id:crypto.randomUUID(),name:"새 단계",tasks:[]}])}>＋ 단계 추가</button><p className="mt-4 text-xs text-muted">담당은 직접 골라요. 미정으로 넣으면 계획을 넣는 사람이 담당자로 지정돼요. 조건은 한 줄에 하나씩 적어 주세요.</p>{error&&<p role="alert" className="mt-3 text-sm text-danger">{error}</p>}{needsConsent&&<div className="mt-3 rounded-lg border border-line p-3 text-sm"><p>프로젝트 이름·소개·결과물·일정·기존 작업 정보를 외부 AI에 전송해요. 개인정보는 서버에서 가립니다. 동의는 내 프로필에서 철회할 수 있어요.</p><button type="button" className={primary+" mt-3"} onClick={()=>void generate(true)}>외부 AI 전송에 동의하고 다시 받기</button></div>}<footer><button type="button" onClick={()=>{if(!draft.loaded||confirm("AI에게 다시 요청하면 하루 사용 횟수를 사용해요. 성공하면 수정한 초안을 교체할까요?"))void generate()}}>{draft.loaded?"다시 만들기":"계획 다시 받기"}</button><button type="button" onClick={()=>{if(confirm("이 계획 초안을 넣지 않을까요?")){plans.delete(projectId);setDraft(undefined)}}}>안 넣을래요</button><button className={primary} disabled={pending||!count} onClick={()=>void apply()}>{pending?"넣는 중…":`계획 넣기 (작업 ${count}개)`}</button></footer></fieldset></section>
}
