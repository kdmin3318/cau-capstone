import {request,unwrap} from "./api"
export type MemoryPreparation={records?:number;chats?:number;changed:boolean;failed:boolean;skipped?:boolean}
export async function preparePlan(base:string,onStage:(stage:string)=>void):Promise<MemoryPreparation>{
 onStage("1/2 AI 팀원 기억 정리 중")
 const result=unwrap(await request(base+"/plan/prepare",{method:"POST"})) as MemoryPreparation
 // A failed or skipped preparation is a successful API response; continue planning.
 onStage("2/2 계획 만드는 중")
 return result
}
export function mergePreparation(first:MemoryPreparation,last?:MemoryPreparation):MemoryPreparation{
 return {...first,...last,changed:first.changed||!!last?.changed,failed:first.failed||!!last?.failed,skipped:first.skipped||last?.skipped}
}
