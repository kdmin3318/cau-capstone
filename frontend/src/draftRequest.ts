import {ApiError,request} from "./api"
// Only replacement operations opt in. Never retry version conflicts automatically.
export async function draftRequest(path:string,init:RequestInit):Promise<unknown>{
 try{return await request(path,init)}catch(e){if(!(e instanceof ApiError)||e.status!==409||e.body.code!=="PLAN_DRAFT_IN_USE")throw e
 if(!window.confirm(e.message+"\n기존 초안을 교체하거나 버리는 작업을 계속할까요?"))throw new Error("취소했어요. 기존 초안은 유지돼요.")
 return init.method==="DELETE"?request(path+(path.includes("?")?"&":"?")+"force=true",init):request(path,{...init,body:JSON.stringify({...JSON.parse(String(init.body||"{}")),force:true})})
 }
}
