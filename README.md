# 공부 정리 블로그

[![Deploy to GitHub Pages](https://github.com/untiwin21/Blog/actions/workflows/deploy.yml/badge.svg)](https://github.com/untiwin21/Blog/actions/workflows/deploy.yml)

공부한 내용을 정리해 복습하고, 실제로 공부한 기록을 포트폴리오로 보여주기 위한 블로그입니다.
Astro + Content Collections로 만들었고 GitHub Pages(프로젝트 사이트)로 배포합니다.

- 배포 주소: https://untiwin21.github.io/Blog/
- 메뉴: Home | Robotics | AI | ME | CSE | Books

## 로컬 실행

Node.js 22.22 이상이 필요합니다.

```bash
npm install
npm run dev        # 개발 서버: http://localhost:4321/Blog/
npm run build      # dist/ 에 정적 사이트 생성
npm run preview    # 빌드 결과 미리보기: http://localhost:4321/Blog/
```

> `draft: true` 인 글은 `npm run dev` 에서는 보이고, `npm run build` 결과에서는 빠집니다.

## 사용자명/저장소 이름 바꾸기

`astro.config.mjs` 맨 위 두 줄만 고치면 `site`와 `base`가 함께 바뀝니다.

```js
const GITHUB_USERNAME = 'untiwin21';
const REPO_NAME = 'Blog';
```

모든 내부 링크는 `src/lib/url.ts`의 `url()` 함수로 만들기 때문에 base 경로가 자동으로 붙습니다.
사이트 제목(홈 제목), 외부 링크는 `src/config/site.ts`에서 수정합니다.

## 폴더 구조

```
src/
├─ content.config.ts          # 컬렉션 스키마 (zod)
├─ config/
│  ├─ site.ts                 # 사이트 정보, 자기소개, 카테고리 메뉴
│  └─ books.ts                # 교보문고 분류 순서 (Books 페이지 행 순서)
├─ content/
│  ├─ series/<category>/<series-slug>.md
│  ├─ posts/<category>/<series-slug>/<NN-post-slug>.md
│  │                         └─ images/  # 글에 쓰는 이미지
│  └─ books/<book-slug>/index.md + cover.jpg
├─ components/ layouts/ pages/ lib/ styles/
```

URL 규칙

| 대상 | 파일 | URL |
| --- | --- | --- |
| 카테고리 | `config/site.ts` | `/Blog/robotics/` |
| 시리즈 | `series/robotics/modern-robotics.md` | `/Blog/robotics/modern-robotics/` |
| 글 | `posts/robotics/modern-robotics/01-configuration-space.md` | `/Blog/robotics/modern-robotics/01-configuration-space/` |
| 책 | `books/sapiens/index.md` | `/Blog/books/sapiens/` |

## 새 시리즈 추가

`src/content/series/<category>/<series-slug>.md` 를 만듭니다. category는 `robotics | ai | me | cse | writings` 중 하나입니다.

```md
---
title: 자료구조 및 알고리즘
category: cse
description: 한 줄 설명  # 선택. 지금은 화면에 표시하지 않음
order: 1            # 선택. 카테고리 페이지에서 카드 정렬 순서 (없으면 최근 업데이트 순)
---
```

시리즈의 id는 `series/` 아래 경로에서 확장자를 뺀 것입니다. 예: `robotics/modern-robotics`

## 새 글 추가

`src/content/posts/<category>/<series-slug>/<NN-post-slug>.md` (또는 `.mdx`)

```md
---
title: "Configuration Space와 자유도"
date: 2026-09-20
series: robotics/modern-robotics     # 시리즈 id
order: 1                              # 선택. 시리즈 내 순서 (없으면 날짜순)
tags: [kinematics, c-space]           # 선택
youtube: https://www.youtube.com/watch?v=XXXXXXXXXXX   # 선택. 있으면 본문 위에 영상 삽입
draft: false                          # 선택. true면 빌드에서 제외
---

## 핵심 개념
인라인 수식 $\theta$, 블록 수식은

$$
\dot x = Ax + Bu
$$

![설명](./images/diagram.png)
```

- 이미지는 글 파일 옆 `images/` 폴더에 두고 **상대 경로**(`./images/...`)로 참조합니다. Astro가 최적화하고 base 경로도 자동으로 붙입니다.
- `public/`에 둔 파일을 Markdown에서 `/...` 절대 경로로 쓰면 base가 붙지 않으니 사용하지 마세요.

## 새 책 추가

`src/content/books/<book-slug>/` 폴더를 만들고 `index.md`와 표지 `cover.jpg`(또는 png/webp)를 넣습니다.

```md
---
title: "사피엔스"
author: 유발 하라리
category: 역사/문화        # src/config/books.ts 의 분류 중 하나
cover: ./cover.jpg         # 선택. 폴더에 cover.* 파일이 있으면 생략해도 자동 인식
coverUrl: https://...      # 선택. 빌드 전에 cover.jpg로 자동 다운로드 (표지 파일이 없을 때)
readDate: 2026-03-10       # 선택
rating: 4                  # 선택 (0~5)
oneLine: 한줄평             # 선택
---

여기부터 독서 노트 본문 (Markdown)
```

Books 페이지의 행 순서는 `src/config/books.ts`의 배열(교보문고 국내도서 분류) 순서를 따르며, 책이 없는 분류도 빈 행으로 표시됩니다.
카드는 높이가 고정이고 너비는 표지 원본 비율을 따릅니다. 표지가 없으면 1:1.45 placeholder가 나옵니다.
`coverUrl`만 적어 두면 `npm run build`/`npm run dev` 직전에 `scripts/fetch-covers.mjs`가 표지를 내려받습니다(GitHub Actions 배포에서도 동작).

## 배포 (GitHub Pages)

1. (완료) GitHub `untiwin21/Blog` 저장소의 `main` 브랜치에 push 되어 있습니다.
2. (완료) 저장소 **Settings → Pages → Build and deployment → Source** 를 **GitHub Actions** 로 바꿉니다.
3. 이후 `main`에 push 할 때마다 `.github/workflows/deploy.yml`이 빌드 후 자동 배포합니다.
   (Actions 탭에서 진행 상황 확인, 수동 실행은 `workflow_dispatch`)

## 기술 스택

- Astro 7, Content Collections(glob loader + zod 스키마), MDX
- 수식: remark-math + rehype-katex (`@astrojs/markdown-remark`의 unified 프로세서)
- 코드 하이라이팅: Shiki (github-light / github-dark 듀얼 테마)
- 폰트: Pretendard(본문), JetBrains Mono(코드)
- 라이트/다크 모드: 시스템 설정을 따르고, 상단 토글로 바꾼 값은 브라우저에 저장

## 로컬 강의 도구

개인 강의용 레이아웃과 편집 규칙은 [PPT_STYLE.md](PPT_STYLE.md)에 기록되어 있습니다. PDF에는 Playwright의 Chromium과 Poppler의 `pdfinfo`가 필요합니다. 자체 Chromium 설치 경로는 `LECTURE_CHROMIUM`으로 지정할 수 있습니다.

~~~bash
npx playwright-core install chromium
node scripts/lecture/print.mjs scripts/lecture/gridworld-example.json gridworld.pdf
node scripts/lecture/convert.mjs pdf-to-draft gridworld.pdf gridworld-draft.md ai/machine-learning 'Gridworld'
node scripts/lecture/convert.mjs slides-to-draft scripts/lecture/gridworld-example.json gridworld-notes.md ai/machine-learning
node scripts/lecture/convert.mjs blog-to-outline src/content/posts/ai/machine-learning/01-linear-regression.md lecture-outline.json
~~~

`pdf-to-draft`는 PDF 텍스트를 추출합니다. 원본 수식과 도해는 직접 대조합니다. 슬라이드 JSON을 사용하면 LaTeX 원문과 출처를 초안에 보존합니다. 블로그에서 추출한 개요를 바탕으로 영어 제목·본문과 수식을 슬라이드 JSON에 편집한 후 렌더링합니다. 생성기는 검수 전인 글에 `draft: true`를 지정합니다.

영상 처리에는 FFmpeg, FFprobe, Poppler가 필요합니다. `--transcript`로 시간과 문구를 담은 JSON 배열을 공급하거나, 로컬에 받아둔 faster-whisper 모델을 `--model`로 지정합니다. 강의 영상과 PDF가 있는 폴더에서 다음 명령을 실행합니다.

~~~bash
python3 scripts/lecture/media.py analyze source.mp4 slides.pdf analysis --transcript transcript.json
python3 scripts/lecture/media.py render source.mp4 analysis/edit-plan.json export
~~~

분석은 발화 속도, 추임새 후보, PDF 페이지 후보와 무음 후보를 생성합니다. 편집 계획의 자막과 제목·설명을 확인하고, 잘라도 되는 구간만 `approved_cuts`에 `approved: true`로 지정합니다. 초 단위 원본 타임스탬프를 쓴 챕터와 영어 자막을 추가할 수 있습니다. 출력은 MP4, 자막, 첫 프레임 썸네일, 제목·설명 초안입니다. YouTube에서는 수동 업로드 후 일부 공개를 선택합니다.

## 검수한 글의 자동 발행

기존 GitHub Pages 워크플로가 main 변경 시와 매일 한국시간 오전 8시 17분 일정에 따라 빌드합니다. 게시한 원문은 평소와 같이 렌더링됩니다. 예약 글에는 발행 시각과 실제 검수 결과를 추가합니다.

~~~yaml
draft: true
publication:
  approved: true
  publishAt: "2026-12-01T08:00:00+09:00"
  review:
    technical: true
    sourceRights: true
    editorial: true
    privacy: true
  sources: ["https://example.org/replace-with-your-source"]
~~~

기술 사실·수식과 출처·이미지 권리, 글 구성·문법과 개인정보를 확인한 뒤 심사를 통과한 항목만 `true`로 둡니다. 승인 또는 심사 플래그가 하나라도 빠지거나, 출처가 없거나, 발행 시각이 미래인 글은 공개 빌드에서 빠집니다.

## 기술 검증 및 보충 영상

로컬 Ollama 모델과 원본 강의 PDF, `media.py analyze`가 만든 시간 정보 포함 자막을 준비합니다. 먼저 검증 초안을 만들고, 직접 확인한 항목만 `approved: true`로 바꿉니다. 한국어를 지원하는 글꼴을 지정해 보충 MP4를 만듭니다.

~~~bash
python3 scripts/lecture/technical.py verify analysis/transcript.json slides.pdf review.json --model YOUR_LOCAL_MODEL
python3 scripts/lecture/technical.py supplement review.json slides.pdf supplement --font /path/to/korean-font.ttc
~~~

후보마다 강의 원문 시간, PDF 쪽 번호와 원문 인용이 들어갑니다. PDF가 바뀌었거나 근거를 대조할 수 없으면 영상 출력이 중단됩니다. 보충 영상은 720p H.264 설명 슬라이드와 원본 삽입 시점을 담은 `inserts.json`으로 저장합니다.

### 개인 Lecture Studio

공개 글은 GitHub Pages에서 읽고, 비공개 제작은 소유자 PC의 작업실에서 진행합니다. 작업실을 열려면 Windows에서 `scripts/lecture/Start-Lecture-Studio.cmd`를 실행합니다. 다른 운영체제에서는 `python scripts/lecture/studio_server.py`로 시작합니다. 서버는 127.0.0.1에만 바인딩하며 시작 시 열린 브라우저에만 작업 API 세션을 부여합니다. 브라우저를 닫아도 로컬 프로그램이 켜져 있는 동안 대기열을 처리합니다.

한 번 필요한 준비는 Python 3.10 이상, Pillow, faster-whisper 및 로컬에 설치된 인식 모델, Ollama 및 설치된 로컬 언어 모델, FFmpeg/FFprobe, Poppler, 이 저장소의 Node 의존성과 Chromium입니다. PDF 렌더러가 시스템 Chromium을 사용해야 하면 `LECTURE_CHROMIUM`에 실행 파일 경로를 지정합니다. Studio의 실행 환경 항목에서 설치된 Ollama 모델 이름과 faster-whisper 모델 폴더를 지정합니다. 설치와 모델 다운로드는 Studio가 자동으로 수행하지 않습니다.

- 강의 편집은 영상과 참고 PDF에서 시작합니다. 자동 자막·번역, 침묵 제거, 근거가 확인된 용어 표시, 챕터, 분석 보고서, MP4와 학습 자료를 프로젝트에 모읍니다.
- 기술 검증의 현재 범위는 제공 자료와 발언의 대조입니다. 중요한 문구 변경은 검토 제안으로 남깁니다. 기술 검수 범위와 측정하지 못한 항목은 보고서에 표시합니다.
- PDF·Markdown·텍스트를 별도로 등록해 강의 PDF 또는 교재형 초안을 제작할 수 있습니다. 생성된 글은 비공개 초안이며 공개 발행 심사를 마친 글에 기존 예약 발행 규칙을 적용합니다.
- 첫 실행에서 정해지는 작업 폴더는 Windows의 `%LOCALAPPDATA%\TW-Lecture-Studio`, 기타 운영체제의 `~/TW-Lecture-Studio`입니다. 앱 실행에 문제가 있으면 `--data`로 별도 작업 폴더를 지정할 수 있습니다. 중단 후 다시 켜면 처리 중이던 작업을 저장된 단계부터 재개합니다.

Lecture Studio 화면의 실행 환경 상태에서 Python, FFmpeg, Poppler, Chromium 및 로컬 모델의 준비 상태를 확인할 수 있습니다. Windows에서 처음 한 번 Studio를 시작한 후 `Enable-Studio-Startup.cmd`를 실행하면 사용자 로그인 시 숨김 상태로 시작하고, 이미 연결한 브라우저에서는 블로그 푸터의 Studio 링크로 열 수 있습니다. Windows 설정의 시작 앱 관리 또는 사용자 시작 폴더에서 이 동작을 되돌릴 수 있습니다.

강의 분석 결과는 전사 교정, PDF와 발언의 차이, 독립 출처 대조 후보, 전체 구조, 음향 측정을 나눠 표시합니다. 지원하는 수치 장면은 2차계 응답, 그리드 가치 반복, 경사 하강법, 평면 2링크, 선형 좌표 변환입니다. 음성 보충은 원래 음성이 비어 있는 관측 구간의 길이 안에 맞을 때 렌더링합니다. 영문 음성은 FFmpeg의 Flite 필터를, 한국어 음성은 Windows에 설치된 System.Speech 호환 한국어 음성을 사용합니다.
