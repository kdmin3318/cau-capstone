"""팀 메모 (AI 팀원의 기억): 사람이 고치기·버전·되돌리기, AI가 기록을 읽고 줄 단위로 고치기."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.time import now_utc
from app.models import TeamMemory
from app.services import assistant, memory
from app.services.llm_client import FakeClient, LlmError, LlmReply
from tests.test_records import _new


def _url(project, tail=""):
    return f"/api/projects/{project['id']}/memory{tail}"


def _consent(client, *people_):
    for p in people_:
        client.put("/api/users/me/llm-consent", json={"agree": True}, headers=p.headers)


class Recorder:
    model = "test-model"

    def __init__(self, reply=None, error=None):
        self.reply = reply or {"edits": [], "summary": ""}
        self.error = error
        self.prompts: list[str] = []

    def chat_json(self, system, user, *, schema):
        self.prompts.append(user)
        if self.error:
            raise LlmError(self.error)
        return LlmReply(self.reply, self.model)


@pytest.fixture
def ai(monkeypatch, settings):
    def _use(fake):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(memory, "get_client", lambda: fake)
        return fake

    return _use


def _later(minutes):
    return now_utc() + timedelta(minutes=minutes)


# ---------- 사람 ----------

def test_open_save_conflict_and_revisions(client, project, people):
    s, h = people["seoyeon"], people["hyunwoo"]
    m = client.get(_url(project), headers=s.headers).json()
    assert m["body"] == memory.TEMPLATE and m["version"] == 1 and m["updated_by"] is None and m["ai_pending"] is False
    body = memory.TEMPLATE.replace("## 일정\n", "## 일정\n- 11/20 중간 발표\n")
    saved = client.put(_url(project), json={"body": body, "base_version": 1}, headers=s.headers).json()
    assert saved["version"] == 2 and saved["updated_by"]["name"] == "서연"
    # 같은 글은 버전 안 올림
    assert client.put(_url(project), json={"body": body, "base_version": 2}, headers=h.headers).json()["version"] == 2
    # 그사이 바뀌었으면 409
    res = client.put(_url(project), json={"body": body + "x", "base_version": 1}, headers=h.headers)
    assert res.status_code == 409 and res.json()["code"] == "VERSION_CONFLICT"
    revs = client.get(_url(project, "/revisions"), headers=h.headers).json()
    assert [(r["version"], r["source"]) for r in revs] == [(2, "HUMAN"), (1, "INIT")]
    assert revs[0]["summary"] == "1줄 추가" and revs[0]["edited_by"]["name"] == "서연"
    assert client.get(_url(project), headers=people["outsider"].headers).status_code == 403
    assert client.put(_url(project), json={"body": "x" * 10001}, headers=s.headers).status_code == 422


def test_revert(client, project, people):
    s = people["seoyeon"]
    client.get(_url(project), headers=s.headers)
    client.put(_url(project), json={"body": "## 정한 것\n- 엉망"}, headers=s.headers)
    old = client.get(_url(project, "/revisions/1"), headers=s.headers).json()
    assert old["body"] == memory.TEMPLATE and old["source"] == "INIT"
    back = client.post(_url(project, "/revert"), json={"version": 1, "base_version": 2}, headers=s.headers).json()
    assert back["body"] == memory.TEMPLATE and back["version"] == 3
    rev = client.get(_url(project, "/revisions"), headers=s.headers).json()[0]
    assert rev["source"] == "REVERT" and rev["summary"] == "1번 버전으로 되돌림"
    assert client.post(_url(project, "/revert"), json={"version": 9}, headers=s.headers).status_code == 404
    assert client.post(_url(project, "/revert"), json={"version": 1, "base_version": 2}, headers=s.headers).status_code == 409


# ---------- 줄 단위 고치기 ----------

def test_apply_edits_rules():
    body = "## 정한 것\n- 가격은 공식 홈페이지 기준\n\n## 일정\n- 11/20 중간 발표\n\n## 피드백\n\n## 역할\n"
    ai_lines = {"11/20 중간 발표": [1]}  # AI가 넣은 줄
    out, n, ai = memory.apply_edits(body, [
        {"op": "add", "section": "일정", "text": "11/18 설문 마감"},
        {"op": "add", "section": "정한 것", "text": "- 가격은  공식 홈페이지 기준"},  # 이미 있음
        {"op": "replace", "old": "11/20 중간 발표", "text": "11/27 중간 발표 (1주 미뤄짐)"},
        {"op": "replace", "old": "없는 줄", "text": "무시"},
        {"op": "add", "section": "참고", "text": "새 칸도 만듦"},
        {"op": "remove", "old": "## 역할"},  # 칸 제목은 못 지움
        "이상한 값",
    ], ai_lines, [7])
    assert n == 3
    assert out == ("## 정한 것\n- 가격은 공식 홈페이지 기준\n\n## 일정\n- 11/27 중간 발표 (1주 미뤄짐)\n- 11/18 설문 마감\n\n"
                   "## 피드백\n\n## 역할\n\n## 참고\n- 새 칸도 만듦\n")
    # 바꾼 줄은 원래 기록 + 이번 기록, 새 줄은 이번 기록
    assert ai == {"11/27 중간 발표 (1주 미뤄짐)": [1, 7], "11/18 설문 마감": [7], "새 칸도 만듦": [7]}
    # AI 줄 지우기는 한 번에 3줄까지
    many = "## 정한 것\n" + "".join(f"- 결정 {i}\n" for i in range(5))
    out, n, ai = memory.apply_edits(many, [{"op": "remove", "old": f"결정 {i}"} for i in range(5)],
                                    {f"결정 {i}": [1] for i in range(5)})
    assert n == 3 and out == "## 정한 것\n- 결정 3\n- 결정 4\n" and set(ai) == {"결정 3", "결정 4"}
    out, _, _ = memory.apply_edits(memory.TEMPLATE, [{"op": "add", "section": "피드백", "text": "교수님: 표본 늘리기"}])
    assert "## 피드백\n- 교수님: 표본 늘리기\n\n## 역할" in out
    # 너무 길어지면 아무것도 안 바꿈
    assert memory.apply_edits("a" * 9990, [{"op": "add", "section": "x", "text": "b" * 100}])[:2] == ("a" * 9990, 0)


def test_ai_never_changes_human_lines():
    """동민 #32 리뷰: 사람이 고친 게 이긴다. 사람 줄은 바꾸지도 지우지도 않고 '(확인 필요)' 줄을 붙임."""
    body = "## 일정\n- 11/20 중간 발표\n- 11/18 설문 마감\n"
    out, n, ai = memory.apply_edits(body, [
        {"op": "replace", "old": "11/20 중간 발표", "text": "11/27 중간 발표"},
        {"op": "remove", "old": "11/18 설문 마감"},
    ], {}, [3])
    assert n == 1
    assert out == "## 일정\n- 11/20 중간 발표\n- (확인 필요) 11/27 중간 발표\n- 11/18 설문 마감\n"
    assert ai == {"(확인 필요) 11/27 중간 발표": [3]}
    # 같은 확인 필요 줄을 또 붙이지 않음
    again, n, _ = memory.apply_edits(out, [{"op": "replace", "old": "11/20 중간 발표", "text": "11/27 중간 발표"}], ai, [4])
    assert n == 0 and again == out


# ---------- AI 팀원이 고치기 ('지금 반영') ----------

def _refresh(client, project, who):
    return client.post(_url(project, "/refresh"), headers=who.headers)


def test_ai_updates_memory_on_refresh(client, project, people, ai, db):
    s, lead = people["seoyeon"], people["minjun"]
    _consent(client, s)
    r = _new(client, project, s, kind="FEEDBACK", title="중간 발표 피드백", source="교수님",
             body="서연이 맡은 설문 표본이 적다. 30명은 넘길 것. 연락은 seo@example.com").json()
    assert client.get(_url(project), headers=lead.headers).json()["ai_pending"] is True
    fake = ai(Recorder({"edits": [
        {"op": "add", "section": "피드백", "text": "교수님: 설문 표본 30명 이상 (팀원2 담당)", "old": ""},
        {"op": "add", "section": "일정", "text": "", "old": ""},
    ], "summary": "교수님 피드백(설문 표본)을 넣음"}))

    m = _refresh(client, project, lead).json()
    prompt = fake.prompts[0]
    assert "팀원2" in prompt and "서연" not in prompt and "seo@example.com" not in prompt  # 이름·이메일 가림
    assert "[기록 R" in prompt and "] 피드백 · " in prompt and "교수님" in prompt and "<memory>" in prompt
    assert m["changed"] is True and m["ai_pending"] is False and m["version"] == 2 and m["updated_by"] is None
    assert "## 피드백\n- 교수님: 설문 표본 30명 이상 (서연 담당)\n" in m["body"]  # 이름 되돌림
    rev = client.get(_url(project, "/revisions"), headers=lead.headers).json()[0]
    assert rev["source"] == "AI" and rev["record_ids"] == [r["id"]] and rev["summary"] == "교수님 피드백(설문 표본)을 넣음"
    assert db.scalar(select(TeamMemory.ai_lines).where(TeamMemory.team_id == project["id"])) == {
        "교수님: 설문 표본 30명 이상 (서연 담당)": [r["id"]]}
    # 새 기록이 없으면 다시 안 부름
    assert _refresh(client, project, lead).json()["changed"] is False and len(fake.prompts) == 1


def test_cycle_no_longer_touches_memory(client, project, people, ai):
    """11/15 회의: 1분 주기 메모 고치기는 뺌 (배포 때 호출이 많아짐). '지금 반영'을 눌러야만."""
    from app.services.judgment import run_judgment_cycle

    s = people["seoyeon"]
    _consent(client, s)
    _new(client, project, s, body="11/20 발표")
    fake = ai(Recorder())
    run_judgment_cycle(_later(60))
    assert fake.prompts == []
    assert client.get(_url(project), headers=s.headers).json()["ai_pending"] is True


def test_only_consented_records_are_sent(client, project, people, ai, db):
    s, h = people["seoyeon"], people["hyunwoo"]
    _consent(client, s)
    fake = ai(Recorder())
    _new(client, project, h, title="현우 회의록", body="비밀 내용")  # 현우 미동의
    assert _refresh(client, project, s).json()["changed"] is False and fake.prompts == []
    assert client.get(_url(project), headers=s.headers).json()["ai_pending"] is False  # 보낼 게 없어서 끝난 것으로
    mine = _new(client, project, s, title="서연 회의록", body="11/18까지 설문 마감하기로 함").json()
    client.patch(f"/api/projects/{project['id']}/records/{mine['id']}", json={"body": "현우가 고침"}, headers=h.headers)
    _refresh(client, project, s)
    assert fake.prompts == []  # 마지막으로 고친 현우가 미동의


def test_refresh_failure_tells_the_screen(client, project, people, ai, db):
    s = people["seoyeon"]
    _consent(client, s)
    _new(client, project, s, body="11/20 발표")
    fake = ai(Recorder(error="HTTP 503"))
    res = _refresh(client, project, s)
    assert res.status_code == 502 and res.json()["code"] == "MEMORY_AI_FAILED"
    assert client.get(_url(project), headers=s.headers).json()["ai_pending"] is True  # 다시 누를 수 있음
    fake.error = None
    assert _refresh(client, project, s).status_code == 200 and len(fake.prompts) == 2


def test_many_records_are_read_in_batches(client, project, people, ai, db):
    """인준 #32 리뷰: 21개면 20개만 읽고 '반영 완료'가 되던 것 → 오래된 것부터 나눠 읽고, 남으면 대기 유지."""
    s = people["seoyeon"]
    _consent(client, s)
    for i in range(21):
        _new(client, project, s, title=f"회의 {i:02d}", body=f"내용 {i:02d}")
    fake = ai(Recorder())
    memory.sync_team(project["id"], now_utc())
    first = fake.prompts[0]
    assert "'회의 00'" in first and "'회의 19'" in first and "'회의 20'" not in first
    assert client.get(_url(project), headers=s.headers).json()["ai_pending"] is True  # 남은 1개
    memory.sync_team(project["id"], now_utc())
    assert "'회의 20'" in fake.prompts[1] and "'회의 00'" not in fake.prompts[1]
    assert client.get(_url(project), headers=s.headers).json()["ai_pending"] is False
    # '지금 반영'은 남은 기록을 이어서 읽음
    for i in range(25):
        _new(client, project, s, title=f"두 번째 {i:02d}", body="x")
    assert _refresh(client, project, s).json()["ai_pending"] is False and len(fake.prompts) == 4


def test_budget_split_also_keeps_pending(client, project, people, ai, monkeypatch):
    s = people["seoyeon"]
    _consent(client, s)
    monkeypatch.setattr(memory, "RECORDS_BUDGET", 600)
    for i in range(3):
        _new(client, project, s, title=f"긴 회의 {i}", body="가" * 250)
    fake = ai(Recorder())
    memory.sync_team(project["id"], now_utc())
    assert fake.prompts[0].count("[기록 R") == 2
    assert client.get(_url(project), headers=s.headers).json()["ai_pending"] is True
    memory.sync_team(project["id"], now_utc())
    assert fake.prompts[1].count("[기록 R") == 1 and "'긴 회의 2'" in fake.prompts[1]


def test_human_edit_makes_ai_line_human(client, project, people, ai, db):
    """AI가 넣은 줄도 사람이 고치면 사람 줄 → 그 뒤 AI는 못 바꿈."""
    s = people["seoyeon"]
    _consent(client, s)
    _new(client, project, s, body="11/20 발표")
    fake = ai(Recorder({"edits": [{"op": "add", "section": "일정", "text": "11/20 중간 발표", "old": ""}], "summary": "일정"}))
    m = _refresh(client, project, s).json()
    edited = m["body"].replace("- 11/20 중간 발표", "- 11/20 중간 발표 (강의실 310)")
    client.put(_url(project), json={"body": edited, "base_version": m["version"]}, headers=s.headers)
    assert db.scalar(select(TeamMemory.ai_lines).where(TeamMemory.team_id == project["id"])) == {}
    _new(client, project, s, body="발표 11/27로 미뤄짐")
    fake.reply = {"edits": [{"op": "replace", "old": "- 11/20 중간 발표 (강의실 310)", "text": "11/27 중간 발표", "section": ""}],
                  "summary": "발표 미뤄짐"}
    body = _refresh(client, project, s).json()["body"]
    assert "- 11/20 중간 발표 (강의실 310)\n- (확인 필요) 11/27 중간 발표" in body


def test_deleting_record_removes_its_ai_lines(client, project, people, ai, db):
    """동민 #32 리뷰: 지운 기록에서 나온 메모 줄이 남던 것. 그 기록에서만 나온 AI 줄을 뺌 (사람 줄·다른 기록 줄은 남김)."""
    s = people["seoyeon"]
    _consent(client, s)
    fake = ai(Recorder({"edits": [{"op": "add", "section": "일정", "text": "11/20 중간 발표", "old": ""},
                                  {"op": "add", "section": "정한 것", "text": "로고는 초록", "old": ""}], "summary": "a"}))
    r1 = _new(client, project, s, title="잘못 올린 회의록", body="11/20 발표, 로고 초록").json()
    _refresh(client, project, s)
    fake.reply = {"edits": [{"op": "add", "section": "정한 것", "text": "로고는 초록", "old": ""},
                            {"op": "add", "section": "역할", "text": "서연: 프론트", "old": ""}], "summary": "b"}
    _new(client, project, s, title="디자인 회의", body="로고 초록, 서연 프론트")
    m = _refresh(client, project, s).json()
    assert "- 로고는 초록" in m["body"]
    # '로고는 초록'은 두 기록 모두에서 나옴 → 이미 있어서 두 번째엔 추가 안 됐으니 첫 기록 것만 기억함
    client.put(_url(project), json={"body": m["body"] + "- 사람이 쓴 줄\n", "base_version": m["version"]}, headers=s.headers)
    assert client.delete(f"/api/projects/{project['id']}/records/{r1['id']}", headers=s.headers).status_code == 204
    after = client.get(_url(project), headers=s.headers).json()
    assert "11/20 중간 발표" not in after["body"] and "로고는 초록" not in after["body"]
    assert "- 서연: 프론트" in after["body"] and "- 사람이 쓴 줄" in after["body"]
    rev = client.get(_url(project, "/revisions"), headers=s.headers).json()[0]
    assert rev["source"] == "AI" and rev["summary"] == "지운 기록 '잘못 올린 회의록'에서 나온 줄 2개를 뺐어요"
    # 사람이 손댄 AI 줄은 기록을 지워도 남음
    ai_left = db.scalar(select(TeamMemory.ai_lines).where(TeamMemory.team_id == project["id"]))
    assert set(ai_left) == {"서연: 프론트"}


def test_human_edit_meanwhile_is_kept(client, project, people, ai, db, monkeypatch):
    """AI가 답하는 사이 사람이 메모를 고쳐도 사람 글은 남고, AI 수정은 줄 단위로 더해짐."""
    s = people["seoyeon"]
    _consent(client, s)
    _new(client, project, s, body="11/20 중간 발표")
    client.get(_url(project), headers=s.headers)

    class Slow(Recorder):
        def chat_json(self, system, user, *, schema):
            client.put(_url(project), json={"body": memory.TEMPLATE.replace("## 역할\n", "## 역할\n- 서연: 설문\n")},
                       headers=s.headers)
            return super().chat_json(system, user, schema=schema)

    ai(Slow({"edits": [{"op": "add", "section": "일정", "text": "11/20 중간 발표", "old": ""}], "summary": "일정 추가"}))
    assert memory.sync_team(project["id"], now_utc()) is True
    body = client.get(_url(project), headers=s.headers).json()["body"]
    assert "- 서연: 설문" in body and "- 11/20 중간 발표" in body


def test_refresh_now_with_fake_provider(client, project, people, ai):
    s = people["seoyeon"]
    _consent(client, s)
    ai(FakeClient())
    _new(client, project, s, kind="MEETING", title="11/12 회의",
         body="- 15:12 서연: 가격은 공식 홈페이지 기준으로 맞추기로 함\n- 15:13 현우: 11/18까지 설문 마감\n- 15:14 서연: 배고프다")
    res = _refresh(client, project, s).json()
    assert res["changed"] is True and res["ai_pending"] is False and res["ai_available"] is True
    assert "## 정한 것\n- 가격은 공식 홈페이지 기준으로 맞추기로 함" in res["body"]
    assert "- 11/18까지 설문 마감" in res["body"] and "배고프다" not in res["body"]
    assert _refresh(client, project, s).json()["changed"] is False


def test_refresh_when_ai_off(client, project, people, monkeypatch):
    monkeypatch.setattr(memory, "get_client", lambda: None)
    res = client.post(_url(project, "/refresh"), headers=people["seoyeon"].headers)
    assert res.status_code == 503 and res.json()["code"] == "MEMORY_AI_OFF"
    assert client.get(_url(project), headers=people["seoyeon"].headers).json()["ai_available"] is False


def test_record_changes_mark_pending(client, project, people, db):
    s = people["seoyeon"]
    r = _new(client, project, s).json()
    m = db.scalar(select(TeamMemory).where(TeamMemory.team_id == project["id"]))
    first = m.records_changed_at
    assert first is not None
    client.patch(f"/api/projects/{project['id']}/records/{r['id']}", json={"title": "첫 회의"}, headers=s.headers)  # 그대로
    db.refresh(m)
    assert m.records_changed_at == first
    client.delete(f"/api/projects/{project['id']}/records/{r['id']}", headers=s.headers)
    db.refresh(m)
    assert m.records_changed_at > first


def test_assistant_reads_memory(client, project, people, db):
    s = people["seoyeon"]
    ctx_prompt = lambda: assistant.build_context(db, _ctx(db, project, s)).prompt
    assert "[M] 팀 메모" not in ctx_prompt()  # 빈 칸뿐이면 안 보냄
    client.put(_url(project), json={"body": "## 정한 것\n- 서연이 정리: 가격은 공식 홈페이지 기준"}, headers=s.headers)
    p = ctx_prompt()
    assert "[M] 팀 메모\n## 정한 것\n- 팀원2이 정리: 가격은 공식 홈페이지 기준" in p
    c = assistant.build_context(db, _ctx(db, project, s))
    assert assistant._source_out(c, "M") == {"type": "MEMORY", "label": "AI 팀원 기억"}


def _ctx(db, project, who):
    from app.models import Team, TeamMember
    from app.services.projects import ProjectContext

    team = db.get(Team, project["id"])
    member = db.scalar(select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == who.id))
    return ProjectContext(team=team, member=member)


def test_lines_remember_only_their_own_record_when_read_together(client, project, people, ai, db):
    """11/16 회의 '기록 삭제 때 메모 줄이 덜 지워져요': 한 번에 여러 기록을 읽으면 줄마다 그 묶음 전체가 출처로 남아서
    기록 하나를 지워도 줄이 안 빠지던 것 → AI가 수정마다 근거 기록(from)을 적고, 그 기록만 출처로 남김."""
    s = people["seoyeon"]
    _consent(client, s)
    r1 = _new(client, project, s, title="잘못 올린 회의록", body="11/20 발표").json()
    r2 = _new(client, project, s, title="디자인 회의", body="로고 초록").json()
    fake = ai(Recorder({"edits": [
        {"op": "add", "section": "일정", "text": "11/20 중간 발표", "old": "", "from": [f"R{r1['id']}"]},
        {"op": "add", "section": "정한 것", "text": "로고는 초록", "old": "", "from": [f"R{r2['id']}", "R999"]},
        {"op": "add", "section": "역할", "text": "서연: 프론트", "old": "", "from": []},  # 안 적으면 묶음 전체
    ], "summary": "a"}))
    _refresh(client, project, s)
    assert f"[기록 R{r1['id']}]" in fake.prompts[0] and f"[기록 R{r2['id']}]" in fake.prompts[0]
    ai_lines = db.scalar(select(TeamMemory.ai_lines).where(TeamMemory.team_id == project["id"]))
    assert ai_lines == {"11/20 중간 발표": [r1["id"]], "로고는 초록": [r2["id"]],  # 없는 기록 번호(R999)는 버림
                        "서연: 프론트": sorted([r1["id"], r2["id"]])}

    client.delete(f"/api/projects/{project['id']}/records/{r1['id']}", headers=s.headers)
    body = client.get(_url(project), headers=s.headers).json()["body"]
    assert "11/20 중간 발표" not in body and "- 로고는 초록" in body and "- 서연: 프론트" in body


# ---------- 긴 기록 (11/20 동민 #41: 3,000자 넘으면 뒤쪽만 읽던 문제) ----------

def test_long_record_front_part_is_read(client, project, people, ai):
    """4,000자 회의록 맨 앞의 결정이 AI에 그대로 감 (예전엔 뒤 3,000자만)."""
    s = people["seoyeon"]
    _consent(client, s)
    body = "결정: 발표 자료는 PPT로 만든다\n" + ("회의 내용 " * 400)[:4000]
    _new(client, project, s, title="긴 회의록", body=body)
    fake = ai(Recorder({"edits": [{"op": "add", "section": "정한 것", "text": "발표 자료는 PPT"}], "summary": ""}))
    m = _refresh(client, project, s).json()
    assert "결정: 발표 자료는 PPT로 만든다" in fake.prompts[0] and "긴 기록" not in fake.prompts[0]
    assert "- 발표 자료는 PPT" in m["body"] and m["ai_pending"] is False


def test_record_longer_than_budget_is_read_in_pieces(client, project, people, ai, db, monkeypatch):
    """한 번에 보내는 양보다 긴 기록(카톡 20,000자 등)은 앞에서부터 나눠서 이어 읽음."""
    s = people["seoyeon"]
    _consent(client, s)
    monkeypatch.setattr(memory, "RECORDS_BUDGET", 1000)
    lines = [f"{i:03d} 대화 줄입니다" for i in range(150)]  # 약 2,000자
    _new(client, project, s, kind="CHAT", title="카톡", body="\n".join(lines))
    _new(client, project, s, title="다음 회의", body="짧은 회의")
    fake = ai(Recorder())
    memory.sync_team(project["id"], now_utc())
    first = fake.prompts[0]
    assert "000 대화" in first and "149 대화" not in first and "뒤는 다음에 이어서" in first
    assert "'다음 회의'" not in first
    db.expire_all()
    m = db.scalar(select(TeamMemory).where(TeamMemory.team_id == project["id"]))
    assert m.ai_cursor and memory.ai_pending(m)
    for _ in range(5):
        if not memory.ai_pending(m):
            break
        memory.sync_team(project["id"], now_utc())
        db.expire_all()
        m = db.scalar(select(TeamMemory).where(TeamMemory.team_id == project["id"]))
    joined = "\n".join(fake.prompts)
    assert all(f"{i:03d} 대화" in joined for i in range(150))  # 빠진 줄 없음
    assert "'다음 회의'" in fake.prompts[-1] and m.ai_cursor is None and not memory.ai_pending(m)


def test_failed_piece_is_read_again(client, project, people, ai, db, monkeypatch):
    s = people["seoyeon"]
    _consent(client, s)
    monkeypatch.setattr(memory, "RECORDS_BUDGET", 1000)
    _new(client, project, s, kind="CHAT", title="카톡", body="\n".join(f"{i:03d} 대화 줄입니다" for i in range(150)))
    fake = ai(Recorder(error="HTTP 503"))
    with pytest.raises(LlmError):
        memory.sync_team(project["id"], now_utc())
    fake.error = None
    memory.sync_team(project["id"], now_utc())
    assert "000 대화" in fake.prompts[1]  # AI가 실패한 조각은 건너뛰지 않음


# ---------- 11/20 동민: [지금 반영]도 팀 하루 AI 사용량 안에서 ----------

def test_refresh_blocked_when_team_budget_used(client, project, people, ai, db, settings, monkeypatch):
    from tests.test_ai_budget import spend

    s = people["seoyeon"]
    _consent(client, s)
    _new(client, project, s, title="회의", body="발표는 PPT로")
    fake = ai(Recorder())
    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 1_000)
    spend(db, project["id"], 1_000, "ASK")
    res = _refresh(client, project, s)
    assert res.status_code == 429 and res.json()["code"] == "MEMORY_DAILY_LIMIT" and fake.prompts == []
    m = client.get(f"/api/projects/{project['id']}/memory", headers=s.headers).json()
    assert m["ai_pending"] is True and m["refresh"]["status"] != "RUNNING"  # 읽는 중으로 남지 않음


def test_refresh_stops_between_rounds_when_budget_runs_out(client, project, people, ai, monkeypatch):
    s = people["seoyeon"]
    _consent(client, s)
    monkeypatch.setattr(memory, "BATCH", 1)
    for i in range(3):
        _new(client, project, s, title=f"회의{i}", body=f"내용 {i}")
    fake = ai(Recorder())
    calls = iter([True])  # 첫 묶음 뒤에 다 썼다고 치기
    monkeypatch.setattr(memory, "_over_budget", lambda db, t: next(calls, True))
    m = _refresh(client, project, s).json()
    assert len(fake.prompts) == 1 and m["ai_pending"] is True
