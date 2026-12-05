import {criteriaCheckAction} from "./criteriaActivity"
import ActivityTimeline, {activityDay} from "./ActivityTimeline"
import { useEffect, useState } from "react"
import { request, unwrap, listActivity, type ActivityItem } from "./api"
import { personName } from "./people"
import { navigate } from "./router"
import KnowledgeMarkdown from "./KnowledgeMarkdown"
import type { RecordItem } from "./TeamKnowledge"

export const activityLabels: Record<string,string> = {TASK_CREATED:"작업 생성",TASK_EDITED:"작업 정보 수정",TASK_DELETED:"작업 삭제",STATUS_CHANGED:"상태 변경",BODY_EDITED:"본문 수정",COMMENT_ADDED:"댓글 작성",COMMENT_EDITED:"댓글 수정",COMMENT_DELETED:"댓글 삭제",FILE_UPLOADED:"파일 첨부",FILE_DELETED:"파일 삭제",LINK_ADDED:"링크 추가",LINK_DELETED:"링크 삭제",MEMBER_JOINED:"팀 참여",MEMBER_LEFT:"팀 나감"}
const fields: Record<string,string>={title:"작업명",description:"설명",assignees:"담당자",start_date:"시작일",due_date:"마감",completion_criteria:"완료 조건",deliverable_type:"결과물 형태"}
const states: Record<string,string>={NOT_STARTED:"시작 전",DRAFTING:"작성 중",SUBMITTED:"제출됨",COMPLETED:"완료",MISSED:"미제출",SUBMITTED_PARTIAL:"제출됨(일부 미충족)",NEEDS_REVISION:"보완 필요"}
function valueText(value:unknown):string { if(value==null||value==="")return "없음";if(Array.isArray(value))return value.length?value.map(valueText).join(" · "):"없음";if(typeof value==="object")return "정보 없음";return String(value) }
function peopleText(value:unknown,fallback:unknown){return Array.isArray(value)?value.map(p=>personName(p)).join(" · ")||"담당자 없음":valueText(fallback)}
export default function ActivityDetail({item,projectId}:{item:ActivityItem;projectId:string}){
 const d=item.detail;const [version,setVersion]=useState<{content:string;previous:string|null}|null>(null);const [loading,setLoading]=useState(false);const [error,setError]=useState("")
 async function openVersion(){setLoading(true);setError("");try{setVersion(unwrap(await request(`/projects/${encodeURIComponent(projectId)}/tasks/${item.taskId}/page/revisions/${d.revision_id}`)) as {content:string;previous:string|null})}catch(e){setError(e instanceof Error?e.message:"버전을 불러오지 못했어요.")}finally{setLoading(false)}}
 let content=null
 if(criteriaCheckAction(item))content=<p>{criteriaCheckAction(item)}</p>
 else if(item.type==="TASK_EDITED"){
 const key=String(d.key??"");const from=key==="assignees"?peopleText(d.from_people,d.from):valueText(d.from);const to=key==="assignees"?peopleText(d.to_people,d.to):valueText(d.to)
 content=<p><strong>{fields[key]??String(d.field??"작업 정보")}</strong>{"from" in d || "to" in d ? <><br/><span>{from}</span> → <span>{to}</span></>:null}</p>
 }else if(item.type==="STATUS_CHANGED")content=<p>{states[String(d.from)]??valueText(d.from)} → {states[String(d.to)]??valueText(d.to)}</p>
 else if(item.type==="BODY_EDITED")content=<><p>{valueText(d.summary)}</p>{!item.taskDeleted && d.revision_id!=null && <button className="text-brand underline" disabled={loading} onClick={()=>void openVersion()}>{loading?"불러오는 중…":`버전 ${d.version??""} 보기`}</button>}</>
 else if(item.type.startsWith("COMMENT_"))content=<p>{item.type==="COMMENT_DELETED"||d.deleted===true?"삭제된 댓글":valueText(d.preview)}</p>
 else if(item.type.startsWith("FILE_"))content=<p>{valueText(d.name)}</p>
 else if(item.type.startsWith("LINK_"))content=<p>{valueText(d.title||d.url)}</p>
 return <div className="activity-detail mt-1 whitespace-pre-wrap break-words text-xs text-muted">{content}{error&&<p role="alert" className="text-danger">{error}</p>}{version&&<section className="activity-version rounded-lg border border-line bg-white p-3"><div className="flex justify-between"><strong>본문 버전 {String(d.version??"")}</strong><button onClick={()=>setVersion(null)}>닫기</button></div><details open><summary>이 버전 본문</summary><KnowledgeMarkdown value={version.content} label="이 버전 본문"/></details><details><summary>직전 본문</summary>{version.previous===null?<p>직전 버전이 없어요.</p>:<KnowledgeMarkdown value={version.previous} label="직전 본문"/>}</details></section>}</div>
}
export function TaskRecentActivity({projectId,taskId,refreshKey}:{projectId:string;taskId:string;refreshKey:unknown}){
 const [expanded,setExpanded]=useState(false);const [items,setItems]=useState<ActivityItem[]>([]);const [error,setError]=useState("");const [busy,setBusy]=useState(true);const [more,setMore]=useState(false);const [retry,setRetry]=useState(0)
 useEffect(()=>{const c=new AbortController();setBusy(true);setError("");setItems([]);setExpanded(false);listActivity(projectId,undefined,c.signal,{taskId,limit:3}).then(list=>{if(!c.signal.aborted){setItems(list);setMore(list.length===3)}}).catch(e=>{if(!c.signal.aborted)setError(e.message)}).finally(()=>{if(!c.signal.aborted)setBusy(false)});return()=>c.abort()},[projectId,taskId,refreshKey,retry])
 async function loadMore(){setExpanded(true);if(busy||!items.length)return;setBusy(true);setError("");try{const next=await listActivity(projectId,items[items.length-1].at,undefined,{taskId,limit:20});setItems(old=>[...old,...next]);setMore(next.length===20)}catch(e){setError(e instanceof Error?e.message:"불러오지 못했어요.")}finally{setBusy(false)}}
 const shown=expanded?items:items.slice(0,3)
 return <section className="document-panel activity-timeline"><header><h2>최근 활동</h2><span>{items.length}{more?"+":""}건</span></header>{error&&<p role="alert">{error} <button onClick={()=>setRetry(v=>v+1)}>다시 불러오기</button></p>}<ul>{shown.map((item,i)=><li key={`${item.type}-${item.at}-${i}`}>{(i===0||activityDay(shown[i-1].at)!==activityDay(item.at))&&<h3 className="activity-day">{activityDay(item.at)}</h3>}<ActivityTimeline item={item} projectId={projectId}/></li>)}</ul>{busy?<p role="status">불러오는 중…</p>:!items.length&&!error?<p className="mt-2 text-xs text-muted">최근 작업 활동이 없어요.</p>:null}{!expanded&&items.length>3?<button className="activity-more" onClick={()=>setExpanded(true)}>이전 활동 {items.length-3}건{more?" 이상":""} 더 보기</button>:more&&<button disabled={busy} className="activity-more" onClick={()=>void loadMore()}>이전 활동 더 보기</button>}{expanded&&<button className="activity-more" onClick={()=>setExpanded(false)}>접기</button>}</section>
}
export function RelatedRecords({projectId,taskId}:{projectId:string;taskId:string}){
 const [data,setData]=useState<{items:RecordItem[];total:number}|null>(null);const [error,setError]=useState("");const [retry,setRetry]=useState(0)
 useEffect(()=>{const c=new AbortController();setData(null);setError("");request(`/projects/${encodeURIComponent(projectId)}/records?task_id=${encodeURIComponent(taskId)}&limit=3`,{signal:c.signal}).then(v=>{if(!c.signal.aborted)setData(unwrap(v) as {items:RecordItem[];total:number})}).catch(e=>{if(!c.signal.aborted)setError(e.message)});return()=>c.abort()},[projectId,taskId,retry])
 return <section className="task-links"><div className="flex items-center justify-between"><h2>관련 기록{data&&` ${data.total??data.items.length}개`}</h2>{!!data?.items.length&&<button className="text-sm text-brand" onClick={()=>navigate(`/projects/${encodeURIComponent(projectId)}/records?task_id=${encodeURIComponent(taskId)}`)}>전체 보기</button>}</div>{error?<p role="alert">{error} <button onClick={()=>setRetry(v=>v+1)}>다시 불러오기</button></p>:!data?<p>불러오는 중…</p>:data.items.length?<ul className="mt-3 space-y-2">{data.items.slice(0,3).map(record=><li key={record.id}><button className="text-brand" onClick={()=>navigate(`/projects/${encodeURIComponent(projectId)}/records/${record.id}`)}>{record.title}</button><small className="ml-2 text-muted">{record.occurred_on}{record.created_by&&` · ${personName(record.created_by)}`}</small></li>)}</ul>:<p className="mt-3 text-sm text-muted">연결된 기록이 없어요.</p>}</section>
}
