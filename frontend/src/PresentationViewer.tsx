import {useState,useRef,useEffect,type ReactNode} from "react"
type Slide={title:string;bullets:string[];note?:string;sources:string[]}
export default function PresentationViewer({title,slides,renderSources,editable=false}:{title:string;slides:Slide[];renderSources:(keys:string[])=>ReactNode;editable?:boolean}){
 const [draft,setDraft]=useState(slides)
 const [editing,setEditing]=useState<{index:number;title:string;body:string}|null>(null)
 const dialog=useRef<HTMLDialogElement>(null)
 useEffect(()=>{if(editing&&!dialog.current?.open)dialog.current?.showModal();else if(!editing&&dialog.current?.open)dialog.current.close()},[editing])
 function openEditor(index:number){const slide=draft[index];setEditing({index,title:slide.title,body:slide.bullets.join("\n")})}
 const shown=editable?draft:slides
 function update(index:number,patch:Partial<Slide>){setDraft(old=>old.map((slide,i)=>i===index?{...slide,...patch}:slide))}
 function move(index:number,direction:number){setDraft(old=>{const next=[...old];[next[index],next[index+direction]]=[next[index+direction],next[index]];return next})}
 return <section className="slide-collection" aria-label={`${title} 슬라이드 모음`}>
 {editable&&<p className="slide-demo-note">데모 구성 예시예요. 수정 내용은 이 화면에서만 유지되며 PPT 파일에 저장되지 않아요.</p>}
 <div className="slide-collection-grid">{shown.map((slide,i)=><article className="slide-collection-item" key={i}>
 <div role={editable?"button":undefined} tabIndex={editable?0:undefined} aria-label={editable?`${i+1}번 슬라이드 수정`:undefined} onClick={()=>{if(editable)openEditor(i)}} onKeyDown={e=>{if(editable&&(e.key==="Enter"||e.key===" ")){e.preventDefault();openEditor(i)}}} className={`slide-tile ${i===0?"slide-cover":""}`} style={{borderLeftColor:["#e6ba50","#52bccb","#d985b7","#9b85dc"][i%4]}}>
 <small>{i===0?"발표 초안":`${i+1} · ${slide.title}`}</small><h3>{slide.title}</h3><ul>{slide.bullets.map((bullet,j)=><li key={j}>{bullet}</li>)}</ul>
 </div><div className="slide-tile-tools"><strong>{i+1}</strong>{editable&&<><span/><button type="button" disabled={i===0} aria-label={`${i+1}번 슬라이드 앞으로 이동`} onClick={()=>move(i,-1)}>←</button><button type="button" disabled={i===shown.length-1} aria-label={`${i+1}번 슬라이드 뒤로 이동`} onClick={()=>move(i,1)}>→</button></>}</div>
 <div className="slide-tile-sources">{renderSources(slide.sources)}</div>
 </article>)}{editable&&<button type="button" className="slide-add-tile" onClick={()=>{setDraft(old=>[...old,{title:"새 슬라이드",bullets:["내용을 입력하세요"],note:"",sources:[]}])}}>＋ 슬라이드 추가</button>}</div>
 <dialog ref={dialog} className="slide-edit-dialog" aria-labelledby="slide-edit-heading" onCancel={()=>setEditing(null)} onClose={()=>setEditing(null)}>
 {editing&&<form onSubmit={e=>{e.preventDefault();update(editing.index,{title:editing.title,bullets:editing.body.split("\n").filter(line=>line.trim())});setEditing(null)}}>
 <h2 id="slide-edit-heading">슬라이드 {editing.index+1} 고치기</h2>
 <label htmlFor="slide-edit-title">제목</label><input id="slide-edit-title" autoFocus value={editing.title} onChange={e=>setEditing({...editing,title:e.target.value})}/>
 <label htmlFor="slide-edit-body">내용</label><textarea id="slide-edit-body" rows={5} value={editing.body} onChange={e=>setEditing({...editing,body:e.target.value})}/>
 <p>한 줄에 하나씩 적어요. 한 줄이 글머리 하나가 돼요.</p>
 <footer><button type="button" className="slide-edit-delete" onClick={()=>{setDraft(old=>old.filter((_,i)=>i!==editing.index));setEditing(null)}}>슬라이드 삭제</button><span/><button type="button" onClick={()=>setEditing(null)}>취소</button><button type="submit" className="slide-edit-save">저장</button></footer>
 </form>}
 </dialog>
 </section>
}
