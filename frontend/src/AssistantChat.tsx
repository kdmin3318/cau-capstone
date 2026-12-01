import AiTeamUsage from "./AiTeamUsage"
import PlanRevision from "./PlanRevision"
import type { Person } from "./people"
import { personName } from "./people"
import { useEffect, useRef, useState } from "react"

import { request, unwrap, ApiError } from "./api"

import { navigate } from "./router"

export type AssistantOverview = {
  available: boolean
  subtitle: string
  remaining_today: number
  suggestions: string[]
  unavailable_message?: string
  notice: string
}

type Source = {
 type: string
 label: string
 task_id?: number | string
}

export type AssistantMessage = {
  id: number
  question: string
  answer: {
    answer: string
    advice?: string
    memory_update?: {summary:string;lines:string[];version:number;undone:boolean} | null
    quote?: {
 text: string
 source: Source
} | null
    sources: Source[]
    tasks: {
      id: number | string
      title: string
      due_label: string
      assignees: { name: string; withdrawn?: boolean }[]
    }[]
  } | null
}

export const projectApi = (id: string) => "/projects/" + encodeURIComponent(id)

export default function AssistantChat({ projectId, people = [] }: { projectId: string; people?: Person[] }) {
  const [open, setOpen] = useState(false)
  const [revisionOpen,setRevisionOpen]=useState(false)

  const [overview, setOverview] = useState<AssistantOverview | null>(null)

  const [messages, setMessages] = useState<AssistantMessage[]>([])

  const [question, setQuestion] = useState("")

  const [error, setError] = useState("")

  const [busy, setBusy] = useState(false)

  const [undoing,setUndoing]=useState<number|null>(null)
  const undoLock=useRef(false)
  const [undoNotes,setUndoNotes]=useState<Record<number,string>>({})
  const [undoUnavailable,setUndoUnavailable]=useState<number[]>([])
  const lock = useRef(false)

  const bottom = useRef<HTMLDivElement>(null)

  const base = projectApi(projectId)
  const activeProject=useRef(projectId)
  activeProject.current=projectId
  const memoryChanged=()=>window.dispatchEvent(new CustomEvent("team-memory-changed",{detail:{projectId}}))
  useEffect(()=>{setMessages([]);setOverview(null);setQuestion("");setUndoNotes({});setUndoUnavailable([])},[projectId])
  async function undoMemory(message:AssistantMessage){
    if(undoLock.current||message.answer?.memory_update?.undone)return
    undoLock.current=true;setUndoing(message.id);setUndoNotes(notes=>({...notes,[message.id]:""}))
    try{
      const result=unwrap(await request(base+`/assistant/messages/${message.id}/undo-memory`,{method:"POST"})) as {undone_lines:number;memory_version:number}
      if(activeProject.current!==projectId)return
      setMessages(items=>items.map(item=>item.id===message.id&&item.answer?.memory_update?{...item,answer:{...item.answer,memory_update:{...item.answer.memory_update,undone:true}}}:item))
      setUndoNotes(notes=>({...notes,[message.id]:`${result.undone_lines}줄을 되돌렸어요. 그사이 사람이 고친 줄은 그대로 남아요.`}))
      memoryChanged()
    }catch(e){
      if(activeProject.current!==projectId)return
      const unavailable=e instanceof ApiError&&(e.status===409||e.status===404)
      if(unavailable)setUndoUnavailable(ids=>[...ids,message.id])
      setUndoNotes(notes=>({...notes,[message.id]:unavailable?"이미 되돌렸거나 사람이 수정해서 되돌릴 변경이 없어요. AI 팀원 기억를 확인해 주세요.":e instanceof Error?e.message:"되돌리지 못했어요. 다시 시도해 주세요."}))
      if(unavailable)memoryChanged()
    }finally{undoLock.current=false;setUndoing(null)}
  }

  useEffect(() => {
    if (!open) return

    const controller = new AbortController()

    setError("")

    Promise.all([
      request(base + "/assistant", { signal: controller.signal }),
      request(base + "/assistant/messages", { signal: controller.signal }),
    ])
      .then(([info, history]) => {
        if (controller.signal.aborted) return

        setOverview(unwrap(info) as AssistantOverview)

        setMessages(unwrap(history) as AssistantMessage[])
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message)
      })

    return () => controller.abort()
  }, [base, open])

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" })
  }, [messages, busy])

  async function ask() {
    const text = question.trim()

    if (!text || lock.current || !overview?.available) return

    lock.current = true
    setBusy(true)
    setError("")

    try {
      const message = unwrap(
        await request(base + "/assistant/ask", {
          method: "POST",
          body: JSON.stringify({ question: text }),
        }),
      ) as AssistantMessage

      if(activeProject.current!==projectId)return
      setMessages((old) => [...old, message])
      if(message.answer?.memory_update)memoryChanged()
      setQuestion("")

      setOverview((old) =>
        old
          ? {
              ...old,
              
            }
          : old,
      )

      try {
        setOverview(
          unwrap(await request(base + "/assistant")) as AssistantOverview,
        )
      } catch {
        /* The answer remains visible if usage refresh fails. */
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "답변을 받지 못했어요.")
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  function sourceLink(source: Source) {
    const suffix = source.task_id
      ? "/tasks/" + source.task_id
      : source.type === "MEMORY"
        ? "/memory"
        : ""

    navigate(base + suffix)
    setOpen(false)
  }

  return (
    <>
      <button
        className="assistant-launch"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        ✦ AI 팀원에게 물어보기
      </button>
      {open && (
        <aside
          className="assistant-chat"
          role="dialog"
          aria-label="AI 팀원에게 물어보기"
          onKeyDown={(e) => {
            if (e.key === "Escape") setOpen(false)
          }}
        >
          <header>
            <div>
              <h2>AI 팀원에게 물어보기</h2>
              <p>{overview?.subtitle || "AI 팀원 기억 · 작업 · 댓글 · 일정을 참고해 답해요"}</p>
            </div>
            <button aria-label="AI 질문창 닫기" onClick={() => setOpen(false)}>
              ✕
            </button>
          </header>
          <div className="assistant-plan-action"><span>대화와 AI 팀원 기억으로 계획을 다시 살펴봐요.</span><button disabled={busy} onClick={()=>setRevisionOpen(true)}>이 대화로 AI 계획 수정</button></div>
          <div className="assistant-messages">
            {!overview && !error && <p role="status">불러오는 중…</p>}
            {!messages.length && overview && (
              <p className="text-muted text-sm">
                AI 팀원에게 궁금한 내용을 물어보세요.
              </p>
            )}
            {messages.map((message) => (
              <article key={message.id} id={`assistant-message-${message.id}`}>
                <p className="assistant-question">{message.question}</p>
                {message.answer ? (
                  <div className="assistant-answer">
                    <p className="whitespace-pre-wrap">
                      {message.answer.answer}
                    </p>
                    {message.answer.advice?.trim()&&<section className="assistant-advice"><h3>AI 팀원 조언</h3><p className="whitespace-pre-wrap">{message.answer.advice}</p></section>}
                    {message.answer.quote && (
                      <blockquote>{message.answer.quote.text}</blockquote>
                    )}
                    {message.answer.tasks.map((task) => (
                      <button
                        key={task.id}
                        className="assistant-task"
                        onClick={() =>
                          sourceLink({
                            type: "TASK",
                            label: task.title,
                            task_id: task.id,
                          })
                        }
                      >
                        <strong>{task.title}</strong>
                        <small>
                          {task.assignees.map((p) => personName(p)).join(" · ")} ·{" "}
                          {task.due_label}
                        </small>
                      </button>
                    ))}
                    {message.answer.memory_update && <section className="assistant-memory-update" aria-label="AI 팀원 기억 반영">
                      <p>{message.answer.memory_update.summary}</p>
                      {!!message.answer.memory_update.lines.length && <ul>{message.answer.memory_update.lines.map((line,i)=><li key={i}>{line}</li>)}</ul>}
                      <div className="mt-2 flex flex-wrap gap-3">
                        <a href={`#assistant-message-${message.id}`} onClick={e=>{e.preventDefault();document.getElementById(`assistant-message-${message.id}`)?.scrollIntoView({block:"nearest"})}}>출처 · 이 대화</a>
                        <button onClick={()=>sourceLink({type:"MEMORY",label:"AI 팀원 기억"})}>AI 팀원 기억 보기</button>
                        {message.answer.memory_update.undone ? <span>되돌림 완료</span> : !undoUnavailable.includes(message.id) && <button disabled={undoing!==null} onClick={()=>void undoMemory(message)}>{undoing===message.id?"되돌리는 중…":"되돌리기"}</button>}
                      </div>
                      {undoNotes[message.id]&&<p className="mt-2" role="status">{undoNotes[message.id]}</p>}
                    </section>}
                    <div className="assistant-sources">
                      {message.answer.sources.map((source, i) => (
                        <button key={i} onClick={() => sourceLink(source)}>
                          출처 · {source.label}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <p className="text-muted text-sm">
                    답변을 만들지 못한 질문이에요.
                  </p>
                )}
              </article>
            ))}
            {busy && <p role="status">팀 기록을 확인하고 있어요…</p>}
            <div ref={bottom} />
          </div>
          <footer>
            {error && (
              <p role="alert" className="text-danger text-sm">
                {error}
              </p>
            )}
            {overview && !overview.available && (
              <p className="text-sm text-muted">
                {overview.unavailable_message ||
                  "오늘 팀 AI 사용량을 모두 사용했어요."}{" "}
                <button
                  className="text-brand"
                  onClick={() => {
                    navigate("/profile")
                    setOpen(false)
                  }}
                >
                  내 프로필
                </button>
              </p>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void ask()
              }}
            >
              <label className="sr-only" htmlFor="assistant-question">
                AI 팀원에게 질문
              </label>
              <textarea
                autoFocus
                id="assistant-question"
                maxLength={300}
                rows={2}
                value={question}
                disabled={busy}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void ask()}}}
                placeholder="AI 팀원에게 궁금한 내용을 물어보세요"
              />
              <button
                aria-label="질문 보내기"
                disabled={busy || !overview?.available || !question.trim()}
              >
                ↑
              </button>
            </form>
            <AiTeamUsage projectId={projectId}/>
          </footer>
        </aside>
      )}
      {revisionOpen&&<PlanRevision projectId={projectId} people={people} messageId={[...messages].reverse().find(m=>m.answer)?.id} onClose={()=>setRevisionOpen(false)}/>}
    </>
  )
}
