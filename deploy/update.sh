#!/usr/bin/env bash
# 서버에서 main 최신 코드로 다시 배포합니다.
# GitHub Actions(deploy.yml)가 SSH로 접속하면 이 파일만 실행됩니다 (authorized_keys의 command=).
# 손으로 실행해도 같음: bash ~/cau-capstone/deploy/update.sh
set -euo pipefail

REPO_DIR="$HOME/cau-capstone"
cd "$REPO_DIR"

echo "== git: main 최신으로"
git fetch --prune origin
git checkout main
git pull --ff-only origin main
git log --oneline -1

cd deploy
DOMAIN="$(grep -E '^DOMAIN=' .env | cut -d= -f2-)"

echo "== docker: 다시 빌드하고 바뀐 컨테이너만 재시작 (DB·업로드는 볼륨이라 그대로)"
docker compose up -d --build --remove-orphans

echo "== 확인: https://$DOMAIN/api/health"
for i in $(seq 1 30); do
  if curl -fsS --max-time 5 "https://$DOMAIN/api/health" >/dev/null; then
    echo "OK ($((i * 3))초 안에 응답)"
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 3
done

echo "실패: 90초 동안 서버가 응답하지 않음. 최근 로그:"
docker compose ps
docker compose logs --tail 50 backend
exit 1
