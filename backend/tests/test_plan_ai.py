"""첫 계획 'AI 팀원에게 첫 계획 받기': 날짜·개수·중복 정리, 단계 안 작업, 이름 가리기, 동의·횟수·실패, 계획 넣기."""

from datetime import timedelta

import pytest

from app.core.time import today_kst
from app.services import criteria_ai, plan_ai
from app.services.llm_client import FakeClient, LlmError, LlmReply
from tests.test_tasks import _create


class Recorder:
    model = "test-model"

    def __init__(self, reply=None, error=None):
        self.reply = reply or {}
        self.error = error
        self.prompts: list[str] = []

    def chat_json(self, system, user, *, schema):
        self.prompts.append(user)
        if self.error:
            raise LlmError(self.error)
        return LlmReply({"phases": [], "tasks": [], "note": "", **self.reply}, self.model)


@pytest.fixture
def ai(monkeypatch, settings):
    def _use(fake):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(plan_ai, "get_client", lambda: fake)
        monkeypatch.setattr(criteria_ai, "get_client", lambda: fake)
        return fake

    return _use


def _consent(client, *people_):
    for p in people_:
        client.put("/api/users/me/llm-consent", json={"agree": True}, headers=p.headers)


def _d(n: int) -> str:
    return (today_kst() + timedelta(days=n)).isoformat()


def _draft(client, project, who, **body):
    payload = {"final_due": _d(30), "outputs": ["발표 슬라이드"], "team_size": 4, "style": "daily", **body}
    return client.post(f"/api/projects/{project['id']}/plan/draft", json=payload, headers=who.headers)


def _task(title, start, due, phase):
    return {"title": title, "description": "", "start_date": start, "due_date": due, "criteria": [], "phase": phase}


def _titles(body):
    return {p["title"]: [t["title"] for t in p["tasks"]] for p in body["phases"]}


def test_dates_counts_and_duplicates_are_fixed_by_server(client, project, people, ai):
    me = people["seoyeon"]  # 조장이 아니어도 됨
    _consent(client, me)
    _create(client, project, people["minjun"], title="경쟁 서비스 조사")
    ai(Recorder({
        "phases": [
            {"title": "만들기", "start_date": _d(10), "end_date": _d(25)},
            {"title": "기획", "start_date": _d(-5), "end_date": _d(9)},  # 오늘 전 → 오늘로
            {"title": "발표", "start_date": _d(26), "end_date": _d(60)},  # 마감 뒤 → 마감으로
            {"title": "", "start_date": _d(1), "end_date": _d(2)},
            {"title": "날짜 없음", "start_date": "다음 주", "end_date": _d(2)},
        ],
        "tasks": [
            _task("  경쟁 서비스 조사 ", _d(0), _d(3), "기획"),  # 이미 있는 작업
            {**_task("화면 설계서 초안", _d(-3), _d(-1), "기획"), "description": "주요 화면 5개",
             "criteria": ["화면 5개", "화면 5개", " 화면마다 버튼 설명 "]},
            _task("아이디어 각자 3개", _d(0), _d(2), "없는 단계"),  # 시작일로 '기획'에
            _task("앱 화면 만들기", _d(12), _d(14), "모름"),  # 시작일로 '만들기'에
            _task("최종 발표 리허설", _d(27), _d(29), "발표"),  # 2주 뒤 → 뺌
            _task("아이디어 각자 3개", _d(1), _d(2), ""),  # 중복
        ],
        "note": "발표 1주 전까지 구현을 마친다고 봤어요.",
    }))
    res = _draft(client, project, me)
    assert res.status_code == 200, res.text
    body = res.json()
    assert _titles(body) == {"기획": ["화면 설계서 초안", "아이디어 각자 3개"], "만들기": ["앱 화면 만들기"], "발표": []}
    assert body["phases"][0]["start_date"] == _d(0)
    assert body["phases"][2]["end_date"] == _d(30)
    design = body["phases"][0]["tasks"][0]
    assert (design["start_date"], design["due_date"]) == (_d(0), _d(0))  # 지난 날짜 → 오늘
    assert design["criteria"] == ["화면 5개", "화면마다 버튼 설명"]
    assert body["dropped"] == 3
    assert body["note"].startswith("발표 1주 전")
    assert body["style"] == "daily" and body["remaining_today"] > 0 and body["ai_usage"]["limit_tokens"] > 0


def test_full_style_keeps_later_tasks_and_caps_count(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    many = [_task(f"작업 {i}", _d(i), _d(i + 1), "") for i in range(20)]
    fake = ai(Recorder({"phases": [{"title": "전부", "start_date": _d(0), "end_date": _d(30)}], "tasks": many}))
    body = _draft(client, project, me, style="full").json()
    assert len(body["phases"][0]["tasks"]) == 15 and body["dropped"] == 5
    assert body["phases"][0]["tasks"][-1]["title"] == "작업 14"  # 2주 뒤 작업도 남음
    assert "처음에 나누고 각자" in fake.prompts[0]


def test_no_phases_from_ai_gives_one_phase(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder({"tasks": [_task("자료 조사", _d(0), _d(2), "")]}))
    body = _draft(client, project, me).json()
    assert _titles(body) == {"첫 작업": ["자료 조사"]}


def test_names_and_contacts_hidden_then_restored(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    fake = ai(Recorder({"tasks": [_task("팀원2 발표 자료 검토", _d(0), _d(2), "")]}))
    res = _draft(client, project, me, goal="서연이랑 앱 만들기", note="연락은 minjun@example.com")
    assert res.status_code == 200, res.text
    prompt = fake.prompts[0]
    assert "서연" not in prompt and "minjun@example.com" not in prompt and "팀원2" in prompt
    assert res.json()["phases"][0]["tasks"][0]["title"] == "서연 발표 자료 검토"


def test_prompt_has_project_context(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    _create(client, project, me, title="회의록 정리")
    fake = ai(Recorder())
    _draft(client, project, me, outputs=["보고서", "발표 슬라이드"], team_size=5, way_of_working="주 1회 회의")
    prompt = fake.prompts[0]
    assert f"오늘: {_d(0)}" in prompt and f"최종 마감: {_d(30)}" in prompt and "남은 날: 30일" in prompt
    assert "프로젝트 소개: 캡스톤" in prompt and "팀원 수: 5" in prompt
    assert "내야 하는 결과물: 보고서, 발표 슬라이드" in prompt and "매일 보고 다음 일" in prompt
    assert "주 1회 회의" in prompt and "- 회의록 정리" in prompt
    _draft(client, project, me, team_size=None)
    assert "팀원 수: 3" in fake.prompts[1]  # 안 보내면 지금 팀원 수


def test_rules_consent_due_limit_failure(client, project, people, ai, monkeypatch, settings, db):
    me = people["minjun"]
    ai(Recorder())
    assert _draft(client, project, me).json()["code"] == "PLAN_CONSENT_REQUIRED"
    _consent(client, me)
    assert _draft(client, project, me, final_due=_d(-1)).json()["code"] == "PLAN_DUE_PAST"
    assert _draft(client, project, me, final_due=_d(400)).json()["code"] == "PLAN_DUE_TOO_FAR"
    assert _draft(client, project, me, style="weekly").status_code == 422
    assert client.post(f"/api/projects/{project['id']}/plan/draft", json={"final_due": _d(5)},
                       headers=people["outsider"].headers).status_code in (403, 404)

    ai(Recorder(error="timeout"))
    res = _draft(client, project, me)
    assert res.status_code == 502 and res.json()["code"] == "PLAN_AI_FAILED"

    # 팀 공용 하루 토큰을 다 쓰면 (11/20)
    from tests.test_ai_budget import spend

    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 1_000)
    spend(db, project["id"], 1_000, "ASK")
    res = _draft(client, project, me)
    assert res.status_code == 429 and res.json()["code"] == "PLAN_DAILY_LIMIT"

    monkeypatch.setattr(plan_ai, "get_client", lambda: None)
    assert _draft(client, project, me).json()["code"] == "PLAN_AI_OFF"


def test_goal_required_when_no_description_and_no_outputs(client, people, ai):
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder())
    made = client.post("/api/projects", json={"name": "빈 프로젝트"}, headers=me.headers).json()
    res = client.post(f"/api/projects/{made['id']}/plan/draft", json={"final_due": _d(10)}, headers=me.headers)
    assert res.status_code == 400 and res.json()["code"] == "PLAN_GOAL_REQUIRED"
    res = client.post(f"/api/projects/{made['id']}/plan/draft", json={"final_due": _d(10), "outputs": ["보고서"]},
                      headers=me.headers)
    assert res.status_code == 200, res.text


# ---------- 계획 넣기 (#35 InitialPlan이 보내는 모양 그대로) ----------

def _apply(client, project, who, phases):
    body = {"setup": {"name": "x", "due": _d(30), "outputs": ["보고서"], "size": "4명", "style": "daily"},
            "phases": phases}
    return client.post(f"/api/projects/{project['id']}/initial-plan", json=body, headers=who.headers)


def test_apply_creates_all_tasks(client, project, people):
    me = people["seoyeon"]  # 조장 아니어도 됨
    other = people["minjun"]
    res = _apply(client, project, me, [
        {"id": "p1", "name": "1 · 목표", "tasks": [
            {"id": "t1", "title": "목표 정리", "due": _d(3), "owner": "", "conditions": "목표 3개 정리"},
            {"id": "t2", "title": "자료 조사", "due": _d(5), "owner": str(other.id),
             "conditions": ["자료 3개", "출처 링크"]},
        ]},
        {"id": "p2", "name": "2 · 큰 단계", "tasks": []},
    ])
    assert res.status_code == 201, res.text
    assert res.json()["created"] == 2
    tasks = client.get(f"/api/projects/{project['id']}/tasks", headers=me.headers).json()
    tasks = {t["title"]: t for t in tasks}
    first, second = tasks["목표 정리"], tasks["자료 조사"]
    assert first["assignees"] == [] and first["unassigned"] is True  # 미정은 미정 그대로 (11/21 회의)
    assert [a["user_id"] for a in second["assignees"]] == [other.id]
    detail = client.get(f"/api/projects/{project['id']}/tasks/{first['id']}", headers=me.headers).json()
    assert detail["start_date"] == _d(0) and detail["completion_criteria"] == ["목표 3개 정리"]


def test_apply_is_all_or_nothing(client, project, people):
    me = people["minjun"]
    before = client.get(f"/api/projects/{project['id']}/tasks", headers=me.headers).json()
    res = _apply(client, project, me, [{"name": "단계", "tasks": [
        {"title": "괜찮은 작업", "due": _d(3), "owner": ""},
        {"title": "밖 사람 담당", "due": _d(3), "owner": str(people["outsider"].id)},
    ]}])
    assert res.status_code == 422, res.text
    err = res.json()["errors"][0]
    assert err["field"].startswith("phases[0].tasks[1].") and "밖 사람 담당" in err["message"]
    after = client.get(f"/api/projects/{project['id']}/tasks", headers=me.headers).json()
    assert after == before  # 첫 작업도 안 생김

    assert _apply(client, project, me, [{"name": "단계", "tasks": [
        {"title": "지난 마감", "due": _d(-1), "owner": ""}]}]).status_code == 422
    assert _apply(client, project, me, [{"name": "", "tasks": []}]).json()["code"] == "PLAN_EMPTY"
    # 11/17: 이름 있는 단계는 작업이 없어도 저장 (daily의 나중 단계)
    assert _apply(client, project, me, [{"name": "빈 단계", "tasks": []}]).json()["phase_ids"]
    assert _apply(client, project, people["outsider"], [{"name": "단계", "tasks": [
        {"title": "x", "due": _d(3)}]}]).status_code in (403, 404)


def test_fake_ai_end_to_end(client, project, people, ai):
    """가짜 AI 초안 → 화면 모양(name·due·owner·conditions)으로 바꿔 → 계획 넣기."""
    me = people["minjun"]
    _consent(client, me)
    ai(FakeClient())
    res = _draft(client, project, me, final_due=_d(20))
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body["phases"]) == 4 and body["phases"][-1]["end_date"] == _d(20)
    assert sum(len(p["tasks"]) for p in body["phases"]) == 3
    phases = [{"name": p["title"], "tasks": [
        {"title": t["title"], "start": t["start_date"], "due": t["due_date"], "owner": "",
         "conditions": "\n".join(t["criteria"])} for t in p["tasks"]]} for p in body["phases"]]
    made = _apply(client, project, me, phases)
    assert made.status_code == 201 and made.json()["created"] == 3, made.text


def test_apply_keeps_unassigned_tasks_unassigned(client, project, people):
    """11/21 회의: 계획 넣을 때 담당 미정은 넣은 사람에게 자동 배정하지 않고 미정 그대로 + 눈에 띄게."""
    lead, s = people["minjun"], people["seoyeon"]
    body = {"phases": [{"name": "1단계", "tasks": [
        {"title": "미정 작업", "due": _d(3), "owner": "", "conditions": ["a"]},
        {"title": "서연 작업", "due": _d(3), "owner": s.id, "conditions": ["a"]}]}]}
    res = client.post(f"/api/projects/{project['id']}/initial-plan", json=body, headers=lead.headers)
    assert res.status_code == 201, res.text
    tasks = {t["title"]: t for t in client.get(f"/api/projects/{project['id']}/tasks", headers=lead.headers).json()}
    assert tasks["미정 작업"]["assignees"] == [] and tasks["미정 작업"]["unassigned"] is True
    assert tasks["서연 작업"]["unassigned"] is False
    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert [a["kind"] for a in att] == ["NO_ASSIGNEE"] and att[0]["task"]["title"] == "미정 작업"
    # 조장이 나중에 담당을 정하면 띠에서 사라지고 그 사람에게 알림
    client.patch(f"/api/projects/{project['id']}/tasks/{tasks['미정 작업']['id']}", json={"assignee_ids": [s.id]},
                 headers=lead.headers)
    assert client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json() == []


def test_interpret_fixes_task_dates_into_phase_and_seven_days():
    """11/29 평가: AI가 8일짜리 작업, 단계 끝을 넘는 작업을 자주 냄 → 서버가 맞춤."""
    from datetime import date

    from app.services.plan_ai import interpret

    data = {"phases": [{"title": "조사", "start_date": "2026-11-17", "end_date": "2026-11-23"},
                       {"title": "작성", "start_date": "2026-11-24", "end_date": "2026-12-05"}],
            "tasks": [{"title": "8일짜리", "start_date": "2026-11-24", "due_date": "2026-12-01", "phase": "작성"},
                      {"title": "단계 넘김", "start_date": "2026-11-20", "due_date": "2026-11-26", "phase": "조사"},
                      {"title": "이름만 다른 단계", "start_date": "2026-11-25", "due_date": "2026-11-27", "phase": "조사"}]}
    out = interpret(data, today=date(2026, 11, 17), final_due=date(2026, 12, 5), existing_titles=[], style="full")
    got = {t["title"]: (p["title"], t["start_date"], t["due_date"]) for p in out["phases"] for t in p["tasks"]}
    assert got["8일짜리"] == ("작성", date(2026, 11, 24), date(2026, 11, 30))
    assert got["단계 넘김"] == ("조사", date(2026, 11, 20), date(2026, 11, 23))
    assert got["이름만 다른 단계"] == ("작성", date(2026, 11, 25), date(2026, 11, 27))


def test_interpret_drops_unreadable_titles():
    """12/2 평가: 빈칸만이거나 러시아어 같은 알 수 없는 제목은 버림."""
    from datetime import date

    from app.services.plan_ai import shape_split

    data = {"tasks": [{"title": "  ", "start_date": "2026-12-01", "due_date": "2026-12-02"},
                      {"title": "сервер агрегат", "start_date": "2026-12-01", "due_date": "2026-12-02"},
                      {"title": "서버 배포", "start_date": "2026-12-01", "due_date": "2026-12-02"}]}
    out = shape_split(data, lo=date(2026, 12, 1), hi=date(2026, 12, 4), existing_titles=[])
    assert [t["title"] for t in out["phases"][0]["tasks"]] == ["서버 배포"]
