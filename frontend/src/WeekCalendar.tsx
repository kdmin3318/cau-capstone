import { displayStatus, statusColor } from "./TaskStatusBadge"
import type { Task } from "./TeamPlan"
import { dateKey, taskDates } from "./schedule"

export default function WeekCalendar({week,month,today,tasks,onOpen,onAdd}:{week:Date[];month:number;today:string;tasks:Task[];onOpen:(id:string|number)=>void;onAdd:(date:string)=>void}) {
  const keys=week.map(dateKey)
  const lanes:number[]=[]
  const segments=tasks.flatMap(task=>{
    const range=taskDates(task,today)
    const matching=keys.map((key,index)=>key>=range.start && key<=range.due ? index : -1).filter(index=>index>=0)
    if(!matching.length)return []
    return [{task,start:matching[0],end:matching[matching.length-1],before:range.start<keys[0],after:range.due>keys[6]}]
  }).sort((a,b)=>a.start-b.start || b.end-a.end || String(a.task.id).localeCompare(String(b.task.id))).map(segment=>{
    let row=lanes.findIndex(end=>end<segment.start)
    if(row<0){row=lanes.length;lanes.push(segment.end)}else lanes[row]=segment.end
    return {...segment,row}
  })

  return <section className="border-b border-line last:border-b-0" aria-label={`${keys[0]} 주간 일정`}>
    <div className="month-dates">{week.map((day,index) =>
      <button key={keys[index]} data-outside={day.getMonth()!==month} aria-current={keys[index]===today ? "date" : undefined} onClick={() => onAdd(keys[index])} aria-label={`${keys[index]} 작업 추가`}><span>{day.getDate()}</span></button>
    )}</div>
    <div className="month-events relative grid grid-cols-7" style={{gridTemplateRows:`repeat(${Math.max(lanes.length,1)}, 22px)`}}>
      {keys.map((key,index)=><div aria-hidden="true" key={key} style={{gridColumn:index+1,gridRow:`1 / ${Math.max(lanes.length,1)+1}`}} className={`pointer-events-none border-r border-line last:border-0 ${key===today?"bg-brand-soft/30":""}`}/>)}
      {segments.map(({task,start,end,row,before,after})=><button key={task.id} data-task-id={task.id} data-continues-before={before} data-continues-after={after} onClick={()=>onOpen(task.id)} style={{gridColumn:`${start+1} / ${end+2}`,gridRow:row+1}} title={`${task.title} · ${task.aiAssignment?"AI 팀원":task.owner} · ${task.start} ~ ${task.due} · ${displayStatus(task.status)}`} aria-label={`${task.title}, ${task.aiAssignment?"AI 팀원, ":""}${displayStatus(task.status)}${task.flags?.includes("LATE")?", 지각":""}${before?", 이전 주에서 이어짐":""}${after?", 다음 주로 이어짐":""}`} className={`z-10 mx-1 flex min-w-0 items-center gap-2 rounded-lg border px-3 text-left text-xs font-bold transition hover:brightness-95 ${task.aiAssignment?"status-ai-task":statusColor(task.status)}`}><span className="shrink-0">{before?"←":""}</span>{task.aiAssignment&&<span className="shrink-0" aria-hidden="true">✦ AI</span>}<span className="truncate">{task.title}</span>{task.flags?.includes("LATE") && <span className="shrink-0 rounded bg-warning-soft px-1 text-warning">지각</span>}<span className="ml-auto shrink-0">{after?"→":""}</span></button>)}

    </div>
  </section>
}
