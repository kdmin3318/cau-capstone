import {useEffect,useState} from "react"
import {request,unwrap} from "./api"
import {demoMode} from "./demoApi"
export default function AiTeamUsage({projectId}:{projectId:string}){
 const [liveUsage,setUsage]=useState<{used_tokens:number;limit_tokens:number;percent:number}|null>(null),[failed,setFailed]=useState(false)
 const usage=demoMode?{used_tokens:350000,limit_tokens:1000000,percent:35}:liveUsage
 useEffect(()=>{if(demoMode)return;const c=new AbortController();let timer:ReturnType<typeof setTimeout>;let loading=false;async function load(){if(loading||c.signal.aborted)return;loading=true;try{const v=unwrap(await request(`/projects/${encodeURIComponent(projectId)}/ai-usage`,{signal:c.signal})) as typeof usage;if(!c.signal.aborted){setUsage(v);setFailed(false)}}catch{if(!c.signal.aborted)setFailed(true)}finally{loading=false;if(!c.signal.aborted)timer=setTimeout(load,15000)}};void load();const update=()=>{clearTimeout(timer);void load()};window.addEventListener("ai-usage-changed",update);return()=>{c.abort();clearTimeout(timer);window.removeEventListener("ai-usage-changed",update)}},[projectId])
 if(!usage)return <small className="text-muted">{failed?"팀 AI 잔여량을 불러오지 못했어요.":"팀 AI 잔여량 확인 중…"}</small>
 const percent=Math.max(0,Math.min(100,100-usage.percent))
 const remainingTokens=Math.max(0,usage.limit_tokens-usage.used_tokens)
 const displayedPercent=percent===0?0:Math.ceil(percent)
 const detail=`오늘 ${remainingTokens.toLocaleString()} / ${usage.limit_tokens.toLocaleString()} 토큰 남음${percent===0?" · 오늘 팀 AI 한도를 모두 사용했어요.":""}${demoMode?" · 데모 예시, 실제 사용량은 집계하지 않아요.":""}${failed?" · 갱신 지연":""}`
 return <div className="team-ai-usage" title={detail}><span className="team-ai-usage-label">팀 AI 잔여량</span><div role="progressbar" aria-label="오늘 팀 AI 잔여량" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-valuetext={`${displayedPercent}% 남음. ${detail}`}><span style={{width:`${percent}%`}}/></div><strong>{displayedPercent}%</strong>{failed&&<span className="team-ai-usage-delay">갱신 지연</span>}</div>
}
