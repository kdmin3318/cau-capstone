import { useEffect } from "react"
import { EditorContent, useEditor } from "@tiptap/react"
import StarterKit from "@tiptap/starter-kit"
import { Markdown } from "@tiptap/markdown"
export default function KnowledgeMarkdown({value,onChange,disabled=false,label="메모 본문"}:{value:string;onChange?:(value:string)=>void;disabled?:boolean;label?:string}){
 const editor=useEditor({extensions:[StarterKit,Markdown],content:value,contentType:"markdown",editable:!!onChange&&!disabled,editorProps:{attributes:{class:"knowledge-markdown",role:"textbox","aria-label":label,"aria-multiline":"true"}},onUpdate:({editor})=>onChange?.(editor.getMarkdown())})
 useEffect(()=>{if(editor&&editor.getMarkdown()!==value)editor.commands.setContent(value,{contentType:"markdown",emitUpdate:false})},[editor,value])
 useEffect(()=>{editor?.setEditable(!!onChange&&!disabled,false)},[editor,disabled,!!onChange])
 return <EditorContent editor={editor}/>
}
