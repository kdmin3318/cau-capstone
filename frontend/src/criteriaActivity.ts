import type {ActivityItem} from "./api"
export function criteriaCheckAction(item:ActivityItem):string|null {
 if(item.type!=="TASK_EDITED"||item.detail.key!=="criteria_check")return null
 const value=item.detail.to
 if(!value||typeof value!=="object")return "완료 조건 체크를 변경했어요"
 const next=value as Record<string,unknown>
 const name=typeof next.criterion==="string"?`“${next.criterion}” 조건을`:"완료 조건을"
 return next.checked===true?`${name} 직접 체크했어요`:next.checked===false?`${name} 직접 체크 해제했어요`:`${name} 변경했어요`
}
