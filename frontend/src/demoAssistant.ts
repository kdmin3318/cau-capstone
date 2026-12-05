import type { AssistantMessage } from "./AssistantChat"

import type { RecordItem, MemoryData, Revision } from "./TeamKnowledge"

import { ApiError } from "./api"

type TaskSummary = {
  id: string
  title: string
  due_at: string
  assignees: { name: string }[]
}

type State = {
  records: RecordItem[]
  memory: MemoryData
  revisions: Revision[]
  messages: AssistantMessage[]
  criteriaUsed: number
  nextRecord: number
}

const states = new Map<string, State>()

function state(id: string) {
  let value = states.get(id)

  if (!value) {
    const body =
      "## 정한 것\n- 변경 사항은 팀원과 함께 확인하기\n\n## 일정\n\n## 피드백\n\n## 역할\n"

    value = {
      records: [],
      memory: {
        body,
        version: 1,
        updated_by: null,
        updated_at: new Date().toISOString(),
        ai_pending: false,
        ai_available: true,
      },
      revisions: [
        {
          version: 1,
          source: "INIT",
          summary: "데모 메모 생성",
          record_ids: [],
          created_at: new Date().toISOString(),
          body,
        },
      ],
      messages: [],
      criteriaUsed: 0,
      nextRecord: 1,
    }

    if(id === "demo-empty"){
      value.records=[{id:90,kind:"MEETING",title:"탈퇴 전 이서연의 회의 기록",source:"팀 회의",occurred_on:new Date().toLocaleDateString("sv-SE"),body:"## 정한 것\n예전 계정의 기록은 새 계정에 합치지 않고 남기기로 했어요.",preview:"예전 계정으로 남긴 기록이에요.",version:1,created_by:{name:"이서연",withdrawn:true},can_delete:false,tasks:[{id:90,title:"탈퇴 계정 표시 확인",deleted:false}]}]
      value.memory.ai_pending=true;value.nextRecord=91
    }
    if(id==="demo"||id==="demo-empty"){
      const now=new Date().toISOString(), earlier=new Date(Date.now()-86400000).toISOString()
      const recordId=value.nextRecord++
      const text="## 정한 것\n- AI 사용량과 비용을 팀 단위로 확인하기\n\n## 피드백\n- 발표에서 PPT 화면 흐름을 먼저 보여 주기\n- 계획 수정 이유를 근거 기록과 함께 설명하기\n- 시연 결과물 예시를 준비하기\n- AI 판정에서 충족·미충족 근거를 보여 주기\n\n## 일정\n- 다음 팀 회의에서 발표 리허설 진행\n\n## 역할\n- 김민준: 화면 시연과 발표 자료 준비\n- 이서연: 피드백 정리와 결과물 검토\n"
      const source={id:recordId,title:"멘토 피드백 · 발표 준비 (데모)",kind:"FEEDBACK",deleted:false}
      value.records.push({id:recordId,kind:"FEEDBACK",title:source.title,source:"멘토 미팅 (데모)",occurred_on:now.slice(0,10),body:text,preview:"발표 흐름과 AI 근거 표시, 리허설 역할을 정리한 테스트 기록이에요.",version:1,created_by:{name:"김민준"},can_delete:true,tasks:[]})
      let section=""
      value.memory={...value.memory,body:text,version:2,updated_at:now,ai_pending:false,lines:text.split("\n").flatMap((line,index)=>{if(line.startsWith("## ")){section=line.slice(3);return []}return line.trim()?[{index,text:line.replace(/^- /,""),section,kind:"RECORD" as const,records:[source],chat_message_ids:[],author:null,needs_check:false}]:[]}),pending:{count:0,records:[],estimated_seconds:2,waiting_consent:0},refresh:{status:"DONE",started_at:now,finished_at:now}}
      value.revisions[0].created_at=earlier
      value.revisions.push({version:2,source:"AI",summary:"발표 피드백 4개와 결정 사항, 일정·역할을 정리했어요. (데모 예시)",record_ids:[recordId],records:[source],created_at:now,body:text})
    }
    if(id==="demo"||id==="demo-empty"){
      const previous=value.memory.body
      const third=previous.replace("다음 팀 회의에서 발표 리허설 진행","발표 전날 오후 7시에 온라인 리허설 진행").replace("## 정한 것\n","## 정한 것\n- 발표는 시연 5분과 질의응답 3분으로 진행하기\n")
      const fourth=third.replace("## 피드백\n","## 피드백\n- 시연 시작 전에 테스트 계정과 예시 자료 확인하기\n").replace("## 역할\n","## 역할\n- 박지훈: 시연 환경 점검과 질의응답 준비\n")
      value.revisions[0].created_at=new Date(Date.now()-3*86400000).toISOString()
      value.revisions[1].created_at=new Date(Date.now()-2*86400000).toISOString()
      for(const [index,content] of [third,fourth].entries()){
        const version=index+3,recordId=value.nextRecord++,at=new Date(Date.now()-(1-index)*86400000).toISOString()
        const source={id:recordId,title:index===0?"발표 일정 확정 (데모)":"리허설 점검 회의 (데모)",kind:"MEETING",deleted:false}
        value.records.push({id:recordId,kind:"MEETING",title:source.title,source:"팀 회의 (데모)",occurred_on:at.slice(0,10),body:content,preview:index===0?"발표 시간과 온라인 리허설 일정을 정했어요.":"시연 준비 사항과 담당 역할을 추가했어요.",version:1,created_by:{name:"김민준"},can_delete:true,tasks:[]})
        value.revisions.push({version,source:"AI",summary:index===0?"발표 시간과 리허설 일정을 반영했어요. (데모 예시)":"시연 전 점검 사항과 박지훈의 역할을 추가했어요. (데모 예시)",record_ids:[recordId],records:[source],created_at:at,body:content})
        let section=""
        value.memory={...value.memory,body:content,version,updated_at:at,lines:content.split("\n").flatMap((line,index)=>{if(line.startsWith("## ")){section=line.slice(3);return []}return line.trim()?[{index,text:line.replace(/^- /,""),section,kind:"RECORD" as const,records:[source],chat_message_ids:[],author:null,needs_check:false}]:[]})}
      }
    }
    states.set(id, value)
  }

  return value
}

export async function demoAssistant(
  path: string,
  init: RequestInit,
  tasks: TaskSummary[],
): Promise<unknown> {
  const url = new URL(path, "http://demo")

  const parts = url.pathname.split("/")

  const s = state(parts[2])

  const section = parts[3],
    action = parts[4]

  const method = init.method ?? "GET"

  const payload =
    init.body && !(init.body instanceof FormData)
      ? JSON.parse(String(init.body))
      : {}

  if (section === "assistant") {
    if (action === "messages" && method === "POST" && parts[6] === "undo-memory") {
      const msg=s.messages.find(m=>m.id===Number(parts[5]));const update=msg?.answer?.memory_update
      if(!msg||!update)throw new ApiError(404,{code:"MEMORY_UPDATE_NOT_FOUND",message:"메모 변경을 찾을 수 없어요."})
      const removable=s.memory.lines?.filter(line=>line.kind==="CHAT"&&line.chat_message_ids.includes(msg.id))??[]
      if(update.undone||!removable.length)throw new ApiError(409,{code:"MEMORY_UNDO_NOTHING",message:"되돌릴 줄이 없어요."})
      const indexes=new Set(removable.map(line=>line.index));const lines=s.memory.body.split("\n");s.memory.body=lines.filter((_,i)=>!indexes.has(i)).join("\n")
      s.memory.lines=s.memory.lines?.filter(line=>!indexes.has(line.index)).map(line=>({...line,index:line.index-removable.filter(r=>r.index<line.index).length}))
      s.memory.version++;s.memory.updated_at=new Date().toISOString();s.memory.updated_by={name:"김민준"};update.undone=true
      s.revisions.push({version:s.memory.version,source:"REVERT",summary:"채팅에서 적은 메모 되돌림",body:s.memory.body,created_at:s.memory.updated_at,record_ids:[],chat_message_id:msg.id})
      return {undone_lines:removable.length,memory_version:s.memory.version}
    }
    if (action === "messages") return structuredClone(s.messages)

    if (action === "ask") {
      if (s.messages.length >= 30)
        throw new Error("오늘 질문 횟수를 모두 사용했어요.")

      const calendar = /일정|마감|작업/.test(payload.question)

      const found = s.records.find((record) =>
        payload.question
          .split(/\s+/)
          .some(
            (word: string) => word.length > 1 && record.body.includes(word),
          ),
      )

      const answer = calendar
        ? {
            answer: "데모 프로젝트에 등록된 작업 일정이에요.",
            quote: null,
            sources: [{ type: "CALENDAR", label: "팀 달력" }],
            tasks: tasks.map((task) => ({
              ...task,
              id: task.id,
              due_label: task.due_at.slice(5, 10),
            })),
          }
        : {
            answer: found
              ? "데모에서 질문과 관련된 기록을 찾았어요."
              : "데모 답변이에요. AI 팀원 기억에 기록된 내용을 확인해 보세요.",

            quote: {
              text: found?.body.slice(0, 150) ?? s.memory.body,
              source: { type: "MEMORY", label: found?.title ?? "AI 팀원 기억" },
            },

            sources: [{ type: "MEMORY", label: "AI 팀원 기억" }],
            tasks: [],
          }

      const msg: AssistantMessage = {
        id: s.messages.length + 1,
        question: payload.question,
        answer,
      }

      if(/기억해|메모해|하기로|정했/.test(payload.question) && msg.answer){
        const text=String(payload.question).trim();const line="- "+text
        s.memory.body+="\n"+line;s.memory.version++;s.memory.updated_at=new Date().toISOString();s.memory.updated_by=null
        s.memory.lines=[...(s.memory.lines??[]),{index:s.memory.body.split("\n").length-1,text:line,section:"역할",kind:"CHAT",records:[],chat_message_ids:[msg.id],author:null,needs_check:false}]
        msg.answer.memory_update={summary:"팀 메모에 적었어요: "+text,lines:[text],version:s.memory.version,undone:false}
        s.revisions.push({version:s.memory.version,source:"CHAT",summary:"대화에서 팀 메모 추가 (데모)",body:s.memory.body,created_at:s.memory.updated_at,record_ids:[],chat_message_id:msg.id})
      }
      s.messages.push(msg)
      return structuredClone(msg)
    }

    return {
      available: s.messages.length < 30,
      subtitle: "데모 작업 " + tasks.length + "개와 AI 팀원 기억을 확인해요",
      remaining_today: 30 - s.messages.length,
      suggestions: ["이번 주 작업 일정 알려줘", "팀에서 정한 내용 알려줘"],
      notice: "이 화면은 예시 응답을 사용해요.",
    }
  }

  if (section === "criteria") {
    if (s.criteriaUsed >= 50)
      throw new Error("오늘 조건 추천 횟수를 모두 사용했어요.")

    s.criteriaUsed++

    const suggestions = /설문/.test(payload.title)
      ? ["설문 문항 정리", "응답 수와 결과 요약", "설문 출처 링크"]
      : /발표/.test(payload.title)
        ? ["발표 목차 작성", "핵심 내용과 근거 정리", "결론과 다음 단계 작성"]
        : ["주요 내용 3개 정리", "항목별 근거 작성", "출처 표시"]

    return {
      mode: payload.criteria.length ? "review" : "suggest",
      suggestions: payload.criteria.length ? [] : suggestions,
      reviews: payload.criteria.map((text: string, index: number) => ({
        index,
        text,
        checked: true,
        checkable: !/꼼꼼|열심|잘/.test(text),
        reason: /꼼꼼|열심|잘/.test(text)
          ? "결과물에서 확인할 수 있는 기준으로 구체화해 주세요."
          : "",
        rewrite: /꼼꼼|열심|잘/.test(text) ? suggestions.slice(0, 2) : [],
      })),
      note: "데모 추천이에요. 프로젝트에 맞게 수정한 뒤 저장하세요.",
      remaining_today: 50 - s.criteriaUsed,
    }
  }

  if (section === "records") {
    if (action === "import-kakao") {
      const file = (init.body as FormData).get("file") as File

      let text: string

      const bytes = await file.arrayBuffer()

      try {
        text = new TextDecoder("utf-8", { fatal: true }).decode(bytes)
      } catch {
        text = new TextDecoder("euc-kr").decode(bytes)
      }

      if (!/\[(오전|오후) \d|\d{4}[.년]/.test(text))
        throw new Error("카톡 내보내기 txt 형식을 확인해 주세요.")

      return {
        title: "가져온 카톡 대화",
        body: text.slice(-20000),
        occurred_on: null,
        omitted_count: 0,
        message_trimmed: text.length > 20000,
      }
    }

    if (!action && method === "GET") {
      const counts: Record<string, number> = { ALL: s.records.length }

      for (const record of s.records)
        counts[record.kind] = (counts[record.kind] ?? 0) + 1

      const filtered=s.records.filter(record=>(!url.searchParams.get("kind")||record.kind===url.searchParams.get("kind"))&&(!url.searchParams.get("task_id")||record.tasks.some(task=>String(task.id)===url.searchParams.get("task_id")))).sort((a,b)=>b.occurred_on.localeCompare(a.occurred_on)||b.id-a.id)
      const limit=url.searchParams.get("limit")
      return {counts,total:filtered.length,items:structuredClone(limit?filtered.slice(0,Number(limit)):filtered)}
    }

    const index = s.records.findIndex((record) => String(record.id) === action)

    if (action && index < 0) throw new Error("기록을 찾을 수 없어요.")

    if (method === "DELETE") {
      s.records.splice(index, 1)
      s.memory.ai_pending = true
      return null
    }

    if (method === "GET") return structuredClone(s.records[index])

    if (method === "PATCH" && payload.base_version !== s.records[index].version)
      throw new ApiError(409, { message: "다른 팀원이 먼저 저장했어요." })

    const record = {
      ...payload,
      id: method === "POST" ? s.nextRecord++ : s.records[index].id,
      version: method === "POST" ? 1 : s.records[index].version + 1,
      can_delete: true,
      preview: payload.body.slice(0, 60),
      tasks: tasks
        .filter((task) => payload.task_ids.some((id:string|number)=>String(id)===String(task.id)))
        .map((task) => ({
          id: task.id,
          title: task.title,
          deleted: false,
        })),
    }

    if (method === "POST") s.records.unshift(record)
    else s.records[index] = record

    s.memory.ai_pending = true
    return structuredClone(record)
  }

  if (section === "memory") {
    if (action === "revisions") {
      if (!parts[5]) return structuredClone([...s.revisions].reverse())

      return structuredClone(
        s.revisions.find((rev) => rev.version === Number(parts[5])),
      )
    }

    const recordSources = () => s.records.map(r=>({id:r.id,title:r.title,kind:r.kind,deleted:false}))
    const metadata = () => {
      s.memory.pending={count:s.memory.ai_pending?s.records.length:0,records:s.memory.ai_pending?recordSources():[],waiting_consent:0,estimated_seconds:2}
      s.memory.refresh ??= {status:"IDLE",started_at:null,finished_at:null}
      s.memory.lines ??= s.memory.body.split("\n").flatMap((text,index)=>text.trim()&&!text.startsWith("#")?[{index,text,section:"정한 것",kind:"HUMAN" as const,records:[],chat_message_ids:[],author:{name:"김민준"},needs_check:false}]:[])
    }
    metadata()
    if (method === "GET") return structuredClone(s.memory)
    if(s.memory.refresh?.status === "RUNNING") throw new ApiError(409,{message:"다른 팀원이 메모를 반영 중이에요."})
    if(action === "refresh"){
      s.memory.refresh={status:"RUNNING",started_at:new Date().toISOString(),finished_at:null}
      await new Promise(resolve=>setTimeout(resolve,1800))
    }

    if (action !== "refresh" && payload.base_version !== s.memory.version)
      throw new ApiError(409, {
        message:
          "그사이 메모가 바뀌었어요. 입력 내용을 보관하고 최신 메모를 확인해 주세요.",
      })

    const body =
      action === "revert"
        ? s.revisions.find((rev) => rev.version === payload.version)!.body!
        : action === "refresh"
          ? s.memory.body +
            "\n" +
            s.records
              .map((record) => "- " + record.title)
              .filter((line) => !s.memory.body.includes(line))
              .join("\n")
          : payload.body

    if (body !== s.memory.body) {
      s.memory = {
        ...s.memory,
        body,
        version: s.memory.version + 1,
        updated_at: new Date().toISOString(),
        updated_by: action === "refresh" ? null : { name: "김민준" },
      }

      s.revisions.push({
        version: s.memory.version,
        body,
        source:
          action === "refresh"
            ? "AI"
            : action === "revert"
              ? "REVERT"
              : "HUMAN",
        summary:
          action === "refresh"
            ? "데모 기록 제목 반영"
            : action === "revert"
              ? "이전 버전으로 되돌림"
              : "AI 팀원 기억 수정",
        record_ids: action === "refresh" ? s.records.map((r) => r.id) : [],
        records: action === "refresh" ? recordSources() : [],
        created_at: new Date().toISOString(),
      })
    }

    let sectionName=""
    s.memory.lines=s.memory.body.split("\n").flatMap((text,index)=>{
      if(text.startsWith("#")){sectionName=text.replace(/^#+\s*/,"");return []}
      if(!text.trim())return []
      const old=s.memory.lines?.find(line=>line.text===text)
      const record=action === "refresh" ? s.records.find(r=>text==="- "+r.title) : null
      return [{index,text,section:sectionName,kind:record?"RECORD" as const:old?.kind??"HUMAN" as const,records:record?[{id:record.id,title:record.title,kind:record.kind,deleted:false}]:old?.records??[],chat_message_ids:old?.chat_message_ids??[],author:record?null:old?.author??{name:"김민준"},needs_check:text.includes("(확인 필요)")}]
    })
    if (action === "refresh") {s.memory.ai_pending = false;s.memory.refresh={status:"DONE",started_at:s.memory.refresh?.started_at??null,finished_at:new Date().toISOString()}}
    metadata()
    return structuredClone(s.memory)
  }

  throw new Error("지원하지 않는 데모 요청이에요.")
}
