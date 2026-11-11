import { useEffect, useState } from "react"

const koreaToday = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" })
const dayNumber = (date: string) => /^\d{4}-\d{2}-\d{2}$/.test(date) ? Date.parse(`${date}T00:00:00+09:00`) / 86400000 : NaN

export default function TaskTimeline({ start, due }: { start: string; due: string }) {
  const [today, setToday] = useState(koreaToday)
  useEffect(() => { const timer = window.setInterval(() => setToday(koreaToday()), 60000); return () => window.clearInterval(timer) }, [])
  const first = dayNumber(start), last = dayNumber(due), current = dayNumber(today)
  if (![first, last, current].every(Number.isFinite) || last < first) return null
  const axisStart = Math.min(first, current)
  const axisEnd = Math.max(last, current)
  const location = (day: number) => axisEnd === axisStart ? 50 : (day - axisStart) / (axisEnd - axisStart) * 100
  const position = location(current)
  const hint = current < first ? `시작까지 ${first - current}일` : current > last ? `마감일로부터 ${current - last}일 경과` : current === last ? "오늘 마감" : `마감까지 ${last - current}일`
  return <section className="task-date-timeline" aria-label="작업 일정">
    <header><h2>작업 일정 <small>{Math.round(last-first)+1}일간</small></h2><span>{hint}</span></header>
    <div className="task-date-track" aria-hidden="true">
      <div className="task-date-fill" style={{ left: `${location(first)}%`, width: `${location(last)-location(first)}%` }}/>
      <i className="task-date-endpoint" style={{left:`${location(first)}%`}}/><i className="task-date-endpoint" style={{left:`${location(last)}%`}}/>
      <span className={`task-date-today ${position <= 10 ? "at-start" : position >= 90 ? "at-end" : ""}`} style={{ left: `${position}%` }}>오늘 {Number(today.slice(5,7))}/{Number(today.slice(8))}</span>
    </div>
    <div className="task-date-labels"><div><span>시작일</span><time dateTime={start}>{start.replace(/-/g, ".")}</time></div><div><span>마감일</span><time dateTime={due}>{due.replace(/-/g, ".")}</time></div></div>
    <span className="sr-only">오늘 {today}</span>
  </section>
}
