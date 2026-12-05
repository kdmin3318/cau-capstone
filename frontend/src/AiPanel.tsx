import { useEffect, useState, useRef, useId } from "react"
import { request, unwrap } from "./api"
import type { AiCheck, TaskDetailData } from "./taskApi"
const button = "rounded-xl border border-line px-4 py-2 text-sm font-bold disabled:opacity-50"
export default function AiPanel({data,busy,onPreview,inlineResults=false}:{data:TaskDetailData;busy:boolean;onPreview:()=>void;inlineResults?:boolean}) {
 const check=data.aiCheck
 return <section className="ai-panel compact-preview" aria-label="AI 미리 확인"><div className="flex flex-wrap items-center justify-between gap-3"><button title={data.ai?.available ? undefined : data.ai?.message ?? undefined} className={button} disabled={busy||!data.ai?.available} onClick={onPreview}>{busy?'확인 중…':'AI로 미리 확인하기'}</button></div>
 {check?.criteria_changed&&<p className="text-sm font-bold text-warning">다시 확인 필요 · 확인한 뒤 완료 조건이 바뀌었어요.</p>}
 {check?.status==='PENDING'?<p role="status">확인 중 · 잠시 후 새로고침해 주세요.</p>:check?.status==='FAILED'?<p role="status">AI 확인 실패 — 잠시 후 다시 확인해요</p>:check?.status==='DONE'&&!inlineResults?<ul className="space-y-3">{check.items.map((item,i)=><li key={`${item.index}-${i}`} className="rounded-xl bg-surface p-4"><p className="text-sm font-bold">{item.criterion} <span className={item.verdict==='MET'?'text-success':item.verdict==='NOT_MET'?'text-warning':'text-muted'}>{item.verdict==='MET'?'✓ 충족':item.verdict==='NOT_MET'?'미충족':'판단 불가'}</span></p>{item.feedback&&<p className="mt-2 text-sm">{item.feedback}</p>}{item.quote_verified&&item.quote&&<QuoteExcerpt key={item.quote} quote={item.quote} repeatedCriterion={check.items.slice(0,i).find(previous=>previous.quote_verified&&previous.quote?.trim()===item.quote?.trim())?.criterion}/>}</li>)}</ul>:null}
 </section>
}

export function ConditionCheckResult({item,previousItems=[]}:{item:AiCheck["items"][number];previousItems?:AiCheck["items"]}){
 return <div className="condition-ai-result"><strong className={item.verdict==="MET"?"text-success":item.verdict==="NOT_MET"?"text-warning":"text-muted"}>AI 확인 · {item.verdict==="MET"?"✓ 충족":item.verdict==="NOT_MET"?"미충족":"판단 불가"}</strong>{item.feedback&&<p>{item.feedback}</p>}{item.quote_verified&&item.quote&&<QuoteExcerpt key={item.quote} quote={item.quote} repeatedCriterion={previousItems.find(previous=>previous.quote_verified&&previous.quote?.trim()===item.quote?.trim())?.criterion}/>}</div>
}

export function ConsentSettings(){
 const [consent,setConsent]=useState<boolean|null>(null)
 const [pending,setPending]=useState(false)
 const [error,setError]=useState("")
 useEffect(()=>{const controller=new AbortController();request('/users/me',{signal:controller.signal}).then(value=>{const user=unwrap(value) as {llm_consent_at:string|null};if(!controller.signal.aborted)setConsent(!!user.llm_consent_at)}).catch(e=>{if(!controller.signal.aborted)setError(e.message)});return()=>controller.abort()},[])
 async function changeConsent(){if(pending||consent)return;setPending(true);setError("");try{const user=unwrap(await request('/users/me/llm-consent',{method:'PUT',body:JSON.stringify({agree:true})})) as {llm_consent_at:string|null};setConsent(!!user.llm_consent_at);}catch(e){setError(e instanceof Error?e.message:'동의 설정을 저장하지 못했어요.')}finally{setPending(false)}}
 return <section className="document-panel"><h2>외부 AI 전송 동의</h2> <div className="border-t border-line pt-4"><ol className="ai-notice"><li>작성한 글이 외부 AI 서비스로 전송돼요.</li><li>이름·학번 등 개인정보는 서버에서 가리고 보내며, 링크·파일 내용은 보내지 않아요.</li><li>담당자 모두가 동의해야 AI 확인을 사용할 수 있어요.</li></ol><p className="mt-2 text-xs text-muted">{consent===null?'내 동의 상태를 확인하는 중…':consent?'내 AI 전송 동의: 동의함':'내 AI 전송 동의: 동의하지 않음'}</p><button disabled={pending||consent===null||consent} className={`${button} mt-3`} onClick={()=>void changeConsent()}>{pending?'저장 중…':consent?'✓ 동의 완료':'외부 AI 전송에 동의'}</button>{error&&<p role="alert" className="mt-2 text-sm text-danger">{error}</p>}</div></section>
}

function QuoteExcerpt({quote,repeatedCriterion}:{quote:string;repeatedCriterion?:string}){
 const repeated=repeatedCriterion!==undefined
 const [expanded,setExpanded]=useState(false),[overflows,setOverflows]=useState(false),ref=useRef<HTMLQuoteElement>(null),id=useId()
 useEffect(()=>{const node=ref.current;if(!node)return;const measure=()=>{if(!expanded)setOverflows(node.scrollHeight>node.clientHeight+1)};measure();const observer=new ResizeObserver(measure);observer.observe(node);return()=>observer.disconnect()},[quote,expanded,repeated])
 return <div className="ai-quote-excerpt">{repeated&&!expanded&&<p className="ai-quote-repeat">“{repeatedCriterion}” 조건과 같은 인용</p>}<blockquote id={id} ref={ref} className={expanded?"is-expanded":repeated?"is-repeated":"is-collapsed"}>{quote}</blockquote>{(repeated||overflows||expanded)&&<button type="button" aria-expanded={expanded} aria-controls={id} onClick={()=>setExpanded(v=>!v)}>{expanded?"접기":"더 보기"}</button>}</div>
}
