프론트엔드 구조

React, Vite, TypeScript, Tailwind CSS를 사용한다.

frontend/

├── public/
파일명을 유지한 채 제공할 정적 파일을 보관한다. 파비콘, 다운로드용 파일 등이 해당한다.

예를 들어 public/favicon.svg는 코드에서 /favicon.svg 경로로 사용할 수 있다.             

├── src/
직접 작성하는 React 화면, 기능 코드, 스타일을 보관한다.

│   ├── assets/
컴포넌트에서 가져와 사용하는 이미지, 아이콘, 폰트 등을 보관한다.

public의 파일은 URL로 직접 참조하고, assets의 파일은 보통 코드에서 import하여 사용한다.

│   ├── components/
여러 화면이나 기능에서 재사용하는 공통 UI를 보관한다.

예시:

버튼, 입력창, 모달

헤더, 사이드바

공통 로딩 표시

특정 기능에서만 사용하는 컴포넌트는 해당 features 폴더에 둔다.

│   ├── features/
기능별 컴포넌트와 관련 로직을 함께 관리한다.

예를 들어 업무 관리 기능은 다음처럼 구성할 수 있다. 아래 구조는 향후 추가할 때의 예시다.

features/tasks/
├── components/
│   ├── TaskCard.tsx
│   └── TaskForm.tsx
├── hooks/
│   └── useTasks.ts
├── api.ts
└── types.ts

로그인, 프로젝트 관리, 업무 관리 등 기능 단위로 폴더를 나누면 관련 코드를 한곳에서 찾을 수 있다.

│   ├── hooks/
여러 기능에서 공통으로 사용하는 React 커스텀 훅을 보관한다.

예를 들어 화면 크기를 확인하는 useMediaQuery 등을 둘 수 있다. 특정 기능에서만 사용하는 훅은 해당 features 폴더에 둔다.

│   ├── pages/
│   │   └── TeamPlan.tsx
페이지 단위의 화면을 보관한다. 공통 컴포넌트와 기능별 컴포넌트를 조합하여 화면을 구성한다.

현재 TeamPlan.tsx가 있으며, 팀 계획 화면을 담당한다.

│   ├── routes/
페이지 주소와 해당 주소에서 보여줄 화면을 연결하는 설정을 보관한다.

예를 들어 /login에는 로그인 화면을, /projects에는 프로젝트 목록 화면을 연결한다. 라우팅 기능을 도입할 때 사용한다.

│   ├── services/
서버 통신에 사용하는 공통 설정을 보관한다.

예시:

API 기본 주소

공통 요청 함수

인증 정보 전달

공통 오류 처리

업무 조회처럼 특정 기능에 속하는 API 함수는 해당 features 폴더에서 관리한다.

│   ├── types/
여러 기능에서 공유하는 TypeScript 타입을 보관한다.

예를 들어 공통 API 응답 형식을 정의할 수 있다. 특정 기능에만 필요한 타입은 해당 기능 폴더에 둔다.

│   ├── utils/
여러 곳에서 사용하는 일반 함수를 보관한다.

예시:

날짜 표시 형식 변환

파일 크기 표시

문자열 가공

React 상태나 생명주기를 사용하는 로직은 hooks에서 관리한다.

│   ├── App.tsx
앱의 최상위 컴포넌트다. 전체 화면 구성과 주요 화면 연결을 담당한다.

현재는 화면 전환과 여러 UI 코드가 함께 들어 있다. 개발이 진행되면서 페이지와 공통 컴포넌트를 각 폴더로 분리할 수 있다.

│   ├── main.tsx
React 앱의 실행 진입점이다.

App.tsx와 전역 스타일을 가져오고, index.html의 root 요소에 앱을 표시한다.

│   ├── index.css
Tailwind CSS와 앱 전체에 적용되는 스타일을 관리한다.

기본 글꼴, 배경색, 공통 스타일 등을 설정한다.

│   └── vite-env.d.ts
Vite에서 사용하는 환경변수와 정적 파일 가져오기 등에 필요한 타입 정보를 연결한다.

├── index.html
브라우저가 처음 불러오는 HTML 파일이다.

페이지 제목, 메타 정보, React가 표시될 root 요소를 정의하고 src/main.tsx를 불러온다.

├── package.json
프로젝트에 필요한 패키지와 실행 명령을 정의한다. 패키지 관리는 pnpm으로 하며, packageManager 항목에 버전(pnpm@10.34.9)을 고정한다.
pnpm이 없으면 npm install -g pnpm으로 한 번 설치한다.

pnpm install

필요한 패키지를 설치한다.

pnpm dev

개발 서버를 실행한다.

pnpm build

배포용 파일을 생성한다.

pnpm preview

생성된 배포용 결과를 로컬에서 확인한다.

├── pnpm-lock.yaml
설치할 패키지의 구체적인 버전과 의존 관계를 기록한다.

팀원 간 설치 결과를 일관되게 유지하기 위해 Git에 포함한다. 직접 수정하지 않고 pnpm이 관리하도록 한다. npm install로 생기는 package-lock.json은 쓰지 않는다.

├── tsconfig.json
TypeScript 검사 및 코드 해석 방식을 설정한다.

JSX 처리, 타입 검사 옵션, 경로 별칭 등을 정의한다.

└── vite.config.ts
Vite 개발 서버와 빌드 설정을 관리한다.

React와 Tailwind CSS 플러그인, @ 경로 별칭 등을 설정한다. @는 src 폴더를 가리킨다.

자동 생성되는 폴더

폴더                        설명

node_modules/               pnpm install로 설치된 패키지다. 직접 수정하거나 Git에 올리지 않는다.

dist/                       pnpm build로 생성되는 배포용 결과다. 직접 수정하지 않으며 일반적으로 Git에서 제외한다.

파일 배치 기준

페이지 전체를 담당하는 코드는 pages에 둔다.

여러 기능에서 사용하는 UI는 components에 둔다.

특정 기능의 UI, API 함수, 훅, 타입은 features 안에 모은다.

여러 기능이 공유하는 훅, 타입, 함수는 각각 hooks, types, utils에 둔다.

프로젝트 설정 파일은 src 안이 아닌 frontend 바로 아래에 둔다.