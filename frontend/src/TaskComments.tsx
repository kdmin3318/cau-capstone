import { personName } from "./people"
import { useEffect, useRef, useState } from "react"
import { request, unwrap } from "./api"
type Comment = { id: number | string; author: { user_id: number; name: string; withdrawn?: boolean }; body: string | null; deleted: boolean; created_at: string; edited_at: string | null; can_edit: boolean; can_delete: boolean }
const button = "rounded-lg border border-line px-3 py-2 text-xs font-bold disabled:opacity-50"
export default function TaskComments({path,count,onCountChange}:{path:string;count:number;onCountChange:(count:number)=>void}) {
 const [comments,setComments]=useState<Comment[]>([])
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState("")
 const [retry,setRetry]=useState(0)
 const [draft,setDraft]=useState("")
 const [editing,setEditing]=useState<string|number|null>(null)
 const [editBody,setEditBody]=useState("")
 const [pending,setPending]=useState(false)
 const busy=useRef(false)
 const onCount=useRef(onCountChange);onCount.current=onCountChange
 useEffect(()=>{const abort=new AbortController();setLoading(true);setError("");request(`${path}/comments`,{signal:abort.signal}).then(value=>{const list=unwrap(value);if(!Array.isArray(list))throw new Error("댓글 응답 형식을 확인할 수 없어요.");if(!abort.signal.aborted){setComments(list);onCount.current(list.filter(c=>!c.deleted).length)}}).catch(e=>{if(!abort.signal.aborted)setError(e.message)}).finally(()=>{if(!abort.signal.aborted)setLoading(false)});return()=>abort.abort()},[path,retry])
 async function mutate(method:"POST"|"PATCH"|"DELETE",comment?:Comment){
  if(busy.current)return
  const body=(method==="PATCH"?editBody:draft).trim()
  if(method!=="DELETE"&&(!body||body.length>2000)){setError("댓글은 공백을 제외한 내용이 있어야 하며, 2000자까지 입력할 수 있어요.");return}
  if(method==="DELETE"&&!window.confirm("댓글을 삭제할까요?"))return
  busy.current=true;setPending(true);setError("")
  try{
   const result=unwrap(await request(`${path}/comments${comment?`/${encodeURIComponent(String(comment.id))}`:""}`,{method,...(method!=="DELETE"?{body:JSON.stringify({body})}:{})})) as Comment
   const next=method==="POST"?[...comments,result]:comments.map(c=>c.id!==comment?.id?c:method==="DELETE"?{...c,body:null,deleted:true,can_edit:false,can_delete:false}:result)
   setComments(next);onCount.current(next.filter(c=>!c.deleted).length)
   if(method==="POST")setDraft("");else setEditing(null)
  }catch(e){setError(e instanceof Error?e.message:"댓글을 저장하지 못했어요.")}
  finally{busy.current=false;setPending(false)}
 }
 return <section id="task-comments" aria-label="작업 댓글" className="task-comments"><h2 className="font-extrabold">댓글 {count}</h2>{loading&&<p role="status" className="mt-4 text-sm text-muted">댓글을 불러오는 중…</p>}{error&&<div role="alert" className="mt-3 text-sm text-danger">{error}<button disabled={pending||loading} className={`${button} ml-2`} onClick={()=>setRetry(v=>v+1)}>다시 불러오기</button></div>}
 <ul className="mt-5 space-y-5">{comments.map(c=><li key={c.id} className="flex gap-3"><span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-soft text-xs font-bold text-brand">{c.author.name.slice(0,1)}</span><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-bold">{personName(c.author)}</span><time className="text-xs text-muted" dateTime={c.created_at}>{new Date(c.created_at).toLocaleString("ko-KR",{timeZone:"Asia/Seoul",month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"})}</time>{c.edited_at&&!c.deleted&&<span className="text-xs text-muted">(수정됨)</span>}</div>{c.deleted?<p className="mt-2 text-sm text-muted">삭제된 댓글</p>:editing===c.id?<form className="mt-2" onSubmit={e=>{e.preventDefault();void mutate("PATCH",c)}}><textarea aria-label="댓글 수정 내용" value={editBody} onChange={e=>setEditBody(e.target.value)} maxLength={2000} disabled={pending} className="w-full rounded-xl border border-line p-3 text-sm"/><div className="mt-2 flex gap-2"><button disabled={pending||!editBody.trim()} className={button}>수정 저장</button><button type="button" disabled={pending} onClick={()=>setEditing(null)} className={button}>취소</button></div></form>:<><p className="mt-2 whitespace-pre-wrap break-words text-sm leading-relaxed">{c.body}</p><div className="mt-2 flex gap-3">{c.can_edit&&<button disabled={pending} onClick={()=>{setEditing(c.id);setEditBody(c.body||"")}} className="text-xs text-muted">수정</button>}{c.can_delete&&<button disabled={pending} onClick={()=>void mutate("DELETE",c)} className="text-xs text-danger">삭제</button>}</div></>}</div></li>)}</ul>
 {!loading&&!comments.length&&!error&&<p className="mt-4 text-sm text-muted">첫 댓글을 남겨보세요.</p>}
 <form className="mt-6" onSubmit={e=>{e.preventDefault();void mutate("POST")}}><label className="sr-only" htmlFor="comment-body">댓글 내용</label><textarea id="comment-body" aria-label="댓글 내용" placeholder="팀원들과 의견을 나눠보세요" rows={2} value={draft} maxLength={2000} disabled={pending||loading} onChange={e=>setDraft(e.target.value)} className="w-full rounded-xl border border-line p-3 text-sm outline-none focus:border-brand"/><div className="mt-2 flex items-center justify-between"><span className="text-xs text-muted">{draft.length}/2000 · 모든 팀원이 댓글을 쓸 수 있어요.</span><button disabled={pending||loading||!draft.trim()} className="shrink-0 rounded-xl bg-brand px-4 py-2 text-sm font-bold text-white disabled:opacity-50">{pending?"처리 중…":"댓글 등록"}</button></div></form></section>
}
