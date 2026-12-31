# 배포 (AWS EC2 + Docker)

> **2026-12-31 종료:** 프로젝트가 끝나서 EC2 서버·탄력적 IP·Vercel 프로젝트를 모두 지웠고, GitHub의 Deploy 워크플로도 꺼 뒀어요. 아래 주소는 더 이상 열리지 않아요. 같은 구성으로 다시 띄울 때 참고하도록 기록으로 남겨 둬요. 시연은 https://teamon-demo.vercel.app 에서 볼 수 있어요.

백엔드·DB·HTTPS를 EC2 한 대에서 Docker로 띄우고, 프론트는 Vercel에 올립니다.

```
브라우저 ─▶ Vercel (프론트)
   │
   └─ API ─▶ EC2 :443 caddy (HTTPS 자동) ─▶ backend :8000 ─▶ db :5432
                                              └─ uploads 볼륨      └─ pgdata 볼륨
```

## 주소

| | 주소 | 설명 |
|---|---|---|
| **서비스** | https://cau-capstone.vercel.app | main 브랜치가 배포됨. 다른 브랜치는 push하면 Vercel Preview 주소가 따로 생김 |
| 백엔드 API | https://13.54.234.244.sslip.io/api | 내 컴퓨터 프론트를 배포 서버에 붙일 때 `frontend/.env.local`의 `VITE_API_BASE_URL` |
| API 문서 | https://13.54.234.244.sslip.io/docs | 배포된 API 목록·직접 호출 |
| 서버 상태 | https://13.54.234.244.sslip.io/api/health | `{"status":"ok"}`면 서버·DB 정상 |

배포 서버의 데이터는 실제 서비스 데이터입니다. 기능을 막 시험할 때는 로컬 환경(README)을 씁니다.

## 서버 구성

| 항목 | 값 |
|---|---|
| 리전 | 아시아 태평양(시드니) ap-southeast-2 |
| 인스턴스 | `team-on-backend`, t4g.small (Arm, 2GB), Ubuntu 24.04, 디스크 30GB gp3 |
| 탄력적 IP | `13.54.234.244` (sslip.io가 이 IP로 연결해 주는 무료 도메인) |
| 보안 그룹 | 22(SSH), 80(HTTP), 443(HTTPS)만 열기. 8000·5432는 열지 않음 |
| 파일 | `backend/Dockerfile`, `deploy/docker-compose.yml`, `deploy/Caddyfile`, `deploy/env.example`, `deploy/backup.sh`, `frontend/vercel.json` |

## 1. 서버 접속

키 파일(`team-on-key.pem`)은 `C:\Users\<나>\.ssh\`에 두고 나만 읽게 잠급니다. 레포 폴더에는 절대 두지 않습니다.

```powershell
icacls $HOME\.ssh\team-on-key.pem /inheritance:r
icacls $HOME\.ssh\team-on-key.pem /grant:r "$($env:USERNAME):(R)"
```

`C:\Users\<나>\.ssh\config`에 별명을 등록하면 `ssh team-on`으로 접속됩니다 (VS Code Remote-SSH도 이 파일을 씀).

```
Host team-on
    HostName 13.54.234.244
    User ubuntu
    IdentityFile C:\Users\<나>\.ssh\team-on-key.pem
```

## 2. 서버 준비 (처음 한 번)

```bash
sudo apt update && sudo apt upgrade -y

# 스왑 2GB (메모리 2GB라 빌드·DB가 몰릴 때 대비)
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu   # 적용하려면 exit 후 다시 접속
```

`do-release-upgrade`(우분투 판 올리기)는 하지 않습니다.

## 3. 레포 받기 (Deploy key)

레포가 private이라 서버 전용 읽기 키를 만듭니다. 이 키로는 이 레포를 **읽기만** 할 수 있습니다.

```bash
ssh-keygen -t ed25519 -C "team-on-server" -f ~/.ssh/github_deploy -N ""
cat ~/.ssh/github_deploy.pub
```

출력된 한 줄을 GitHub 레포 → Settings → Deploy keys → Add deploy key에 붙여 넣습니다 ("Allow write access"는 체크하지 않음).

```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
    IdentityFile ~/.ssh/github_deploy
    IdentitiesOnly yes
EOF

git clone git@github.com:kdmin3318/cau-capstone.git ~/cau-capstone
```

## 4. 설정 파일 (.env)

```bash
cd ~/cau-capstone/deploy
cp env.example .env
openssl rand -hex 24   # → POSTGRES_PASSWORD
openssl rand -hex 32   # → SECRET_KEY
nano .env              # 값 채우기 (Gemini 키 포함). 저장: Ctrl+O, 엔터, 종료: Ctrl+X
chmod 600 .env
```

`.env`는 서버에만 있습니다. 커밋하거나 채팅에 붙여 넣지 않습니다.
`POSTGRES_PASSWORD`는 DB를 처음 만들 때 정해지므로, 나중에 바꾸려면 DB 안에서도 바꿔야 합니다.

## 5. 실행

```bash
cd ~/cau-capstone/deploy
docker compose up -d --build
docker compose ps              # 셋 다 running, backend는 (healthy)
docker compose logs -f backend # 로그 보기 (나가기: Ctrl+C)
```

backend는 켜질 때 `alembic upgrade head`로 DB 구조를 먼저 맞춥니다.
처음 실행하면 Caddy가 인증서를 받느라 수십 초 걸릴 수 있습니다.

확인: <https://13.54.234.244.sslip.io/api/health>, API 문서 <https://13.54.234.244.sslip.io/docs>

## 6. 새 버전 올리기

서버는 **main 브랜치**를 씁니다 (main = 배포된 버전).
**보통은 main에 머지하면 GitHub Actions가 자동으로 합니다 (9번).** 손으로 할 때는:

```bash
bash ~/cau-capstone/deploy/update.sh   # main pull → 다시 빌드 → /api/health 확인 → 옛 이미지 정리
```

## 7. 백업

```bash
bash ~/cau-capstone/deploy/backup.sh   # ~/backups에 db-날짜.sql.gz, uploads-날짜.tar.gz
crontab -e                             # 매일 한국 시간 새벽 4시 자동 백업
# 0 19 * * * bash /home/ubuntu/cau-capstone/deploy/backup.sh >> /home/ubuntu/backups/backup.log 2>&1
```

백업은 같은 서버 디스크에 있으므로, 중요한 시점(발표 전 등)에는 내 컴퓨터로도 받아 둡니다.

```powershell
scp "team-on:~/backups/db-*.sql.gz" .
```

복원 (DB를 덮어쓰니 주의):

```bash
gunzip -c ~/backups/db-날짜.sql.gz | docker compose exec -T db psql -U capstone -d capstone
```

## 8. 프론트 (Vercel)

1. <https://vercel.com> → GitHub로 로그인 → Add New → Project → `cau-capstone` 레포 Import
2. 설정
   - **Root Directory: `frontend`** (Edit을 눌러 바꿈)
   - Framework, 설치·빌드 명령은 `frontend/vercel.json`이 정함 (pnpm 사용, 모든 경로를 index.html로)
   - Environment Variables: `VITE_API_BASE_URL` = `https://13.54.234.244.sslip.io/api`
3. Deploy → 나온 주소(예: `https://cau-capstone.vercel.app`)를 서버 `.env`에 넣고 적용

```bash
cd ~/cau-capstone/deploy
nano .env   # FRONTEND_URL=https://<vercel 주소>
            # CORS_ORIGINS=https://<vercel 주소>,http://localhost:5173
docker compose up -d
```

- 주소 끝에 `/`를 붙이지 않습니다. CORS는 글자가 정확히 같아야 통과합니다.
- `VITE_API_BASE_URL`은 빌드할 때 코드에 박히므로, 바꾸면 Vercel에서 Redeploy해야 적용됩니다.
- 프론트 패키지는 **pnpm**으로 관리합니다 (`pnpm-lock.yaml`이 기준, 버전은 `package.json`의 `packageManager`).
- 내 컴퓨터 프론트를 배포 서버에 붙이려면 `frontend/.env.local`에 `VITE_API_BASE_URL=https://13.54.234.244.sslip.io/api`를 넣고 `pnpm dev`를 다시 켭니다. 서버 `CORS_ORIGINS`에 `http://localhost:5173`이 있어야 합니다.

## 9. CI/CD (GitHub Actions)

| 워크플로 | 언제 | 하는 일 |
|---|---|---|
| `.github/workflows/ci.yml` | `backend/`를 바꾼 PR | PostgreSQL을 띄우고 `pytest` |
| `.github/workflows/deploy.yml` | main에 push(머지) | `pytest` 통과하면 SSH로 서버에 들어가 `deploy/update.sh` 실행 |

프론트는 Vercel이 main을 따로 배포합니다. **main 머지는 레포 주인(팀원 A)이 합니다**: Vercel 무료 플랜은 주인이 아닌 사람의 커밋을 배포하지 않습니다.

### 처음 한 번: 배포용 키 연결

Actions 전용 키를 만들고, 서버에서는 이 키로 **main을 받아 `update.sh`를 실행하는 것만** 할 수 있게 묶습니다 (`restrict,command=`). 키가 새도 서버 셸은 열리지 않습니다.
main을 먼저 받고 나서 `update.sh`를 실행하므로, 이 파일이 아직 서버에 없을 때 등록해도 첫 배포부터 동작합니다.

서버에서:

```bash
ssh-keygen -t ed25519 -f ~/actions_key -N "" -C "github-actions-deploy"
echo "restrict,command=\"cd /home/ubuntu/cau-capstone && git checkout -q main && git pull -q --ff-only origin main && bash deploy/update.sh\" $(cat ~/actions_key.pub)" >> ~/.ssh/authorized_keys
```

내 컴퓨터(Git Bash, 레포 폴더)에서 Secrets 등록. 개인 키는 화면에 띄우지 않고 바로 GitHub로 보냅니다:

```bash
gh secret set EC2_HOST --body "13.54.234.244"
ssh team-on 'cat ~/actions_key' | gh secret set EC2_SSH_KEY
ssh team-on 'echo "13.54.234.244 $(cut -d" " -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"' | gh secret set EC2_KNOWN_HOSTS
ssh team-on 'rm ~/actions_key ~/actions_key.pub'   # 서버에 남은 개인 키 삭제
gh secret list
```

확인: GitHub → Actions → Deploy → **Run workflow** (main). 초록색이면 연결 끝.

- 배포가 실패하면 Actions 로그 마지막에 `docker compose logs`가 찍힙니다.
- 키를 바꾸거나 끊으려면 서버 `~/.ssh/authorized_keys`에서 `github-actions-deploy` 줄을 지웁니다.

## 자주 쓰는 명령

| 하고 싶은 것 | 명령 (deploy/ 폴더에서) |
|---|---|
| 상태 보기 | `docker compose ps` |
| 로그 보기 | `docker compose logs -f backend` (caddy, db도 가능) |
| 다시 시작 | `docker compose restart backend` |
| .env 고친 뒤 적용 | `docker compose up -d` |
| 전부 멈추기 | `docker compose down` (데이터는 남음) |
| DB 직접 보기 | `docker compose exec db psql -U capstone -d capstone` |
| 디스크·메모리 | `df -h`, `free -h`, `docker stats` |

`docker compose down -v`는 **DB와 업로드 파일까지 지웁니다.** 쓰지 않습니다.

## 주의

- backend는 프로세스 하나(worker 1개)로 돌립니다. 마감 자동 판정이 서버 안에서 돌기 때문에, 늘리면 판정이 여러 번 돕니다.
- 탄력적 IP는 인스턴스에 붙어 있는 동안은 무료입니다. 인스턴스를 지우면 IP도 해제해야 요금이 나가지 않습니다.
- 인스턴스를 새로 만들어 같은 IP를 붙이면, 내 컴퓨터에서 `REMOTE HOST IDENTIFICATION HAS CHANGED` 경고가 납니다. 그때는 `ssh-keygen -R 13.54.234.244`로 옛 기록을 지웁니다.
