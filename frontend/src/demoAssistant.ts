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
              id: Number(task.id),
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

      const msg = {
        id: s.messages.length + 1,
        question: payload.question,
        answer,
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

      return {
        counts,
        items: structuredClone(
          s.records
            .filter(
              (record) =>
                (!url.searchParams.get("kind") ||
                  record.kind === url.searchParams.get("kind")) &&
                (!url.searchParams.get("task_id") ||
                  record.tasks.some(
                    (task) =>
                      String(task.id) === url.searchParams.get("task_id"),
                  )),
            )
            .sort(
              (a, b) =>
                b.occurred_on.localeCompare(a.occurred_on) || b.id - a.id,
            ),
        ),
      }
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
        .filter((task) => payload.task_ids.includes(Number(task.id)))
        .map((task) => ({
          id: Number(task.id),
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

    if (method === "GET") return structuredClone(s.memory)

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
        created_at: new Date().toISOString(),
      })
    }

    if (action === "refresh") s.memory.ai_pending = false

    return structuredClone(s.memory)
  }

  throw new Error("지원하지 않는 데모 요청이에요.")
}
