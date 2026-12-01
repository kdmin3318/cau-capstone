import {request,unwrap} from "./api"
import { personName } from "./people"
import { InitialPlan, hasPendingPlan } from "./ProjectOnboarding"
import StatusBadge, { statusStyles as statusStyle, type TaskStatus } from "./TaskStatusBadge"
import TaskPage from "./TaskPage"
import TaskEditor from "./TaskEditor"
import type { Person } from "./people"
import WeekCalendar, {phaseColor} from "./WeekCalendar"
import { useEffect, useState, useRef, type PointerEvent } from "react"

import { dateKey, getWeek, taskDates } from "./schedule"

import { listTasks } from "./taskApi"



type ResultType = "글" | "파일" | "링크" | "사진"

export type Task = {
  id: number | string

  unassigned?: boolean
  aiAssignment?: {formats:string[];instructions:string;sources?:{kind:string;id:string;title:string;confirmed?:boolean;owner?:string}[]}
  phaseNames?: string[]
  commentCount?: number
  flags?: string[]
  title: string

  permissions?: { can_edit: boolean; can_edit_due_date: boolean; can_delete: boolean }
  progressEligible?: boolean
  assignees?: Person[]
  owner: string

  avatar: string

  avatarClass: string

  start: string

  due: string

  dday: string

  resultType: ResultType

  status: TaskStatus



  uploadedBy: string

  checkpointSubmitted: boolean

  conditions: string[]

  gantt: string
}

function TeamPlan({ initialTaskId, onOpenTask, onBack, projectId, projectName, people, onInvite, members, email, isOwner, onPlanningChange }: {
  onPlanningChange?: (planning:boolean)=>void;
  initialTaskId?: string; onOpenTask: (id: string | number) => void; onBack: () => void;
  projectId: string; projectName: string; people: Person[]; onInvite: () => void;
  members: string[]; email: string; isOwner: boolean;
}) {
  const [planning,setPlanning]=useState(true)
  useEffect(()=>{onPlanningChange?.(!initialTaskId&&planning)},[planning,initialTaskId,onPlanningChange])
  const [today, setToday] = useState(() => dateKey(new Date()))
  const [monthOffset, setMonthOffset] = useState(0)
  const [tab, setTab] = useState<"calendar" | "list">("calendar")
  const [retry, setRetry] = useState(0)
  useEffect(()=>{const open=(e:Event)=>{const detail=(e as CustomEvent).detail;if(detail?.projectId===projectId)onOpenTask(detail.taskId)};window.addEventListener("phase-task-open",open);return()=>window.removeEventListener("phase-task-open",open)},[projectId,onOpenTask])
  const [phases,setPhases]=useState<{id:number;title:string;start_date:string;end_date:string}[]>([])
  const [phaseId,setPhaseId]=useState("")
  const [phaseError,setPhaseError]=useState("")
  useEffect(()=>{const c=new AbortController();setPhaseError("");request(`/projects/${encodeURIComponent(projectId)}/phases`,{signal:c.signal}).then(v=>{if(!c.signal.aborted)setPhases(unwrap(v) as typeof phases)}).catch(()=>{if(!c.signal.aborted){setPhases([]);setPhaseError("단계를 불러오지 못했어요.")}});return()=>c.abort()},[projectId,retry])
  const [personId, setPersonId] = useState("")
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [addOpen, setAddOpen] = useState(false)
  const [prefillDue, setPrefillDue] = useState("")
  const [prefillStart,setPrefillStart]=useState("")
  useEffect(()=>{const add=(e:Event)=>{const detail=(e as CustomEvent).detail;if(detail?.projectId!==projectId)return;setPrefillStart(detail.start);setPrefillDue(detail.due);setAddOpen(true)};window.addEventListener("phase-task-add",add);return()=>window.removeEventListener("phase-task-add",add)},[projectId])
  const [selection,setSelection]=useState<string[]>([])
  const drag=useRef<{start:string;end:string;pointer:number}|null>(null)
  function dateAt(e:PointerEvent<HTMLDivElement>){
    const hit=document.elementFromPoint(e.clientX,e.clientY)
    const row=hit?.closest<HTMLElement>(".deadline-week")
    if(!row||!e.currentTarget.contains(row))return null
    const dates=Array.from(row.querySelectorAll<HTMLElement>("[data-calendar-date]"))
    return dates.find(d=>{const r=d.getBoundingClientRect();return e.clientX>=r.left&&e.clientX<r.right})?.dataset.calendarDate
  }
  function selectStart(e:PointerEvent<HTMLDivElement>){
    if(e.button!==0||!(e.target as HTMLElement).closest("[data-calendar-date]"))return
    const date=dateAt(e);if(!date)return
    drag.current={start:date,end:date,pointer:e.pointerId};setSelection([date,date]);e.currentTarget.setPointerCapture(e.pointerId);e.preventDefault()
  }
  function selectMove(e:PointerEvent<HTMLDivElement>){if(!drag.current)return;const date=dateAt(e);if(date){drag.current.end=date;setSelection([drag.current.start,date].sort())}}
  function selectEnd(e:PointerEvent<HTMLDivElement>){
    const range=drag.current;if(!range||range.pointer!==e.pointerId)return
    const date=dateAt(e);drag.current=null;setSelection([])
    if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId)
    if(!date)return
    const [start,end]=[range.start,date].sort();setPrefillStart(start);setPrefillDue(end);setAddOpen(true)
  }

  const refresh = () => setRetry(value => value + 1)
  useEffect(()=>{const update=(e:Event)=>{if((e as CustomEvent).detail?.projectId===projectId)setRetry(v=>v+1)};window.addEventListener("team-plan-changed",update);return()=>window.removeEventListener("team-plan-changed",update)},[projectId])
  useEffect(() => {
    const timer = window.setInterval(() => setToday(dateKey(new Date())), 60000)
    return () => window.clearInterval(timer)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError("")
    listTasks(projectId, controller.signal).then(tasks => { if (!controller.signal.aborted) setTasks(tasks) }).catch(error => { if (!controller.signal.aborted) setError(error.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [projectId, retry])
  const choices = [...new Map([...people, ...tasks.flatMap(task => task.assignees || [])].map(person => [person.id, person])).values()]
  const calendarPhases=phases.map((p,i)=>({...p,color:phaseColor(i)})).filter(p=>!phaseId||String(p.id)===phaseId)
  const matchingPhases=(task:Task)=>task.aiAssignment?[]:phases.filter(p=>task.start<=p.end_date&&task.due>=p.start_date)
  const filtered = tasks.filter(task => (!personId || task.assignees?.some(person => person.id === personId))&&(!phaseId||matchingPhases(task).some(p=>String(p.id)===phaseId))).map(task=>({...task,phaseNames:matchingPhases(task).map(p=>p.title.replace(/^\d+\s*[.·]\s*/,""))}))
  const eligible = tasks.filter(task => task.progressEligible !== false)
  const completed = eligible.filter(task => ["제출됨", "완료", "제출됨(일부 미충족)"].includes(task.status)).length
  const progress = eligible.length ? Math.round(completed / eligible.length * 100) : 0
  const month = new Date(Number(today.slice(0,4)), Number(today.slice(5,7)) - 1 + monthOffset, 1, 12)
  const monthStart = dateKey(month)
  const lastDay = new Date(month.getFullYear(), month.getMonth()+1, 0).getDate()
  const weeks = Math.ceil(((month.getDay()+6)%7 + lastDay)/7)
  const label = `${month.getFullYear()}년 ${month.getMonth()+1}월`
  const primary = "rounded-xl bg-brand px-5 py-3 text-sm font-bold text-white hover:bg-brand-hover"
  const secondary = "rounded-xl border border-line bg-white px-4 py-3 text-sm font-bold text-brand hover:bg-brand-soft"
  if (initialTaskId) return <TaskPage key={`${projectId}/${initialTaskId}`} projectId={projectId} taskId={initialTaskId} projectName={projectName} people={people} onBack={onBack} onChanged={refresh} />
  return <div className={`team-document ${planning?"is-planning":""}`}><div className="team-document-main">
    <header className="flex flex-wrap items-end justify-between gap-5">
      <div className="min-w-0"><span className="rounded-full bg-brand-soft px-3 py-1 text-xs font-bold text-brand">{isOwner ? "조장" : "팀원"}</span><h1 className="mt-3 break-words text-3xl font-extrabold">{projectName}</h1><p className="mt-2 text-sm text-muted">우리 팀의 작업과 일정을 함께 확인해요.</p></div>
      <div className="flex gap-2"><button disabled={planning || loading || !!error} onClick={() => { setPrefillStart(""); setPrefillDue(""); setAddOpen(true) }} className={`${primary} disabled:opacity-50`}>+ 작업 추가</button><button onClick={onInvite} className={secondary}>팀원 초대</button></div>
    </header>
    <InitialPlan key={projectId} projectId={projectId} people={people} onApplied={refresh} onVisibilityChange={setPlanning}/>
    {!planning&&<><section className="team-properties">
      <div><p className="mb-3 text-xs font-bold text-muted">팀원</p><div className="flex flex-wrap gap-3">{people.map(person => <div key={person.id} className="flex items-center gap-2" title={person.email || person.name}><span className="grid size-9 place-items-center rounded-xl bg-brand-soft font-bold text-brand">{person.name.slice(0,1)}</span><span className="text-sm font-semibold">{personName(person)}</span>{person.role === "LEADER" && <span className="rounded-full bg-warning-soft px-2 py-0.5 text-xs font-bold text-warning">조장</span>}</div>)}<span className="inline-flex items-center gap-2 text-sm font-semibold text-brand"><span className="person-initial" aria-hidden="true">✦</span>AI 팀원</span>{!people.length && <span className="text-sm text-muted">팀원 정보가 제공되지 않았어요.</span>}</div></div>
      <div className="w-full sm:w-56"><p className="mb-2 flex justify-between text-sm font-bold"><span>진행률</span><span>{loading || error ? "-" : `${progress}% · ${completed}/${eligible.length}`}</span></p><div role="progressbar" aria-label="진행률" aria-valuenow={loading || error ? undefined : progress} aria-valuemin={0} aria-valuemax={100} className="h-2 overflow-hidden rounded-full bg-surface"><div style={{width:`${loading || error ? 0 : progress}%`}} className="h-full rounded-full bg-brand" /></div></div>
    </section>
    {loading ? <p role="status" className="p-8 text-muted">작업을 불러오는 중이에요…</p> : error ? <div className="p-8"><p role="alert">{error}</p><button onClick={() => setRetry(value => value+1)} className={`${secondary} mt-4`}>다시 시도</button></div> : <>{tasks.length === 0 && <section className="mt-6 rounded-card border border-dashed border-line bg-white px-5 py-14 text-center"><h2 className="text-xl font-extrabold">첫 작업을 추가해 보세요</h2><p className="mt-2 text-sm text-muted">팀원을 초대하고 함께할 일을 계획해요.</p><div className="mt-6 flex justify-center gap-2"><button onClick={() => { setPrefillStart(""); setPrefillDue(""); setAddOpen(true) }} className={primary}>작업 추가</button><button onClick={onInvite} className={secondary}>팀원 초대</button></div></section>}<section className="schedule-section">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4"><div className="schedule-switch"><h2>일정</h2><div className="flex rounded-xl bg-surface p-1">{(["calendar","list"] as const).map(value => <button key={value} aria-pressed={tab === value} onClick={() => setTab(value)} className={`rounded-lg px-5 py-2 text-sm font-bold ${tab === value ? "bg-white text-brand shadow-sm" : "text-muted"}`}>{value === "calendar" ? "달력" : "목록"}</button>)}</div></div><label className="flex items-center gap-2 text-sm font-bold">담당자<select aria-label="담당자 필터" value={personId} onChange={event => setPersonId(event.target.value)} className="max-w-52 rounded-lg border border-line bg-white p-2"><option value="">전체</option>{choices.map(person => <option key={person.id} value={person.id}>{personName(person)}</option>)}</select></label></div>
      <div className="flex flex-wrap items-center gap-2 py-2 text-sm"><label>프로젝트 단계 <select aria-label="프로젝트 단계 필터" className="max-w-64 rounded border border-line p-2" value={phaseId} onChange={e=>setPhaseId(e.target.value)}><option value="">전체 단계</option>{phases.map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</select></label><span className="text-xs text-muted">작업 기간과 겹치는 단계 기준</span>{phaseError&&<span role="alert">{phaseError}<button onClick={refresh}>다시 불러오기</button></span>}</div>
      {tab === "calendar" && <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4"><p className="text-sm font-bold">{label}</p><div className="flex flex-wrap gap-2"><button aria-label="이전 달" onClick={() => setMonthOffset(value => value-1)} className="rounded-lg border border-line px-3">←</button><button onClick={() => setMonthOffset(0)} className="rounded-lg border border-line px-3 text-sm text-brand">오늘</button><button aria-label="다음 달" onClick={() => setMonthOffset(value => value+1)} className="rounded-lg border border-line px-3">→</button></div></div>}
      {tab==="calendar"&&calendarPhases.length>0&&<div className="calendar-phase-legend" aria-label="프로젝트 단계 색상">{calendarPhases.map(p=><span key={p.id} title={`${p.start_date} → ${p.end_date}`}><i style={{background:p.color}} aria-hidden="true"/>{p.title.replace(/^\d+\s*[.·]\s*/,"")}</span>)}<span><b className="calendar-owner is-unassigned">?</b>담당 미정</span></div>}
      {!filtered.length && tab === "list" ? <p className="p-10 text-center text-muted">선택한 담당자의 작업이 없어요.</p> : tab === "calendar" ? <div className="overflow-x-auto"><div className="month-sheet" onPointerDown={selectStart} onPointerMove={selectMove} onPointerUp={selectEnd} onPointerCancel={()=>{drag.current=null;setSelection([])}} onLostPointerCapture={()=>{drag.current=null;setSelection([])}}><div className="month-days">{["월","화","수","목","금","토","일"].map(day => <span key={day}>{day}</span>)}</div>{Array.from({length:weeks},(_,index) => <WeekCalendar selection={selection} phases={calendarPhases} key={index} month={month.getMonth()} week={getWeek(monthStart,index)} today={today} tasks={filtered} onOpen={onOpenTask} onAdd={date => { setPrefillStart(date); setPrefillDue(date); setAddOpen(true) }} />)}</div></div> : <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="bg-surface text-xs text-muted"><tr>{["작업명","프로젝트 단계","담당자","시작일","마감일","상태"].map(text => <th key={text} className="px-5 py-3">{text}</th>)}</tr></thead><tbody>{[...filtered].sort((a,b)=>a.due.localeCompare(b.due)).map(task => <tr key={task.id} className={`border-t border-line ${task.aiAssignment?"ai-task-row":""}`}><td className="px-5 py-4">{task.aiAssignment&&<span className="status-ai-task mr-2 inline-flex rounded border px-2 py-1 text-xs font-bold">✦ AI 팀원</span>}<button onClick={()=>onOpenTask(task.id)} className="font-bold text-brand hover:underline">{task.title}</button>{task.unassigned&&<span className="unassigned-badge ml-2">담당 미정</span>}<span className="ml-2 text-xs text-muted">댓글 {task.commentCount ?? 0}</span></td><td className="px-5 py-4"><div className="flex flex-wrap gap-1">{task.phaseNames?.length?task.phaseNames.map(name=><span key={name} className="rounded bg-violet-50 px-2 py-1 text-xs text-violet-700">{name}</span>):"—"}</div></td><td className="px-5 py-4">{[...(task.assignees?.map(person=>personName(person))||[]),...(task.aiAssignment?["AI 팀원"]:[])].join(", ") || "담당자 없음"}</td><td className="px-5 py-4">{task.start}</td><td className="px-5 py-4">{task.due}</td><td className="px-5 py-4"><StatusBadge status={task.status} flags={task.flags}/></td></tr>)}</tbody></table></div>}
      <div className="flex flex-wrap gap-4 border-t border-line px-5 py-3 text-xs text-muted">{Object.entries(statusStyle).map(([status,style])=><span key={status} className={`rounded px-2 py-1 ${style}`}>{status}</span>)}<span className="status-ai-task rounded border px-2 py-1">✦ AI 팀원 작업</span></div>
    </section></>}
    </>} </div>{!planning&&<aside className="team-document-aside" aria-label="팀 일정 요약">
      <section className="document-panel"><h2>오늘 진행 중 · {Number(today.slice(5,7))}/{Number(today.slice(8))}</h2>
      {loading ? <p>작업을 불러오는 중이에요…</p> : error ? <p>일정을 불러오지 못했어요.</p> : <div className="today-task-list">{tasks.filter(task => { const range = taskDates(task,today); return range.start <= today && range.due >= today }).map(task => <button key={task.id} onClick={() => onOpenTask(task.id)}><span className="today-task-copy"><span>{task.title}</span>{task.unassigned&&<span className="unassigned-badge">담당 미정</span>}</span><StatusBadge status={task.status} flags={task.flags}/></button>)}{!tasks.some(task => {const range=taskDates(task,today);return range.start<=today&&range.due>=today}) && <p>오늘 예정된 작업이 없어요.</p>}</div>}</section>
    </aside>}
    {addOpen && <TaskEditor projectId={projectId} people={people} defaultStart={prefillStart} defaultDue={prefillDue} onClose={() => setAddOpen(false)} onSaved={() => { setAddOpen(false); refresh() }} />}
  </div>
}
export default TeamPlan
