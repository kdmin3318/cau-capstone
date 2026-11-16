"""팀 기록: 만들기·목록·자동 저장·겹친 저장·관련 작업·지우기 권한·카톡 대화 가져오기."""

from app.core.time import today_kst
from tests.test_tasks import _base, _create


def _url(project, tail=""):
    return f"/api/projects/{project['id']}/records{tail}"


def _new(client, project, who, **body):
    body.setdefault("kind", "MEETING")
    body.setdefault("title", "첫 회의")
    return client.post(_url(project), json=body, headers=who.headers)


def test_create_and_open(client, project, people):
    lead = people["minjun"]
    swot = _create(client, project, lead, title="SWOT 분석").json()
    res = _new(client, project, lead, kind="FEEDBACK", title="  교수님 중간 점검 피드백 ", source=" 교수님 ",
               occurred_on="2026-11-20", task_ids=[swot["id"], swot["id"]],
               body="## 들은 것\n- **SWOT**에서 약점 근거가 부족함. 숫자 자료 넣을 것.\n- 경쟁사가 1개뿐")
    assert res.status_code == 201, res.text
    r = res.json()
    assert r["title"] == "교수님 중간 점검 피드백" and r["source"] == "교수님" and r["occurred_on"] == "2026-11-20"
    assert [t["title"] for t in r["tasks"]] == ["SWOT 분석"]
    assert r["preview"].startswith("들은 것 SWOT에서 약점 근거가 부족함.") and "**" not in r["preview"]
    assert r["version"] == 1 and r["created_by"]["name"] == "민준" and r["can_delete"] is True
    # 다른 팀원도 열 수 있음
    got = client.get(_url(project, f"/{r['id']}"), headers=people["seoyeon"].headers).json()
    assert got["body"].startswith("## 들은 것") and got["can_delete"] is False


def test_defaults_and_validation(client, project, people):
    lead = people["minjun"]
    r = _new(client, project, lead).json()
    assert r["occurred_on"] == today_kst().isoformat() and r["source"] is None and r["body"] == "" and r["tasks"] == []
    assert _new(client, project, lead, title="   ").status_code == 422
    assert _new(client, project, lead, kind="MEMO").status_code == 422
    assert _new(client, project, lead, body="x" * 20001).status_code == 422
    assert _new(client, project, lead, task_ids=list(range(1, 12))).status_code == 422


def test_list_counts_order_and_filters(client, project, people):
    lead, s = people["minjun"], people["seoyeon"]
    table = _create(client, project, lead, title="경쟁 브랜드 비교표").json()
    _new(client, project, lead, kind="MEETING", title="첫 회의", occurred_on="2026-11-11")
    _new(client, project, lead, kind="MEETING", title="브랜드 확정 회의", occurred_on="2026-11-15")
    _new(client, project, s, kind="DECISION", title="가격은 공식 홈페이지 기준", occurred_on="2026-11-16", task_ids=[table["id"]])
    _new(client, project, lead, kind="FEEDBACK", title="교수님 피드백", occurred_on="2026-11-20", task_ids=[table["id"]])
    body = client.get(_url(project), headers=s.headers).json()
    assert body["counts"] == {"ALL": 4, "FEEDBACK": 1, "MEETING": 2, "CHAT": 0, "DECISION": 1, "MATERIAL": 0}
    assert [i["title"] for i in body["items"]] == ["교수님 피드백", "가격은 공식 홈페이지 기준", "브랜드 확정 회의", "첫 회의"]
    meetings = client.get(_url(project, "?kind=MEETING"), headers=s.headers).json()
    assert [i["title"] for i in meetings["items"]] == ["브랜드 확정 회의", "첫 회의"] and meetings["counts"]["ALL"] == 4
    related = client.get(_url(project, f"?task_id={table['id']}"), headers=s.headers).json()["items"]
    assert [i["title"] for i in related] == ["교수님 피드백", "가격은 공식 홈페이지 기준"]


def test_autosave_versions_and_conflict(client, project, people):
    lead, h = people["minjun"], people["hyunwoo"]
    r = _new(client, project, lead, title="첫 회의", body="역할 나누기").json()
    url = _url(project, f"/{r['id']}")
    # 팀원 누구나 고칠 수 있음
    a = client.patch(url, json={"body": "역할 나누기\n12/5 발표 확인", "base_version": 1}, headers=h.headers).json()
    assert a["version"] == 2 and a["last_edited_by"]["name"] == "현우" and a["created_by"]["name"] == "민준"
    # 같은 내용이면 version 그대로
    assert client.patch(url, json={"body": "역할 나누기\n12/5 발표 확인", "base_version": 2}, headers=h.headers).json()["version"] == 2
    # 예전 version으로 저장하면 409
    res = client.patch(url, json={"body": "덮어쓰기", "base_version": 1}, headers=lead.headers)
    assert res.status_code == 409 and res.json()["code"] == "VERSION_CONFLICT"
    # 보낸 칸만 바뀜, source는 null로 비우기, occurred_on null이면 오늘
    client.patch(url, json={"source": "조교"}, headers=lead.headers)
    b = client.patch(url, json={"kind": "DECISION", "source": None, "occurred_on": None}, headers=lead.headers).json()
    assert b["kind"] == "DECISION" and b["source"] is None and b["body"] == "역할 나누기\n12/5 발표 확인"
    assert b["occurred_on"] == today_kst().isoformat() and b["version"] == 4


def test_related_tasks(client, project, people):
    lead = people["minjun"]
    t1 = _create(client, project, lead, title="SWOT 분석").json()
    t2 = _create(client, project, lead, title="4P 분석").json()
    r = _new(client, project, lead, task_ids=[t1["id"]]).json()
    url = _url(project, f"/{r['id']}")
    assert [t["id"] for t in client.patch(url, json={"task_ids": [t1["id"], t2["id"]]}, headers=lead.headers).json()["tasks"]] == [t1["id"], t2["id"]]
    # 연결된 작업이 지워지면 '지운 작업'으로 남고, 그대로 저장해도 됨
    client.delete(f"{_base(project)}/{t1['id']}", headers=lead.headers)
    got = client.get(url, headers=lead.headers).json()
    assert [(t["title"], t["deleted"]) for t in got["tasks"]] == [("SWOT 분석", True), ("4P 분석", False)]
    assert client.patch(url, json={"task_ids": [t1["id"], t2["id"]], "title": "고친 제목"}, headers=lead.headers).status_code == 200
    # 지운 작업을 새로 연결하거나 다른 프로젝트 작업은 안 됨
    r2 = _new(client, project, lead).json()
    res = client.patch(_url(project, f"/{r2['id']}"), json={"task_ids": [t1["id"]]}, headers=lead.headers)
    assert res.status_code == 404 and res.json()["code"] == "TASK_NOT_FOUND"
    other = client.post("/api/projects", json={"name": "다른 팀"}, headers=people["outsider"].headers).json()
    foreign = _create(client, other, people["outsider"], title="남의 작업").json()
    assert _new(client, project, lead, task_ids=[foreign["id"]]).status_code == 404


def test_delete_permissions_and_isolation(client, project, people):
    lead, s, h = people["minjun"], people["seoyeon"], people["hyunwoo"]
    mine = _new(client, project, s, title="서연 기록").json()
    assert client.delete(_url(project, f"/{mine['id']}"), headers=h.headers).status_code == 403
    assert client.delete(_url(project, f"/{mine['id']}"), headers=s.headers).status_code == 204
    other = _new(client, project, h, title="현우 기록").json()
    assert client.delete(_url(project, f"/{other['id']}"), headers=lead.headers).status_code == 204  # 조장
    assert client.get(_url(project, f"/{other['id']}"), headers=lead.headers).status_code == 404
    assert client.get(_url(project), headers=lead.headers).json()["counts"]["ALL"] == 0
    # 멤버가 아니면 못 봄
    assert client.get(_url(project), headers=people["outsider"].headers).status_code == 403


PC_EXPORT = """팀플방 님과 카카오톡 대화
저장한 날짜 : 2026-11-17 15:30:00

--------------- 2026년 11월 16일 월요일 ---------------
현우님이 들어왔습니다.
[현우] [오후 3:12] SWOT 내가 할게 수요일까지
[서연] [오후 3:13] 그럼 나는 비교표!
가격은 공식 홈페이지 기준으로
[민준] [오전 11:05] ㅇㅋ
--------------- 2026년 11월 17일 화요일 ---------------
[현우] [오전 9:01] 초안 올림
"""

MOBILE_EXPORT = """팀플방 님과 카카오톡 대화
저장한 날짜 : 2026. 11. 18. 오후 3:30

2026년 11월 17일 화요일
2026. 11. 17. 오후 3:12, 현우 : SWOT 내가 할게 수요일까지
2026. 11. 17. 오후 12:40, 서연 : 점심 먹고 보자
"""


def _kakao(client, project, who, text, encoding="utf-8", name="talk.txt"):
    return client.post(_url(project, "/import-kakao"), files={"file": (name, text.encode(encoding), "text/plain")},
                       headers=who.headers)


def test_kakao_pc_export(client, project, people):
    res = _kakao(client, project, people["seoyeon"], PC_EXPORT)
    assert res.status_code == 200, res.text
    k = res.json()
    assert k["title"] == "팀플방" and k["occurred_on"] == "2026-11-16" and k["message_count"] == 4 and k["omitted_count"] == 0
    assert k["body"] == (
        "### 11/16 (월)\n"
        "- 15:12 현우: SWOT 내가 할게 수요일까지\n"
        "- 15:13 서연: 그럼 나는 비교표!\n  가격은 공식 홈페이지 기준으로\n"
        "- 11:05 민준: ㅇㅋ\n"
        "\n### 11/17 (화)\n"
        "- 09:01 현우: 초안 올림"
    )
    # 정리한 글로 바로 기록 저장
    saved = _new(client, project, people["seoyeon"], kind="CHAT", title=k["title"], occurred_on=k["occurred_on"], body=k["body"])
    assert saved.status_code == 201


def test_kakao_mobile_and_cp949(client, project, people):
    k = _kakao(client, project, people["seoyeon"], MOBILE_EXPORT, encoding="cp949").json()
    assert k["body"] == "### 11/17 (화)\n- 15:12 현우: SWOT 내가 할게 수요일까지\n- 12:40 서연: 점심 먹고 보자"


def test_kakao_long_keeps_latest(client, project, people):
    lines = ["--------------- 2026년 11월 1일 일요일 ---------------"]
    lines += [f"[현우] [오후 1:{i % 60:02d}] 메시지 {i} " + "가" * 80 for i in range(400)]
    k = _kakao(client, project, people["seoyeon"], "\n".join(lines)).json()
    assert k["omitted_count"] > 0 and k["message_count"] + k["omitted_count"] == 400
    assert len(k["body"]) <= 20000 and k["body"].startswith("(앞부분 메시지") and "메시지 399" in k["body"]


def test_kakao_odd_lines_do_not_break(client, project, people):
    text = "--------------- 2026년 2월 30일 월요일 ---------------\n[현우] [오후 3:12] 안녕\x00하세요"
    k = _kakao(client, project, people["seoyeon"], text).json()
    assert k["body"] == "- 15:12 현우: 안녕하세요" and k["occurred_on"] is None


def test_kakao_system_lines_only_when_whole_line(client, project, people):
    """인준 #31 리뷰: '채팅방 관리자가'가 들어간 대화는 남기고, 줄 전체가 알림일 때만 뺌."""
    text = ("--------------- 2026년 11월 12일 목요일 ---------------\n"
            "[서연] [오후 3:12] 결정 사항\n채팅방 관리자가 발표 자료를 맡기로 했어요.\n"
            "현우님이 들어왔습니다.\n민수님이 지수님을 초대했습니다.\n채팅방 관리자가 메시지를 가렸습니다.\n"
            "2026. 11. 12. 오후 3:20: 지수님이 나갔습니다.\n"
            "[현우] [오후 3:21] 지수님이 나갔습니다 라고 뜨던데 왜지?")
    k = _kakao(client, project, people["seoyeon"], text).json()
    assert k["body"] == ("### 11/12 (목)\n- 15:12 서연: 결정 사항\n  채팅방 관리자가 발표 자료를 맡기로 했어요.\n"
                         "- 15:21 현우: 지수님이 나갔습니다 라고 뜨던데 왜지?")


def test_kakao_one_huge_message_keeps_author(client, project, people):
    """인준 #31 리뷰: 메시지 하나가 혼자 너무 길면 작성자·시각과 잘림 안내를 남김."""
    text = "--------------- 2026년 11월 12일 목요일 ---------------\n[서연] [오후 3:12] " + "가" * 21000 + "끝"
    k = _kakao(client, project, people["seoyeon"], text).json()
    assert k["body"].startswith("### 11/12 (목)\n- 15:12 서연: (이 메시지의 앞부분은 길어서 뺐어요) … 가")
    assert k["body"].endswith("가끝") and len(k["body"]) <= 20000
    assert k["message_trimmed"] is True and k["omitted_count"] == 0 and k["message_count"] == 1
    # 저장도 됨
    assert _new(client, project, people["seoyeon"], kind="CHAT", body=k["body"]).status_code == 201


def test_kakao_errors(client, project, people):
    s = people["seoyeon"]
    res = _kakao(client, project, s, "그냥 메모\n아무 형식 아님")
    assert res.status_code == 400 and res.json()["code"] == "KAKAO_NO_MESSAGES"
    res = _kakao(client, project, s, "x" * (2 * 1024 * 1024 + 1))
    assert res.status_code == 413 and res.json()["code"] == "KAKAO_TOO_LARGE"
    assert _kakao(client, project, people["outsider"], PC_EXPORT).status_code == 403
