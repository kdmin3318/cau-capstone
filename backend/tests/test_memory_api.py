"""팀 메모 API 보강 (11/17 인준): 줄별 출처, 읽을 기록 목록, '지금 반영' 상태, 동의 후 다시 읽기."""

from datetime import timedelta

from sqlalchemy import update

from app.core.time import now_utc
from app.models import TeamMemory
from app.services import memory
from tests.test_memory import (  # noqa: F401  (ai는 fixture)
    Recorder,
    _consent,
    _refresh,
    _url,
    ai,
)
from tests.test_records import _new


def test_each_line_says_where_it_came_from(client, project, people, ai):  # noqa: F811
    s, h = people["seoyeon"], people["hyunwoo"]
    _consent(client, s)
    rec = _new(client, project, s, kind="FEEDBACK", title="중간 발표 피드백", body="표본 30명").json()
    ai(Recorder({"edits": [{"op": "add", "section": "피드백", "text": "교수님: 표본 30명 이상", "old": "",
                            "from": [f"R{rec['id']}"]}], "summary": "피드백 추가"}))
    m = _refresh(client, project, s).json()
    # 현우가 사람 줄을 씀 → AI가 다른 내용을 찾아서 (확인 필요) 줄
    body = m["body"].replace("## 일정\n", "## 일정\n- 11/20 중간 발표\n")
    m = client.put(_url(project), json={"body": body, "base_version": m["version"]}, headers=h.headers).json()

    lines = {x["text"]: x for x in m["lines"]}
    fb = lines["교수님: 표본 30명 이상"]
    assert fb["kind"] == "RECORD" and fb["section"] == "피드백" and fb["author"] is None
    assert fb["records"] == [{"id": rec["id"], "title": "중간 발표 피드백", "kind": "FEEDBACK", "deleted": False}]
    mine = lines["11/20 중간 발표"]
    assert mine["kind"] == "HUMAN" and mine["author"]["user_id"] == h.id and mine["records"] == []
    assert m["body"].split("\n")[mine["index"]] == "- 11/20 중간 발표"
    assert not any(x["text"].startswith("#") for x in m["lines"])

    # 서연이 그 줄을 고치면 이제 서연 줄
    body = m["body"].replace("- 11/20 중간 발표", "- 11/27 중간 발표")
    m = client.put(_url(project), json={"body": body, "base_version": m["version"]}, headers=s.headers).json()
    assert {x["text"]: x for x in m["lines"]}["11/27 중간 발표"]["author"]["user_id"] == s.id

    # 변경 이력에 기록 제목
    rev = next(r for r in client.get(_url(project, "/revisions"), headers=s.headers).json() if r["source"] == "AI")
    assert rev["records"][0]["title"] == "중간 발표 피드백" and rev["chat_message_id"] is None


def test_pending_records_and_estimate(client, project, people, ai):  # noqa: F811
    s, h = people["seoyeon"], people["hyunwoo"]
    _consent(client, s)
    _new(client, project, s, title="1차 회의")
    _new(client, project, s, title="2차 회의")
    _new(client, project, h, title="현우 메모")  # 현우는 동의 안 함
    m = client.get(_url(project), headers=s.headers).json()
    assert m["pending"]["count"] == 2 and [r["title"] for r in m["pending"]["records"]] == ["1차 회의", "2차 회의"]
    assert m["pending"]["waiting_consent"] == 1
    assert m["pending"]["estimated_seconds"] == 15  # AI 호출 기록이 아직 없으면 한 묶음 15초
    assert m["refresh"] == {"status": "IDLE", "started_at": None, "finished_at": None}


def test_refresh_status_running_done_failed(client, project, people, ai, db):  # noqa: F811
    s = people["seoyeon"]
    _consent(client, s)
    _new(client, project, s, title="회의", body="11/20 발표")
    seen = []

    class Watch(Recorder):
        def chat_json(self, system, user, *, schema):
            seen.append(client.get(_url(project), headers=s.headers).json()["refresh"]["status"])  # 읽는 동안 다른 화면
            return super().chat_json(system, user, schema=schema)

    ai(Watch())
    m = _refresh(client, project, s).json()
    assert seen == ["RUNNING"] and m["refresh"]["status"] == "DONE" and m["refresh"]["finished_at"]

    _new(client, project, s, title="또 회의")
    ai(Recorder(error="Gemini 호출 실패: HTTP 503"))
    assert _refresh(client, project, s).status_code == 502
    assert client.get(_url(project), headers=s.headers).json()["refresh"]["status"] == "FAILED"

    # 누가 이미 누른 반영이 도는 중이면 409 → 화면은 GET으로 기다림
    db.execute(update(TeamMemory).where(TeamMemory.team_id == project["id"])
               .values(refresh_status="RUNNING", refresh_started_at=now_utc()))
    db.commit()
    res = _refresh(client, project, s)
    assert res.status_code == 409 and res.json()["code"] == "MEMORY_REFRESHING"
    # 서버가 중간에 멈춰서 오래된 RUNNING은 실패로 보이고, 다시 누를 수 있음
    db.execute(update(TeamMemory).where(TeamMemory.team_id == project["id"])
               .values(refresh_started_at=now_utc() - timedelta(minutes=7)))
    db.commit()
    assert client.get(_url(project), headers=s.headers).json()["refresh"]["status"] == "FAILED"
    ai(Recorder())
    assert _refresh(client, project, s).json()["refresh"]["status"] == "DONE"


def test_skipped_records_are_read_after_consent(client, project, people, ai):  # noqa: F811
    """11/16 회의 '한 번 건너뛴 기록은 나중에 동의해도 다시 안 읽어요' → 동의하면 다시 읽음."""
    s, h = people["seoyeon"], people["hyunwoo"]
    _consent(client, s)
    _new(client, project, h, title="디자인 회의록", body="로고는 초록")
    _new(client, project, s, title="일정 회의록", body="11/20 발표")
    fake = ai(Recorder())
    _refresh(client, project, s)
    assert "'일정 회의록'" in fake.prompts[0] and "'디자인 회의록'" not in fake.prompts[0]
    m = client.get(_url(project), headers=s.headers).json()
    assert m["ai_pending"] is False and m["pending"]["count"] == 0 and m["pending"]["waiting_consent"] == 1

    _consent(client, h)
    m = client.get(_url(project), headers=s.headers).json()
    assert m["ai_pending"] is True and [r["title"] for r in m["pending"]["records"]] == ["디자인 회의록"]
    _refresh(client, project, s)
    assert "'디자인 회의록'" in fake.prompts[1] and "'일정 회의록'" not in fake.prompts[1]
    m = client.get(_url(project), headers=s.headers).json()
    assert m["ai_pending"] is False and m["pending"]["waiting_consent"] == 0


def test_estimate_uses_recent_ai_calls(db):
    from app.models.ai_call import AiCall

    for ms in (20_000, 30_000):
        db.add(AiCall(feature="MEMORY", provider="gemini", model="m", prompt_version="v2", status="OK", duration_ms=ms))
    db.commit()
    assert memory.estimate_seconds(db, 5) == 25 and memory.estimate_seconds(db, 45) == 75  # 3묶음
