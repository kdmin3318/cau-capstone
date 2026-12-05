"""대화 후 계획 수정 초안 (11/17 인준): 추가·변경·삭제 제안 → 사람이 고침 → 한 번에 반영."""

import pytest

from app.services import plan_revise
from app.services.llm_client import FakeClient, LlmReply
from tests.test_assistant import Recorder as ChatRecorder
from tests.test_assistant import _ask
from tests.test_assistant import ai as chat_ai  # noqa: F401  (fixture)
from tests.test_plan_ai import _consent, _d
from tests.test_tasks import _base, _create


def _p(project, tail=""):
    return f"/api/projects/{project['id']}{tail}"


class Fixed:
    model = "test"

    def __init__(self, data):
        self.data, self.prompts = data, []

    def chat_json(self, system, user, *, schema):
        self.prompts.append(user)
        return LlmReply(self.data(user) if callable(self.data) else self.data, self.model)


@pytest.fixture
def ai(monkeypatch, settings):
    def _use(fake):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(plan_revise, "get_client", lambda: fake)
        return fake
    return _use


@pytest.fixture
def plan(client, project, people):
    lead = people["minjun"]
    ph = client.post(_p(project, "/phases"), json={"title": "발표 준비", "start_date": _d(0), "end_date": _d(14)},
                     headers=lead.headers).json()
    slides = _create(client, project, lead, title="발표 슬라이드", assignee_ids=[people["seoyeon"].id],
                     due_date=_d(10), phase_id=ph["id"]).json()
    survey = _create(client, project, lead, title="설문 돌리기", due_date=_d(6)).json()
    return {"phase": ph, "slides": slides, "survey": survey}


def test_propose_shows_before_after_and_drops_bad_items(client, project, people, plan, ai):
    lead = people["minjun"]
    _consent(client, lead)
    s, sv, ph = plan["slides"], plan["survey"], plan["phase"]
    fake = ai(Fixed({"changes": [
        {"op": "update", "target": "task", "id": s["id"], "title": "", "description": "", "start_date": "",
         "due_date": _d(5), "criteria": [], "phase": "", "reason": "발표가 당겨져서 마감을 앞당겨요."},
        {"op": "update", "target": "phase", "id": ph["id"], "title": "", "description": "", "start_date": "",
         "due_date": _d(7), "criteria": [], "phase": "", "reason": "단계도 줄여요."},
        {"op": "add", "target": "task", "id": 0, "title": "리허설", "description": "한 번 맞춰 봐요.", "start_date": _d(5),
         "due_date": _d(6), "criteria": ["리허설 녹음 링크"], "phase": "발표 준비", "reason": "발표 전에 연습해요."},
        {"op": "delete", "target": "task", "id": sv["id"], "title": "", "description": "", "start_date": "", "due_date": "",
         "criteria": [], "phase": "", "reason": "설문은 빼기로 했어요."},
        {"op": "update", "target": "task", "id": 999999, "title": "없는 작업", "description": "", "start_date": "",
         "due_date": "", "criteria": [], "phase": "", "reason": "x"},  # 없는 번호 → 버림
        {"op": "update", "target": "task", "id": s["id"], "title": "발표 슬라이드", "description": "", "start_date": "",
         "due_date": "", "criteria": [], "phase": "", "reason": "x"},  # 바뀌는 게 없음 → 버림
        {"op": "add", "target": "task", "id": 0, "title": "지난 날짜", "description": "", "start_date": _d(-5),
         "due_date": _d(-3), "criteria": [], "phase": "", "reason": "x"},
    ], "note": "발표가 당겨져서 앞당겼어요."}))
    out = client.post(_p(project, "/plan/revise"), json={"request": "중간 발표가 1주 당겨졌어"}, headers=lead.headers).json()
    assert f"[T{s['id']}] 작업 '발표 슬라이드'" in fake.prompts[0] and "<request>" in fake.prompts[0]
    assert "서연" not in fake.prompts[0]  # 이름은 팀원N
    ch = {c["key"]: c for c in out["changes"]}
    assert len(out["changes"]) == 5
    assert ch["c1"]["before"]["due_date"] == _d(10) and ch["c1"]["after"] == {"due_date": _d(5)}
    assert ch["c2"]["target"] == "phase" and ch["c2"]["before"]["due_date"] == _d(14)
    assert ch["c3"]["after"]["phase_id"] == ph["id"] and ch["c3"]["id"] is None
    assert ch["c4"]["op"] == "delete" and ch["c4"]["before"]["title"] == "설문 돌리기"
    assert ch["c7"]["after"]["due_date"] >= _d(0)  # 지난 날짜는 오늘 뒤로
    cur = client.get(_p(project, "/plan/drafts/current"), params={"kind": "REVISION"}, headers=lead.headers).json()
    assert cur["id"] == out["draft_id"] and cur["data"]["changes"] == out["changes"]


def test_apply_all_or_nothing_and_once(client, project, people, plan, ai):
    lead, s = people["minjun"], people["seoyeon"]
    _consent(client, lead)
    ai(FakeClient())
    draft = client.post(_p(project, "/plan/revise"), json={"request": "바뀌었어"}, headers=lead.headers).json()
    sl, sv, ph = plan["slides"], plan["survey"], plan["phase"]
    changes = [
        {"op": "update", "target": "task", "id": sl["id"], "due_date": _d(5), "title": "발표 슬라이드 (줄임)"},
        {"op": "add", "target": "phase", "title": "리허설 주간", "start_date": _d(5), "due_date": _d(7)},
        {"op": "add", "target": "task", "title": "리허설", "due_date": _d(6), "phase_title": "리허설 주간",
         "owner_ids": [s.id], "criteria": ["녹음 링크"]},
        {"op": "delete", "target": "task", "id": sv["id"]},
        {"op": "update", "target": "phase", "id": ph["id"], "due_date": _d(8)},
    ]
    # 서연은 마감을 못 바꿈 → 전부 취소
    bad = client.post(_p(project, "/plan/revise/apply"), json={"changes": changes, "draft_id": draft["draft_id"]},
                      headers=s.headers)
    assert bad.status_code == 403
    assert client.get(f"{_base(project)}/{sv['id']}", headers=lead.headers).status_code == 200  # 안 지워짐
    assert len(client.get(_p(project, "/phases"), headers=lead.headers).json()) == 1

    out = client.post(_p(project, "/plan/revise/apply"),
                      json={"changes": changes, "draft_id": draft["draft_id"], "draft_version": draft["draft_version"]},
                      headers=lead.headers).json()
    assert out["updated_task_ids"] == [sl["id"]] and out["deleted_task_ids"] == [sv["id"]]
    assert len(out["created_phase_ids"]) == 1 and out["updated_phase_ids"] == [ph["id"]]
    new = client.get(f"{_base(project)}/{out['created_task_ids'][0]}", headers=lead.headers).json()
    assert new["phase_id"] == out["created_phase_ids"][0] and new["assignees"][0]["user_id"] == s.id
    t = client.get(f"{_base(project)}/{sl['id']}", headers=lead.headers).json()
    assert (t["title"], t["due_date"]) == ("발표 슬라이드 (줄임)", _d(5))
    again = client.post(_p(project, "/plan/revise/apply"), json={"changes": changes, "draft_id": draft["draft_id"]},
                        headers=lead.headers)
    assert again.status_code == 409 and again.json()["code"] == "PLAN_ALREADY_APPLIED"

    err = client.post(_p(project, "/plan/revise/apply"), json={"changes": [
        {"op": "update", "target": "task", "id": sl["id"], "title": "괜찮음"},
        {"op": "add", "target": "task", "title": "마감 없음"}]}, headers=lead.headers)
    assert err.status_code == 422 and err.json()["errors"][0]["field"].startswith("changes[1]")
    assert client.get(f"{_base(project)}/{sl['id']}", headers=lead.headers).json()["title"] == "발표 슬라이드 (줄임)"


def test_revise_with_chat_message(client, project, people, plan, ai, chat_ai):  # noqa: F811
    lead = people["minjun"]
    _consent(client, lead)
    chat_ai(ChatRecorder(reply={"answer": "알겠어요."}))
    msg = _ask(client, project, lead, "교수님이 설문 빼라고 하셨어").json()
    fake = ai(Fixed({"changes": [], "note": "바꿀 게 없어요."}))
    out = client.post(_p(project, "/plan/revise"), json={"request": "그거 반영해 줘", "message_id": msg["id"]},
                      headers=lead.headers).json()
    assert "<chat>" in fake.prompts[0] and "설문 빼라고" in fake.prompts[0] and out["changes"] == []
    other = client.post(_p(project, "/plan/revise"), json={"request": "x", "message_id": msg["id"]},
                        headers=people["seoyeon"].headers)
    assert other.status_code in (403, 404)  # 남의 대화는 못 씀 (서연은 동의도 안 함)


def test_revision_draft_not_wiped_by_other_member(client, project, people, ai):
    """11/20 동민 #45: 누가 수정안을 검토하는데 다른 팀원이 새 수정안을 받으면 앞 것이 사라지던 문제."""
    lead, s = people["minjun"], people["seoyeon"]
    _consent(client, lead, s, people["hyunwoo"])
    ai(FakeClient())
    mine = client.post(_p(project, "/plan/revise"), json={"request": "중간 발표가 당겨졌어"}, headers=s.headers).json()
    r = client.post(_p(project, "/plan/revise"), json={"request": "다른 거"}, headers=people["hyunwoo"].headers)
    assert r.status_code == 403 and r.json()["code"] == "PLAN_DRAFT_OWNED"
    cur = client.get(_p(project, "/plan/drafts/current?kind=REVISION"), headers=s.headers).json()
    assert cur["id"] == mine["draft_id"] and cur["status"] == "OPEN"
    # 조장도 서연이 방금 받은(=검토 중인) 수정안이면 한 번 묻고, 확인하면 새로 받음
    r = client.post(_p(project, "/plan/revise"), json={"request": "다른 거"}, headers=lead.headers)
    assert r.status_code == 409 and r.json()["code"] == "PLAN_DRAFT_IN_USE"
    assert client.post(_p(project, "/plan/revise"), json={"request": "다른 거", "force": True},
                       headers=lead.headers).status_code == 200


# ---------- 11/20 동민 #45: 계획 수정 전에 기억부터 (채팅에서만 정한 것도) ----------

def _chat(db, project, who, question, answer="알겠어요.", memory_update=None):
    from app.models import AssistantMessage

    m = AssistantMessage(team_id=project["id"], user_id=who.id, kind="ASK", question=question, status="DONE",
                         answer={"answer": answer, **({"memory_update": memory_update} if memory_update else {})})
    db.add(m)
    db.commit()
    return m.id


def test_revise_reads_new_chats_into_memory_first(client, project, people, ai, db, monkeypatch):
    from app.services import memory
    from tests.test_memory import Recorder as MemRecorder

    lead = people["minjun"]
    _consent(client, lead)
    decided = _chat(db, project, lead, "민준: 중간 점검 12/4로 하기로 했어")
    _chat(db, project, lead, "이미 적은 대화", memory_update={"lines": ["x"], "undone": False})  # 대화 중 이미 적음
    mem = MemRecorder({"edits": [{"op": "add", "section": "일정", "text": "12/4 중간 점검", "old": "", "from": [f"C{decided}"]}],
                       "summary": "중간 점검 날짜"})
    monkeypatch.setattr(memory, "get_client", lambda: mem)
    class Rec(FakeClient):
        def __init__(self):
            self.prompts: list[str] = []

        def chat_json(self, system, user, *, schema):
            self.prompts.append(user)
            return super().chat_json(system, user, schema=schema)

    rec = ai(Rec())
    out = client.post(_p(project, "/plan/revise"), json={"request": "일정 맞춰 줘"}, headers=lead.headers).json()
    assert out["memory_refresh"] == {"records": False, "chats": 1, "changed": True, "failed": False, "skipped": False}
    sent = mem.prompts[0]
    assert f"[대화 C{decided}]" in sent and "이미 적은 대화" not in sent and "민준" not in sent  # 이름은 팀원N
    assert "12/4 중간 점검" in rec.prompts[0].split("<memory>")[1]  # 계획 수정이 새 기억을 봄
    m = client.get(f"/api/projects/{project['id']}/memory", headers=lead.headers).json()
    line = {x["text"]: x for x in m["lines"]}["12/4 중간 점검"]
    assert line["kind"] == "CHAT" and line["chat_message_ids"] == [decided]
    # 다시 누르면 읽은 채팅은 다시 안 읽음
    client.post(_p(project, "/plan/revise"), json={"request": "다시", "force": True}, headers=lead.headers)
    assert len(mem.prompts) == 1


def test_revise_goes_on_when_memory_fails(client, project, people, ai, db, monkeypatch):
    from app.services import memory
    from tests.test_memory import Recorder as MemRecorder

    lead = people["minjun"]
    _consent(client, lead)
    _chat(db, project, lead, "발표는 서연이 하기로 했어")
    monkeypatch.setattr(memory, "get_client", lambda: MemRecorder(error="HTTP 503"))
    ai(FakeClient())
    res = client.post(_p(project, "/plan/revise"), json={"request": "x"}, headers=lead.headers)
    assert res.status_code == 200 and res.json()["memory_refresh"]["failed"] is True


def test_prepare_then_revise_shows_two_steps(client, project, people, ai, db, monkeypatch):
    """11/20 동민: 화면이 '1/2 기억 정리 중' → '2/2 계획 만드는 중'을 보여 줄 수 있게 따로 부르기."""
    from app.services import memory
    from tests.test_memory import Recorder as MemRecorder

    lead = people["minjun"]
    _consent(client, lead)
    _chat(db, project, lead, "발표 연습은 11/26으로 하기로 했어")
    mem = MemRecorder({"edits": [{"op": "add", "section": "일정", "text": "11/26 발표 연습", "old": ""}], "summary": ""})
    monkeypatch.setattr(memory, "get_client", lambda: mem)
    ai(FakeClient())
    first = client.post(_p(project, "/plan/prepare"), headers=lead.headers).json()
    assert first == {"records": False, "chats": 1, "changed": True, "failed": False, "skipped": False}
    out = client.post(_p(project, "/plan/revise"), json={"request": "일정 맞춰 줘"}, headers=lead.headers).json()
    assert out["memory_refresh"]["chats"] == 0 and len(mem.prompts) == 1  # 이미 정리해서 바로 지나감
    assert client.post(_p(project, "/plan/prepare"), headers=people["hyunwoo"].headers).status_code == 403


def test_prepare_skips_when_budget_used(client, project, people, ai, db, settings, monkeypatch):
    from app.services import memory
    from tests.test_ai_budget import spend
    from tests.test_memory import Recorder as MemRecorder

    lead = people["minjun"]
    _consent(client, lead)
    _chat(db, project, lead, "발표는 서연이 하기로 했어")
    mem = MemRecorder()
    monkeypatch.setattr(memory, "get_client", lambda: mem)
    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 1_000)
    spend(db, project["id"], 1_000, "ASK")
    out = client.post(_p(project, "/plan/prepare"), headers=lead.headers).json()
    assert out["skipped"] is True and mem.prompts == []


# ---------- 11/21 동민: 버튼만 눌러도 (요청 글 없이) ----------

def test_revise_without_request_uses_memory_and_recent_chats(client, project, people, ai, db):
    lead = people["minjun"]
    _consent(client, lead)
    _chat(db, project, lead, "리허설은 12/9로 하기로 했어")

    class Rec(FakeClient):
        def __init__(self):
            self.prompts: list[str] = []

        def chat_json(self, system, user, *, schema):
            self.prompts.append(user)
            return super().chat_json(system, user, schema=schema)

    rec = ai(Rec())
    out = client.post(_p(project, "/plan/revise"), json={}, headers=lead.headers)
    assert out.status_code == 200, out.text
    sent = rec.prompts[0]
    assert "<request>" not in sent and "<chats>" in sent and "리허설은 12/9" in sent and "민준" not in sent
    body = out.json()
    assert body["up_to_date"] is False and body["changes"][0]["evidence"]


def test_revise_nothing_to_change_makes_no_draft(client, project, people, ai, db):
    lead, s = people["minjun"], people["seoyeon"]
    _consent(client, lead, s)
    from tests.test_plan_ai import Recorder

    ai(FakeClient())
    mine = client.post(_p(project, "/plan/revise"), json={"request": "x"}, headers=s.headers).json()
    ai(Recorder({"changes": [], "note": ""}))
    out = client.post(_p(project, "/plan/revise"), json={}, headers=s.headers).json()
    assert out["up_to_date"] is True and out["draft_id"] is None and "기억과 맞아요" in out["note"]
    cur = client.get(_p(project, "/plan/drafts/current?kind=REVISION"), headers=s.headers).json()
    assert cur["id"] == mine["draft_id"] and cur["status"] == "OPEN"  # 보던 수정안은 그대로


def test_recent_chats_include_advice(client, project, people, db):
    from app.services import plan_revise

    lead = people["minjun"]
    from app.models import AssistantMessage

    db.add(AssistantMessage(team_id=project["id"], user_id=lead.id, kind="ASK", question="데모 앞? 뒤?", status="DONE",
                            answer={"answer": "기록에 없어요.", "advice": "앞에 넣어 보세요."}))
    db.commit()
    [line] = plan_revise._recent_chats(db, project["id"])
    assert "조언: 앞에 넣어 보세요." in line
    assert "그렇게 하자\"고 해야 근거" in plan_revise.SYSTEM_PROMPT and "행사 전에 끝나게" in plan_revise.SYSTEM_PROMPT


def test_memory_sweep_sees_advice(client, project, people, db, monkeypatch):
    """조언 → 'ㅇㅋ 그렇게 하자'만 있는 대화도 계획 전 기억 정리에서 무엇을 정했는지 알 수 있게."""
    from app.models import AssistantMessage
    from app.services import memory
    from tests.test_memory import Recorder as MemRecorder

    lead = people["minjun"]
    _consent(client, lead)
    db.add(AssistantMessage(team_id=project["id"], user_id=lead.id, kind="ASK", question="데모 앞에 넣을까 뒤에 넣을까?",
                            status="DONE", answer={"answer": "기록에 없어요.", "advice": "발표 앞부분에 넣어 보세요."}))
    db.commit()
    _chat(db, project, lead, "ㅇㅋ 그렇게 하자")
    mem = MemRecorder()
    monkeypatch.setattr(memory, "get_client", lambda: mem)
    client.post(_p(project, "/plan/prepare"), headers=lead.headers)
    assert "AI 팀원 조언: 발표 앞부분에 넣어 보세요." in mem.prompts[0]


def test_note_says_what_was_dropped():
    """12/4 동민: 서버가 끝난 작업 제안을 버려도 노트는 "두 가지 고쳤어요" 그대로였음."""
    from types import SimpleNamespace

    tasks = [SimpleNamespace(id=1, status="COMPLETED"), SimpleNamespace(id=2, status="IN_PROGRESS")]
    data = {"changes": [{"op": "update", "target": "task", "id": 1}, {"op": "update", "target": "task", "id": 2},
                        {"op": "update", "target": "task", "id": 99}]}
    kept = [{"id": 2}]
    note = plan_revise.dropped_note(data, kept, tasks)
    assert note.startswith("제안 3개 중 1개는 이미 끝난 작업이라, 1개는 계획에 맞지 않아 뺐어요.")
    assert "새 작업으로" in note
    assert plan_revise.dropped_note({"changes": [{"op": "add"}]}, [{"id": None}], tasks) == ""
