"""채팅 개선 (11/16 회의): 대화 중 팀 메모에 쓰기·되돌리기, 검색해서 보내기, 지난 대화 더 기억, 말투 정리."""

from sqlalchemy import select

from app.models import TeamMemory
from app.services import assistant, memory
from tests.test_assistant import (  # noqa: F401  (ai는 fixture)
    Recorder,
    _ask,
    _consent,
    _url,
    ai,
)
from tests.test_tasks import _base, _create


def _memo(client, project, who):
    return client.get(f"/api/projects/{project['id']}/memory", headers=who.headers).json()


def test_chat_writes_memory_and_can_undo(client, project, people, ai, db):  # noqa: F811
    s, h = people["seoyeon"], people["hyunwoo"]
    _consent(client, s, h, people["minjun"])
    fake = ai(Recorder(reply={"answer": "알겠어요. 팀 메모에도 적어 둘게요. [M]",
                               "memory": [{"op": "add", "section": "일정", "text": "12/4 중간 점검", "old": ""}]}))
    res = _ask(client, project, s, "중간 점검은 12/4로 하기로 했어").json()
    assert res["answer"]["answer"] == "알겠어요. 팀 메모에도 적어 둘게요."  # [M] 같은 번호는 빼고
    up = res["answer"]["memory_update"]
    assert up["lines"] == ["12/4 중간 점검"] and up["summary"] == "AI 팀원 기억에 적었어요: 12/4 중간 점검" and not up["undone"]

    m = _memo(client, project, s)
    line = {x["text"]: x for x in m["lines"]}["12/4 중간 점검"]
    assert line["kind"] == "CHAT" and line["chat_message_ids"] == [res["id"]] and line["section"] == "일정"
    rev = client.get(f"/api/projects/{project['id']}/memory/revisions", headers=s.headers).json()[0]
    assert rev["source"] == "CHAT" and rev["chat_message_id"] == res["id"]

    # 일정이 바뀜 → AI 줄을 바꿈
    fake.reply = {"answer": "바꿔 둘게요.", "memory": [
        {"op": "replace", "section": "일정", "text": "12/6 중간 점검 (이틀 미뤄짐)", "old": "- 12/4 중간 점검"}]}
    second = _ask(client, project, h, "중간 점검 12/6으로 미뤄졌어").json()
    body = _memo(client, project, s)["body"]
    assert "- 12/6 중간 점검 (이틀 미뤄짐)" in body and "12/4" not in body

    # 되돌리기 → 원래 줄로
    out = client.post(_url(project, f"/messages/{second['id']}/undo-memory"), headers=s.headers).json()
    assert out["undone_lines"] == ["12/6 중간 점검 (이틀 미뤄짐)"]
    m = _memo(client, project, s)
    assert "- 12/4 중간 점검" in m["body"] and "12/6" not in m["body"]
    assert {x["text"]: x for x in m["lines"]}["12/4 중간 점검"]["kind"] == "CHAT"  # 원래 출처도 되돌아옴
    again = client.post(_url(project, f"/messages/{second['id']}/undo-memory"), headers=s.headers)
    assert again.status_code == 409 and again.json()["code"] == "MEMORY_UNDO_NOTHING"
    hist = client.get(_url(project, "/messages"), headers=h.headers).json()
    assert hist[-1]["answer"]["memory_update"]["undone"] is True

    # 사람이 고친 줄은 되돌리기에서도 그대로 (사람이 고친 게 이긴다)
    m = _memo(client, project, s)
    client.put(f"/api/projects/{project['id']}/memory",
               json={"body": m["body"].replace("- 12/4 중간 점검", "- 12/4 중간 점검 (강의실 301)"), "base_version": m["version"]},
               headers=s.headers)
    res3 = client.post(_url(project, f"/messages/{res['id']}/undo-memory"), headers=s.headers)
    assert res3.status_code == 409 and "12/4 중간 점검 (강의실 301)" in _memo(client, project, s)["body"]


def test_chat_never_overwrites_human_lines(client, project, people, ai, db):  # noqa: F811
    s = people["seoyeon"]
    _consent(client, s)
    m = _memo(client, project, s)
    client.put(f"/api/projects/{project['id']}/memory",
               json={"body": m["body"].replace("## 역할\n", "## 역할\n- 서연: 설문\n"), "base_version": m["version"]},
               headers=s.headers)
    ai(Recorder(reply={"answer": "네.", "memory": [{"op": "replace", "section": "역할", "text": "서연: 발표", "old": "- 서연: 설문"},
                                                   {"op": "remove", "section": "역할", "text": "", "old": "- 서연: 설문"}]}))
    res = _ask(client, project, s, "나 발표 맡기로 했어").json()
    body = _memo(client, project, s)["body"]
    assert "- 서연: 설문" in body and "- (확인 필요) 서연: 발표" in body  # 지우기는 채팅에서 안 함
    assert res["answer"]["memory_update"]["lines"] == ["(확인 필요) 서연: 발표"]
    # 되돌리면 확인 필요 줄만 빠짐
    client.post(_url(project, f"/messages/{res['id']}/undo-memory"), headers=s.headers)
    assert "(확인 필요)" not in _memo(client, project, s)["body"]


def test_plain_question_writes_nothing(client, project, people, ai, db):  # noqa: F811
    s = people["seoyeon"]
    _consent(client, s)
    ai(Recorder(reply={"answer": "아직 없어요.", "memory": []}))
    res = _ask(client, project, s, "다음 회의 언제야?").json()
    assert res["answer"]["memory_update"] is None
    assert client.post(_url(project, f"/messages/{res['id']}/undo-memory"), headers=s.headers).json()["code"] == "MEMORY_UPDATE_NOT_FOUND"
    assert db.scalar(select(TeamMemory.version).where(TeamMemory.team_id == project["id"])) in (None, 1)


def test_big_team_sends_only_related_records(client, project, people, ai, monkeypatch):  # noqa: F811
    """11/16 회의 '작업을 통째로 보내서 느려요': 기록이 길면 질문으로 검색해서 관련 본문·댓글만."""
    s, lead = people["seoyeon"], people["minjun"]
    _consent(client, s, lead)
    monkeypatch.setattr(assistant, "FOCUS_OVER", 300)
    t1 = _create(client, project, lead, title="로고 디자인", assignee_ids=[lead.id]).json()
    t2 = _create(client, project, lead, title="설문 돌리기", assignee_ids=[lead.id]).json()
    client.post(f"{_base(project)}/{t1['id']}/comments", json={"body": "로고 색은 초록으로 정했어요 " * 5}, headers=lead.headers)
    client.post(f"{_base(project)}/{t2['id']}/comments", json={"body": "설문 표본은 30명 이상 모으기 " * 5}, headers=lead.headers)
    fake = ai(Recorder(reply={"answer": "초록이에요."}))
    res = _ask(client, project, s, "로고 색 뭐로 정했어?").json()
    prompt = fake.prompts[0]
    assert "로고 색은 초록" in prompt and "설문 표본은 30명" not in prompt
    assert "'설문 돌리기'" in prompt  # 고르지 않은 작업도 이름·일정 한 줄은 보냄
    assert res["answer"]["answer"] == "초록이에요."


def test_more_history_and_clean_quote(client, project, people, ai, db):  # noqa: F811
    s, lead = people["seoyeon"], people["minjun"]
    _consent(client, s, lead)
    t = _create(client, project, lead, title="자료조사", assignee_ids=[lead.id]).json()
    client.post(f"{_base(project)}/{t['id']}/comments", json={"body": "가격은 공식 홈페이지 기준"}, headers=lead.headers)
    cid = db.execute(__import__("sqlalchemy").text("SELECT id FROM task_comments")).scalar()
    fake = ai(Recorder(reply={"answer": "공식 홈페이지 기준이에요.", "quote": "`가격은 공식 홈페이지 기준`",
                              "quote_source": f"C{cid}", "sources": [f"C{cid}"]}))
    for i in range(6):
        res = _ask(client, project, s, f"질문 {i}").json()
    assert res["answer"]["quote"]["text"] == "가격은 공식 홈페이지 기준"  # ` 기호 없이
    assert all(f"질문 {i}" in fake.prompts[-1] for i in range(5))  # 3개보다 많이 기억


def test_write_from_chat_ignores_empty(db, project):
    assert memory.write_from_chat(db, project["id"], 1, [], by=1) is None
    assert memory.write_from_chat(db, project["id"], 1, [{"op": "remove", "old": "x"}], by=1) is None


def test_previous_shows_what_was_written(client, project, people, ai):  # noqa: F811
    """11/20 동민 #44: 'ㅇㅋ 그렇게 반영하자'가 앞 대화를 보고 적을 수 있게, 앞에서 기억에 적은 줄도 같이 보냄."""
    s = people["seoyeon"]
    _consent(client, s)
    fake = ai(Recorder(reply={"answer": "12/4로 당기면 조사 기간이 줄어요.", "memory": []}))
    _ask(client, project, s, "중간 점검 12/4로 당기는 거 어때?")
    fake.reply = {"answer": "12/4로 기억해 둘게요.",
                  "memory": [{"op": "add", "section": "일정", "text": "12/4 중간 점검", "old": ""}]}
    _ask(client, project, s, "ㅇㅋ 그렇게 반영하자")
    _ask(client, project, s, "고마워")
    prompt = fake.prompts[-1]
    prev = prompt.split("<previous>")[1].split("</previous>")[0]
    assert "질문: 중간 점검 12/4로 당기는 거 어때?" in prev and "질문: ㅇㅋ 그렇게 반영하자" in prev
    assert prev.count("기억에 적음: 12/4 중간 점검") == 1
    assert prev.index("당기는 거") < prev.index("ㅇㅋ")  # 오래된 것부터


def test_format_previous_skips_undone():
    turns = [("q1", {"answer": "a1", "memory_update": {"lines": ["x"], "undone": True}}),
             ("q2", {"answer": "a2", "memory_update": {"lines": [], "replaced": [{"text": "y", "old": "z"}]}})]
    out = assistant.format_previous(turns)
    assert "기억에 적음: x" not in out and "기억에 적음: y" in out
    assert "ㅇㅋ" in assistant.SYSTEM_PROMPT and assistant.PROMPT_VERSION >= "v3"


def test_previous_includes_advice():
    """11/23 동민: 조언 뒤 'ㅇㅋ 그렇게 하자'가 무엇을 정한 건지 보이게 지난 대화에 조언도 넣음."""
    out = assistant.format_previous([("데모 앞에 넣을까 뒤에 넣을까?",
                                      {"answer": "팀 기록에는 아직 없어요.", "advice": "앞에 넣어 보세요."})])
    assert "조언: 앞에 넣어 보세요." in out
