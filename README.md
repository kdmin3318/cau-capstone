# cau-capstone

팀 프로젝트 진행 공유 협업 도구 · 캡스톤디자인(1) 팀 리트리버

## 폴더 구조

```
cau-capstone/
├── frontend/      # 웹 화면 (팀원 B)
├── backend/       # API, DB, 판정 (팀원 C)
├── docs/          # PRD, ERD, API 명세, 아키텍처 (팀원 A)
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

백엔드 실행·테스트 방법은 [backend/README.md](backend/README.md)를 보세요.

## 작업 흐름

1. 이슈를 만들거나 보드에서 내 이슈를 확인한다
2. dev에서 작업 브랜치를 딴다: `git checkout dev && git pull && git checkout -b feature/task-add`
3. 커밋 규칙에 맞춰 커밋하고 push한다
4. dev로 PR을 올리고 팀원 1명에게 리뷰를 요청한다
5. 리뷰가 끝나면 **Create a merge commit**으로 합친다

자세한 규칙은 [docs/github-rules.md](docs/github-rules.md)를 참고하세요.
