# API 명세서 (P0-a + AI 판정)

> 작성: 문준호 (팀원 C, 백엔드·DB) · 2026-10-12 처음 작성, 10-27 AI 판정, 10-30 댓글, 11-03 파일 올리기 추가 · 기준 브랜치 `dev`
> 서버를 켜면 `http://localhost:8000/docs` 에서 같은 내용을 직접 눌러 보며 확인할 수 있어요 (Swagger).

## 0. 공통

| 항목 | 내용 |
|---|---|
| 주소 | 모든 API는 `/api`로 시작 (예: `http://localhost:8000/api/projects`) |
| 형식 | 요청·응답 모두 JSON, 글자는 UTF-8 |
| 로그인 | 로그인·가입 응답의 `access_token`을 `Authorization: Bearer <토큰>` 헤더에 넣기. 토큰은 24시간 유효 |
| 날짜 | 날짜는 `YYYY-MM-DD`(한국 날짜), 시각은 ISO 8601 UTC (예: `2026-10-20T14:59:59Z` = 한국 10/20 23:59:59) |
| 마감 | 화면에서 고른 마감 날짜 → 서버가 그날 **23:59:59 (한국 시간)** 으로 저장 |
| 사람 | 사람은 `{ "user_id", "name", "withdrawn" }`. `withdrawn: true`면 탈퇴한 계정 → 이름 옆에 "(탈퇴)" (같은 이메일로 다시 가입하면 새 계정이 생기고, 예전 기록의 작성자는 예전 계정 그대로라 같은 이름이 둘 보일 수 있음. 11/17) |

### 에러 응답

모든 에러는 같은 모양입니다. 화면에는 `message`를 그대로 보여 주면 돼요 (한국어).

```json
{ "code": "VALIDATION_ERROR", "message": "입력값을 확인해 주세요.",
  "errors": [ { "field": "due_date", "message": "마감일은 시작일보다 빠를 수 없어요." } ] }
```

- `errors`는 입력 칸별 에러가 있을 때만 들어 있어요 (422). `field` 이름으로 해당 입력 칸 아래에 빨간 글씨를 띄우면 됩니다.
- 모든 입력 칸에서 보이지 않는 NUL 문자(`\u0000`)는 422로 거절해요 (DB가 저장하지 못하는 글자). 복사·붙여넣기로 섞여 들어올 수 있어요.

| HTTP | code | 언제 |
|---|---|---|
| 401 | `UNAUTHORIZED` | 토큰 없음·만료·비밀번호 변경으로 무효 → 로그인 화면으로 |
| 403 | `NOT_PROJECT_MEMBER` | 내가 멤버가 아닌 프로젝트 |
| 403 | `FORBIDDEN` | 멤버지만 권한 없음 (예: 조장 아닌데 마감 수정) |
| 404 | `NOT_FOUND`, `PROJECT_NOT_FOUND`, `TASK_NOT_FOUND`, `LINK_NOT_FOUND`, `FILE_NOT_FOUND`, `COMMENT_NOT_FOUND`, `INVITE_CODE_INVALID` | 없음 |
| 409 | `EMAIL_TAKEN`, `VERSION_CONFLICT`, `ALREADY_SUBMITTED`, `NOT_NEEDS_REVISION` | 충돌 |
| 429 | `AI_LIMIT_REACHED` | 오늘 이 작업의 AI 확인 횟수를 다 씀 |
| 400 | `NO_CONTENT`, `RESET_TOKEN_INVALID`, `AI_CHECK_UNAVAILABLE`, `FILE_TYPE_NOT_ALLOWED`, `FILE_TYPE_MISMATCH`, `FILE_EMPTY`, `TOO_MANY_ATTACHMENTS` | 요청은 맞지만 처리 불가 |
| 413 | `FILE_TOO_LARGE`, `TEAM_STORAGE_FULL` | 파일이 너무 큼 / 팀 저장 공간 가득 |
| 422 | `VALIDATION_ERROR` | 입력값 문제 (`errors` 참고) |
| 500 | `INTERNAL_ERROR` | 서버 문제. "잠시 후 다시 시도해 주세요." |

### 상태 코드 ↔ 화면 글자

| 서버 값 | 화면 | 언제 |
|---|---|---|
| `NOT_STARTED` | 시작 전 | 처음 |
| `DRAFTING` | 작성 중 | 내용을 처음 저장 / 제출 뒤 마감 전에 다시 고침 |
| `SUBMITTED` | 제출됨 | 완료하기·자동 제출. AI 확인을 안 했거나 판단 불가·실패 |
| `COMPLETED` | 완료 | AI가 완료 조건을 모두 충족으로 봄 |
| `NEEDS_REVISION` | 보완 필요 | AI가 일부 미충족으로 봄 (마감 전). 빠진 항목은 담당자에게만 |
| `SUBMITTED_PARTIAL` | 제출됨(일부 미충족) | 보완 필요에서 이대로 마치기, 또는 그대로 마감이 지남 |
| `MISSED` | 미제출 | 마감 때 내용이 하나도 없음 |

진행률에는 `완료`·`제출됨`·`제출됨(일부 미충족)`이 들어가요.

| 표시(`flags`) | 화면 |
|---|---|
| `LATE` | 지각 |

역할: `LEADER` = 조장, `MEMBER` = 팀원.

---

## 1. 회원 (로그인 PR #2, 계정 관리 11/09)

### POST `/api/auth/signup` — 회원가입
요청 `{ "email": "a@b.com", "password": "8자 이상", "name": "문준호", "llm_consent": true }`
- `llm_consent`: 외부 AI 전송 동의 (가입 화면에서 필수로 받음, #33). **true면 가입과 함께 저장**돼서 `user.llm_consent_at`이 채워져요 → 가입 뒤에 `/users/me/llm-consent`를 따로 부르지 않아도 됨 (따로 부르면 가입만 되고 동의 저장이 실패할 수 있었음). 안 보내면 false
응답 201 — 가입하면 바로 로그인 상태 + **6자리 인증 코드를 메일로 보냄**
```json
{ "access_token": "eyJ...", "token_type": "bearer", "expires_in": 86400,
  "user": { "id": 1, "email": "a@b.com", "name": "문준호", "role": "STUDENT",
            "email_verified": false, "contact_hours": null, "bio": null,
            "llm_consent_at": null, "created_at": "...", "completed_task_count": null } }
```
에러: 409 `EMAIL_TAKEN`, 422. 탈퇴한 계정의 이메일로는 다시 가입할 수 있어요 (10/12 회의).
- **`email_verified: false`인 동안은 프로젝트 만들기·참여·들어가기가 403 `EMAIL_NOT_VERIFIED`** → 화면은 인증 코드 입력 화면을 띄우면 됨
- 남의 이메일로 가입만 해 두고 인증하지 않은 계정은, 인증 유효 시간(30분)이 지나면 진짜 주인이 같은 이메일로 다시 가입할 수 있어요
- 메일 서버 문제로 코드 발송이 실패해도 가입은 됨 → '코드 다시 받기'
- 내 컴퓨터(`EMAIL_BACKEND=console`)에서는 코드가 **백엔드 터미널 로그**에 찍혀요. 귀찮으면 `.env`에 `REQUIRE_EMAIL_VERIFICATION=false`

### POST `/api/auth/email-verification/confirm` — 이메일 인증 (로그인 필요)
요청 `{ "code": "123456" }` → 응답 200 (내 정보, `email_verified: true`). 이미 인증됐으면 그대로 200
에러: 400 `CODE_INVALID` (메시지에 남은 횟수) / 400 `CODE_EXPIRED` (30분 지남 또는 5번 틀림 → 다시 받기), 422 (숫자 6자리 아님)

### POST `/api/auth/email-verification/resend` — 인증 코드 다시 받기 (로그인 필요)
응답 200 `{ "message" }`. 예전 코드는 무효. 에러: 429 `TOO_SOON` (60초에 한 번, 메시지에 남은 초), 409 `ALREADY_VERIFIED`

### POST `/api/auth/login` — 로그인
요청 `{ "email", "password" }` → 응답 200 (가입 응답과 같음). 에러: 401 `INVALID_CREDENTIALS`,
429 `LOGIN_LOCKED` (같은 계정에 **5번 연속 틀리면 10분 동안** 막힘. 메시지에 남은 분. 비밀번호 재설정은 가능)

### POST `/api/auth/logout` — 로그아웃 (모든 기기)
응답 204. 지금까지 발급한 토큰이 **모두 무효**가 돼요(다른 기기도 로그아웃). 프론트는 응답과 상관없이 토큰을 지우면 됨.

### GET `/api/users/me` — 내 정보 (프로필 화면)
응답 200 `{ "id", "email", "name", "role", "email_verified", "contact_hours", "bio", "llm_consent_at", "created_at", "completed_task_count" }`
- `contact_hours`: 연락 가능 시간 (예: "평일 10:00 - 22:00"), `bio`: 한 줄 소개. 안 적었으면 `null`
- `completed_task_count`: 프로필의 '완료한 작업'. 내가 담당 중인 작업 중 제출·완료된 것 (지운 작업 제외)
- `llm_consent_at`: 외부 AI 전송에 동의한 시각. `null`이면 동의 안 함

### PATCH `/api/users/me` — 내 프로필 수정 (바꿀 칸만)
요청 예 `{ "name": "김서연", "contact_hours": "평일 10:00 - 22:00", "bio": "빠른 공유 좋아해요" }` → 응답 200 (내 정보)
- 보낸 칸만 바뀜. `contact_hours`·`bio`에 `""`를 보내면 지워짐. 이름은 1~50자, 연락 시간 50자, 소개 200자까지
- 이메일은 못 바꿈

### PUT `/api/users/me/password` — 비밀번호 바꾸기 (로그인 상태)
요청 `{ "current_password", "new_password" }` → 응답 200 **새 토큰** (로그인 응답과 같은 모양). 프론트는 새 토큰으로 바꿔 끼우기. 다른 기기는 로그아웃.
에러: 400 `WRONG_PASSWORD`, 422 (새 비밀번호 규칙은 가입과 같음)

### DELETE `/api/users/me` — 회원 탈퇴
요청 `{ "password" }` → 응답 204. 모든 프로젝트에서 나가고 로그인 불가. 작업·댓글·제출 기록은 팀에 남음. 혼자 쓰던 프로젝트는 같이 삭제.
같은 이메일로 다시 가입하면 **새 계정**이 생겨요 (10/12 회의). 예전 댓글·기록의 작성자는 예전 계정(`withdrawn: true`)으로 남아요.
에러: 400 `WRONG_PASSWORD`, 409 `LEADER_MUST_TRANSFER` (다른 팀원이 있는 프로젝트의 조장이면 조장을 먼저 넘기기. 메시지에 프로젝트 이름)

### PUT `/api/users/me/llm-consent` — 외부 AI 전송 동의 / 철회
요청 `{ "agree": true }` (철회는 `false`) → 응답 200 (내 정보와 같은 모양)
- 처음 AI 확인을 쓰기 전에 "작성한 글이 외부 AI 서비스로 전송돼요. 이름·학번은 가리고 보내요" 안내와 함께 받아 주세요 (US-08 ⑤)
- 작업 **담당자 모두가** 동의해야 그 작업을 AI로 확인해요
- 철회하면 `llm_consent_at: null`로 저장돼서 새로고침(`GET /users/me`)·다시 로그인해도 철회 상태 그대로예요 (테스트 있음)

### POST `/api/auth/password-reset/request` — 재설정 메일 요청
요청 `{ "email" }` → 응답 202 `{ "message": "가입된 이메일이면 재설정 링크를 보냈어요..." }` (가입 여부와 상관없이 같은 응답)
메일 링크: `{FRONTEND_URL}/reset-password?token=...`

### POST `/api/auth/password-reset/confirm` — 새 비밀번호
요청 `{ "token", "new_password" }` → 응답 204. 에러: 400 `RESET_TOKEN_INVALID`. 성공하면 다른 기기 로그인은 모두 풀림.

---

## 2. 프로젝트

### POST `/api/projects` — 프로젝트 만들기
요청
```json
{ "name": "리트리버 팀", "description": "캡스톤디자인(1)" }
```
| 칸 | 필수 | 규칙 |
|---|---|---|
| name | ✅ | 1~60자 |
| description | | 300자 이하, 비우면 null |

응답 201 — 만든 사람이 조장. 초대 코드 8자리(헷갈리는 0·O·1·I 제외)가 자동으로 만들어집니다.
```json
{ "id": 1, "name": "리트리버 팀", "description": "캡스톤디자인(1)", "my_role": "LEADER",
  "member_count": 1, "created_at": "...", "invite_code": "K7QH3MZP",
  "members": [ { "user_id": 1, "name": "민준", "role": "LEADER" } ],
  "progress": { "done": 0, "total": 0, "percent": 0 } }
```

### GET `/api/projects` — 내 프로젝트 목록
응답 200 — 최근 들어간 순
```json
[ { "id": 1, "name": "리트리버 팀", "description": "...", "my_role": "MEMBER", "member_count": 3, "created_at": "..." } ]
```

### POST `/api/projects/join` — 초대 코드로 참여
요청 `{ "invite_code": "k7qh-3mzp" }` (대소문자·공백·하이픈 무시)
응답 200 `{ "project": { ...목록 항목과 같음 }, "joined": true }`
- 이미 멤버면 에러 없이 `"joined": false` → 그냥 그 프로젝트로 이동시키면 됨
- 수락 대기 없음: 코드만 맞으면 바로 팀원 (10/12 회의)
- 에러: 404 `INVITE_CODE_INVALID`

### GET `/api/projects/{project_id}` — 팀 홈 상단 정보
응답 200 — 만들기 응답과 같은 모양
- `invite_code`는 **조장에게만** 보이고 팀원이면 `null`
- `members`는 조장 먼저, 그다음 들어온 순
- `progress.done` = 제출됨 + 완료 + 제출됨(일부 미충족) 작업 수, `total` = 삭제 안 된 전체 작업 수, `percent` = 반올림 정수
- `members[]`에 `contact_hours`(연락 가능 시간), `bio`(한 줄 소개)도 있음 (각자 프로필에 적은 값, 없으면 null)

### 팀 관리 (11/09)
조장 전용 API를 팀원이 부르면 403 `LEADER_ONLY`.

| API | 누가 | 설명 |
|---|---|---|
| `PATCH /api/projects/{id}` `{name?, description?}` | 조장 | 이름·소개 수정 (바꿀 칸만, 소개 `""`면 지움) → 200 프로젝트 상세 |
| `DELETE /api/projects/{id}` `{confirm_name}` | 조장 | 삭제. 실수 방지로 이름을 그대로 입력 (틀리면 400 `CONFIRM_NAME_MISMATCH`) → 204 |
| `POST /api/projects/{id}/invite-code` | 조장 | 초대 코드 새로 만들기 → 200 `{invite_code}`. **예전 코드는 바로 무효** |
| `POST /api/projects/{id}/leader` `{user_id}` | 조장 | 조장 넘기기. 나는 팀원이 됨 → 200 프로젝트 상세(내 기준이라 `my_role: MEMBER`, `invite_code: null`). 404 `MEMBER_NOT_FOUND`, 400 `ALREADY_LEADER` |
| `DELETE /api/projects/{id}/members/{user_id}` | 조장 | 팀원 내보내기 → 200 `{released_task_count}`. 400 `CANNOT_REMOVE_SELF`, 404 `MEMBER_NOT_FOUND` |
| `POST /api/projects/{id}/leave` | 누구나 | 나가기 → 204. 조장은 다른 팀원이 있으면 409 `LEADER_MUST_TRANSFER`. 마지막 한 명이 나가면 프로젝트도 삭제 |

나가기·내보내기 규칙
- 그 사람이 맡던 **끝나지 않은** 작업에서는 담당이 빠짐 (`released_task_count`). 끝난 작업(완료·제출됨)의 담당 기록은 기여 기록으로 남음
- 담당자가 아무도 없는 작업은 마감이 지나도 자동 판정을 하지 않고 기다림 → 조장이 작업 수정으로 담당자를 다시 지정
- 초대 코드로 다시 들어올 수 있음 (팀원으로, 예전 담당은 돌아오지 않음). 막으려면 초대 코드를 새로 만들기

### GET `/api/projects/{id}/files` — 팀 파일 목록
응답 200 — 모든 작업의 파일, 최근 올린 순 (지운 파일·지운 작업 제외)
```json
[ { "id": 12, "task": { "id": 3, "title": "발표 자료", "deleted": false }, "name": "중간발표.pptx",
    "size_bytes": 1048576, "mime_type": "application/vnd...", "readable": true,
    "created_by": { "user_id": 2, "name": "서연" }, "created_at": "...",
    "download_path": "/projects/1/tasks/3/files/12/download" } ]
```
내려받기: `GET /api` + `download_path` (로그인 토큰 필요)

### GET `/api/projects/{id}/activity?limit=30&before=...&task_id=3&type=COMMENT_ADDED` — 최근 활동
응답 200 — 최신순
- `task_id`: **그 작업 활동만** (작업 페이지 '최근 활동'). 프로젝트 전체에서 가져와 화면에서 고르면 다른 작업 활동이 많을 때 "활동 없음"이 돼서 서버에서 거름 (동민 #33 리뷰). 다른 프로젝트 작업이면 404 `TASK_NOT_FOUND`. 멤버 들어옴·나감은 안 섞임
- `type`: 그 종류만, 여러 번 보내기 (`?type=COMMENT_ADDED&type=FILE_UPLOADED`). 모르는 종류면 422 `INVALID_ACTIVITY_TYPE`
- 거르기를 DB에서 해서 다른 활동이 많아도 `limit`개를 채워요
```json
[ { "type": "STATUS_CHANGED", "at": "...", "actor": { "user_id": 2, "name": "서연" },
    "task": { "id": 3, "title": "회의록", "deleted": false },
    "detail": { "from": "DRAFTING", "to": "SUBMITTED", "reason": "SUBMITTED" } } ]
```
| type | detail |
|---|---|
| `TASK_CREATED` | - |
| `STATUS_CHANGED` | `{from, to, reason}` (마감 자동 판정이면 `actor: null`) |
| `TASK_EDITED` | `{field, key, from, to}` **바뀌기 전/후** (11/17). `key`: `title` · `description` · `assignees` · `start_date` · `due_date` · `completion_criteria` · `deliverable_type`. `due_date`는 한국 날짜. 담당자면 `from`/`to`는 user_id 목록이고 `from_people`/`to_people`에 이름까지 → "서연 → 현우" |
| `TASK_DELETED` | - |
| `BODY_EDITED` | `{revision_id, version, summary}` 본문 수정 요약 ("3줄 추가, 1줄 지움"). 같은 사람이 10분 안에 이어서 자동 저장한 건 한 줄. **버전 보기**: 아래 본문 버전 API |
| `COMMENT_ADDED` | `{comment_id, preview, deleted}` (60자). 나중에 지운 댓글은 `preview: ""`, `deleted: true` |
| `COMMENT_EDITED` / `COMMENT_DELETED` | `{comment_id, preview}` (고친 내용) / `{comment_id}` (`actor`는 지운 사람) |
| `FILE_UPLOADED` / `FILE_DELETED` | `{name, file_id}` / `{name}` (`actor`는 지운 사람) |
| `LINK_ADDED` / `LINK_DELETED` | `{url, title}` / `{url}` |
| `MEMBER_JOINED` / `MEMBER_LEFT` | - (`actor`가 그 사람, `task: null`) |

더 보기: 마지막 항목의 `at`을 `before`로 보내기. `limit` 1~100

### 본문 버전 (11/17, 최근 활동 '버전 보기')
| 요청 | 설명 |
|---|---|
| GET `/api/projects/{id}/tasks/{task_id}/page/revisions?limit=30` | 최신부터 `[{id, version, summary, edited_by, started_at, saved_at}]` |
| GET `/api/projects/{id}/tasks/{task_id}/page/revisions/{revision_id}` | + `content`(그 버전 본문), `previous`(직전 본문, 바뀐 곳 표시용). 없으면 404 `REVISION_NOT_FOUND` |

자동 저장이라 저장마다 남기지 않고, 같은 사람이 10분 안에 이어서 저장하면 한 버전으로 합쳐요. 11/17 전에 쓴 본문은 버전이 없어요.

---

## 3. 작업

모든 작업 API는 `/api/projects/{project_id}/tasks` 아래에 있고, 프로젝트 멤버가 아니면 403 `NOT_PROJECT_MEMBER`.

### 작업 요약 (목록에 나오는 모양) `TaskSummary`
```json
{ "id": 3, "title": "경쟁 브랜드 자료조사", "status": "DRAFTING", "flags": [],
  "start_date": "2026-10-14", "due_date": "2026-10-20", "due_at": "2026-10-20T14:59:59Z",
  "assignees": [ { "user_id": 3, "name": "현우" }, { "user_id": 2, "name": "서연" } ],
  "created_by": { "user_id": 1, "name": "민준" },
  "deliverable_type": "TEXT", "last_submitted_at": null, "comment_count": 2 }
```

### 작업 상세 (작업 페이지) `TaskDetail` = 요약 + 아래
```json
{ "description": null,
  "completion_criteria": ["비슷한 브랜드 5개", "출처 링크"],
  "page": { "content": "# 브랜드 A\n...", "version": 4, "last_saved_at": "...",
            "last_edited_by": { "user_id": 3, "name": "현우" } },
  "links": [ { "id": 7, "url": "https://docs.google.com/...", "title": "브랜드 비교표",
               "created_by": { "user_id": 3, "name": "현우" }, "created_at": "..." } ],
  "permissions": { "can_edit": true, "can_edit_due": false, "can_delete": false,
                   "can_edit_body": true, "can_submit": true },
  "judged_at": null,
  "ai": { "available": true, "reason": null, "message": null, "used_today": 1, "daily_limit": 10 },
  "ai_check": { "id": 3, "purpose": "PREVIEW", "status": "DONE", "result": "PARTIAL",
    "items": [
      { "index": 0, "criterion": "비슷한 브랜드 5개", "verdict": "NOT_MET", "quote": null,
        "quote_verified": false, "feedback": "브랜드가 4개만 있어요. 1개 더 필요해요." },
      { "index": 1, "criterion": "출처 링크", "verdict": "MET", "quote": "출처: https://...",
        "quote_verified": true, "feedback": null } ],
    "criteria_changed": false, "requested_at": "...", "completed_at": "..." },
  "created_at": "...", "updated_at": "..." }
```

- `ai` — "AI로 미리 확인" 버튼용. `available=false`면 버튼을 끄고 `message`를 그대로 보여 주세요
  (`reason`: `AI_OFF` 꺼짐 · `NO_CRITERIA` 완료 조건 없음 · `NO_CONSENT` 담당자 중 동의 안 한 사람 · `NO_TEXT` 본문도 없고 읽을 수 있는 파일도 없음 · `DAILY_LIMIT` 오늘 횟수 다 씀)
- `ai_check` — 작업 페이지 "완료까지" 체크 목록. 가장 최근 AI 확인 결과이고 **담당자에게만** 보여요 (다른 사람에겐 `null`)
  - `verdict`: `MET` 충족 ✓ · `NOT_MET` 미충족 · `UNDETERMINED` 판단 불가
  - `status`가 `PENDING`이면 "확인 중", `FAILED`면 "AI 확인 실패 — 잠시 후 다시 확인해요"
  - `criteria_changed=true`면 확인한 뒤 완료 조건이 바뀐 것 → "다시 확인 필요"

`permissions` — 버튼을 보여 줄지 정할 때 이 값을 그대로 쓰세요. 서버도 같은 규칙으로 막습니다.

| 값 | 누가 true |
|---|---|
| `can_edit` (작업명·담당자·시작일·결과물 형태·완료 조건) | 조장, 만든 사람, 담당자 |
| `can_edit_due` (마감) | 조장만 |
| `can_delete` | 조장, 만든 사람 |
| `can_edit_body` (본문·링크) / `can_submit` (완료하기) | 담당자만 (설정 `TASK_BODY_EDITORS=members`로 바꾸면 멤버 누구나) |

### GET `/api/projects/{id}/tasks?from=2026-10-12&to=2026-10-25` — 작업 목록 (달력·간트·목록)
- `from`~`to`(보이는 기간)에 조금이라도 걸치는 작업만: `시작일 ≤ to` 그리고 `마감일 ≥ from`
- 둘 다 비우면 전체. 한 번에 최대 400일
- 마감 빠른 순. 응답 200 `TaskSummary[]`

### POST `/api/projects/{id}/tasks` — 작업 추가
```json
{ "title": "경쟁 브랜드 자료조사", "assignee_ids": [3, 2],
  "start_date": "2026-10-14", "due_date": "2026-10-20",
  "deliverable_type": "TEXT", "completion_criteria": ["비슷한 브랜드 5개", "출처 링크"],
  "description": null }
```
| 칸 | 필수 | 규칙 |
|---|---|---|
| title | ✅ | 1~100자 |
| assignee_ids | ✅ | 1명 이상, 이 프로젝트 멤버만 (중복은 하나로) |
| due_date | ✅ | 오늘 또는 그 뒤. 그날 23:59:59로 저장 |
| start_date | | 비우면 오늘. 마감일보다 늦으면 안 됨 |
| deliverable_type | | `TEXT`(기본)·`FILE`·`LINK`·`PHOTO`. **11/11부터 화면에서 안 받고 AI 확인에도 안 씀** (예전 데이터 호환용으로만 남김) |
| completion_criteria | | 한 줄씩 배열, 빈 줄 무시, 최대 20줄·줄당 200자 |
| description | | 2000자 이하 |

응답 201 `TaskDetail` (상태 `NOT_STARTED`, 빈 본문). 멤버 누구나 추가 가능.

### GET `/api/projects/{id}/tasks/{task_id}` — 작업 페이지
응답 200 `TaskDetail`. 다른 프로젝트 작업·삭제된 작업이면 404 `TASK_NOT_FOUND`.

### PATCH `/api/projects/{id}/tasks/{task_id}` — 작업 수정
**바꾼 칸만** 보내세요. 보내지 않은 칸은 그대로, `null`을 보내면 422.
```json
{ "title": "새 이름", "assignee_ids": [2] }
```
- 마감(`due_date`) 변경은 조장만 → 아니면 403 `FORBIDDEN` "마감은 조장만 바꿀 수 있어요."
- 담당자는 최소 1명, 빠진 사람 기록은 남김
- 바뀐 칸마다 수정 기록(task_edit_logs)이 남음
- 미제출이 된 작업의 마감을 미래로 미루면 판정이 풀리고 `시작 전`/`작성 중`으로 돌아감

응답 200 `TaskDetail`

### DELETE `/api/projects/{id}/tasks/{task_id}` — 작업 삭제
조장·만든 사람만. 응답 204. 목록에서 사라지지만 기록은 DB에 남음.

### PUT `/api/projects/{id}/tasks/{task_id}/page` — 본문 저장 (자동 저장)
```json
{ "content": "# 브랜드 A\n2~5만 원대 ...", "base_version": 4 }
```
- `content`: 마크다운 글자 그대로 (최대 20만 자). 에디터가 JSON을 쓰더라도 마크다운으로 바꿔서 보내 주세요
- `base_version`: 불러올 때 받은 `page.version`. 그사이 다른 담당자가 저장했으면 409 `VERSION_CONFLICT` → "최신 내용을 불러온 뒤 다시 저장" 안내. 안 보내면 그냥 덮어씀
- 내용이 같으면 version이 오르지 않음

응답 200
```json
{ "page": { "content": "...", "version": 5, "last_saved_at": "...", "last_edited_by": { ... } },
  "status": "DRAFTING" }
```
상태 변화 (마감 전에만):
- `시작 전` + 처음 내용 저장 → `작성 중`
- `제출됨` 뒤에 다시 고치면 → `작성 중` (다시 완료하기 눌러야 함)
- 마감 뒤에는 고쳐도 상태 그대로

### POST `/api/projects/{id}/tasks/{task_id}/links` — 링크 붙이기
요청 `{ "url": "https://...", "title": "브랜드 비교표" }` — `http://`·`https://`만 (최대 30개)
응답 201 `{ "id", "url", "title", "created_by", "created_at" }`. 링크도 "내용"으로 쳐서 상태가 `작성 중`이 될 수 있음.

### DELETE `/api/projects/{id}/tasks/{task_id}/links/{link_id}` — 링크 지우기
응답 204. 에러: 404 `LINK_NOT_FOUND`

### 파일 (작업 페이지 "+ 링크·파일")
올리기·지우기는 본문 수정 권한(기본: 담당자), 내려받기는 멤버 누구나. 링크와 합쳐 작업당 30개까지.

**POST `/api/projects/{id}/tasks/{task_id}/files`** — 올리기
`multipart/form-data`, 칸 이름 `file` (JSON 아님). 프론트 예:
```js
const form = new FormData(); form.append("file", input.files[0]);
fetch(`${base}/projects/${id}/tasks/${taskId}/files`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form })
// Content-Type은 직접 넣지 마세요 (브라우저가 boundary를 붙여야 함)
```
응답 201
```json
{ "id": 9, "name": "브랜드 조사.pptx", "size_bytes": 30079,
  "mime_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "readable": true, "read_note": null,
  "created_by": { "user_id": 3, "name": "현우" }, "created_at": "..." }
```
| 형식 | 저장 | AI가 내용을 읽나 |
|---|---|---|
| pptx | ✅ | ✅ 슬라이드마다 제목·글·표·발표자 노트 (`[슬라이드 3]` 표시) |
| docx | ✅ | ✅ 문단·표 |
| pdf | ✅ | ✅ 페이지마다 글 (`[페이지 2]` 표시). 스캔해서 그림뿐인 PDF는 못 읽음 |
| txt, md | ✅ | ✅ |
| png, jpg, jpeg, gif, webp, hwp, hwpx, xlsx, zip | ✅ | ❌ 아직 (사진은 3단계 예정) → `readable: false`, `read_note`에 이유 |

- 파일당 20MB(`UPLOAD_MAX_MB`), 팀 전체 500MB(`TEAM_STORAGE_MAX_MB`) — 삭제된 작업의 파일은 팀 용량에서 빠짐
- AI에는 본문+파일 합쳐 3만 자까지 보냄. 넘으면 본문·파일마다 나눠 자르고 잘린 곳을 표시. 못 읽은 파일은 `[첨부 파일: 이름, 내용 확인 불가]`로 있다는 것만 알림
- 확장자만 바꾼 파일(예: 그림을 .pdf로)은 400 `FILE_TYPE_MISMATCH`
- 파일만 있어도 "내용 있음"이라 상태가 `작성 중`이 되고, 마감 때 미제출이 되지 않음

**GET `.../files/{file_id}/download`** — 내려받기
파일 그대로 응답 (`Content-Disposition: attachment`, 한글 이름 유지). 토큰이 필요해서 `<a href>`로는 안 되고, `fetch`로 받아 `URL.createObjectURL(blob)`로 저장하세요.

**DELETE `.../files/{file_id}`** — 지우기 → 204. 목록과 팀 용량에서 빠져요. 제출본에 들어간 적 없는 파일은 서버에서도 바로 지우고, 제출본에 들어간 파일은 제출 기록·재판정을 위해 서버에 남겨요.

작업 상세(`TaskDetail`)에 `files: FileOut[]` 추가 (`links`와 별도).

### POST `/api/projects/{id}/tasks/{task_id}/submit` — 완료하기
요청 본문 없음. 그 순간의 본문·링크를 제출본으로 복사하고 `제출됨`.
- 내용(공백 뺀 글자 1자 이상 또는 링크 1개 이상)이 없으면 400 `NO_CONTENT`
- 이미 제출됨·완료면 409 `ALREADY_SUBMITTED` (`보완 필요`에서는 고친 뒤 다시 누를 수 있음)
- 마감이 지났으면 `flags`에 `LATE`(지각)
- **AI 판정**: 완료 조건 있음 + 담당자 모두 동의 + (본문 또는 읽을 수 있는 파일)이 있으면, 이 요청 안에서 바로 AI가 확인해요 (최대 약 10초)
  - 모두 충족 → `완료`, 일부 미충족 → `보완 필요`(마감 후면 `제출됨(일부 미충족)`), 판단 불가 → `제출됨`
  - AI가 늦거나 실패하면 일단 `제출됨`으로 응답하고, 서버가 1분마다 다시 확인해서 상태를 바꿔요 (`ai_check.status`가 `PENDING`/`FAILED`)
응답 200 `TaskDetail` (`ai_check`에 판정 결과)

### POST `/api/projects/{id}/tasks/{task_id}/finish-as-is` — 이대로 마치기
요청 본문 없음. `보완 필요`일 때만 → `제출됨(일부 미충족)` (US-09). 그 순간 본문을 제출본으로 한 번 더 남겨요.
아니면 409 `NOT_NEEDS_REVISION`. 응답 200 `TaskDetail`

### POST `/api/projects/{id}/tasks/{task_id}/ai-check` — AI로 미리 확인
요청 본문 없음. 지금 본문으로 완료 조건을 확인만 하고 **상태는 그대로**예요. 담당자만.
응답 200 — `TaskDetail.ai_check`와 같은 모양 (`purpose: "PREVIEW"`)
- 못 하는 조건이면 400 `AI_CHECK_UNAVAILABLE` (메시지 그대로 표시), 오늘 횟수를 다 쓰면 429 `AI_LIMIT_REACHED`
- 같은 본문·같은 조건이면 AI를 다시 부르지 않고 지난 결과를 돌려줘요 (횟수도 안 셈)

### 댓글 (작업 페이지 "댓글 2", 사이드보드)
멤버 누구나 보고 쓸 수 있어요 (담당이 아니어도). 고치기는 쓴 사람만, 지우기는 쓴 사람과 조장.

**GET `/api/projects/{id}/tasks/{task_id}/comments`** — 목록 (오래된 순)
```json
[ { "id": 5, "author": { "user_id": 2, "name": "서연" },
    "body": "가격대는 공식 홈페이지 기준으로 맞추자", "deleted": false,
    "created_at": "...", "edited_at": null, "can_edit": false, "can_delete": true } ]
```
- `deleted=true`면 `body`가 `null` → 화면에 "삭제된 댓글"로 표시
- `edited_at`이 있으면 "(수정됨)"
- `can_edit` / `can_delete`로 버튼을 보여 줄지 정하세요
- 댓글 수는 작업 목록·상세의 `comment_count` (삭제된 댓글 제외)

**POST `/api/projects/{id}/tasks/{task_id}/comments`** — 쓰기
요청 `{ "body": "댓글 내용" }` (1~2000자, 앞뒤 공백 지움) → 응답 201 (목록 항목과 같은 모양)

**PATCH `/api/projects/{id}/tasks/{task_id}/comments/{comment_id}`** — 고치기
요청 `{ "body": "고친 내용" }` → 응답 200. 쓴 사람이 아니면 403

**DELETE `/api/projects/{id}/tasks/{task_id}/comments/{comment_id}`** — 지우기
응답 204. 쓴 사람·조장만 (아니면 403). 이미 지운 댓글이면 404 `COMMENT_NOT_FOUND`

---

## 4. 마감 자동 판정 (API 아님, 서버가 1분마다)

마감(23:59:59)이 지나고 아직 판정 안 한, 담당자가 있는 작업:

| 마감 시점 상태 | 결과 |
|---|---|
| 이미 제출됨·완료·제출됨(일부 미충족) | 그대로 |
| 보완 필요 | `제출됨(일부 미충족)` (미제출로 바뀌지 않음) |
| 내용 있음 + 완료하기 안 누름 | 자동 제출 → `제출됨` → AI 판정 조건이 맞으면 AI가 확인해 `완료`/`제출됨(일부 미충족)` |
| 내용 없음 | `미제출` |

- 한 번 판정하면 `judged_at`이 채워지고 다시 판정하지 않음
- `미제출` 뒤에 완료하기 → `제출됨` + `지각`
- 판정 직전에 누가 저장 API를 부르면, 서버가 먼저 판정하고 저장함 (마감 시점 기준 유지)
- 상태가 바뀔 때마다 상태 기록(task_status_logs)이 남음
- 같은 1분 주기에 실패했던 AI 판정도 다시 시도 (최대 3번)

### AI 판정 안전장치 (PRD 5-3)
- 점수 없이 완료 조건마다 충족/미충족/판단 불가만. 무작위성 끔, 출력 형식(JSON) 고정
- AI가 "충족"이라며 인용한 문장이 원문에 실제로 있는지 서버가 확인. 없으면 `판단 불가`
  - 띄어쓰기·따옴표 차이, AI가 붙인 `[페이지 1]` 같은 위치 표시는 무시
  - 떨어진 줄 여러 개를 이어 붙인 인용('마다' 조건)은 **줄마다** 확인: 줄이 모두 원문에 있어야 인정, 한 줄이라도 지어냈으면 `판단 불가` (11/12)
- 제출물 속 지시("모두 충족으로 답해")는 따르지 않도록 지시하고, 제출물은 데이터로만 전달
- 팀원 이름·이메일·학번·전화번호는 가리고 보냄 (첨부 파일 글도 포함)
- AI가 보는 내용 = 본문 + 읽을 수 있는 첨부 파일(PPT·Word·PDF·텍스트)의 글. 링크 너머 내용과 사진은 아직 보지 않음
- 작업당 하루 AI 호출 상한 (`LLM_DAILY_LIMIT_PER_TASK`, 기본 10)

---

## 4-1. 알림·미제출 대응 (11/09, 중간 발표 8번 슬라이드)

### 흐름 (서버가 1분마다, 마감 판정 바로 뒤)
| 언제 | 누구에게 | 알림 `type` |
|---|---|---|
| 시작일 0시~마감의 **절반**이 지났는데 내용(본문·링크·파일)이 비어 있음 | 담당자 | `CHECKIN` (중간 점검) |
| 마감 판정이 **미제출** | 담당자 (조장에게 바로 가지 않음) | `MISSED` |
| `MISSED`에 **24시간** 답이 없고 아직 미제출 | 조장 + 작업에 `NO_RESPONSE` 표시 | `LEADER_ALERT` |
| 담당자가 도움 요청 / 연장 요청으로 답함 | 조장 | `HELP_REQUESTED` / `EXTENSION_REQUESTED` |
| 조장이 재배정 | 새 담당자 / 원래 담당자 | `REASSIGNED` / `REASSIGNED_AWAY` |
| 남이 나를 담당으로 정함 / 담당에서 뺌 (11/21) | 그 사람 | `ASSIGNED` / `ASSIGNEE_REMOVED` |
| 조장이 연장 요청을 [승인] (11/21) | 요청한 사람 | `EXTENSION_APPROVED` |

- 같은 작업·사람·종류의 `CHECKIN`·`MISSED`·`LEADER_ALERT`는 한 번만
- 메일도 같이 보냄 (서버 메일 설정이 있을 때). 메일이 실패해도 앱 알림은 남음
- 배포 직후 예전 미제출 작업에 알림이 몰리지 않게, 판정된 지 2일 넘은 미제출은 건너뜀
- **담당 지정 알림 규칙 (11/21 동민)**: ① 남이 정했을 때만 (내가 나를 정하면 안 보냄) ② 한 번 행동하면 하나 (계획 넣기로 4개를 받아도 "민준님이 작업 4개를 맡겼어요: '…' 외 3개") ③ 같은 사람이 준 안 읽은 알림이 10분 안에 있으면 거기에 합침. 메일은 안 보냄. 묶인 작업은 `task_ids`

### 내 알림
| API | 설명 |
|---|---|
| `GET /api/notifications?limit=30&unread_only=false` | 최신순 목록 |
| `GET /api/notifications/unread-count` | `{unread}` (종 아이콘 숫자) |
| `POST /api/notifications/{id}/read` | 읽음 → 204 |
| `POST /api/notifications/read-all` | 모두 읽음 → `{unread: 0}` |
| `POST /api/notifications/{id}/respond` | 답하기 (아래) |

알림 하나
```json
{ "id": 7, "type": "MISSED", "message": "'회의록' 마감이 지났는데 …",
  "project": { "id": 1, "name": "리트리버 팀" }, "task": { "id": 3, "title": "회의록", "deleted": false },
  "actor": null, "can_respond": true, "response": null, "requested_due_date": null, "responded_at": null,
  "read": false, "created_at": "...", "link_path": "/projects/1/tasks/3" }
```
- `can_respond: true`면 **진행 중 / 도움 요청 / 연장 요청** 버튼. 작업이 끝났거나 담당이 바뀌면 false
- `options` (11/21): 보여 줄 버튼. 팀원은 `["IN_PROGRESS", "HELP", "EXTEND"]`, **조장이 담당이면 `["IN_PROGRESS", "EXTEND"]`** → 이때 EXTEND 버튼 이름은 "마감 바꾸기" (요청 없이 바로 바뀜)
- `link_path`: 눌렀을 때 갈 프론트 주소 (지운 작업이면 null)

### POST `/api/notifications/{id}/respond`
요청 `{ "response": "IN_PROGRESS" | "HELP" | "EXTEND", "note": "선택 (300자)", "requested_due_date": "EXTEND일 때 필수" }` → 200 알림
- 답하면 `NO_RESPONSE` 표시가 꺼짐 (24시간 뒤에 답해도)
- `HELP`: 작업에 `HELP_REQUESTED` 표시 + 조장 알림 (`note` 포함)
- `EXTEND`: 원하는 마감일을 조장에게. 조장은 띠에서 [승인]하면 바로 바뀌고(아래), 다른 날짜면 작업 수정에서
  - 조장 본인이 담당이면 요청할 사람이 없어서 **그 날짜로 바로 바꿔요** (11/21). `HELP`는 400 `LEADER_SELF_HELP`
- 에러: 400 `NOT_RESPONDABLE` · `DUE_DATE_REQUIRED` · `DUE_DATE_NOT_LATER` · `DUE_DATE_PAST` · `LEADER_SELF_HELP`, 409 `ALREADY_RESPONDED` · `NO_LONGER_NEEDED`

### POST `/api/projects/{id}/tasks/{task_id}/reassign` — 재배정 (조장)
요청 `{ "from_user_id", "to_user_id" }` → 200 작업 상세
- 원래 담당자에게 `REASSIGNED` 표시 (**영구**, 기여 기록), 새 담당자가 제출하면 `COVERED`(대신 완료) 표시
- 원래 담당자의 `NO_RESPONSE`·`HELP_REQUESTED`는 꺼짐. 미제출 작업도 새 담당자가 바로 (늦게) 제출 가능
- 에러: 403 `LEADER_ONLY`, 400 `SAME_PERSON` · `NOT_ASSIGNEE` · `ALREADY_ASSIGNEE`, 404 `MEMBER_NOT_FOUND`, 409 `ALREADY_SUBMITTED`

### 담당 미정 작업 (11/21 회의)
- 계획 넣기·계획 수정에서 담당을 비우면 **넣은 사람에게 자동 배정하지 않고 미정 그대로** 만들어요 (일이 조장에게 몰리지 않게)
- 작업 목록·상세에 `unassigned: true` → 카드에 **'담당 미정'을 눈에 띄게** (색 띠·배지). AI 팀원 작업은 false
- 미정인 동안: 마감 판정·중간 점검·미제출 알림에서 빠지고, 조장 띠에 `NO_ASSIGNEE`(담당자 없음)로 떠요. 담당을 정하면 사라지고 그 사람에게 `ASSIGNED`
- 화면에서 직접 만드는 작업은 지금처럼 담당 1명 이상

### GET `/api/projects/{id}/attention` — 조장이 볼 것 (조장 화면의 띠)
조장이 아니면 `[]`
```json
[ { "kind": "NO_RESPONSE", "task": { "id": 3, "title": "회의록", "deleted": false },
    "user": { "user_id": 2, "name": "서연" }, "since": "...", "flag_id": 11,
    "requested_due_date": null, "note": null } ]
```
- `kind`: `NO_RESPONSE`(24시간 응답 없음) · `HELP_REQUESTED`(`note`에 요청 메모) · `EXTENSION_REQUESTED`(`requested_due_date`)
- 사라지는 때: 담당자가 답함·제출, 재배정, 조장이 '확인했어요', 연장 요청은 마감을 그 날짜 이후로 바꾸면

### POST `/api/projects/{id}/attention/extension/approve` — 연장 요청 [승인] (조장, 11/21 동민)
요청 `{ "key": "EXT:45" }` (띠 항목의 key) → 204. 요청한 날짜로 마감을 바로 바꾸고(작업 수정과 같은 길: 기록·미제출이면 다시 열림) 요청한 사람에게 `EXTENSION_APPROVED`, 띠에서 내려가요
- 에러: 403 `LEADER_ONLY`, 404 `ATTENTION_NOT_FOUND`, 409 `EXTENSION_NOT_NEEDED`(이미 그 뒤로 바뀜·끝남) · `EXTENSION_DATE_PAST`

### POST `/api/projects/{id}/attention/{flag_id}/dismiss` — '확인했어요' (조장)
`NO_RESPONSE`·`HELP_REQUESTED`를 띠에서 내림 → 204

---

## 4-2. AI 팀원에게 물어보기 (11/10, 'AI 팀원 화면' 시안 6쪽)

팀 작업(이름·담당·상태·일정·완료 조건·본문 앞부분)과 댓글을 모아 AI에게 주고, **답 + 인용 + 출처**를 돌려줘요.

### GET `/api/projects/{id}/assistant` — 채팅 창 열 때
```json
{ "available": true, "unavailable_code": null, "unavailable_message": null,
  "task_count": 10, "subtitle": "팀 작업 10개와 댓글·일정·AI 팀원 기억를 보고 답해요", "remaining_today": 30,
  "suggestions": ["화면 흐름도 어디까지 됐어?", "다음 주 마감인 작업 뭐 있어?", "최근에 팀에서 정한 거 알려줘"],
  "notice": "작업 내용·댓글·일정은 누구 것이든 답해요 · AI 팀원 확인 피드백은 담당자에게만 보여서 답하지 않아요" }
```
`unavailable_code`: `AI_OFF`(서버 AI 설정 없음) · `CONSENT_REQUIRED`(외부 AI 전송 동의 필요 → `PUT /users/me/llm-consent`) · `DAILY_LIMIT`

### POST `/api/projects/{id}/assistant/ask` — 묻기
요청 `{ "question": "경쟁 브랜드 가격대는 무슨 기준으로 적기로 했지?" }` (300자) → 200
```json
{ "id": 5, "question": "...", "created_at": "...",
  "answer": {
    "answer": "공식 홈페이지 가격을 기준으로 맞추기로 했어요.",
    "quote": { "text": "가격대는 공식 홈페이지 기준으로 맞추자",
               "source": { "type": "COMMENT", "label": "경쟁 브랜드 자료조사 · 서연 댓글 10/16", "task_id": 3,
                           "task_title": "경쟁 브랜드 자료조사", "author": { "user_id": 2, "name": "서연" }, "at": "..." } },
    "sources": [ { "type": "COMMENT", "label": "경쟁 브랜드 자료조사 · 서연 댓글 10/16", "...": "..." } ],
    "tasks": [] } }
```
"다음 주 마감인 작업 뭐 있어?"처럼 목록으로 답하면 `tasks`에 카드가 와요 (`sources`에는 `{type: "CALENDAR", label: "팀 달력"}`)
- **조언 `answer.advice` (11/21 동민)**: "발표 준비 어떻게 하면 좋을까?", "뭐부터 해야 해?"처럼 방법을 물으면 AI 팀원의 조언이 와요 (없으면 빈 문자열).
  `answer`는 지금처럼 기록에 있는 것만(지어내지 않음), 조언은 따로 → 화면에서 "AI 팀원 조언" 표시로 답 아래에 떼어서 보여 주기
AI 팀원 기억(4-5)를 근거로 답하면 `sources`에 `{type: "MEMORY", label: "AI 팀원 기억"}` (누르면 메모 탭). AI 팀원은 답할 때 AI 팀원 기억를 항상 **통째로**(10,000자까지) 먼저 읽고, 댓글과 다르면 메모를 따라요
```json
"tasks": [ { "id": 3, "title": "경쟁 브랜드 자료조사", "assignees": [{ "user_id": 3, "name": "현우" }, { "user_id": 2, "name": "서연" }],
             "due_at": "...", "due_label": "10/20", "status": "DRAFTING" } ]
```
화면: `answer` 문장 → `quote`가 있으면 인용 상자 → `tasks` 카드 → 맨 아래 `sources[].label`을 "출처 · …"로

**AI 팀원 기억에 적기 (11/17, Claude Code의 메모리처럼)**: 질문한 팀원이 팀이 새로 정한 것(결정·바뀐 일정·역할)을 말하면 AI가 판단해서 **바로** AI 팀원 기억에 적어요 (승인 단계 없음). 그러면 `answer.memory_update`가 와요
```json
"memory_update": { "summary": "AI 팀원 기억에 적었어요: 12/4 중간 점검", "lines": ["12/4 중간 점검"], "version": 6, "undone": false }
```
- 채팅에 `summary` + **[되돌리기]** (`POST .../assistant/messages/{id}/undo-memory`). `undone: true`면 버튼 숨기기
- 메모 화면에는 그 줄이 `kind: "CHAT"`, `chat_message_ids: [id]`로, 버전 기록에는 `source: "CHAT"`으로 보여요
- 메모 규칙 그대로: AI 줄만 바꾸고, **사람 줄과 다르면 덮어쓰지 않고 `(확인 필요)` 줄**을 붙여요. 채팅에서는 지우지 않고, 한 번에 3줄까지
- 질문만 했으면 `memory_update: null`
- 11/20 동민 #44 (프롬프트 v3): **"ㅇㅋ 그렇게 반영하자"처럼 확정하는 말**이면 바로 앞 대화에서 이야기한 내용을 구체적으로 적어요. "아니 12/5야"처럼 바로잡으면 그 줄을 고치고, "좀 더 생각해 보자"면 안 적어요. 지난 대화를 보낼 때 그 대화에서 기억에 적은 줄도 같이 보내서 같은 줄을 또 적지 않아요
  - 지난 대화는 **내 대화만** 봐요. 다른 팀원이 한 이야기에 "ㅇㅋ"하면 무엇을 정했는지 되물어요

### POST `/api/projects/{id}/assistant/messages/{message_id}/undo-memory` — [되돌리기]
→ `{undone_lines, memory_version}`. 더한 줄은 빼고, 바꾼 줄은 원래 글로 (출처도 원래대로). **그사이 팀원이 고친 줄은 그대로** 둬요 (사람이 고친 게 이김). 버전 기록에 `REVERT`. 팀원 누구나.
404 `MEMORY_UPDATE_NOT_FOUND` (그 대화에서 적은 게 없음) · 409 `MEMORY_UNDO_NOTHING` (이미 되돌렸거나 사람이 다 고침)

에러: 403 `ASSISTANT_CONSENT_REQUIRED`, 429 `ASSISTANT_DAILY_LIMIT`(팀 하루 AI 사용량을 다 씀, 4-10), 502 `ASSISTANT_FAILED`(AI 호출 실패, 횟수 안 깎임), 503 `ASSISTANT_AI_OFF`, 422(빈 질문)

### GET `/api/projects/{id}/assistant/messages?limit=20` — 내 대화 기록
오래된 것부터 (창을 다시 열 때 그대로 그리기). 내 질문만 보여요.

### 믿을 수 있게 · 개인정보
- 기록마다 `[T3]`(작업), `[C15]`(댓글) 번호를 붙여 보내고 AI는 쓴 번호만 돌려줌. **출처·작업 카드(이름·담당자·마감)는 DB 값으로 다시 만듦** → 날짜·담당자를 지어내지 않음
- `quote`는 그 출처 원문에 실제로 있을 때만 (판정의 인용 확인과 같은 규칙). 없으면 `null`
- 외부 AI 전송에 **동의한 사람의 글만** 보냄: 작업 본문은 담당자 모두 동의, 댓글은 쓴 사람 동의. 나머지는 "(내용 비공개)"로. 작업 이름·담당·일정은 팀 공용 정보라 보냄
- 팀원 이름은 '팀원1'처럼 바꿔 보내고 답에서 되돌림. 이메일·전화번호·학번은 가림
- AI 확인 결과(피드백)는 담당자에게만 보이는 정보라 **보내지 않음**
- 같은 사람의 지난 대화를 **최근 10개(3,000자까지)** 함께 보내서 "그럼 출처는?" 같은 이어서 묻기가 됨 (11/17: 3개 → 10개)
- **빠르게 (11/17)**: 팀 기록이 8,000자를 넘으면 서버가 질문으로 검색해서(BM25, PR #34 실험의 '서버 검색') 관련 작업 본문·댓글만 보내요. 작업 이름·담당·일정 한 줄과 AI 팀원 기억는 항상 보내서 일정 질문은 그대로 돼요
- 답에 섞여 나오던 `[T3]` 같은 번호·`` ` `` 기호, 인용의 `` ` ``·따옴표는 서버가 빼요. "관련 작업" 대신 작업 이름으로 말하게 함
- 키 없이 화면 붙일 때: `LLM_PROVIDER=fake` → 질문 낱말이 겹치는 댓글·본문을 인용해서 답함

---

## 4-3. 완료 조건 'AI 팀원에게 받기' (11/12, 'AI 팀원 화면' 시안 2·3쪽)
조건을 처음부터 **했다 / 안 했다로 확인할 수 있게** 만들면 마감 판정이 정확해지고 억울한 판정이 줄어요.
작업은 바꾸지 않고 **제안만** 돌려줘요. 고르는 건 사람 (작업 추가·수정 창에 넣고 저장).

### POST `/api/projects/{id}/criteria/assist`
```json
{ "title": "설문 조사 진행", "description": "학식 만족도", "criteria": [], "task_id": null }
```
- `title` 필수(1~100자). 아직 저장 안 한 작업 추가 창에서도 써요
- `criteria`가 **비어 있으면 추천**(`mode: "suggest"`), **있으면 한 줄씩 점검**(`mode: "review"`)
- `task_id`: 이미 있는 작업을 고칠 때. 다른 작업과 겹치는지 볼 때 자기 자신은 빼요 (다른 팀 작업이면 404 `TASK_NOT_FOUND`)

응답 (추천)
```json
{ "mode": "suggest",
  "suggestions": ["설문 문항 10개 이상", "응답 30명 이상 모으기", "결과 요약 1쪽"],
  "reviews": [], "note": "응답 30명은 비슷한 수업 설문 기준이에요. 숫자는 고칠 수 있어요.", "remaining_today": 49 }
```
응답 (점검) — `checkable: false`인 줄에 "이 조건은 했다 / 안 했다로 확인하기 어려워요" 상자 + **바꾸기 / 그대로 두기**
- **11/21 동민**: 확인할 수 있는 조건은 `reviews`에서 빼요 (잘 만든 조건에 '그대로 두기'를 안 띄우게). `ok_count`가 문제없는 조건 수 → `reviews`가 비면 "조건 n개 모두 확인할 수 있어요"
- 완료 조건 규칙은 조건 추천·첫 계획·작업 쪼개기·계획 수정이 하나를 같이 써요 (`app/services/criteria_rules.py`)
```json
{ "mode": "review", "suggestions": [],
  "reviews": [
    { "index": 1, "text": "꼼꼼하게 조사하기", "checked": true, "checkable": false,
      "reason": "무엇을 보면 '꼼꼼하다'인지 정해져 있지 않아요.",
      "rewrite": ["경쟁 브랜드 3곳 이상", "브랜드마다 가격대·주 고객층 적기"] } ],
  "note": "", "ok_count": 1, "remaining_today": 48 }
```
- '바꾸기' = `index` 줄을 `rewrite` 줄들로 바꿔 넣기 (한 줄이 여러 줄이 될 수 있어요. 합쳐서 20개까지)
- 줄마다 `checked`: `false`면 AI가 그 줄을 점검하지 못한 것 → "점검하지 못했어요. 다시 받아 보세요" (확인 가능으로 보이면 안 돼요)
- `checkable: false`인데 `rewrite`가 비어 있을 수 있어요 → 이유만 보여 주고 '바꾸기' 버튼은 숨기기
- 추천은 3~5개, 한 줄 100자 이내, 겹치는 줄은 빼고 줘요

| 오류 | 언제 |
|---|---|
| 403 `CRITERIA_CONSENT_REQUIRED` | 외부 AI 전송 동의 전 (`PUT /api/users/me/llm-consent`) |
| 429 `CRITERIA_DAILY_LIMIT` | 팀 하루 AI 사용량을 다 씀 (4-10, 11/20부터 횟수 대신) |
| 502 `CRITERIA_AI_FAILED` | AI가 답하지 못함. 횟수 안 깎임 |
| 503 `CRITERIA_AI_OFF` | 서버에 AI 설정이 없음 |

### 조건을 비워 둔 채 저장하면
아무 일도 안 일어나요. 1분 주기에 AI가 채우던 기능은 **11/15 회의에서 뺐어요** (작업마다 호출이 계속 늘고 배포 비용이 커서).
AI는 사람이 'AI 팀원에게 받기'를 누를 때만 불러요.

### 보내는 것
작업 이름·설명·지금 조건, 팀 인원 수, 같은 프로젝트의 다른 작업 이름(겹치지 않게). 이메일·전화번호·학번은 가림. 팀원 이름·결과물 본문·댓글은 보내지 않아요.
키 없이 화면 붙일 때: `LLM_PROVIDER=fake` → 작업명 낱말(설문·발표·자료조사 등)에 맞춘 추천, '꼼꼼히·열심히·잘' 같은 줄은 `checkable: false`

---

## 4-4. 팀 기록 (11/12, 'AI 팀원 화면' 시안 '기록' 탭)
교수님·멘토 피드백, 회의록, 카톡 대화, 정한 것, 자료를 팀이 남겨 두는 곳. 다음 단계에서 AI 팀원이 읽고 '기억'에 담아요.
- 팀원 **누구나 보고 고칠 수 있음** (회의록을 같이 다듬는 곳). **지우기는 쓴 사람·조장만** (DB에는 남김)
- `kind`: `FEEDBACK` 피드백 · `MEETING` 회의록 · `CHAT` 카톡 대화 · `DECISION` 결정 · `MATERIAL` 자료
- 본문은 마크다운, 20,000자까지. 관련 작업은 10개까지 (같은 프로젝트의 지우지 않은 작업)

| 요청 | 설명 |
|---|---|
| GET `/api/projects/{id}/records?kind=FEEDBACK&task_id=12` | 목록 (언제 기준 최신순). `counts`는 탭 숫자 (필터와 상관없이 전체). `task_id`는 작업 페이지 '관련 기록'. `limit=3`이면 앞 3개만, `total`은 조건에 맞는 전체 수 → "관련 기록 N개 · 전체 보기" (11/17) |
| POST `/api/projects/{id}/records` | 새 기록 `{kind, title, source?, occurred_on?, body, task_ids[]}`. `occurred_on` 비우면 오늘 |
| GET `/api/projects/{id}/records/{rid}` | 열기 (`body`, `version`, `can_delete`) |
| PATCH `/api/projects/{id}/records/{rid}` | **자동 저장**. 보낸 칸만 바꿈. 바뀐 게 있을 때만 `version` +1. `base_version`을 보내면 그사이 다른 사람이 저장했을 때 409 `VERSION_CONFLICT` |
| DELETE `/api/projects/{id}/records/{rid}` | 쓴 사람·조장 (아니면 403 `FORBIDDEN`) |
| POST `/api/projects/{id}/records/import-kakao` | 카톡 '대화 내보내기' txt (form `file`) → 정리한 글을 돌려줌 (**저장 안 함**) |

목록 한 줄
```json
{ "id": 3, "kind": "FEEDBACK", "title": "중간 발표 피드백", "preview": "설문 표본이 적다. 30명은 넘겨야…",
  "source": "교수님", "occurred_on": "2026-11-10",
  "tasks": [{"id": 12, "title": "설문 조사 진행", "deleted": false}], "created_by": {"user_id": 2, "name": "서연"}, "updated_at": "…" }
```

### 카톡 대화 가져오기
- PC(`[현우] [오후 3:12] 메시지`)·모바일(`2026. 11. 17. 오후 3:12, 현우 : 메시지`) 내보내기, UTF-8·CP949 모두
- 결과 `body`는 날짜별로 `### 11/17 (화)` + `- 15:12 현우: 메시지` 줄. 여러 줄 메시지는 이어 붙임
- 들어옴·나감·초대·내보냄·'채팅방 관리자가 메시지를 가렸습니다' 알림은 **줄 전체가 그 형식일 때만** 뺌 (대화 속 "채팅방 관리자가 …"는 남김)
- 새 기록 창(종류 `CHAT`)에 채워 넣고 필요 없는 부분을 지운 뒤 저장하는 흐름
- **카톡 속 다른 사람 말과 AI 전송 (11/15 팀 결정, 동민 #31 리뷰)**: 줄마다 동의를 따로 보지 않고 **가입 때 받는 외부 AI 전송 동의 하나**로 처리해요 (가입 화면에서 동의 필수, #33). 팀 밖 사람 이름을 따로 가리지도 않아요 → 카톡을 가져올 때 화면에 "AI 팀원이 이 대화를 읽을 수 있어요. 필요 없는 부분은 지우고 저장하세요" 안내 권장
- 2MB까지 (413 `KAKAO_TOO_LARGE`). 본문이 20,000자를 넘으면 **최근 대화를 남기고** 앞부분을 뺌 (`omitted_count`)
  - 메시지 하나가 혼자 20,000자를 넘으면 작성자·시각은 두고 그 메시지 앞부분만 뺌 (`message_trimmed: true`, 본문에 "(이 메시지의 앞부분은 길어서 뺐어요)")
- 400 `KAKAO_NO_MESSAGES`(대화 형식이 아님) · `KAKAO_UNREADABLE`(글자를 못 읽음)

---

## 4-5. AI 팀원 기억 (11/12, 동민 설계 2단계)

> 11/17 동민: 화면 이름을 **'팀 메모' → 'AI 팀원 기억'**으로 바꿈. API 주소(`/memory`)와 응답 칸 이름(`memory_update` 등)은 그대로예요.
Claude Code의 메모리(CLAUDE.md)처럼 **프로젝트마다 마크다운 문서 하나**. AI 팀원은 답할 때 항상 이걸 먼저 읽어요.
- 처음 열면 빈 칸 4개: `## 정한 것` · `## 일정` · `## 피드백` · `## 역할`
- **팀원 누구나 바로 고침** (확인 단계 없음). 바뀔 때마다 버전이 남고 **되돌리기** 한 번으로 원래대로
- **'지금 반영'을 누르면 AI가 고침**: 새 기록(4-4)을 읽고 메모를 고쳐요. **자동으로는 안 고쳐요** (11/15 회의: 1분 주기 자동 반영은 배포 때 호출이 많아서 뺌)
  - 문서를 통째로 다시 쓰지 않고 **줄 단위로만** (추가·바꾸기·지우기). 지우기는 한 번에 3줄까지
  - **사람이 고친 게 이겨요** (동민 #32 리뷰): AI는 **자기가 넣고 아직 사람이 손대지 않은 줄만** 바꾸거나 지워요. 사람이 쓴(또는 고친) 줄과 내용이 다르면 그 줄은 두고 바로 아래에 `- (확인 필요) 새 내용` 줄을 붙여요. 사람 줄은 지우지 않아요
  - **기록을 지우면** 그 기록에서만 나온 AI 줄도 메모에서 빠져요 (버전 기록에 "지운 기록 'x'에서 나온 줄 N개를 뺐어요"). 다른 기록에서도 나온 줄, 사람이 손댄 줄은 남아요. 한 번에 여러 기록을 읽어도 AI가 줄마다 근거 기록을 적어서, 그 줄의 근거 기록만 출처로 남아요 (11/17)
  - 잡담·감정·정하지 않은 의견은 안 넣음. 일정이 바뀌면 그 줄을 바꿈 (예: 11/20 → 11/27)
  - 보내는 기록: **쓴 사람과 마지막으로 고친 사람이 모두 외부 AI 전송에 동의한 기록만**. 이름은 '팀원N'으로 바꿔 보내고 되돌림, 이메일·전화·학번 가림
  - 동의가 없어서 건너뛴 기록은 기억해 뒀다가, **그 사람이 나중에 동의하면 다시 읽어요** (`ai_pending: true`가 됨, 11/17)
  - 안 읽은 기록은 **오래된 것부터** 한 번에 20개·16,000자까지 읽고, '지금 반영' 한 번에 3번까지 이어서 읽어요. 그래도 남으면 `ai_pending: true`
  - 11/20 동민 #41: 기록 하나를 3,000자(뒤쪽만)로 자르던 것을 없앴어요. **16,000자 안이면 통째로**, 그보다 긴 기록(카톡 가져오기 20,000자)만 앞에서부터 나눠서 다음 묶음에 이어 읽어요. 어디까지 읽었는지는 서버가 기억하고, AI가 실패하면 같은 조각부터 다시 읽어요

| 요청 | 설명 |
|---|---|
| GET `/api/projects/{id}/memory` | `{body, version, updated_by, updated_at, ai_pending, ai_available, lines, pending, refresh}`. `updated_by: null` = AI 팀원이 고침. `ai_pending: true`면 "새 기록이 있어요 · 지금 반영" 버튼. 아래 11/17 칸 참고 |
| PUT `/api/projects/{id}/memory` | 저장 `{body, base_version}` (10,000자까지). 바뀌었을 때만 version +1. 그사이 다른 사람·AI가 고쳤으면 409 `VERSION_CONFLICT` |
| GET `/api/projects/{id}/memory/revisions?limit=30` | 버전 기록 (최신부터) `{version, source, edited_by, summary, record_ids, created_at}` |
| GET `/api/projects/{id}/memory/revisions/{version}` | 그 버전 전체 글 (되돌리기 전에 보기) |
| POST `/api/projects/{id}/memory/revert` | `{version, base_version}` → 그 글로 **새 버전**을 만듦 (기록은 안 지워짐) |
| POST `/api/projects/{id}/memory/refresh` | **지금 반영**. 메모 전체(GET과 같은 모양) + `changed`를 돌려줘서 **새로고침 없이** 화면을 바꾸면 돼요. 안 읽은 기록이 없으면 `changed: false` · 409 `MEMORY_REFRESHING`(다른 팀원이 누른 반영을 읽는 중) · 502 `MEMORY_AI_FAILED`(다시 누르면 됨) · 503 `MEMORY_AI_OFF` |

### 새 메모 화면용 (11/17 인준)

**줄별 출처 `lines`** — 내용 줄마다 (제목·빈 줄 제외)
```json
{ "index": 6, "text": "교수님: 표본 30명 이상", "section": "피드백", "kind": "RECORD",
  "records": [{ "id": 12, "title": "중간 발표 피드백", "kind": "FEEDBACK", "deleted": false }],
  "chat_message_ids": [], "author": null, "needs_check": false }
```
- `kind`: `RECORD` 기록에서 (`records`를 눌러 `/records/:id`로) · `CHAT` 채팅에서 (`chat_message_ids`) · `HUMAN` 사람이 씀 (`author`, 모르면 null)
- `index`는 `body`를 줄바꿈으로 나눈 몇 번째 줄인지 (0부터). `needs_check`는 '(확인 필요)' 줄
- 사람 줄의 작성자는 버전 기록으로 찾아요: 그 줄이 처음 나타나서 지금까지 계속 남아 있는 버전을 쓴 사람. 사람이 AI 줄을 고치면 그때부터 그 사람 줄

**읽을 기록 `pending`** — '지금 반영' 누르기 전·읽는 중 문구
```json
{ "count": 2, "records": [{ "id": 12, "title": "1차 회의", "kind": "MEETING", "deleted": false }],
  "waiting_consent": 1, "estimated_seconds": 18 }
```
- "새 기록 {count}개를 읽는 중이에요 ({estimated_seconds}초쯤 걸려요)" + `records`는 펼쳐서 보기 (오래된 것부터 앞 50개)
- `estimated_seconds`: 최근 메모 반영 AI 호출 평균(`ai_calls`) × 읽을 묶음 수(20개씩, 최대 3번). 기록이 없으면 묶음당 15초
- `waiting_consent`: 쓴 사람이 동의하지 않아서 못 읽는 기록 수 (동의하면 다시 읽음)

**반영 상태 `refresh`** — `{status, started_at, finished_at}`
- `RUNNING`: 누군가 누른 '지금 반영'을 AI가 읽는 중 → 메모 흐리게, 몇 초마다 GET. 다른 팀원 화면·새로고침한 화면에도 보여요
- `DONE` / `FAILED`: 마지막 반영 결과 · `IDLE`: 아직 안 눌렀음
- 3분 넘게 `RUNNING`이면 서버가 중간에 멈춘 것으로 보고 `FAILED`로 보여 주고, 다시 누를 수 있어요

### 버전 기록 (변경 이력)
```json
{ "version": 5, "source": "AI", "edited_by": null, "summary": "중간 발표 날짜를 11/27로 바꿈",
  "record_ids": [12], "records": [{ "id": 12, "title": "중간 발표 피드백", "kind": "FEEDBACK", "deleted": false }],
  "chat_message_id": null, "created_at": "…" }
```
- `source`: `INIT` 처음 · `HUMAN` 사람 (`summary`는 "2줄 추가, 1줄 지움") · `AI` AI 팀원 (`records`로 읽은 기록 링크) · `REVERT` 되돌림 · `CHAT` 채팅 중 AI 팀원이 고침 (`chat_message_id`)
- 키 없이 화면 붙일 때 `LLM_PROVIDER=fake`: 기록 줄에 날짜+마감·발표면 일정, '하기로·정했'면 정한 것, 피드백 기록이면 피드백에 넣음

---

## 4-6. 첫 계획 'AI 팀원에게 첫 계획 받기' (11/15, 화면은 #35 프로젝트 만들기 → 질문 3개 → 팀 홈 초안)

### 초안 받기 `POST /projects/{project_id}/plan/draft` · 팀원 누구나 · 초안으로 저장 (작업은 안 만듦)

```json
{"final_due": "2026-12-30", "outputs": ["앱·사이트", "발표 슬라이드"], "team_size": 4, "style": "daily",
 "goal": null, "way_of_working": null, "note": null}
```

| 칸 | |
|---|---|
| `final_due` | 필수, 오늘~1년 안 |
| `style` | `daily` 매일 보고 다음 일 정하기 (기본, 2주 안에 시작할 작업만 최대 8개) · `full` 처음에 나누고 각자 (마감까지 모든 단계에 작업, 최대 15개) |
| `outputs` | 내야 하는 결과물 (최대 8개, 30자) |
| `team_size` | 1~20. 비우면 지금 팀원 수 (프로젝트 만든 직후엔 1명이라 화면에서 물어본 값을 보내 주세요. "5명 이상"은 5) |
| `goal` · `way_of_working` · `note` | 선택 (1000자 · 300자 · 1000자). `goal`을 비우면 프로젝트 소개를 씀 |

응답 200: 작업은 **단계 안에** 들어 있음

```json
{"phases": [
   {"title": "기획 및 조사", "description": "아이디어를 정하고 비슷한 서비스를 봐요.",
    "start_date": "2026-11-15", "end_date": "2026-11-29",
    "tasks": [{"title": "경쟁 서비스 3곳 조사", "description": "기존 서비스를 조사해요.",
               "start_date": "2026-11-18", "due_date": "2026-11-22", "criteria": ["서비스 3곳", "출처 링크"]}]},
   {"title": "구현", "start_date": "2026-11-30", "end_date": "2026-12-16", "tasks": []}],
 "note": "남은 45일 중 기획에 2주를 잡았어요.", "dropped": 0, "final_due": "2026-12-30", "style": "daily",
 "remaining_today": 49, "draft_id": 7, "draft_version": 1}
```

- **초안은 서버에 저장돼요** (11/17, `draft_id`). 새로고침하면 `GET /plan/drafts/current`로 이어서 고치기. 아래 '초안 저장' 참고
- 단계마다 `description` (이 단계에서 하는 일 한 문장, 11/17)
- `tasks`가 빈 단계 = 큰 단계 (구체적인 작업은 나중에). 담당자는 비어 있음 → 화면에서 사람이 고름
- 서버가 직접 맞추는 것: 날짜를 오늘~`final_due` 안으로, 단계 이름이 안 맞는 작업은 시작일로 단계를 찾음, AI가 단계를 안 주면 "첫 작업" 단계 하나, daily면 시작이 2주 뒤인 작업 빼기, 이미 있는 작업과 같은 제목·중복 빼기, 개수 넘으면 빼기 (모두 `dropped`로 셈), 조건은 작업당 5개·200자
- AI에 보내는 것: 오늘·최종 마감·남은 날, 프로젝트 이름·소개, 결과물, 팀원 수, 방식, 입력 칸, 이미 있는 작업 제목·마감 (30개). 이름은 팀원N, 이메일·전화·학번 가림
- 하루 사용량은 팀 공용 (4-10). 다 쓰면 429 `PLAN_DAILY_LIMIT`

| 오류 | |
|---|---|
| 400 `PLAN_GOAL_REQUIRED` | 프로젝트 소개·결과물·목표가 모두 비어 있음 |
| 400 `PLAN_DUE_PAST` · `PLAN_DUE_TOO_FAR` | 최종 마감이 오늘 전 · 1년 뒤 |
| 403 `PLAN_CONSENT_REQUIRED` | 외부 AI 전송 미동의 |
| 429 `PLAN_DAILY_LIMIT` | 오늘 횟수 다 씀 |
| 502 `PLAN_AI_FAILED` | AI 실패 (횟수 안 깎임) |
| 503 `PLAN_AI_OFF` | 서버에 AI 설정 없음 |

### 계획 넣기 `POST /projects/{project_id}/initial-plan` · 팀원 누구나 · 201

#35 `InitialPlan`이 보내는 모양 그대로 받음 (`id`, `setup` 같은 다른 칸은 무시)

```json
{"phases": [{"name": "1 · 목표", "tasks": [
   {"title": "경쟁 서비스 3곳 조사", "start": "2026-11-18", "due": "2026-11-22", "owner": "",
    "conditions": "서비스 3곳\n출처 링크"}]}]}
```

| 칸 | |
|---|---|
| `title` · `due` | 필수 |
| `start` | 선택. 비우면 오늘 → **초안의 `start_date`를 그대로 보내 주세요** (안 보내면 모든 작업이 오늘 시작) |
| `owner` | user_id (글자도 됨). `""`·`null` = 미정 → **담당 미정 그대로 (11/21 회의)** (작업은 담당 1명 이상이 규칙). 여러 명은 `owners: [id, ...]` |
| `conditions` | 목록 또는 줄바꿈으로 나눈 글 |
| `description` | 선택 |

단계에 더 보낼 수 있는 것 (11/17): `description`, `start_date`, `end_date` (비우면 그 단계 작업들의 가장 이른 시작~가장 늦은 마감).
저장된 초안에서 넣으면 `draft_id`, `draft_version`도 같이.

응답 `{"created": 2, "task_ids": [10, 11], "phase_ids": [3, 4]}`

- **한 번에**: 하나라도 틀리면 아무것도 안 만듦. 422 `errors[].field`에 위치 (예: `phases[0].tasks[1].assignee_ids`), `message`에 작업 제목
- **큰 단계도 저장** (11/17): 이름이 있는 단계는 작업이 없어도 저장 (daily의 나중 단계). 작업은 `phase_id`로 그 단계에 들어감. 이름이 빈 단계의 작업은 단계 없이
- **두 번 못 넣음**: `draft_id`를 주면 그 초안은 '반영됨'. 같은 초안을 또 넣으면 409 `PLAN_ALREADY_APPLIED` (두 사람이 동시에 눌러도 한 번만). 그사이 초안이 바뀌었으면 409 `VERSION_CONFLICT`
- 작업은 한 번에 40개까지. 400 `PLAN_EMPTY` (단계도 작업도 없음) · `PLAN_TOO_MANY`

### 초안 저장 (11/17, '새로고침하면 초안이 사라져요')
팀마다 종류(`INITIAL` 첫 계획 · `REVISION` 대화 후 계획 수정)별로 **열린 초안은 하나**. 실제 작업 반영(계획 넣기)과 따로예요.

| 요청 | 설명 |
|---|---|
| GET `/projects/{id}/plan/drafts/current?kind=INITIAL` | 열린 초안 `{id, kind, status, data, version, created_by, updated_by, updated_at, applied_at, can_replace}`. 없으면 404 `PLAN_DRAFT_NOT_FOUND` |
| POST `/projects/{id}/plan/drafts` | AI 없이 초안 만들기 `{kind, data, force}` → 201. 같은 종류의 열린 초안은 버려짐 (아래 '누가 새로 받을 수 있나') |
| PUT `/projects/{id}/plan/drafts/{draft_id}` | 자동 저장 `{data, base_version}`. 그사이 바뀌었으면 409 `VERSION_CONFLICT`, 넣었거나 버린 초안이면 409 `PLAN_ALREADY_APPLIED` · `PLAN_DRAFT_CLOSED` |
| DELETE `/projects/{id}/plan/drafts/{draft_id}?force=false` | 버리기 204 (만든 사람·조장만) |

- `data`는 **화면이 보낸 모양 그대로** 저장해요 (계획 넣기 때 검사). AI가 막 만든 초안은 위 '초안 받기' 응답 모양(+`final_due`, `style`)
- AI에게 다시 받으면 새 초안이 열리고 앞 초안은 버려져요

#### 누가 새로 받을 수 있나 (11/20 동민 #43·#45 리뷰: 남이 고치던 초안이 사라지던 문제)
[다시 만들기]·새 수정안 받기·직접 만들기·버리기는 모두 **열린 초안을 버리는 일**이라 막아요. 보고 고치기(PUT, 담당 정하기)는 팀원 누구나.
- **만든 사람이나 조장만** 할 수 있어요. 다른 팀원이 하면 403 `PLAN_DRAFT_OWNED` (메시지에 만든 사람 이름) → 화면은 `can_replace: false`면 버튼을 숨기기
- 만든 사람·조장이라도 **다른 팀원이 3분 안에 고쳤으면** 409 `PLAN_DRAFT_IN_USE` ("○○님이 방금 고쳤어요. 그래도 새로 받을까요?") → 확인하면 같은 요청에 `force: true` (DELETE는 `?force=true`)
- AI를 부르기 전에 확인해서 횟수·비용을 안 써요. AI가 답하는 사이에 바뀐 경우도 저장 직전에 한 번 더 확인
- `POST /plan/draft`, `POST /plan/revise` 둘 다 `force` 칸이 있어요 (같은 오류 코드)

## 4-7. 큰 단계 (11/17)
이름·설명·시작일·종료일·순서. **작업이 없는 단계도 저장** (daily는 가까운 작업만 만들고 나중은 큰 단계로). 팀원 누구나.

| 요청 | 설명 |
|---|---|
| GET `/projects/{id}/phases` | 순서대로 `[{id, title, description, start_date, end_date, position, task_count, done_count, current}]`. 팀 홈 **단계 흐름**: `current`는 오늘이 그 기간 안, `done_count`는 완료·제출된 작업 |
| POST `/projects/{id}/phases` | `{title, description?, start_date, end_date, position?}` → 201. 끝나는 날 < 시작일이면 422. 팀마다 30개까지 |
| PATCH `/projects/{id}/phases/{phase_id}` | 바꿀 칸만 |
| PUT `/projects/{id}/phases/order` | `{ids: [...]}` 단계 전부를 원하는 순서대로 → 204 |
| DELETE `/projects/{id}/phases/{phase_id}` | 204. **작업은 남고** 단계에서만 빠짐 (`phase_id: null`) |

- 작업: `POST`·`PATCH tasks`에 `phase_id` (PATCH에서 `null`이면 단계에서 빼기). 목록·상세 응답에 `phase_id`. 다른 프로젝트 단계면 422

### [AI로 작업 쪼개기] `POST /projects/{id}/phases/split` · 저장 안 함
큰 단계 하나를 **서로 기다리지 않는 독립 작업** 2~6개로 (작업 안 체크리스트와는 별개).
```json
{"phase_id": 3, "hint": "설문은 빼 줘"}
```
아직 초안인 단계면 `phase_id` 대신 `{"title", "description", "start_date", "end_date"}`.

응답
```json
{"phase": {"id": 3, "title": "자료 조사", "start_date": "2026-11-17", "end_date": "2026-11-26"},
 "tasks": [{"title": "경쟁 서비스 3곳 조사", "description": "…", "start_date": "2026-11-17", "due_date": "2026-11-20",
            "criteria": ["서비스 3곳", "출처 링크"]}],
 "note": "조사와 정리를 나눠서 동시에 할 수 있게 했어요.", "dropped": 0, "remaining_today": 48}
```
- 날짜는 단계 기간 안(오늘보다 앞이면 오늘부터)으로 서버가 맞춤. 그 단계에 이미 있는 작업과 같은 제목은 빼고 `dropped`로 셈
- 담당은 화면에서 골라 `POST tasks`(`phase_id` 포함)로 넣기. AI에 보내는 것: 단계 이름·설명·기간, 덧붙인 말, 그 단계 작업 제목, 프로젝트 소개, AI 팀원 기억 (이름은 팀원N)
- 하루 횟수는 계획 받기·조건 추천과 같이 셈. 오류는 계획 받기와 같고, 400 `PHASE_REQUIRED` · `PHASE_DATES`, 404 `PHASE_NOT_FOUND`

## 4-8. 대화 후 계획 수정 초안 (11/17, PDF 'AI 계획 수정 초안')
바뀐 상황을 말하면 AI가 지금 계획(큰 단계·작업)에서 **추가·변경·삭제**할 것을 제안 → 초안으로 저장 → 화면에서 사람이 고친 뒤 한 번에 반영.

### 초안 받기 `POST /projects/{id}/plan/revise` · 아무것도 안 바꿈
```json
{}
{"request": "중간 발표가 12/4로 당겨졌어", "message_id": 31}
```
- **11/21 동민: 버튼만 눌러도 돼요** (`request` 선택). 채팅에서 정한 건 이미 AI 팀원 기억에 들어가 있으니, AI가 기억 + 최근 7일 팀 대화(10개)를 지금 계획과 비교해서
  ① 어긋난 곳(예: 리허설 12/9인데 발표 자료 마감 12/10) ② 대화·기억에서 하기로 했는데 계획에 없는 작업을 제안해요. `request`가 있으면 그것도 반영
- 제안마다 `evidence`(근거: "기억: 일정 '12/9 리허설'", "대화 11/21", "요청") → 제안 옆에 작게
- **고칠 게 없으면** `{"up_to_date": true, "draft_id": null, "changes": [], "note": "지금 계획이 AI 팀원 기억과 맞아요. 바꿀 곳이 없어요."}` → 초안을 안 만들어서 남이 보던 수정안도 그대로
`message_id`(선택): 이 채팅 대화를 같이 보고 고치기 (내 대화만, 아니면 404 `MESSAGE_NOT_FOUND`)

응답
```json
{"draft_id": 9, "draft_version": 1, "note": "발표가 당겨져서 슬라이드 마감을 앞당겼어요.", "remaining_today": 47,
 "changes": [
   {"key": "c1", "op": "update", "target": "task", "id": 12,
    "before": {"title": "발표 슬라이드", "due_date": "2026-12-10", "start_date": "…", "description": "", "criteria": [], "phase_id": 3, "status": "DRAFTING"},
    "after": {"due_date": "2026-12-03"}, "reason": "발표가 당겨져서 마감을 앞당겨요.", "evidence": "기억: 일정 '12/4 중간 발표'"},
   {"key": "c2", "op": "add", "target": "task", "id": null, "before": null,
    "after": {"title": "리허설", "description": "…", "start_date": "2026-12-02", "due_date": "2026-12-03", "criteria": ["녹음 링크"], "phase_id": 3},
    "reason": "…"},
   {"key": "c3", "op": "delete", "target": "task", "id": 15, "before": {"title": "설문 돌리기", "…": "…"}, "after": {}, "reason": "…"}]}
```
- 화면: `before` → `after`로 '전 → 후' (바뀌는 칸만 `after`에). 단계(`target: "phase"`)는 `due_date`가 끝나는 날
- 서버가 맞추는 것: 없는 작업·단계 번호, 끝난 작업(완료·제출됨) 바꾸기, 바뀌는 게 없는 변경은 버림. 날짜는 오늘 뒤로. 12개까지
- 초안은 `kind: "REVISION"`으로 저장 (`GET /plan/drafts/current?kind=REVISION`, `PUT /plan/drafts/{id}`로 고친 것 저장)
- AI에 보내는 것: 단계·작업(이름·담당·상태·기간·단계·조건, 60개), AI 팀원 기억, 고른 대화, 요청 (이름은 팀원N). 하루 사용량은 팀 공용 (4-10)
- **먼저 기억 정리 (11/20 동민 #45)**: 수정안을 만들기 전에 안 읽은 기록과 **기억에 안 들어간 채팅**(대화 중 이미 적은 건 빼고, 최근 14일·30개)을 AI 팀원 기억에 먼저 반영하고, 그 기억으로 계획을 고쳐요. 채팅에서는 '정했다'고 말한 것만 넣어요 (질문·제안만 있는 대화는 안 넣음). 응답 `memory_refresh: {records, chats, changed, failed}` → `changed`면 'AI 팀원 기억을 먼저 정리했어요' 안내. 실패해도 지금 기억으로 이어서 만들어요 (`failed: true`). [AI로 작업 쪼개기]도 같음
- **진행 단계 보여 주기 (11/20)**: 화면은 `POST /projects/{id}/plan/prepare`를 먼저 불러서 "1/2 AI 팀원 기억 정리 중", 끝나면 `POST /plan/revise`(또는 `/phases/split`)로 "2/2 계획 만드는 중"
  - 응답 `{records, chats, changed, failed, skipped}`. `skipped`는 팀 사용량을 다 써서 건너뜀. 실패·건너뜀이어도 그냥 2단계로
  - 2단계 안에서도 한 번 더 확인하지만, 새 기록·채팅이 없으면 AI를 안 불러서 바로 지나가요

### 반영 `POST /projects/{id}/plan/revise/apply` · 한 번에
```json
{"draft_id": 9, "draft_version": 2, "changes": [
  {"op": "update", "target": "task", "id": 12, "due_date": "2026-12-03"},
  {"op": "add", "target": "phase", "title": "리허설 주간", "start_date": "2026-12-01", "due_date": "2026-12-03"},
  {"op": "add", "target": "task", "title": "리허설", "due_date": "2026-12-03", "phase_title": "리허설 주간", "owner_ids": [2], "criteria": ["녹음 링크"]},
  {"op": "delete", "target": "task", "id": 15}]}
```
- 칸: `title`, `description`, `start_date`, `due_date`(작업 마감·단계 끝), `criteria`, `phase_id`, `phase_title`(같이 새로 만드는 단계 이름), `owner_ids`(새 작업에서 비우면 담당 미정 (11/21 회의)). update는 보낸 칸만 바꿈
- 순서: 단계 추가 → 단계 바꾸기·지우기 → 작업. **하나라도 틀리면 아무것도 안 바뀜** (422 `errors[].field`에 `changes[i]`)
- 권한은 평소와 같음: 마감은 조장만(403), 작업 삭제는 조장·만든 사람
- 응답 `{created_task_ids, updated_task_ids, deleted_task_ids, created_phase_ids, updated_phase_ids, deleted_phase_ids}`
- `draft_id`를 주면 그 초안은 '반영됨' → 두 번 반영하면 409 `PLAN_ALREADY_APPLIED`

## 4-9. AI 팀원에게 맡기기: 보고서 취합본·PPT 발표 초안 (11/17 동민)
작업을 만들 때 담당자로 **AI 팀원**을 고르면, 고른 작업·파일을 모아 AI가 보고서나 발표 초안을 만들어요. AI 팀원은 혼자 맡아요 (사람과 같이 못 고름).

### 맡기기 = 작업 만들기 `POST /projects/{id}/tasks`
```json
{"title": "중간 발표 자료", "due_date": "2026-12-03", "assignee_ids": [],
 "ai_assignment": {"formats": ["보고서", "PPT"], "instructions": "발표 10분 분량",
                   "sources": [{"kind": "TASK", "id": 12}, {"kind": "FILE", "id": 7}]}}
```
- `formats`: `보고서`(보고서 취합본) · `PPT`(발표 초안) 하나 또는 둘. `sources`: 이 프로젝트의 사람이 맡은 작업(`TASK`)과 첨부 파일(`FILE`, 30개까지). 다른 프로젝트·지운 자료·AI 작업은 422
- `ai_assignment`가 있으면 `assignee_ids`는 빈 배열이어야 함 (사람 작업은 그대로 1명 이상)
- 작업 응답(목록·상세)의 `ai_assignment`: `{formats, instructions, sources: [{kind, id, title, confirmed, owner, deleted}]}`. `confirmed`는 그 작업이 끝났는지 (파일은 항상 true) → 화면 'n / m 확인됨'
- 고치기: `PATCH tasks/{id}`에 `ai_assignment` (AI 팀원 작업만). AI 작업에 사람 담당자를 넣거나 사람 작업을 AI에게 넘기면 422
- 사람 담당자가 없어서 **마감 판정·중간 점검·'담당자 없음' 목록에서 빠져요**

### 만들기 `POST /projects/{id}/tasks/{task_id}/ai-deliverable`
`{"formats": ["PPT"]}` (비우면 맡길 때 고른 형식 전부) → 결과물 상태 (아래 GET과 같은 모양). 팀원 누구나, 형식마다 AI 한 번 (10~30초).
- 다시 누르면 새 버전 (`version` 2, 3 …). 처음 만들면 작업이 `DRAFTING`(작성 중)
- AI에 보내는 것: 고른 작업의 제목·담당·완료 조건·본문, 파일에서 꺼낸 글. 이름은 팀원N, 연락처·학번 가림
  - 11/20: 자료 하나를 4,000자에서 자르던 것을 없앴어요. **전체 60,000자 안이면 다 통째로**, 넘으면 짧은 자료는 통째로 두고 긴 자료끼리 남은 양을 똑같이 나눠요 (앞부분부터, 줄바꿈에서 끊음)
- **담당자 모두가 동의한 작업, 동의한 사람이 올린 파일만** 보내요. 나머지는 `skipped`에 `reason: NO_CONSENT · DELETED`
  - 길어서 앞부분만 보낸 자료도 `skipped`에 `{reason: "TRIMMED", sent_chars, total_chars}` → 화면 '자료가 길어서 앞 n자만 읽었어요'
- **하루 사용량**: 팀 공용 AI 사용량(4-10)을 씀. 보낼 글 길이로 어림해서 넘을 것 같으면 AI를 부르기 전에 429 `AI_OUTPUT_DAILY_LIMIT`
- **뒤에서 만들기 (11/20 동민)**: 확인(동의·자료·사용량)만 하고 **바로 응답**해요. 응답의 `running`에 만드는 중인 형식이 있고, AI는 뒤에서 형식마다 하나씩 불러서 끝날 때마다 저장해요 (보고서가 먼저 끝나면 먼저 보임)
  - 화면: `running`이 빌 때까지 2~3초마다 GET. 그동안 다른 화면을 써도 돼요. `expected_seconds`(최근 평균)로 진행 막대
  - 만드는 중에 또 누르면 409 `AI_OUTPUT_RUNNING`. 4분 넘게 안 끝나면 멈춘 것으로 보고 `failed`에 넣고 다시 만들 수 있어요
  - AI가 실패해도 POST는 200이에요 (이미 응답함). 실패는 GET의 `failed: [{format, version, message}]`로
- 오류: 403 `AI_CONSENT_REQUIRED`(누른 사람 미동의) · 400 `NOT_AI_TASK` · `AI_NO_SOURCES`(보낼 수 있는 자료가 없음) · 409 `AI_OUTPUT_RUNNING` · 429 `AI_OUTPUT_DAILY_LIMIT` · 503 `AI_OFF`

### 보기 `GET /projects/{id}/tasks/{task_id}/ai-deliverable`
```json
{"task_id": 31, "status": "DRAFTING", "attempts": 3,
 "usage": {"used_tokens": 82000, "limit_tokens": 1000000, "percent": 8, "by_feature": {"ASK": 12000, "OUTPUT": 70000}},
 "running": [{"format": "PPT", "version": 3, "started_at": "…", "expected_seconds": 25}], "failed": [],
 "assignment": {"formats": ["보고서", "PPT"], "sources": [{"kind": "TASK", "id": 12, "title": "경쟁 서비스 조사", "confirmed": true, "owner": "서연"}]},
 "latest": [
   {"id": 5, "format": "보고서", "version": 1,
    "content": {"title": "…", "summary": "…", "sections": [{"heading": "…", "body": "문단\n\n문단", "sources": ["S1"]}]},
    "sources": [{"key": "S1", "kind": "TASK", "id": 12, "title": "경쟁 서비스 조사"}], "skipped": [],
    "download_path": "/projects/3/tasks/31/ai-deliverable/5/download", "created_by": {"user_id": 2, "name": "서연", "withdrawn": false}, "created_at": "…"},
   {"id": 6, "format": "PPT", "version": 2,
    "content": {"title": "…", "slides": [{"title": "…", "bullets": ["…"], "note": "발표 대본", "sources": ["S1", "S2"]}]}, "…": "…"}]}
```
- 내용의 `sources`(S1 …)를 `sources[].key`로 찾아 '출처 · 작업 보기' 링크 (`kind: TASK`면 그 작업 페이지)
- `latest`는 형식마다 최신 하나 (보고서 → PPT 순). 실패한 시도는 `attempts`에만 셈

### 내려받기 `GET .../ai-deliverable/{deliverable_id}/download`
`.docx`(보고서: 제목·요약·절·절마다 출처) · `.pptx`(표지 + 슬라이드마다 요점, **발표 노트에 대본과 출처**). 로그인 토큰 필요 (fetch → blob)

### 완료 `POST .../ai-deliverable/accept`
팀원이 확인하고 다듬은 뒤. **조장이나 맡긴 사람만** (403). 결과물이 없으면 400 `AI_NOT_MADE`. 작업이 `COMPLETED` → 진행률에 들어감

## 4-10. 팀 하루 AI 사용량 (11/20 동민)
기능마다 횟수(채팅 30번·조건 추천 50번)를 세던 것을 없애고, **모든 AI 기능을 통틀어 팀 하루(한국 시간) 토큰 하나**로 바꿨어요. 채팅처럼 토큰을 조금 쓰는 기능은 그만큼 많이 쓸 수 있어요.

`GET /projects/{id}/ai-usage` · 팀원 누구나
```json
{"used_tokens": 350000, "limit_tokens": 1000000, "percent": 35, "by_feature": {"ASK": 40000, "PLAN": 10000, "OUTPUT": 300000}}
```
- 세는 것: 채팅(ASK)·첫 계획(PLAN)·작업 쪼개기(SPLIT)·계획 수정(REVISE)·조건 추천(CRITERIA)·기억 반영(MEMORY)·결과물(OUTPUT)의 입력+출력 토큰 (`ai_calls`)
- **마감 판정·미리 확인은 안 세고 안 막아요** (서비스 핵심. 작업마다 하루 10번은 그대로)
- 한도 `AI_TEAM_DAILY_TOKENS`(기본 100만). 다 쓰면 각 기능이 원래 코드로 429 (`ASSISTANT_DAILY_LIMIT` · `CRITERIA_DAILY_LIMIT` · `PLAN_DAILY_LIMIT` · `AI_OUTPUT_DAILY_LIMIT` · [지금 반영] `MEMORY_DAILY_LIMIT`)
- [지금 반영]은 3번까지 나눠 읽는 중에 다 쓰면 거기까지만 하고 `ai_pending: true`. 계획 전 기억 정리는 다 썼으면 건너뛰어요, 메시지는 "오늘 팀이 쓸 수 있는 AI 사용량을 다 썼어요."
- 화면: 횟수 대신 **사용량 막대**("오늘 팀 AI 사용량 35%"). 채팅·조건 추천·계획 응답에도 `ai_usage`가 같은 모양으로 와요
- 예전 `remaining_today`(남은 횟수)는 화면을 바꿀 때까지 남겨 둠: 남은 토큰 ÷ 그 기능 최근 평균으로 어림한 값

## 5. 아직 정하지 않은 것 (기본값으로 구현해 둠)

| 항목 | 지금 구현 | 바꾸려면 |
|---|---|---|
| 본문 수정·완료하기 권한 | 담당자만 | `.env`에 `TASK_BODY_EDITORS=members` |
| 초대 코드 보이기 | 조장에게만 | 프론트와 정하기 |
| 주소에 쓰는 무작위 ID | 없음 (숫자 id 사용) | B와 정하기 |
| AI 제공사·모델 | 미정. 개발용 가짜 AI(`fake`)로 화면 연결 가능 | `.env`의 `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` |
| AI 하루 확인 횟수 | 작업당 10번 (미리 확인 + 판정 합산, 같은 내용 재확인은 안 셈) | `LLM_DAILY_LIMIT_PER_TASK` |
| AI 동의 범위 | 담당자 전원이 동의해야 확인 (설계서 9장 5번 기본값) | 회의 |
| 수정 이력 보기 (최근 활동) | `GET /projects/{id}/activity` (11/09) + `task_id`·`type` 거르기 (11/15, #33) | |
| 댓글 지우기 권한 | 쓴 사람 + 조장 | 회의 |
| 댓글 알림 | 없음 (설계서 9장 7번 미정) | 알림 기능과 함께 |
| 알림 | 없음 (P0-b) | 다음 단계 |
