import type { Task } from "./TeamPlan"
import { dateKey, taskDates } from "./schedule"

export default function WeekCalendar({week,today,tasks,onOpen,onAdd}:{week:Date[];today:string;tasks:Task[];onOpen:(id:string|number)=>void;onAdd:(date:string)=>void}) {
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
  const colors:Record<string,string>={"완료":"bg-success-soft text-success border-success/20","보완 필요":"bg-warning-soft text-warning border-warning/20","제출됨(일부 미충족)":"bg-warning-soft text-warning border-warning/20","작성 중":"bg-brand-soft text-brand border-brand/20","시작 전":"bg-surface text-muted border-line","제출됨":"bg-success-soft text-success border-success/20","미제출":"bg-danger-soft text-danger border-danger/20"}
  return <section className="border-b border-line last:border-b-0" aria-label={`${keys[0]} 주간 일정`}>
    <div className="grid grid-cols-7">{week.map((day,index)=><div key={keys[index]} className={`flex items-center justify-between border-r border-line px-3 py-3 last:border-r-0 ${keys[index]===today?"bg-brand-soft/40":""}`}><span className={`text-xs font-bold ${index>=5?"text-danger":"text-muted"}`}>{["월","화","수","목","금","토","일"][index]}</span><button onClick={() => onAdd(keys[index])} aria-label={`${keys[index]} 작업 추가`} className={`rounded-full px-2 py-1 text-sm font-bold ${keys[index]===today?"bg-brand text-white":"text-ink"}`}>{day.getMonth()+1}/{day.getDate()}</button></div>)}</div>
    <div className="relative grid grid-cols-7 gap-y-2 py-3" style={{gridTemplateRows:`repeat(${Math.max(lanes.length,2)}, 36px)`}}>
      {keys.map((key,index)=><div aria-hidden="true" key={key} style={{gridColumn:index+1,gridRow:`1 / ${Math.max(lanes.length,2)+1}`}} className={`pointer-events-none border-r border-line last:border-0 ${key===today?"bg-brand-soft/30":""}`}/>)}
      {segments.map(({task,start,end,row,before,after})=><button key={task.id} data-task-id={task.id} data-continues-before={before} data-continues-after={after} onClick={()=>onOpen(task.id)} style={{gridColumn:`${start+1} / ${end+2}`,gridRow:row+1}} title={`${task.title} · ${task.owner} · ${task.start} ~ ${task.due} · ${task.status}`} aria-label={`${task.title}, ${task.status}${task.flags?.includes("LATE")?", 지각":""}${before?", 이전 주에서 이어짐":""}${after?", 다음 주로 이어짐":""}`} className={`z-10 mx-1 flex min-w-0 items-center gap-2 rounded-lg border px-3 text-left text-xs font-bold transition hover:brightness-95 ${colors[task.status] || "bg-surface text-ink border-line"}`}><span className="shrink-0">{before?"←":""}</span><span className="truncate">{task.title}</span>{task.flags?.includes("LATE") && <span className="shrink-0 rounded bg-warning-soft px-1 text-warning">지각</span>}<span className="ml-auto shrink-0">{after?"→":""}</span></button>)}
      {!segments.length && <p style={{gridColumn:"1 / 8",gridRow:"1 / 3"}} className="z-10 m-auto py-5 text-sm text-muted">이 주에 예정된 작업이 없어요.</p>}
    </div>
  </section>
}
