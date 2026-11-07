#!/usr/bin/env bash
# DB와 업로드 파일을 ~/backups에 날짜별로 저장하고, 14일 지난 것은 지웁니다.
# 직접 실행: bash ~/cau-capstone/deploy/backup.sh
# 매일 새벽 4시(서버 시간 UTC 19시 = 한국 4시) 자동 실행: crontab -e 에 아래 한 줄
#   0 19 * * * bash /home/ubuntu/cau-capstone/deploy/backup.sh >> /home/ubuntu/backups/backup.log 2>&1
set -euo pipefail

cd "$(dirname "$0")"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"

# DB: 실행 중인 db 컨테이너 안에서 pg_dump (서버를 멈출 필요 없음)
docker compose exec -T db pg_dump -U capstone -d capstone --no-owner \
  | gzip > "$BACKUP_DIR/db-$STAMP.sql.gz"

# 업로드 파일: backend 컨테이너의 /data/uploads를 묶어서 저장
docker compose exec -T backend tar -czf - -C /data uploads \
  > "$BACKUP_DIR/uploads-$STAMP.tar.gz"

find "$BACKUP_DIR" -name 'db-*.sql.gz' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR" -name 'uploads-*.tar.gz' -mtime +"$KEEP_DAYS" -delete

echo "$(date '+%F %T') backup ok: db-$STAMP.sql.gz uploads-$STAMP.tar.gz"
