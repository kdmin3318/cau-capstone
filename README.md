# cau-capstone

팀 프로젝트 진행 공유 협업 도구 · 캡스톤디자인(1) 팀온(Team-On)

**서비스: https://cau-capstone.vercel.app** (main 브랜치가 배포됨) · 서버 주소·운영 방법은 [docs/deploy.md](docs/deploy.md)

## 팀원 및 역할

중앙대학교 소프트웨어학부 캡스톤디자인(1) · 2026년 2학기 · 팀온(Team-On)

| 이름 | 담당 | 맡은 일 |
|---|---|---|
| 김동민 (팀원 A, 조장) | 기획·배포 | PRD·API 명세 등 문서, 배포 서버(EC2)·Vercel 운영 |
| 김인준 (팀원 B) | 프론트엔드 | 웹 화면 (React + Vite) |
| 문준호 (팀원 C) | 백엔드·DB·AI | DB 설계와 구현, AI 파이프라인 설계와 구현 |

### 문준호 — DB 설계 및 AI 파이프라인

**DB 설계 (PostgreSQL + Alembic)**
- 회원, 프로젝트·작업, 댓글, 첨부파일, 알림, 팀 기록, AI 호출 기록 등 서비스 전체 테이블 설계
- `backend/app/models/`, 마이그레이션 `backend/alembic/versions/`

**AI 파이프라인 (FastAPI 백엔드)**
- 작업 쪼개기, 첫 계획 만들기, 계획 수정, 완료 조건 확인, 마감 판정, 팀 기억, 자료 검색, 채팅 답변, 결과물 초안
- 서비스 코드 `backend/app/services/` (`plan_ai.py`, `plan_revise.py`, `criteria_ai.py`, `judgment.py`, `memory.py`, `retrieval.py`, `assistant.py`, `ai_deliverable.py`, `llm_client.py` 등)
- 기능별 평가 세트와 성적표로 프롬프트 버전 관리: `backend/evals/`

## 폴더 구조

```
cau-capstone/
├── frontend/      # 웹 화면 (팀원 B)
├── backend/       # API, DB, 판정 (팀원 C)
├── deploy/        # 배포 서버(EC2)용 docker-compose·Caddy·백업 (팀원 A)
├── docs/          # PRD, ERD, API 명세, 아키텍처, 배포 방법 (팀원 A)
├── .github/       # 이슈·PR 템플릿
├── .gitignore
├── .gitattributes
├── .env.example
└── README.md
```

## 시작하기

```bash
git clone https://github.com/kdmin3318/cau-capstone.git
cd cau-capstone
git checkout dev            # 기본 브랜치가 dev라서 clone하면 보통 이미 dev에 있어요
cp .env.example .env        # 실제 값은 팀 채널에서 받아 채우기
```

## 로컬에서 전체 실행하기

DB(Docker) → 백엔드(FastAPI) → 프론트(Vite) 순서로 켭니다.
필요한 것: **Docker Desktop**, **Python 3.11 이상**, **Node.js 20 이상**, **pnpm** (`npm install -g pnpm`으로 한 번 설치)

### 처음 한 번

```bash
# 1. 환경 변수 (레포 루트)
cp .env.example .env
# 프론트는 frontend/ 폴더의 env 파일을 읽어요.
# 에디터로 frontend/.env.local 파일을 만들고 아래 한 줄을 넣으세요 (끝에 /api까지)
#   VITE_API_BASE_URL=http://localhost:8000/api
# (PowerShell의 echo > 는 UTF-16으로 저장돼서 Vite가 못 읽을 수 있어요)

# 2. DB 띄우기 (레포 루트)
docker compose up -d db

# 3. 백엔드 패키지 설치 + 테이블 만들기 + 시연 데이터 (backend/)
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1          # Git Bash: source .venv/Scripts/activate · Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.scripts.seed_demo     # 시연 계정·팀·작업 넣기 (선택)

# 4. 프론트 패키지 설치 (frontend/). npm이 아니라 pnpm을 씁니다
cd ../frontend
pnpm install                        # package.json에 적힌 pnpm 10.34.9로 자동 실행돼요
```

시연 데이터를 넣었다면 `minjun@example.com` / `password123`(조장)으로 로그인할 수 있어요. 계정은 [backend/README.md](backend/README.md)의 "시연 데이터 넣기"를 보세요.

### 매번 실행

터미널 두 개를 씁니다. DB 컨테이너는 Docker Desktop이 켜져 있으면 보통 이미 떠 있어요.

```bash
docker compose up -d db                        # 레포 루트. 이미 떠 있으면 생략

# 터미널 1 (backend/, 가상환경 켠 상태)
uvicorn app.main:app --reload                  # http://localhost:8000/docs

# 터미널 2 (frontend/)
pnpm dev                                       # http://localhost:5173
```

- 백엔드 없이 화면만 보려면 http://localhost:5173/?demo=1 (샘플 데이터)
- 백엔드를 안 켜고 배포 서버에 붙이려면 `frontend/.env.local`의 주소를 배포 서버 주소([docs/deploy.md](docs/deploy.md))로 바꾸고 `pnpm dev`를 다시 켜세요. 이때 만든 데이터는 **실제 서비스 DB에 저장**돼요.
- 누가 새 마이그레이션 파일을 올렸으면 `git pull` 뒤에 `alembic upgrade head`를 한 번 더 실행하세요.

### 끄기

- 백엔드·프론트: 각 터미널에서 `Ctrl + C`
- DB: 레포 루트에서 `docker compose stop db` (데이터는 남아요. 지우려면 `docker compose down -v`)

### 안 될 때

| 증상 | 원인과 해결 |
|---|---|
| `docker compose up`에서 `port is already allocated` | 다른 PostgreSQL(다른 프로젝트 컨테이너 등)이 5432를 쓰는 중이에요. 그걸 끈 뒤 **`docker compose up -d --force-recreate db`** 로 다시 만드세요. 그냥 다시 켜면 포트 연결 없이 켜져서 아래 증상이 나요 |
| `alembic upgrade head`가 에러 없이 멈춤 | DB에 연결이 안 되는 상태예요. `docker ps`에서 `0.0.0.0:5432->5432/tcp`가 보이는지 확인하고, 안 보이면 위처럼 `--force-recreate` |
| `UnicodeDecodeError: 'cp949'` (Windows) | `backend/alembic.ini`에 한글이 들어가면 생겨요. 이 파일은 영어로만 쓰세요 |
| 화면에서 "서버 응답 형식을 확인할 수 없어요" | `frontend/.env.local`의 `VITE_API_BASE_URL`이 없거나 `/api`가 빠졌어요. 고친 뒤 `pnpm dev`를 다시 켜세요 |
| 서버가 안 뜨고 `APP_ENV` 에러 | `.env`에 `APP_ENV=local`이 있는지 확인하세요 |
| `frontend/`에 `package-lock.json`이 생김 | `npm install`을 실행해서 생긴 거예요. 지우고 `pnpm install`을 쓰세요. 프론트 패키지 기준은 `pnpm-lock.yaml`이에요 (Vercel도 pnpm으로 빌드) |
| `pnpm`을 찾을 수 없음 | `npm install -g pnpm`으로 설치한 뒤 터미널을 새로 여세요 |
| 배포된 화면에서 "서버에 연결할 수 없어요" | 서버 상태 주소([docs/deploy.md](docs/deploy.md))가 열리는지 확인하고, 안 열리면 팀원 A에게 알려 주세요 |

백엔드 테스트·메일·AI 설정 등 자세한 내용은 [backend/README.md](backend/README.md)를 보세요.

## 작업 흐름

1. 이슈를 만들거나 보드에서 내 이슈를 확인한다
2. dev에서 작업 브랜치를 딴다: `git checkout dev && git pull && git checkout -b feature/task-add`
3. 커밋 규칙에 맞춰 커밋하고 push한다
4. dev로 PR을 올리고 팀원 1명에게 리뷰를 요청한다
5. 리뷰가 끝나면 **Create a merge commit**으로 합친다

자세한 규칙은 [docs/github-rules.md](docs/github-rules.md)를 참고하세요.
