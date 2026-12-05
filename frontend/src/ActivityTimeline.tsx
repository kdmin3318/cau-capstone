import {criteriaCheckAction} from "./criteriaActivity"
import type {ActivityItem} from "./api"
import ActivityDetail, {activityLabels} from "./ActivityDetail"
import {personName} from "./people"
const colors=["#6356cf","#328fa5","#358267","#be668c"]
function values(value:unknown):string[]{return Array.isArray(value)?value.map(v=>typeof v==="object"?personName(v):String(v)):typeof value==="string"?value.split("\n").filter(Boolean):[]}
function dayKey(date:Date){return date.toLocaleDateString("en-CA",{timeZone:"Asia/Seoul"})}
export function activityDay(at:string){const date=new Date(at),today=new Date(),yesterday=new Date(Date.now()-86400000);return dayKey(date)===dayKey(today)?"오늘":dayKey(date)===dayKey(yesterday)?"어제":date.toLocaleDateString("ko-KR",{timeZone:"Asia/Seoul",month:"long",day:"numeric"})}
export default function ActivityTimeline({item,projectId}:{item:ActivityItem;projectId:string}){
 const d=item.detail,key=String(d.key??""),actor=item.actor??"시스템",date=new Date(item.at)
 const before=values(d.from_people??d.from),after=values(d.to_people??d.to),added=after.filter(v=>!before.includes(v)),removed=before.filter(v=>!after.includes(v)),kept=after.filter(v=>before.includes(v))
 let action=activityLabels[item.type]??"작업을 변경했어요",body=null,tone="neutral"
 if(criteriaCheckAction(item)){action=criteriaCheckAction(item)!;tone="criteria"}
 else if(item.type==="TASK_CREATED")action="작업을 만들었어요"
 else if(item.type==="TASK_EDITED"&&(key==="assignees"||key==="completion_criteria")){
 const subject=key==="assignees"?"담당자를":"완료 조건을"
 action=`${subject} ${added.length&&removed.length?"바꿨어요":added.length?"추가했어요":removed.length?"삭제했어요":"수정했어요"}`;tone=key==="assignees"?"people":"criteria"
 body=<div className={key==="assignees"?"activity-chips":"activity-lines"}>{kept.map((v,i)=><span key={`k${i}`}>{v}</span>)}{added.map((v,i)=><span className="is-added" key={`a${i}`}>＋ {v}</span>)}{removed.map((v,i)=><span className="is-removed" key={`r${i}`}><span className="sr-only">삭제됨: </span>{v}</span>)}</div>
 }else if(item.type==="TASK_EDITED"&&(key==="due_date"||key==="start_date"||key==="title")){
 const delta=(Date.parse(String(d.to))-Date.parse(String(d.from)))/86400000
 const format=(v:unknown)=>{const text=String(v??"없음");return key!=="title"&&/^\d{4}-\d{2}-\d{2}$/.test(text)?new Date(text+"T00:00:00+09:00").toLocaleDateString("ko-KR",{timeZone:"Asia/Seoul",month:"numeric",day:"numeric",weekday:"short"}):text}
 action=key==="title"?"작업 이름을 바꿨어요":key==="start_date"?"시작일을 바꿨어요":delta>0?"마감을 늦췄어요":delta<0?"마감을 앞당겼어요":"마감을 바꿨어요";tone=key==="due_date"?"date":"neutral"
 body=<div className="activity-date-change"><s>{format(d.from)}</s><span>→</span><b>{format(d.to)}</b>{key==="due_date"&&Number.isFinite(delta)&&delta!==0&&<em className={delta<0?"is-earlier":""}>{Math.abs(Math.round(delta))}일 {delta>0?"늦춤":"앞당김"}</em>}</div>
 }else body=<ActivityDetail item={item} projectId={projectId}/>
 const minutes=Math.max(0,Math.floor((Date.now()-date.getTime())/60000)),time=minutes<1?"방금 전":minutes<60?`${minutes}분 전`:minutes<1440?`${Math.floor(minutes/60)}시간 전`:date.toLocaleDateString("ko-KR",{timeZone:"Asia/Seoul",month:"long",day:"numeric"})
 return <div className={`activity-timeline-row tone-${tone}`}><div className="activity-avatar" style={{background:colors[actor.charCodeAt(0)%colors.length]}} aria-hidden="true">{actor[0]}<i/></div><div className="activity-timeline-content"><p><strong>{actor}</strong>{item.actor?"님이 ":" · "}{action}</p><time dateTime={item.at} title={date.toLocaleString("ko-KR",{timeZone:"Asia/Seoul"})}>{time}</time>{body&&<div className="activity-change">{body}</div>}</div></div>
}
