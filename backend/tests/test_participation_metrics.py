"""잠수 방지 효과 지표 (11/17): 실제 흐름(제출·자동 제출·미제출·늦은 제출·중간 점검·조장 알림)으로 쌓인 기록에서 계산."""

from datetime import timedelta

from app.models import Task
from app.scripts.participation_metrics import collect
from app.services.judgment import run_judgment_cycle
from app.services.notifications import checkin_point, run_alert_cycle
from tests.test_notifications import _due, _mine, _task
from tests.test_tasks import _base


def test_metrics_from_real_flow(client, project, people, db):
    s, h = people["seoyeon"], people["hyunwoo"]
    base = _base(project)
    on_time = _task(client, project, people, days=0)  # 서연: 마감 전에 완료하기
    client.put(f"{base}/{on_time['id']}/page", json={"content": "다 했어요"}, headers=s.headers)
    client.post(f"{base}/{on_time['id']}/submit", headers=s.headers)
    auto = _task(client, project, people, days=0)  # 서연: 내용만 쓰고 안 눌렀음 → 마감 자동 제출
    client.put(f"{base}/{auto['id']}/page", json={"content": "쓰는 중"}, headers=s.headers)
    late = _task(client, project, people, days=0, assignees=[h.id])  # 현우: 미제출 → 나중에 냄
    _task(client, project, people, days=0, assignees=[h.id])  # 현우: 미제출, 끝까지 안 냄

    now = _due(on_time) + timedelta(minutes=1)
    run_judgment_cycle(now=now)
    run_alert_cycle(now)
    [m] = [n for n in _mine(client, h) if n["type"] == "MISSED" and n["task"]["id"] == late["id"]]
    client.post(f"/api/notifications/{m['id']}/respond", json={"response": "IN_PROGRESS"}, headers=h.headers)
    client.put(f"{base}/{late['id']}/page", json={"content": "늦었지만 냅니다"}, headers=h.headers)
    client.post(f"{base}/{late['id']}/submit", headers=h.headers)
    run_alert_cycle(now + timedelta(hours=25))  # silent는 24시간 응답 없음 → 조장

    r = collect(db, now=now + timedelta(hours=26))
    assert r["마감 지난 작업"] == 4
    assert r["제때 낸 비율"] == 0.5  # on_time, auto
    assert r["미제출 비율"] == 0.5 and r["늦게라도 낸 비율 (미제출 중)"] == 0.5
    assert r["미제출 알림 응답률"] == 0.5 and r["조장 알림까지 간 비율 (미제출 중)"] == 0.5
    assert r["아무것도 안 낸 담당자 비율 (잠수 의심)"] == 0  # 현우도 하나는 늦게 냄

    # 중간 점검 → 응답 → 3시간 뒤 쓰기 시작
    t = _task(client, project, people, days=4)
    db.get(Task, t["id"]).created_at -= timedelta(days=1)
    db.commit()
    point = checkin_point(db.get(Task, t["id"]))
    run_alert_cycle(point + timedelta(minutes=1))
    [c] = [n for n in _mine(client, s) if n["type"] == "CHECKIN"]
    client.post(f"/api/notifications/{c['id']}/respond", json={"response": "IN_PROGRESS"}, headers=s.headers)
    client.put(f"{base}/{t['id']}/page", json={"content": "시작했어요"}, headers=s.headers)
    db.execute(__import__("sqlalchemy").text(
        "UPDATE task_status_logs SET created_at = :at WHERE task_id = :t AND to_status = 'DRAFTING'"),
        {"at": c_time(db, c["id"]) + timedelta(hours=3), "t": t["id"]})
    db.commit()
    r = collect(db, now=_due(t) + timedelta(minutes=1))
    assert r["중간 점검 알림 수"] == 1 and r["중간 점검 응답률"] == 1
    assert r["중간 점검 뒤 24시간 안에 시작한 비율"] == 1 and round(r["중간 점검 뒤 시작까지 시간 (중앙값, 시간)"]) == 3

    # 팀만 보기·기록 없음
    assert collect(db, team_id=999999)["마감 지난 작업"] == 0


def c_time(db, notification_id):
    from app.models import Notification

    return db.get(Notification, notification_id).created_at


def test_silent_member_is_counted(client, project, people, db):
    h = people["hyunwoo"]
    t = _task(client, project, people, days=0, assignees=[h.id])
    now = _due(t) + timedelta(minutes=1)
    run_judgment_cycle(now=now)
    r = collect(db, now=now)
    assert r["아무것도 안 낸 담당자 비율 (잠수 의심)"] == 1 and r["미제출 비율"] == 1
