"""알림 흐름을 실제 서버로 끝까지 확인 (11/17 동민: '중간이 지났는데 안 하면 알림'이 진짜 가는지).

테스트(pytest)는 함수를 직접 부르지만, 이건 진짜 서버의 1분 주기 루프가 돌면서 API로 보이는지까지 봄.
며칠을 기다릴 수 없어서 DB에서 작업 시각만 옮김. 운영 DB에는 절대 돌리지 말 것 (빈 DB 전용).

    # 1) 빈 DB를 만들고 서버를 3초 주기로 띄움
    createdb capstone_e2e && DATABASE_URL=...capstone_e2e alembic upgrade head
    DATABASE_URL=...capstone_e2e JUDGE_INTERVAL_SECONDS=3 REQUIRE_EMAIL_VERIFICATION=false EMAIL_BACKEND=console \
        uvicorn app.main:app --port 8765 > e2e-server.log 2>&1 &
    # 2) 확인
    E2E_DB=postgresql://capstone:capstone@localhost:5432/capstone_e2e E2E_LOG=e2e-server.log python e2e/alerts.py

11/17 결과: 중간 점검(빈 작업에만, 한 번만, 도움 요청 → 조장), 마감 판정 → 미제출 알림·메일,
24시간 응답 없음 → 조장 알림·메일·NO_RESPONSE 표시까지 모두 ✅. 중간 점검은 앱 알림만 (메일 없음, #22 리뷰)
"""
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import psycopg

API = os.environ.get("E2E_API", "http://localhost:8765/api")
DB = os.environ.get("E2E_DB", "postgresql://capstone:capstone@localhost:5432/capstone_e2e")
LOG = os.environ.get("E2E_LOG", "e2e-server.log")
c = httpx.Client(base_url=API, timeout=20)


def ok(cond, msg):
    print(("✅ " if cond else "❌ ") + msg)
    return cond



def signup(email, name):
    r = c.post("/auth/signup", json={"email": email, "password": "password123", "name": name})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]["id"]


def wait_for(fn, secs=12):
    end = time.time() + secs
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(1)
    return fn()


def notes(h):
    return c.get("/notifications", headers=h).json()


lead, lead_id = signup("lead@example.com", "조장민준")
mem, mem_id = signup("mem@example.com", "팀원서연")
p = c.post("/projects", json={"name": "알림 확인"}, headers=lead).json()
c.post("/projects/join", json={"invite_code": p["invite_code"]}, headers=mem).raise_for_status()
base = f"/projects/{p['id']}/tasks"
today = datetime.now(ZoneInfo("Asia/Seoul")).date()


def task(title):
    r = c.post(base, json={"title": title, "assignee_ids": [mem_id], "start_date": today.isoformat(),
                           "due_date": (today + timedelta(days=4)).isoformat()}, headers=lead)
    r.raise_for_status()
    return r.json()["id"]


t_empty, t_started, t_due = task("빈 작업 (중간 점검 대상)"), task("이미 시작한 작업"), task("마감 지날 작업")
c.put(f"{base}/{t_started}/page", json={"content": "자료 조사 시작했어요"}, headers=mem).raise_for_status()

with psycopg.connect(DB, autocommit=True) as db:
    print("\n[1] 중간 점검: 시작 3일 전 ~ 마감 1일 뒤 → 지금이 가운데를 지남")
    db.execute("UPDATE tasks SET start_date=current_date-3, due_at=now()+interval '1 day', created_at=now()-interval '4 days' "
               "WHERE id = ANY(%s)", ([t_empty, t_started],))
    got = wait_for(lambda: [n for n in notes(mem) if n["type"] == "CHECKIN"])
    ok(len(got) == 1 and got[0]["task"]["id"] == t_empty if got and got[0].get("task") else len(got) == 1,
       f"빈 작업에만 중간 점검 알림 1개 (받은 것: {[n['message'][:30] for n in got]})")
    ok(not [n for n in notes(mem) if n["type"] == "CHECKIN" and "이미 시작" in n["message"]], "이미 시작한 작업에는 안 감")
    time.sleep(4)
    ok(len([n for n in notes(mem) if n["type"] == "CHECKIN"]) == 1, "다음 주기에 또 가지 않음 (한 번만)")
    n = got[0]
    ok(n["can_respond"] is True, "중간 점검 알림에 '진행 중·도움 요청·연장 요청' 답할 수 있음")
    r = c.post(f"/notifications/{n['id']}/respond", json={"response": "HELP"}, headers=mem)
    ok(r.status_code in (200, 201), f"'도움 요청'으로 답함 → {r.status_code}")
    ok(any(x["type"] == "HELP_REQUESTED" for x in wait_for(lambda: notes(lead), 5)), "조장에게 도움 요청 알림")

    print("\n[2] 마감 지남 + 제출 없음 → 미제출 → 알림 + 메일")
    db.execute("UPDATE tasks SET due_at=now()-interval '1 minute', created_at=now()-interval '2 days', start_date=current_date-2 "
               "WHERE id=%s", (t_due,))
    st = wait_for(lambda: c.get(f"{base}/{t_due}", headers=lead).json()["status"] == "MISSED" and "MISSED")
    ok(st == "MISSED", "1분 주기 루프가 마감 판정 → MISSED")
    missed = wait_for(lambda: [n for n in notes(mem) if n["type"] == "MISSED"])
    ok(len(missed) == 1, "담당자에게 미제출 알림")

    print("\n[3] 미제출 알림에 24시간 답 없음 → 조장 알림 + '응답 없음' 표시")
    db.execute("UPDATE notifications SET created_at=now()-interval '25 hours' WHERE type='MISSED' AND task_id=%s", (t_due,))
    alert = wait_for(lambda: [n for n in notes(lead) if n["type"] == "LEADER_ALERT"])
    ok(len(alert) == 1 and "답이 없어요" in alert[0]["message"], "조장에게 '응답 없음' 알림")
    flags = c.get(f"{base}/{t_due}", headers=lead).json().get("flags", [])
    ok("NO_RESPONSE" in flags, f"작업에 NO_RESPONSE 표시 (flags={flags})")
    time.sleep(4)
    ok(len([n for n in notes(lead) if n["type"] == "LEADER_ALERT"]) == 1, "조장 알림도 한 번만")

print("\n[4] 서버 로그의 메일 (console 모드)")
log = ""
if os.path.exists(LOG):
    with open(LOG) as f:
        log = f.read()
for subj in ("중간 점검", "미제출 안내", "응답 없음"):
    print(("📧 " if subj in log else "— ") + f"'{subj}' 메일 {'나감' if subj in log else '안 나감'}")
print("주기 실패 로그:", log.count("실패"))
