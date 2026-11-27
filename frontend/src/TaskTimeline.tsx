import { useEffect, useState } from "react"

const DAY = 86400000
const koreaToday = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" })
const dayNumber = (date: string) => /^\d{4}-\d{2}-\d{2}$/.test(date) ? Date.parse(`${date}T00:00:00Z`) / DAY : NaN
const monthDay = (day: number) => { const d = new Date(day * DAY); return `${d.getUTCMonth() + 1}/${d.getUTCDate()}` }

function axisTicks(from: number, to: number) {
  const span = to - from
  const ticks: { day: number; label: string }[] = []
  if (span <= 70) {
    for (let day = Math.ceil(from); day <= to; day++) {
      const date = new Date(day * DAY)
      if (span <= 14 || date.getUTCDay() === 1) ticks.push({ day, label: span <= 14 ? String(date.getUTCDate()) : monthDay(day) })
    }
  } else {
    const date = new Date(from * DAY)
    const step = span > 400 ? Math.max(3, Math.ceil(span / 365) * 3) : 1
    for (let month = date.getUTCMonth(); ; month += step) {
      const day = Date.UTC(date.getUTCFullYear(), month, 1) / DAY
      if (day > to) break
      if (day >= from) ticks.push({ day, label: `${new Date(day * DAY).getUTCMonth() + 1}월` })
    }
  }
  return ticks
}

export default function TaskTimeline({ start, due }: { start: string; due: string }) {
  const [today, setToday] = useState(koreaToday)
  useEffect(() => { const timer = window.setInterval(() => setToday(koreaToday()), 60000); return () => window.clearInterval(timer) }, [])
  const first = dayNumber(start), last = dayNumber(due), current = dayNumber(today)
  if (![first, last, current].every(Number.isFinite) || last < first) return null
  const days = last - first + 1
  const low = Math.min(first, current), high = Math.max(last + 1, current + 1)
  const padding = Math.max((high - low) * .12, .75)
  const from = low - padding, to = high + padding
  const position = (day: number) => (day - from) / (to - from) * 100
  const left = position(first), right = position(last + 1)
  const elapsed = current < first ? 0 : Math.min(100, (current + .5 - first) / days * 100)
  const late = current > last
  const hint = current < first ? `시작까지 ${first - current}일` : late ? `마감 ${current - last}일 지남` : current === last ? "오늘 마감" : `마감까지 ${last - current}일`
  const duration = days < 14 ? `${days}일간` : days < 60 ? `${days}일간 · 약 ${Math.round(days / 7)}주` : `${days}일간 · 약 ${Math.round(days / 30)}개월`
  return <section className="task-date-timeline task-schedule" data-late={late} aria-label="작업 일정">
    <header><h2>작업 일정 <small>{duration}</small></h2><div className="task-schedule-status">{hint}{current >= first && !late && <small>기간 경과 {Math.round(elapsed)}%</small>}</div></header>
    <div className="task-schedule-axis" aria-hidden="true">
      <div className="task-schedule-pill" style={{ left: `${left}%`, width: `${right - left}%` }}><div style={{ width: `${elapsed}%` }}/><i/><i/></div>
      {axisTicks(from, to).map(tick => <div className="task-schedule-tick" key={tick.day} style={{ left: `${position(tick.day)}%` }}><i/><span>{tick.label}</span></div>)}
      <div className="task-schedule-pin" style={{ left: `clamp(44px, ${position(current + .5)}%, calc(100% - 44px))` }}><span>오늘 {monthDay(current)}</span><i/><b/></div>
    </div>
    <div className="task-schedule-dates"><div><span>시작일</span><time dateTime={start}>{start.replace(/-/g, ".")}</time></div><div><span>마감일</span><time dateTime={due}>{due.replace(/-/g, ".")}</time></div></div>
    <span className="sr-only">오늘 {today}</span>
  </section>
}
