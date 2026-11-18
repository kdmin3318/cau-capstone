import { demoMode } from "./demoApi"
import AiDeliverableResult from "./AiDeliverableResult"
import { useState } from "react"
import type { Task } from "./TeamPlan"
import { navigate } from "./router"
function DemoDeliverablePreview({task,projectId,projectName,onBack}:{task:Task;projectId:string;projectName:string;onBack:()=>void}) {
 const assignment=task.aiAssignment!
 const [format,setFormat]=useState(assignment.formats[0])
 const sources=assignment.sources||[]
 const confirmed=sources.filter(s=>s.confirmed).length
 return <main className="ai-deliverable">
 <button onClick={onBack} className="text-sm text-muted">← {projectName} / 팀 홈</button>
 <header><h1>{task.title}</h1><span className="ai-preview-tag">구성 미리보기</span><p>✦ AI 팀원 담당 · 결과물 {assignment.formats.map(f=>f==="PPT"?"발표 초안 (pptx)":"보고서 취합본").join(", ")}</p></header>
 <div className="ai-deliverable-grid"><div className="min-w-0"><div className="ai-preview-notice"><strong>✦ AI 팀원</strong><p>선택한 자료 {sources.length}개로 구성한 미리보기예요. 아직 실제 내용은 생성되지 않았어요.</p></div>
 <section className="ai-preview-paper"><div className="ai-preview-toolbar"><div>{assignment.formats.map(f=><button key={f} aria-pressed={format===f} onClick={()=>setFormat(f)}>{f==="PPT"?"발표 초안 (pptx)":"보고서 취합본"}</button>)}</div><span>파일 생성 준비 중</span></div><h2>{projectName} · {format==="PPT"?"발표 초안":"보고서"}</h2>
 {sources.map((source,i)=><section key={source.kind+source.id} className={format==="PPT"?"ai-preview-slide":"ai-preview-section"}><div className="flex flex-wrap items-center gap-2"><h3>{i+1}. {source.title}</h3>{source.kind==="TASK"?<button className="ai-source-link" onClick={()=>navigate(`/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(source.id)}`)}>출처 · {source.owner||"작업 보기"} ↗</button>:<span className="ai-source-link">출처 · 첨부 보고서</span>}</div><div className={"ai-preview-placeholder "+(source.confirmed?"is-ready":"")}><strong>{source.kind==="FILE"?"첨부 자료 · 내용 추출 대기":source.confirmed?"확인된 작업 · 취합 대기":"아직 확인 전 · 빈칸"}</strong><p>{source.confirmed?"서버 연결 후 이 작업의 내용을 정리해 넣어요.":"검토된 내용을 바탕으로 채울 자리예요."}</p></div>{format==="PPT"&&<p className="ai-speaker-note">발표 노트 · 생성 후 표시돼요</p>}</section>)}
 <footer>내용의 출처는 각 작업과 첨부 자료에 남아요. 생성된 초안은 팀원이 확인하고 다듬어요.</footer></section></div>
 <aside><section className="document-panel"><h2>합칠 작업·자료 <span className="float-right text-violet-700">{confirmed} / {sources.length} 확인됨</span></h2><div className="ai-source-progress"><span style={{width:`${sources.length?confirmed/sources.length*100:0}%`}}/></div><ul>{sources.map(s=><li key={s.kind+s.id}><span>{s.confirmed?"✓":"○"} {s.title}</span><small>{s.kind==="FILE"?"첨부 자료":s.confirmed?"확인됨":"확인 전"}</small></li>)}</ul></section><section className="document-panel"><h2>최근 활동</h2><p className="mt-3 text-xs text-muted">AI 팀원에게 결과물 구성을 요청했어요.</p><p className="mt-2 text-xs text-muted">실제 생성 기록은 아직 없어요.</p></section></aside></div></main>
}

export default function AiDeliverablePreview(props:Parameters<typeof DemoDeliverablePreview>[0]){return demoMode?<DemoDeliverablePreview {...props}/>:<AiDeliverableResult {...props}/> }
