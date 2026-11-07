"""개발 DB에 시연용 데이터를 넣습니다. 프론트를 붙여 볼 때 쓰세요.

    cd backend
    python -m app.scripts.seed_demo

- 계정 3개 (비밀번호 모두 password123): minjun@example.com(조장), seoyeon@example.com, hyunwoo@example.com
- 프로젝트 "리트리버 팀"과 상태가 여러 가지인 작업 5개 (시작 전 · 작성 중 · 제출됨/완료 · 미제출 대상), 댓글 2개
- 이미 있으면 다시 만들지 않습니다. 처음부터 다시 넣으려면 --reset (개발 DB의 모든 데이터를 지움)
- APP_ENV=local 일 때만 돌아갑니다.
"""

import sys
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.time import KST, today_kst
from app.db.base import Base
from app.db.session import SessionLocal, engine
import app.models  # noqa: F401
from app.main import app

PASSWORD = "password123"
PEOPLE = [("minjun", "민준"), ("seoyeon", "서연"), ("hyunwoo", "현우")]


def _ok(res, *codes):
    if res.status_code not in (codes or (200, 201, 204)):
        sys.exit(f"실패 {res.request.method} {res.request.url}: {res.status_code} {res.text}")
    return res.json() if res.content else None


def main() -> None:
    settings = get_settings()
    if settings.APP_ENV != "local":
        sys.exit("APP_ENV=local 일 때만 시연 데이터를 넣을 수 있어요.")

    if "--reset" in sys.argv:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        print("개발 DB를 비웠어요.")

    c = TestClient(app)  # with 없이 써서 1분 판정 루프는 돌지 않음
    headers, ids = {}, {}
    for key, name in PEOPLE:
        email = f"{key}@example.com"
        res = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        if res.status_code == 401:
            res = c.post("/api/auth/signup", json={"email": email, "password": PASSWORD, "name": name})
        body = _ok(res)
        headers[key] = {"Authorization": f"Bearer {body['access_token']}"}
        ids[key] = body["user"]["id"]

    mine = _ok(c.get("/api/projects", headers=headers["minjun"]))
    if any(p["name"] == "리트리버 팀" for p in mine):
        print("이미 시연 데이터가 있어요. 다시 넣으려면: python -m app.scripts.seed_demo --reset")
        return

    for key in ("seoyeon", "hyunwoo"):
        _ok(c.put("/api/users/me/llm-consent", json={"agree": True}, headers=headers[key]))

    project = _ok(c.post("/api/projects", json={"name": "리트리버 팀", "description": "캡스톤디자인(1)"}, headers=headers["minjun"]))
    for key in ("seoyeon", "hyunwoo"):
        _ok(c.post("/api/projects/join", json={"invite_code": project["invite_code"]}, headers=headers[key]))
    base = f"/api/projects/{project['id']}/tasks"
    d = lambda n: (today_kst() + timedelta(days=n)).isoformat()  # noqa: E731

    def task(who, title, assignees, start, due, criteria=(), content=None, submit=False):
        t = _ok(c.post(base, json={
            "title": title, "assignee_ids": [ids[a] for a in assignees], "start_date": start, "due_date": due,
            "completion_criteria": list(criteria),
        }, headers=headers[who]))
        writer = headers[assignees[0]]
        if content:
            _ok(c.put(f"{base}/{t['id']}/page", json={"content": content}, headers=writer))
        if submit:
            _ok(c.post(f"{base}/{t['id']}/submit", headers=writer))
        return t

    task("minjun", "페르소나 정리", ["seoyeon"], d(0), d(1), ["페르소나 2명", "사람마다 불편한 점"],
         "페르소나 2명을 정리했다.\n- 대학생 A: 사람마다 불편한 점은 잠수하는 팀원\n- 대학생 B: 조장 부담", submit=True)
    task("minjun", "기능 명세 초안", ["minjun"], d(0), d(2), ["기능 10개 이상"], "## 기능 목록\n1. 로그인\n2. 프로젝트 만들기")
    brand = task("minjun", "경쟁 브랜드 자료조사", ["hyunwoo", "seoyeon"], d(0), d(3),
                 ["비슷한 브랜드 5개", "브랜드마다 가격대와 주 고객층", "출처 링크"],
                 "10/17 기준으로 비슷한 가격대의 브랜드를 정리했다.\n\n브랜드 A — 2~5만 원대, 20대 남녀")
    _ok(c.post(f"{base}/{brand['id']}/links", json={"url": "https://docs.google.com/spreadsheets/d/demo", "title": "브랜드 비교표"},
               headers=headers["hyunwoo"]))
    for who, body in [("seoyeon", "가격대는 공식 홈페이지 기준으로 맞추자"), ("minjun", "10/18까지 초안 보면 발표 자료에 바로 쓸 수 있을 것 같아")]:
        _ok(c.post(f"{base}/{brand['id']}/comments", json={"body": body}, headers=headers[who]))
    flow = task("minjun", "화면 흐름도", ["hyunwoo"], d(0), d(0))
    task("minjun", "발표 자료 초안", ["minjun"], d(1), d(7))

    # 화면 흐름도: 마감이 어제 지났고 아무것도 안 쓴 상황 → 다음 판정에서 미제출
    yesterday = today_kst() - timedelta(days=1)
    with SessionLocal() as db:
        db.execute(
            text("UPDATE tasks SET start_date = :s, due_at = :due WHERE id = :id"),
            {"s": yesterday - timedelta(days=3), "due": datetime.combine(yesterday, datetime.max.time(), KST).replace(microsecond=0), "id": flow["id"]},
        )
        db.commit()

    print(f"시연 데이터를 넣었어요. 프로젝트 id={project['id']}, 초대 코드={project['invite_code']}")
    print("로그인: minjun@example.com / seoyeon@example.com / hyunwoo@example.com, 비밀번호 password123")
    print("서버를 켜면 1분 안에 '화면 흐름도'가 미제출로 바뀌어요.")
    if settings.LLM_PROVIDER == "off":
        print("AI 확인을 보려면 .env에 LLM_PROVIDER=fake 를 넣고 다시 --reset 하세요.")


if __name__ == "__main__":
    main()
