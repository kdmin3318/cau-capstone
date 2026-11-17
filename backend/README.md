# backend

FastAPI + PostgreSQL. 회원(가입·로그인·비밀번호 재설정), 프로젝트(만들기·초대 코드 참여·팀 홈), 작업(추가·수정·삭제·본문·링크·완료하기), 마감 자동 판정, AI 완료 조건 확인까지 있습니다.

**API 자세한 설명은 [`docs/api-spec.md`](../docs/api-spec.md)** 에 있어요.

## 처음 한 번 세팅

필요한 것: **Python 3.11 이상**, **PostgreSQL 16** (Docker Desktop이 있으면 따로 설치하지 않아도 됨)

### 1. DB 띄우기

Docker Desktop이 있으면 레포 루트에서:

```bash
docker compose up -d db
```

개발용 `capstone_dev`, 테스트용 `capstone_test` DB가 같이 만들어집니다.
이미 내 컴퓨터에 PostgreSQL이 5432 포트로 떠 있으면 충돌하니, 그쪽을 끄거나 아래처럼 직접 만드세요.

<details>
<summary>Docker 없이 PostgreSQL을 직접 설치한 경우</summary>

psql에서 한 번 실행:

```sql
CREATE USER capstone WITH PASSWORD 'capstone';
CREATE DATABASE capstone_dev OWNER capstone;
CREATE DATABASE capstone_test OWNER capstone;
```
</details>

### 2. 파이썬 패키지 설치

`backend/` 폴더에서:

```bash
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Mac / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

PowerShell에서 Activate.ps1이 막히면 한 번만 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 3. 테이블 만들기

```bash
alembic upgrade head
```

설정은 레포 루트 `.env`를 읽습니다. `.env.example`을 복사만 해 두면 위 docker DB에 연결됩니다.

> **`APP_ENV=local`은 꼭 있어야 해요.** 비어 있거나 오타(`prod`, `Production` 등)면 서버가 뜨지 않습니다.
> 예전에 `.env.example`을 복사해 둔 경우 `.env`에 `APP_ENV=local` 한 줄을 추가하세요.

## 실행

```bash
uvicorn app.main:app --reload
```

- API 문서(Swagger): http://localhost:8000/docs  
  로그인 응답의 `access_token`을 오른쪽 위 **Authorize**에 붙여 넣으면 `/api/users/me`도 눌러볼 수 있어요.
- 동작 확인: http://localhost:8000/api/health

## 테스트

```bash
pytest
```

`capstone_test` DB에서 돌고, 테스트마다 테이블을 비웁니다. 다른 DB를 쓰려면 `.env`나 환경 변수에 `TEST_DATABASE_URL`을 적으세요.
개발 DB를 지우는 사고를 막으려고, DB 이름에 `test`가 없거나 `DATABASE_URL`과 같은 DB면 실행을 거부합니다.

## API 요약

에러는 모두 `{"code": "...", "message": "..."}` 형식입니다. 프론트는 `code`로 분기하고 `message`는 그대로 보여주면 됩니다.
입력값 에러(422)는 `errors: [{field, message}]`가 추가로 붙습니다.
DB 연결 끊김처럼 예상 못 한 에러는 500 `INTERNAL_ERROR`("잠시 후 다시 시도해 주세요.")로 나가고, 자세한 내용은 서버 로그에 남습니다.

| 메서드 | 경로 | 하는 일 | 성공 | 주요 에러 |
| --- | --- | --- | --- | --- |
| POST | `/api/auth/signup` | 가입. 가입하면 바로 로그인 상태 | 201 + 토큰 | 409 `EMAIL_TAKEN`, 422 |
| POST | `/api/auth/login` | 로그인 | 200 + 토큰 | 401 `INVALID_CREDENTIALS` |
| POST | `/api/auth/logout` | 로그아웃 (토큰 확인만, 프론트가 토큰을 지움) | 204 | 401 `UNAUTHORIZED` |
| GET | `/api/users/me` | 내 정보 | 200 | 401 `UNAUTHORIZED` |
| POST | `/api/auth/password-reset/request` | 재설정 메일 요청. 가입 여부와 상관없이 같은 응답 | 202 | 422, 500 `INTERNAL_ERROR`(메일 발송 실패) |
| POST | `/api/auth/password-reset/confirm` | 새 비밀번호 설정 | 204 | 400 `RESET_TOKEN_INVALID`, 422 |
| GET | `/api/health` | 서버·DB 확인 | 200 | |
| POST | `/api/projects` | 프로젝트 만들기 (만든 사람이 조장) | 201 | 422 |
| GET | `/api/projects` | 내 프로젝트 목록 | 200 | |
| POST | `/api/projects/join` | 초대 코드로 참여 (수락 대기 없음) | 200 | 404 `INVITE_CODE_INVALID` |
| GET | `/api/projects/{id}` | 팀 홈 정보 (멤버·진행률·내 역할) | 200 | 403 `NOT_PROJECT_MEMBER`, 404 |
| GET | `/api/projects/{id}/tasks?from=&to=` | 보이는 기간의 작업 목록 | 200 | 403, 422 |
| POST | `/api/projects/{id}/tasks` | 작업 추가 | 201 | 403, 422 |
| GET | `/api/projects/{id}/tasks/{task_id}` | 작업 페이지 (정보·본문·링크·내 권한) | 200 | 403, 404 |
| PATCH | `/api/projects/{id}/tasks/{task_id}` | 작업 수정 (바꿀 칸만, 마감은 조장만) | 200 | 403 `FORBIDDEN`, 422 |
| DELETE | `/api/projects/{id}/tasks/{task_id}` | 작업 삭제 (조장·만든 사람) | 204 | 403 |
| PUT | `/api/projects/{id}/tasks/{task_id}/page` | 본문 저장 (마크다운) | 200 | 403, 409 `VERSION_CONFLICT` |
| POST | `/api/projects/{id}/tasks/{task_id}/links` | 링크 붙이기 | 201 | 403, 422 |
| DELETE | `/api/projects/{id}/tasks/{task_id}/links/{link_id}` | 링크 지우기 | 204 | 404 `LINK_NOT_FOUND` |
| POST | `/api/projects/{id}/tasks/{task_id}/submit` | 완료하기 (조건이 맞으면 AI 판정) | 200 | 400 `NO_CONTENT`, 409 `ALREADY_SUBMITTED` |
| POST | `/api/projects/{id}/tasks/{task_id}/finish-as-is` | 이대로 마치기 (보완 필요 → 제출됨(일부 미충족)) | 200 | 409 `NOT_NEEDS_REVISION` |
| POST | `/api/projects/{id}/tasks/{task_id}/ai-check` | AI로 미리 확인 (상태 그대로) | 200 | 400 `AI_CHECK_UNAVAILABLE`, 429 `AI_LIMIT_REACHED` |
| PUT | `/api/users/me/llm-consent` | 외부 AI 전송 동의·철회 | 200 | |
| GET / POST | `/api/projects/{id}/tasks/{task_id}/comments` | 댓글 목록 / 쓰기 (멤버 누구나) | 200 / 201 | 403, 404, 422 |
| PATCH / DELETE | `/api/projects/{id}/tasks/{task_id}/comments/{comment_id}` | 댓글 고치기 (쓴 사람) / 지우기 (쓴 사람·조장) | 200 / 204 | 403, 404 `COMMENT_NOT_FOUND` |
| POST | `/api/projects/{id}/tasks/{task_id}/files` | 파일 올리기 (multipart, PPT·Word·PDF는 AI가 내용을 읽음) | 201 | 400, 413 `FILE_TOO_LARGE`·`TEAM_STORAGE_FULL` |
| GET | `/api/projects/{id}/tasks/{task_id}/files/{file_id}/download` | 파일 내려받기 | 200 | 404 `FILE_NOT_FOUND` |
| DELETE | `/api/projects/{id}/tasks/{task_id}/files/{file_id}` | 파일 지우기 | 204 | 403, 404 |

가입·로그인 응답:

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": { "id": 1, "email": "junho@example.com", "name": "문준호", "role": "STUDENT", "created_at": "..." }
}
```

로그인이 필요한 API는 헤더에 `Authorization: Bearer <access_token>`을 붙입니다.

## 정해 둔 규칙

| 항목 | 규칙 |
| --- | --- |
| 이메일 | 앞뒤 공백을 지우고 소문자로 저장. 대소문자만 다른 중복 가입은 DB 인덱스로도 막음 |
| 비밀번호 | 8자 이상, 72바이트 이하(bcrypt 한계, 한글은 약 24자), 앞뒤 공백 불가. bcrypt로 해시 저장 |
| 로그인 실패 | 없는 이메일과 틀린 비밀번호를 같은 메시지로 응답 (가입 여부 노출 방지) |
| 로그인 토큰 | JWT, 24시간 유효 (`ACCESS_TOKEN_EXPIRE_MINUTES`). 리프레시 토큰은 아직 없음 |
| 로그아웃 | 서버는 토큰을 저장하지 않음. 프론트가 토큰을 지우면 끝 |
| 비밀번호 재설정 | 링크 30분 유효, 한 번만 사용. 새로 요청하면 예전 링크는 무효. 같은 이메일은 60초에 한 번만 메일 발송. 메일 발송이 실패하면 아무것도 저장하지 않아 바로 다시 요청 가능. 재설정에 성공하면 다른 기기의 로그인도 모두 풀림 |
| 메일 | 내 컴퓨터에서는 서버 로그에 내용을 찍음 (`EMAIL_BACKEND=console`). 실제 발송은 아래 "메일 보내기" 참고 |
| 탈퇴 회원 | `deleted_at`이 있으면 로그인·재설정·토큰 사용 모두 불가. 같은 이메일로 다시 가입할 수 있음 (10/12 회의, 새 계정으로 생성) |
| 마감 | 마감 날짜를 받아 그날 23:59:59 (한국 시간)으로 저장. 만들 때·바꿀 때 오늘 이전은 불가 |
| 마감 자동 판정 | 서버가 켜져 있으면 1분마다 (`JUDGE_INTERVAL_SECONDS`). 내용 있으면 자동 제출, 없으면 미제출. 작업 하나가 실패해도 다음 주기에 다시 시도 |

## 시연 데이터 넣기 (프론트 붙여 볼 때)

```bash
python -m app.scripts.seed_demo          # 처음 한 번
python -m app.scripts.seed_demo --reset  # 개발 DB를 비우고 다시
```

계정 3개(`minjun@example.com` 조장, `seoyeon@example.com`, `hyunwoo@example.com`, 비밀번호 모두 `password123`)와
"리트리버 팀" 프로젝트, 상태가 여러 가지인 작업 5개가 들어갑니다. 서버를 켜면 1분 안에 '화면 흐름도'가 미제출로 바뀌어요.

## AI 완료 조건 확인

완료하기를 누르면 AI가 완료 조건을 한 줄씩 확인해서 완료 / 보완 필요 / 제출됨으로 정합니다 (자세한 규칙은 `docs/api-spec.md`).

| `LLM_PROVIDER` | 하는 일 |
| --- | --- |
| `off` (설정이 없을 때 기본) | AI 확인 안 함. 완료하기 → 제출됨 |
| `fake` (`.env.example` 기본) | 키 없이 쓰는 개발용 가짜 AI. 조건의 단어가 본문 한 줄에 절반 이상 있으면 충족. 화면 연결용이고 판단력은 없음 |
| `anthropic` | Claude API. `LLM_API_KEY`, `LLM_MODEL` 필요 |
| `openai` | OpenAI API, 또는 OpenAI 호환 API(`LLM_BASE_URL`로 다른 회사). `LLM_API_KEY`, `LLM_MODEL` 필요 |
| `gemini` | Google Gemini API. 응답 JSON 모양을 스키마로 강제해서 형식 오류가 적음. `LLM_API_KEY`, `LLM_MODEL` 필요 |

Gemini로 쓸 때 (`.env`):

```env
LLM_PROVIDER=gemini
LLM_API_KEY=AI Studio에서 발급한 키
LLM_MODEL=gemini-3.5-flash-lite
LLM_THINKING_LEVEL=minimal
```

- 키는 [Google AI Studio](https://aistudio.google.com/)에서 발급합니다. `.env`에만 넣고 커밋하지 마세요.
- `LLM_THINKING_LEVEL`: 답하기 전에 "생각"하는 정도(`minimal`·`low`·`medium`·`high`, 비우면 모델 기본값). 낮을수록 빠르고 쌉니다. 모델마다 지원 값이 달라서, 에러가 나면 비워 두세요.
- `LLM_TIMEOUT_SECONDS`(기본 10초) 안에 답이 없으면 일단 "제출됨"으로 두고 1분 판정에서 다시 시도합니다. 생각 정도를 올리거나 모델을 바꿔서 자주 넘으면 이 값을 조정하세요.
- 무료 플랜은 보낸 내용이 학습에 쓰일 수 있어요. 실제 팀원 글을 보내기 전에는 결제를 연결한 유료 플랜으로 바꿔야 합니다 (PRD 9장).
- 테스트(`pytest`)는 `.env`와 상관없이 AI를 끄고 돌아서 실제 API를 부르지 않습니다.

프롬프트는 `app/services/ai_check.py`의 `SYSTEM_PROMPT` 한 곳에 있어서,
AI 판정 실험 결과에 맞게 바꾸면 됩니다 (바꾸면 `PROMPT_VERSION`도 올려 주세요. 지난 결과 재사용이 버전별로 나뉩니다).
담당자 모두가 `PUT /api/users/me/llm-consent`로 동의해야 그 작업을 AI로 확인합니다.

## AI 호출 기록 (속도·실패·비용)

AI를 부를 때마다 `ai_calls` 테이블에 한 줄씩 남습니다 (11/16 회의). 채팅(`ASK`)·첫 계획(`PLAN`)·완료 조건 추천(`CRITERIA`)·
팀 메모(`MEMORY`)·완료 조건 확인(`JUDGE`·`PREVIEW`)이 모두 같은 모양이라 기능끼리 바로 비교할 수 있어요.

| 남는 것 | 설명 |
| --- | --- |
| 기능, 팀, 누른 사람 | 1분 주기 판정처럼 사람이 없으면 비어 있음 |
| 모델, 프롬프트 버전 | 각 서비스 파일의 `PROMPT_VERSION` |
| 성공/실패, 실패 종류 | `TIMEOUT`, `HTTP_503`, `BAD_JSON`, `BLOCKED`, `CUT_OFF`, `NETWORK`, `OTHER` |
| 걸린 시간, 요청 수 | 503 등으로 바로 다시 해 본 시간·횟수까지 포함 |
| 입력·출력·생각 토큰, 비용 | 비용은 단가를 적었을 때만 계산 (안 적어도 토큰은 남아서 나중에 계산 가능) |

요약 보기:

```bash
python -m app.scripts.ai_usage            # 최근 7일, 기능·버전별 호출 수·실패율·평균/p95 시간·토큰·비용
python -m app.scripts.ai_usage --days 30 --team 3
```

비용을 보려면 `.env`에 단가(100만 토큰당 달러, 공식 요금표 값)를 적으세요. 출력 단가는 Gemini '생각' 토큰에도 같이 매깁니다.

```env
LLM_PRICE_INPUT_PER_MTOK=0.10   # 예시 값. 실제 단가는 요금표에서 확인
LLM_PRICE_OUTPUT_PER_MTOK=0.40
```

**시스템 프롬프트를 고치면 그 파일의 `PROMPT_VERSION`을 꼭 올려 주세요** (`assistant.py`, `plan_ai.py`, `criteria_ai.py`, `memory.py`, `ai_check.py`).
그래야 버전끼리 속도·실패·비용을 나눠 볼 수 있어요. 기록 저장이 실패해도 AI 기능은 그대로 동작합니다 (경고 로그만 남음).

## AI 기능별 평가 지표

기능마다 무엇을 재고 목표가 얼마인지는 [`evals/metrics.md`](evals/metrics.md). 실제 사용 기록에서 바로 뽑히는 지표는:

```bash
python -m app.scripts.ai_metrics --days 30   # 판정 판단 불가·인용 확인율, 초안 반영률, 채팅 기억 되돌림률, 결과물 출처율 …
```

판정 시험(`python -m evals.run_eval`)은 '억울한 미충족률'(사람은 충족인데 AI가 미충족)도 같이 보여 줘요.

## 알림 흐름 끝까지 확인 (빈 DB 전용)

중간 점검 → 미제출 → 24시간 응답 없음 → 조장 알림이 **진짜 서버의 1분 주기 루프**로 가는지 확인하는 스크립트: [`e2e/alerts.py`](e2e/alerts.py) (실행 방법은 파일 맨 위). 11/17 결과 모두 통과.

## 첨부 파일

올린 파일은 `backend/uploads/`(`UPLOAD_DIR`)에 무작위 이름으로 저장됩니다 (커밋되지 않음).
PPT·Word·PDF·텍스트는 올릴 때 글을 뽑아 DB에 같이 저장하고, AI 완료 조건 확인 때 본문 뒤에 붙여 보냅니다.
배포할 때는 서버 디스크가 사라질 수 있어서 Supabase Storage·Cloudflare R2 같은 외부 저장소로 바꿔야 해요
(`app/services/storage.py`에 같은 함수를 가진 클래스를 추가).

## 메일 보내기 (비밀번호 재설정)

돈이 들지 않는 **Gmail SMTP + 앱 비밀번호**를 기본으로 정했습니다 (하루 약 500통, 우리 규모엔 충분).

1. 팀 공용 Gmail 계정을 하나 만들고 **2단계 인증**을 켭니다.
2. Google 계정 → 보안 → **앱 비밀번호**에서 16자리 비밀번호를 만듭니다.
3. 배포 서버 환경 변수(또는 `.env`)에:

```
EMAIL_BACKEND=smtp
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=팀계정@gmail.com
SMTP_PASSWORD=앱비밀번호16자리
SMTP_FROM=팀플 도구 <팀계정@gmail.com>
```

앱 비밀번호는 **절대 커밋하지 마세요** (`.env`는 커밋 금지).
Gmail이 막히면 Brevo(무료 하루 300통, SMTP 지원)로 `SMTP_HOST`·계정만 바꾸면 됩니다. 코드 수정 필요 없음.

## 마감 판정 직접 확인하기

1. 서버를 켜고 작업 두 개를 만들어 하나에만 본문을 씁니다.
2. psql에서 마감을 1분 뒤로 당깁니다: `UPDATE tasks SET due_at = now() + interval '1 minute' WHERE id IN (1, 2);`
3. 1~2분 뒤 목록을 다시 보면 본문 쓴 작업은 `SUBMITTED`(제출됨), 빈 작업은 `MISSED`(미제출).
   서버 로그에 `마감 판정: task=1 → SUBMITTED`가 찍힙니다.
| 배포 설정 | `APP_ENV`는 `local`/`production`만 허용. `local`이 아니면 32자 이상 `SECRET_KEY` 필수 |

## 폴더 구조

```
backend/
├── app/
│   ├── main.py            # 앱 시작점
│   ├── core/              # 설정(.env), 비밀번호·토큰, 에러 형식
│   ├── db/                # DB 연결
│   ├── models/            # 테이블 (DB 설계서 3장과 1:1)
│   ├── schemas/           # 요청·응답 모양
│   ├── services/          # 실제 규칙 (가입, 로그인, 재설정, 메일)
│   └── api/routes/        # URL별 처리
├── alembic/versions/      # 테이블 변경 이력
└── tests/
```

새 테이블을 추가할 때: `app/models/`에 모델 추가 → `app/models/__init__.py`에 등록 → `alembic revision --autogenerate -m "설명"` → 생성된 파일 확인 → `alembic upgrade head`.
