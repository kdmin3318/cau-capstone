"""팀 하루 AI 사용량 (11/20 동민): 모든 AI 기능 통틀어 팀 토큰 하나, 화면엔 사용량만."""

from app.models.ai_call import AiCall
from app.services import ai_budget


def spend(db, team_id: int, tokens: int, feature: str = "ASK") -> None:
    """오늘 이 팀이 AI를 이만큼 쓴 것으로 (입력 토큰으로 기록)."""
    db.add(AiCall(feature=feature, team_id=team_id, provider="gemini", model="m", prompt_version="v1",
                  status="OK", duration_ms=1, input_tokens=tokens))
    db.commit()


def test_usage_counts_all_user_features_but_not_judging(client, project, people, db, settings, monkeypatch):
    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 10_000)
    spend(db, project["id"], 1_000, "ASK")
    spend(db, project["id"], 2_000, "OUTPUT")
    spend(db, project["id"], 500, "SPLIT")
    spend(db, project["id"], 9_999, "JUDGE")  # 마감 판정은 안 셈
    spend(db, project["id"] + 999, 5_000, "ASK")  # 다른 팀
    u = client.get(f"/api/projects/{project['id']}/ai-usage", headers=people["seoyeon"].headers).json()
    assert u == {"used_tokens": 3_500, "limit_tokens": 10_000, "percent": 35,
                 "by_feature": {"ASK": 1_000, "OUTPUT": 2_000, "SPLIT": 500}}
    assert client.get(f"/api/projects/{project['id']}/ai-usage", headers=people["outsider"].headers).status_code == 403


def test_remaining_estimate_uses_feature_average(db, project, settings, monkeypatch):
    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 10_000)
    spend(db, project["id"], 1_000, "ASK")
    spend(db, project["id"], 1_000, "ASK")
    assert ai_budget.remaining_estimate(db, project["id"], "ASK") == 8  # 남은 8,000 ÷ 평균 1,000
