import { useEffect } from "react"
import { EditorContent, useEditor } from "@tiptap/react"
import StarterKit from "@tiptap/starter-kit"
import { Markdown } from "@tiptap/markdown"
function plainLines(markdown:string){return markdown.split("\n").filter(line=>line.trim()&&!/^\s*#/.test(line)).map(line=>line.replace(/^\s*(?:[-*+] |\d+\. )/,"").replace(/\[([^\]]+)\]\([^)]*\)/g,"$1").replace(/[*_`]/g,"").trim())}
export default function KnowledgeMarkdown({value,onChange,disabled=false,highlightBaseline,label="메모 본문"}:{value:string;highlightBaseline?:string;onChange?:(value:string)=>void;disabled?:boolean;label?:string}){
 const editor=useEditor({extensions:[StarterKit,Markdown],content:value,contentType:"markdown",editable:!!onChange&&!disabled,editorProps:{attributes:{class:"knowledge-markdown",role:"textbox","aria-label":label,"aria-multiline":"true"}},onUpdate:({editor})=>onChange?.(editor.getMarkdown())})
 useEffect(()=>{if(editor&&editor.getMarkdown()!==value)editor.commands.setContent(value,{contentType:"markdown",emitUpdate:false})},[editor,value])
 useEffect(()=>{editor?.setEditable(!!onChange&&!disabled,false)},[editor,disabled,!!onChange])
 useEffect(()=>{
  if(!editor)return
  const previous=new Set(plainLines(highlightBaseline??value))
  const added=highlightBaseline===undefined?[]:plainLines(value).filter(line=>!previous.has(line))
  editor.view.dom.querySelectorAll("p").forEach(paragraph=>{
   paragraph.classList.toggle("memory-added-text",added.includes(paragraph.textContent?.trim()??""))
  })
 },[editor,value,highlightBaseline])
 return <EditorContent editor={editor}/>
}
