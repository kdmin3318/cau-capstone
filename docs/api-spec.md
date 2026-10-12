# API 명세서 (P0-a 초안)

> 작성: 문준호 (팀원 C, 백엔드·DB) · 2026-10-12 · 기준 브랜치 `feature/projects-tasks`
> 서버를 켜면 `http://localhost:8000/docs` 에서 같은 내용을 직접 눌러 보며 확인할 수 있어요 (Swagger).

## 0. 공통

| 항목 | 내용 |
|---|---|
| 주소 | 모든 API는 `/api`로 시작 (예: `http://localhost:8000/api/projects`) |
| 형식 | 요청·응답 모두 JSON, 글자는 UTF-8 |
| 로그인 | 로그인·가입 응답의 `access_token`을 `Authorization: Bearer <토큰>` 헤더에 넣기. 토큰은 24시간 유효 |
| 날짜 | 날짜는 `YYYY-MM-DD`(한국 날짜), 시각은 ISO 8601 UTC (예: `2026-10-20T14:59:59Z` = 한국 10/20 23:59:59) |
| 마감 | 화면에서 고른 마감 날짜 → 서버가 그날 **23:59:59 (한국 시간)** 으로 저장 |

### 에러 응답

모든 에러는 같은 모양입니다. 화면에는 `message`를 그대로 보여 주면 돼요 (한국어).

```json
{ "code": "VALIDATION_ERROR", "message": "입력값을 확인해 주세요.",
  "errors": [ { "field": "due_date", "message": "마감일은 시작일보다 빠를 수 없어요." } ] }
```

- `errors`는 입력 칸별 에러가 있을 때만 들어 있어요 (422). `field` 이름으로 해당 입력 칸 아래에 빨간 글씨를 띄우면 됩니다.

| HTTP | code | 언제 |
|---|---|---|
| 401 | `UNAUTHORIZED` | 토큰 없음·만료·비밀번호 변경으로 무효 → 로그인 화면으로 |
| 403 | `NOT_PROJECT_MEMBER` | 내가 멤버가 아닌 프로젝트 |
| 403 | `FORBIDDEN` | 멤버지만 권한 없음 (예: 조장 아닌데 마감 수정) |
| 404 | `NOT_FOUND`, `PROJECT_NOT_FOUND`, `TASK_NOT_FOUND`, `LINK_NOT_FOUND`, `INVITE_CODE_INVALID` | 없음 |
| 409 | `EMAIL_TAKEN`, `VERSION_CONFLICT`, `ALREADY_SUBMITTED` | 충돌 |
| 400 | `NO_CONTENT`, `RESET_TOKEN_INVALID` | 요청은 맞지만 처리 불가 |
| 422 | `VALIDATION_ERROR` | 입력값 문제 (`errors` 참고) |
| 500 | `INTERNAL_ERROR` | 서버 문제. "잠시 후 다시 시도해 주세요." |

### 상태 코드 ↔ 화면 글자

| 서버 값 | 화면 | P0-a에서 쓰는지 |
|---|---|---|
| `NOT_STARTED` | 시작 전 | ✅ |
| `DRAFTING` | 작성 중 | ✅ |
| `SUBMITTED` | 제출됨 | ✅ |
| `MISSED` | 미제출 | ✅ |
| `COMPLETED` | 완료 | P0-b (AI 확인) |
| `NEEDS_REVISION` | 보완 필요 | P0-b |
| `SUBMITTED_PARTIAL` | 제출됨(일부 미충족) | P0-b |

| 표시(`flags`) | 화면 |
|---|---|
| `LATE` | 지각 |

역할: `LEADER` = 조장, `MEMBER` = 팀원.

---

## 1. 회원 (로그인 PR #2)

### POST `/api/auth/signup` — 회원가입
요청 `{ "email": "a@b.com", "password": "8자 이상", "name": "문준호" }`
응답 201 — 가입하면 바로 로그인 상태
```json
{ "access_token": "eyJ...", "token_type": "bearer", "expires_in": 86400,
  "user": { "id": 1, "email": "a@b.com", "name": "문준호", "role": "STUDENT", "created_at": "..." } }
```
에러: 409 `EMAIL_TAKEN`, 422. 탈퇴한 계정의 이메일로는 다시 가입할 수 있어요 (10/12 회의).

### POST `/api/auth/login` — 로그인
요청 `{ "email", "password" }` → 응답 200 (가입 응답과 같음). 에러: 401 `INVALID_CREDENTIALS`

### POST `/api/auth/logout` — 로그아웃
응답 204. 프론트는 들고 있던 토큰을 지우면 됩니다.

### GET `/api/users/me` — 내 정보
응답 200 `{ "id", "email", "name", "role", "created_at" }`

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

---

## 3. 작업

모든 작업 API는 `/api/projects/{project_id}/tasks` 아래에 있고, 프로젝트 멤버가 아니면 403 `NOT_PROJECT_MEMBER`.

### 작업 요약 (목록에 나오는 모양) `TaskSummary`
```json
{ "id": 3, "title": "경쟁 브랜드 자료조사", "status": "DRAFTING", "flags": [],
  "start_date": "2026-10-14", "due_date": "2026-10-20", "due_at": "2026-10-20T14:59:59Z",
  "assignees": [ { "user_id": 3, "name": "현우" }, { "user_id": 2, "name": "서연" } ],
  "created_by": { "user_id": 1, "name": "민준" },
  "deliverable_type": "TEXT", "last_submitted_at": null }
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
  "judged_at": null, "created_at": "...", "updated_at": "..." }
```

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
| deliverable_type | | `TEXT`(기본)·`FILE`·`LINK`·`PHOTO` |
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

### POST `/api/projects/{id}/tasks/{task_id}/submit` — 완료하기
요청 본문 없음. 그 순간의 본문·링크를 제출본으로 복사하고 `제출됨`.
- 내용(공백 뺀 글자 1자 이상 또는 링크 1개 이상)이 없으면 400 `NO_CONTENT`
- 이미 제출됨이면 409 `ALREADY_SUBMITTED`
- 마감이 지났으면 `flags`에 `LATE`(지각)
응답 200 `TaskDetail`

---

## 4. 마감 자동 판정 (API 아님, 서버가 1분마다)

마감(23:59:59)이 지나고 아직 판정 안 한, 담당자가 있는 작업:

| 마감 시점 상태 | 결과 |
|---|---|
| 이미 제출됨 | 그대로 |
| 내용 있음 + 완료하기 안 누름 | 자동 제출 → `제출됨` |
| 내용 없음 | `미제출` |

- 한 번 판정하면 `judged_at`이 채워지고 다시 판정하지 않음
- `미제출` 뒤에 완료하기 → `제출됨` + `지각`
- 판정 직전에 누가 저장 API를 부르면, 서버가 먼저 판정하고 저장함 (마감 시점 기준 유지)
- 상태가 바뀔 때마다 상태 기록(task_status_logs)이 남음

---

## 5. 아직 정하지 않은 것 (기본값으로 구현해 둠)

| 항목 | 지금 구현 | 바꾸려면 |
|---|---|---|
| 본문 수정·완료하기 권한 | 담당자만 | `.env`에 `TASK_BODY_EDITORS=members` |
| 초대 코드 보이기 | 조장에게만 | 프론트와 정하기 |
| 주소에 쓰는 무작위 ID | 없음 (숫자 id 사용) | B와 정하기 |
| 댓글·수정 이력 보기 | 없음 (P0-a "되면") | 다음 단계 |
| 알림 | 없음 (P0-b) | 다음 단계 |
