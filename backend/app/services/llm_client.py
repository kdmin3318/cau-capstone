"""AI 제공사 호출. 제공사·모델이 아직 미정이라 설정(LLM_PROVIDER)으로 바꿔 끼웁니다.

모든 제공사는 같은 일을 합니다: 시스템 지시 + 사용자 글을 보내고, JSON 글자를 돌려받음.
판정 규칙과 프롬프트는 services/ai_check.py에 있습니다.
"""

import json
import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


@dataclass
class Usage:
    """토큰 수 (호출 기록용). 제공사가 안 알려 주면 None."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None  # Gemini '생각' 토큰. 요금은 출력 토큰과 같이 매겨짐


class LlmError(Exception):
    """호출 실패, 시간 초과, 형식이 틀린 답. 판정은 '제출됨'으로 두고 나중에 다시 시도합니다.

    usage·attempts: 답은 받았는데 형식이 틀린 경우처럼 토큰을 쓴 실패도 기록하려고 붙여 둠 (services/ai_log.py)
    """

    def __init__(self, message: str, *, usage: Usage | None = None, attempts: int = 1):
        super().__init__(message)
        self.usage = usage
        self.attempts = attempts


@dataclass
class LlmReply:
    data: dict
    model: str
    usage: Usage | None = None
    attempts: int = 1  # 바로 다시 해 본 것까지 포함한 실제 요청 수


class LlmClient(Protocol):
    model: str

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply: ...

    # 판정이 아닌 일반 JSON 답 (AI 팀원 질문 등). schema는 Gemini 응답 스키마 모양, 다른 곳은 무시
    def chat_json(self, system: str, user: str, *, schema: dict) -> LlmReply: ...


def _parse_with_usage(text: str, usage: Usage | None, attempts: int = 1) -> dict:
    """답은 받았는데 JSON이 아니면, 쓴 토큰을 실패에 붙여서 올림."""
    try:
        return parse_json(text)
    except LlmError as e:
        raise LlmError(str(e), usage=usage, attempts=attempts) from e


def parse_json(text: str) -> dict:
    """```json ... ``` 으로 감싸서 오는 경우도 받아 줍니다."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LlmError(f"JSON이 아닌 답: {text[:200]}") from e
    if not isinstance(data, dict):
        raise LlmError("JSON 객체가 아닌 답")
    return data


class AnthropicClient:
    def __init__(self, s: Settings):
        self.model = s.LLM_MODEL
        self._key = s.LLM_API_KEY
        self._timeout = s.LLM_TIMEOUT_SECONDS

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        try:
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={
                    "model": self.model,
                    "max_tokens": 2000,
                    "temperature": 0,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=self._timeout,
            )
            r.raise_for_status()
            body = r.json()
            text = "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text")
            u = body.get("usage") or {}
            usage = Usage(u.get("input_tokens"), u.get("output_tokens"))
        except (httpx.HTTPError, ValueError) as e:
            raise LlmError(f"Anthropic 호출 실패: {type(e).__name__}") from e
        return LlmReply(_parse_with_usage(text, usage), self.model, usage)

    def chat_json(self, system: str, user: str, *, schema: dict) -> LlmReply:
        return self.complete_json(system, user, criteria=[], content="")  # 프롬프트에 JSON 모양을 적어 둠


class OpenAICompatibleClient:
    def __init__(self, s: Settings):
        self.model = s.LLM_MODEL
        self._key = s.LLM_API_KEY
        self._timeout = s.LLM_TIMEOUT_SECONDS
        self._base = (s.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        try:
            r = httpx.post(
                f"{self._base}/chat/completions",
                headers={"Authorization": f"Bearer {self._key}"},
                json={
                    "model": self.model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                },
                timeout=self._timeout,
            )
            r.raise_for_status()
            body = r.json()
            text = body["choices"][0]["message"]["content"]
            u = body.get("usage") or {}
            usage = Usage(u.get("prompt_tokens"), u.get("completion_tokens"))
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
            raise LlmError(f"OpenAI 호환 API 호출 실패: {type(e).__name__}") from e
        return LlmReply(_parse_with_usage(text, usage), self.model, usage)

    def chat_json(self, system: str, user: str, *, schema: dict) -> LlmReply:
        return self.complete_json(system, user, criteria=[], content="")  # json_object 모드


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Gemini가 반드시 이 모양으로 답하게 하는 스키마 (ai_check.SYSTEM_PROMPT의 출력 형식과 같음)
GEMINI_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "index": {"type": "INTEGER"},
                    "verdict": {"type": "STRING", "enum": ["MET", "NOT_MET", "UNDETERMINED"]},
                    "quote": {"type": "STRING"},
                    "feedback": {"type": "STRING"},
                },
                "required": ["index", "verdict", "quote", "feedback"],
                "propertyOrdering": ["index", "verdict", "quote", "feedback"],
            },
        }
    },
    "required": ["items"],
}


# 서버가 붐빌 때(503)·잠깐 한도(429)는 금방 풀리는 경우가 많아서 한 번만 바로 다시 해 본다.
# 사용자가 '완료하기'를 누른 요청 안에서도 불리므로 오래 기다리지 않는다. 그래도 실패하면
# 판정은 '제출됨'으로 남고 1분 주기 재판정(process_pending)이 LLM_MAX_ATTEMPTS번까지 다시 시도한다.
# (11/06 실험: 78번 호출 중 503이 9~13번. 몇 초 뒤 다시 하면 대부분 성공)
GEMINI_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
GEMINI_QUICK_RETRIES = 1
GEMINI_RETRY_WAIT_SECONDS = 2.0
# 시간 초과도 한 번 더 (11/17: #34 실험에서 시간 초과 6번). 판정은 0번 (1분 주기 재판정이 있어서)
_sleep = time.sleep  # 테스트에서 바꿔 끼움


class GeminiClient:
    """Google Gemini API (generateContent). 응답 스키마로 JSON 모양을 강제해서 형식 오류를 줄입니다."""

    def __init__(self, s: Settings):
        self.model = s.LLM_MODEL
        self._key = s.LLM_API_KEY
        self._timeout = s.LLM_TIMEOUT_SECONDS
        self._timeout_retries = 1  # ai_log.logged가 기능마다 바꿈
        self._thinking_level = s.LLM_THINKING_LEVEL

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        return self._generate(system, user, GEMINI_RESPONSE_SCHEMA)

    def chat_json(self, system: str, user: str, *, schema: dict) -> LlmReply:
        return self._generate(system, user, schema)

    def _generate(self, system: str, user: str, schema: dict) -> LlmReply:
        config: dict = {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        }
        if self._thinking_level:
            config["thinkingConfig"] = {"thinkingLevel": self._thinking_level}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": config,
        }
        tries = 1 + max(GEMINI_QUICK_RETRIES, self._timeout_retries)
        timeouts = 0
        for attempt in range(tries):
            try:
                r = httpx.post(
                    GEMINI_URL.format(model=self.model),
                    # 키는 주소(?key=)가 아니라 헤더로 보냄: 주소는 로그·에러 메시지에 남을 수 있어서
                    headers={"x-goog-api-key": self._key, "content-type": "application/json"},
                    json=body,
                    timeout=self._timeout,
                )
                r.raise_for_status()
                data = r.json()
                break
            except httpx.HTTPStatusError as e:
                status = e.response.status_code
                if status in GEMINI_RETRY_STATUSES and attempt < GEMINI_QUICK_RETRIES:
                    _sleep(GEMINI_RETRY_WAIT_SECONDS)
                    continue
                raise LlmError(f"Gemini 호출 실패: HTTP {status}", attempts=attempt + 1) from e
            except httpx.TimeoutException as e:
                if timeouts < self._timeout_retries and attempt < tries - 1:
                    timeouts += 1
                    continue  # 바로 한 번 더 (기다리지 않음: 이미 제한 시간만큼 기다렸음)
                raise LlmError(f"Gemini 호출 실패: {type(e).__name__}", attempts=attempt + 1) from e
            except (httpx.HTTPError, ValueError) as e:
                raise LlmError(f"Gemini 호출 실패: {type(e).__name__}", attempts=attempt + 1) from e
        attempts = attempt + 1
        usage = _gemini_usage(data)
        try:
            text = _gemini_text(data)
        except LlmError as e:
            raise LlmError(str(e), usage=usage, attempts=attempts) from e
        return LlmReply(_parse_with_usage(text, usage, attempts), self.model, usage, attempts)


def _gemini_usage(data: object) -> Usage | None:
    meta = data.get("usageMetadata") if isinstance(data, dict) else None
    if not isinstance(meta, dict):
        return None
    return Usage(meta.get("promptTokenCount"), meta.get("candidatesTokenCount"), meta.get("thoughtsTokenCount"))


def _gemini_text(data: object) -> str:
    """응답에서 답 글자만 꺼냅니다. 차단·중단이면 LlmError."""
    if not isinstance(data, dict):
        raise LlmError("Gemini 응답 형식이 틀림")
    candidates = data.get("candidates") or []
    if not candidates or not isinstance(candidates[0], dict):
        reason = (data.get("promptFeedback") or {}).get("blockReason", "없음")
        raise LlmError(f"Gemini 답 없음 (차단 사유: {reason})")
    candidate = candidates[0]
    finish = candidate.get("finishReason")
    if finish not in (None, "STOP"):
        raise LlmError(f"Gemini가 답을 끝내지 못함: {finish}")
    parts = (candidate.get("content") or {}).get("parts") or []
    # 생각(thought) 부분은 빼고 실제 답만
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))


_WORD = re.compile(r"[0-9A-Za-z가-힣]{2,}")
# 조사·어미를 대충 떼어 내서 "브랜드마다" → "브랜드" 처럼 비교 (가짜 AI 전용)
_SUFFIXES = ("마다", "에서", "으로", "에게", "까지", "부터", "이랑", "하고", "은", "는", "이", "가", "을", "를", "와", "과", "의", "도", "로", "에")


def _stem(word: str) -> str:
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 2:
            return word[: -len(suf)]
    return word


class FakeClient:
    """키 없이 화면을 붙여 볼 수 있는 개발용 가짜 AI. 실제 판단력은 없습니다.

    조건의 단어 절반 이상이 들어간 줄이 본문에 있으면 '충족'(그 줄을 인용), 없으면 '미충족'.
    """

    model = "fake-keyword-v1"

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        items = []
        for i, criterion in enumerate(criteria):
            words = {_stem(w) for w in _WORD.findall(criterion)}
            best, best_score = None, 0
            for ln in lines:
                score = sum(1 for w in words if w in ln)
                if score > best_score:
                    best, best_score = ln, score
            need = max(1, (len(words) + 1) // 2)
            if best is not None and best_score >= need:
                items.append({"index": i, "verdict": "MET", "quote": best[:200], "feedback": ""})
            else:
                items.append(
                    {"index": i, "verdict": "NOT_MET", "quote": "", "feedback": f"'{criterion}'에 해당하는 내용을 찾지 못했어요."}
                )
        return LlmReply({"items": items}, self.model)


    def chat_json(self, system: str, user: str, *, schema: dict) -> LlmReply:
        if "suggestions" in schema.get("properties", {}):
            return LlmReply(_fake_criteria(user), self.model)
        if "edits" in schema.get("properties", {}):
            return LlmReply(_fake_memory(user), self.model)
        if "phases" in schema.get("properties", {}):
            return LlmReply(_fake_plan(user), self.model)
        if "tasks" in schema.get("properties", {}):
            return LlmReply(_fake_split(user), self.model)
        if "changes" in schema.get("properties", {}):
            return LlmReply(_fake_revise(user), self.model)
        if "sections" in schema.get("properties", {}) or "slides" in schema.get("properties", {}):
            return LlmReply(_fake_deliverable(user, "slides" in schema["properties"]), self.model)
        return self._fake_answer(user)

    def _fake_answer(self, user: str) -> LlmReply:
        """AI 팀원 질문용 가짜 답: 질문 낱말이 가장 많이 겹치는 출처 줄을 인용. '마감'이 있으면 마감 순 작업 목록."""
        question = user.split("<question>")[-1].split("</question>")[0]
        words = {_stem(w) for w in _WORD.findall(question)} - {"뭐", "있어", "알려줘", "어디까지"}
        if "마감" in question:
            ids = [int(m) for m in re.findall(r"^\[T(\d+)\]", user, re.MULTILINE)][:5]
            return LlmReply({"answer": f"마감이 가까운 작업 {len(ids)}개예요.", "quote": "", "quote_source": "",
                             "sources": ["CALENDAR"], "task_ids": ids}, self.model)
        best, best_id, best_score = "", "", 0
        current = ""
        records = user.split("<team>")[-1].split("</team>")[0]
        for ln in records.splitlines():
            m = re.match(r"^\[([TC]\d+)\]", ln)
            if m:
                current = m.group(1)
            # 출처 줄 앞머리("[C15] '작업' 댓글 · 팀원2 · 10/16 14:32: ")를 떼고 내용만 (시각에도 ':'가 있어서 ': '로 자름)
            text = ln.split(": ", 1)[1].strip() if re.match(r"^\[[TC]\d+\]", ln) and ": " in ln else ln.strip()
            score = sum(1 for w in words if w in text)
            if current and text and score > best_score:
                best, best_id, best_score = text, current, score
        if not best_id:
            return LlmReply({"answer": "팀 기록에서 관련 내용을 찾지 못했어요.", "quote": "", "quote_source": "",
                             "sources": [], "task_ids": []}, self.model)
        return LlmReply({"answer": "팀 기록에서 찾은 내용이에요.", "quote": best[:200], "quote_source": best_id,
                         "sources": [best_id], "task_ids": []}, self.model)


_VAGUE = ("꼼꼼", "열심히", "잘 ", "충분", "깔끔", "제대로", "성실")
_ACTIONS = {"회의": ["회의록", "결정 사항", "다음 할 일 3개 이상"],
            "설문": ["설문 링크", "응답 30명 이상 (응답 수 화면 캡처)", "결과 요약 3줄 이상"],
            "발표": ["슬라이드 10장 이내", "슬라이드마다 발표자 노트", "발표 시간 15분 이내 리허설 기록"],
            "조사": ["조사 대상 3개 이상", "대상마다 출처 링크", "요약 3줄 이상"]}


def _fake_criteria(user: str) -> dict:
    """완료 조건 추천·점검 가짜 답 (키 없이 화면 붙일 때): 낱말로 고르는 정해진 예시."""
    m = re.search(r"작업명: (.+)", user)
    title = m.group(1) if m else ""
    pick = next((v for k, v in _ACTIONS.items() if k in title), ["결과물 본문 1문단 이상", "핵심 내용 3개 이상", "참고 자료 출처"])
    current = re.findall(r"^\[(\d+)\] (.+)$", user, re.MULTILINE)
    if "mode: review" not in user:
        return {"suggestions": pick, "reviews": [], "note": "가짜 AI 예시예요. 숫자는 고칠 수 있어요."}
    reviews = []
    for i, text in current:
        vague = any(v in text + " " for v in _VAGUE) or any(k in text and "링크" not in text and "록" not in text for k in ("하기", "돌리기"))
        reviews.append({"index": int(i), "checkable": not vague, "reason": "했다/안 했다로 확인하기 어려워요." if vague else "",
                        "rewrite": pick if vague else []})
    return {"suggestions": [], "reviews": reviews, "note": "가짜 AI 예시예요."}


def _fake_plan(user: str) -> dict:
    """계획 초안 가짜 답 (키 없이 화면 붙일 때): 오늘~최종 마감을 넷으로 나누고 첫 주 작업 3개."""
    from datetime import date, timedelta

    found = re.findall(r"(?:오늘|최종 마감): (\d{4}-\d{2}-\d{2})", user)
    today = date.fromisoformat(found[0]) if found else date.today()
    due = date.fromisoformat(found[1]) if len(found) > 1 else today + timedelta(days=28)
    span = max((due - today).days, 3)
    names = ["자료 조사·기획", "설계", "만들기", "발표 준비"]
    cut = [today + timedelta(days=span * i // 4) for i in range(5)]
    phases = [{"title": n, "start_date": cut[i].isoformat(),
               "end_date": (cut[i + 1] - timedelta(days=1) if i < 3 else due).isoformat()} for i, n in enumerate(names)]
    first = min(today + timedelta(days=6), due)
    tasks = [
        {"title": "비슷한 서비스 3곳 조사", "description": "가짜 AI 예시예요.", "start_date": today.isoformat(),
         "due_date": min(today + timedelta(days=3), due).isoformat(),
         "criteria": ["서비스 3곳", "서비스마다 출처 링크", "우리와 다른 점 3줄 이상"], "phase": names[0]},
        {"title": "아이디어 각자 3개 써 오기", "description": "가짜 AI 예시예요.", "start_date": today.isoformat(),
         "due_date": min(today + timedelta(days=2), due).isoformat(),
         "criteria": ["아이디어 3개 이상", "아이디어마다 대상 사용자 한 줄"], "phase": names[0]},
        {"title": "기획 회의록", "description": "가짜 AI 예시예요.", "start_date": min(today + timedelta(days=3), due).isoformat(),
         "due_date": first.isoformat(), "criteria": ["정한 아이디어 1개", "다음 할 일 3개 이상"], "phase": names[0]},
    ]
    return {"phases": phases, "tasks": tasks, "note": "가짜 AI 예시예요. 날짜와 작업은 고칠 수 있어요."}


def _fake_split(user: str) -> dict:
    """작업 쪼개기 가짜 답: 단계 기간을 셋으로 나눈 조사·초안·점검 작업."""
    from datetime import date, timedelta

    m = re.search(r"기간: (\d{4}-\d{2}-\d{2}).*?~ (\d{4}-\d{2}-\d{2})", user)
    from app.core.time import today_kst

    lo, hi = (date.fromisoformat(m.group(1)), date.fromisoformat(m.group(2))) if m else (today_kst(), today_kst())
    step = max((hi - lo).days // 3, 0)
    names = ["자료 모으기", "초안 쓰기", "함께 점검하기"]
    return {"tasks": [{"title": n, "description": "가짜 AI 예시예요.", "start_date": (lo + timedelta(days=step * i)).isoformat(),
                       "due_date": min(lo + timedelta(days=step * (i + 1)), hi).isoformat(),
                       "criteria": ["결과물 1문단 이상", "출처 링크"]} for i, n in enumerate(names)],
            "note": "가짜 AI 예시예요."}


def _fake_revise(user: str) -> dict:
    """계획 수정 가짜 답: 첫 작업 마감을 이틀 미루고, 점검 작업 하나 추가."""
    from datetime import date, timedelta

    today = re.search(r"오늘: (\d{4}-\d{2}-\d{2})", user)
    from app.core.time import today_kst

    base = date.fromisoformat(today.group(1)) if today else today_kst()
    changes = []
    m = re.search(r"^\[T(\d+)\] 작업 '([^']+)'.*? ~ (\d{4}-\d{2}-\d{2})", user, re.MULTILINE)
    if m:
        due = date.fromisoformat(m.group(3)) + timedelta(days=2)
        changes.append({"op": "update", "target": "task", "id": int(m.group(1)), "title": "", "description": "",
                        "start_date": "", "due_date": due.isoformat(), "criteria": [], "phase": "",
                        "reason": "가짜 AI 예시예요. 마감을 이틀 미뤄요.", "evidence": "요청"})
    changes.append({"op": "add", "target": "task", "id": 0, "title": "바뀐 일정 함께 점검하기", "description": "가짜 AI 예시예요.",
                    "start_date": base.isoformat(), "due_date": (base + timedelta(days=2)).isoformat(),
                    "criteria": ["점검 회의록"], "phase": "", "reason": "가짜 AI 예시예요.", "evidence": "기억"})
    return {"changes": changes, "note": "가짜 AI 예시예요."}


def _fake_deliverable(user: str, ppt: bool) -> dict:
    """AI 팀원 결과물 가짜 답: 자료([S1] …)마다 절이나 슬라이드 하나."""
    found = re.findall(r"^\[(S\d+)\] (?:작업|파일): (.+)$", user, re.MULTILINE)
    if ppt:
        return {"title": "가짜 AI 발표 초안", "slides": [
            {"title": t, "bullets": ["가짜 AI 예시예요.", "자료 내용을 요약해요."], "note": "가짜 발표 대본입니다.", "sources": [k]}
            for k, t in found]}
    return {"title": "가짜 AI 보고서", "summary": "가짜 AI 예시예요.", "sections": [
        {"heading": t, "body": "가짜 AI 예시예요.\n\n자료 내용을 정리해요.", "sources": [k]} for k, t in found]}


def get_client() -> LlmClient | None:
    """설정에 맞는 클라이언트. off면 None (AI 확인 안 함)."""
    s = get_settings()
    if s.LLM_PROVIDER == "fake":
        return FakeClient()
    if s.LLM_PROVIDER == "anthropic":
        return AnthropicClient(s)
    if s.LLM_PROVIDER == "openai":
        return OpenAICompatibleClient(s)
    if s.LLM_PROVIDER == "gemini":
        return GeminiClient(s)
    return None


_FAKE_DATE = re.compile(r"\d{1,2}/\d{1,2}")


def _fake_memory(user: str) -> dict:
    """팀 메모용 가짜 AI: 기록 줄 중 날짜가 있으면 일정, '하기로·정했'이면 정한 것, 교수님·멘토 기록이면 피드백."""
    memory = user.split("<memory>")[-1].split("</memory>")[0]
    records = user.split("<records>")[-1].split("</records>")[0]
    edits: list[dict] = []
    feedback_source = ""
    for raw in records.split("\n"):
        line = raw.strip().lstrip("-*• ").strip()
        if line.startswith("[기록"):
            feedback_source = line.split(" · ")[2] if line.count(" · ") >= 3 and "피드백" in line else ""
            continue
        if not line or line.startswith("###") or line in memory:
            continue
        text = line.split(": ", 1)[-1] if re.match(r"^\d{2}:\d{2} ", line) else line
        if feedback_source:
            edits.append({"op": "add", "section": "피드백", "text": f"{feedback_source}: {text}"[:80], "old": ""})
        elif _FAKE_DATE.search(text) and any(w in text for w in ("까지", "발표", "마감", "회의")):
            edits.append({"op": "add", "section": "일정", "text": text[:80], "old": ""})
        elif any(w in text for w in ("하기로", "정했", "으로 맞추", "로 맞추")):
            edits.append({"op": "add", "section": "정한 것", "text": text[:80], "old": ""})
    edits = edits[:5]
    return {"edits": edits, "summary": f"기록에서 {len(edits)}줄을 메모에 넣었어요." if edits else ""}

