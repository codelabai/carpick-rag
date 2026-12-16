# carpick-rag — 작업 인계 문서

중고차 검차 데스크 사내 지식 RAG 챗봇(카픽모빌리티). 라이브: https://carpick-rag.streamlit.app · 포트폴리오: `index.html`(GitHub Pages).
기능 범위는 MCP Agentic AI 과정의 RAG 까지(Day002~043). LangGraph·MCP 는 쓰지 않는다.

## 실행 · 검증

- 가상환경: `py -3.11 -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt` (`run.bat` 이 처음 한 번 해 준다)
- 실행: `run.bat` 또는 `.venv/Scripts/python -m streamlit run ui/app.py --server.port 8501` — 인가 서버(:8011)·API(:8010)는 화면이 자동으로 띄운다
  (boot_api, `app/` 코드 해시가 다르면 그 포트의 서버를 **죽이고** 재기동). 8501 이 다른 프로젝트에 쓰이고 있으면 `--server.port` 만 바꾸면 된다.
- 테스트: `PYTHONUTF8=1 .venv/Scripts/python -m pytest -q` (84개, 약 27초. pgserver 없으면 82 pass + 2 skip). 테스트는 `run(write=False)` 라 `eval/report.*` 를 바꾸지 않는다.
- 선택적 DB: `CARPICK_DATABASE_URL`(Postgres+pgvector, 지식 색인)·`NEO4J_URI`+`NEO4J_PASSWORD`(그래프 질의, scope 속성으로 공유 AuraDB 분리 — NEO4J_SCOPE 기본 carpickrag, 동기화·질의 모두 scope 안에서만)·`REDIS_URL`(세션·캐시).
  비우거나 연결 실패면 파일·메모리로 자동 전환(파생물이라 안전). 현재 backend 는 `/health` 와 화면 계기판에 표시. pgvector 경로는 pgserver 실DB 로 검증됨, Neo4j 서버·Docker compose 실기동은 미검증.
- 린트: `.venv/Scripts/python -m pyflakes ui app eval tests`
- 평가: `PYTHONUTF8=1 .venv/Scripts/python -m eval.run_eval` — 시간 수치만 바뀌었으면 커밋하지 말 것
- 계정(비밀번호 demo1234): kim.eval 김모란(평가사, pricing:read) · lee.cs 이오리(상담원) · park.qa 박미금(품질감사, step-up 으로 audit:read)
- 로그인: 아이디·비밀번호 폼(scope 를 비워 요청 → 인가 서버가 역할별 기본 scope). 시연 계정 목록은 `DEMO_LOGIN=1`(기본)일 때만 — 이때 폼은 시연 계정이 주인공이라 접힌 칸에 두고(로그인 실패 시 펼침), `DEMO_LOGIN=0` 이면 폼을 펼쳐 둔다. 연속 5회 실패 시 5분 잠금(`aserver.FAILS`), 계정별 솔트(`CREDENTIALS`), `audit:read` step-up 은 비밀번호 재입력 + 10분 토큰(만료되면 화면이 기본 토큰으로 복귀), 로그인 감사는 `state_dir/auth_audit.jsonl`(기본 data/state, 테스트는 임시 폴더).

## UI 디자인 시스템 ('검차 베이')

- **구조**: `ui/app.py`(부팅·라우터) → `cr_public.landing()`(로그인 전) / `cr_shell.app_shell()`(로그인 후: 계기판·사이드바·상담 데스크·레일) → `cr_pages`(BAY 02~06).
  세션·API·OAuth·SSE 는 `cr_client`, HTML 부품(도로표지·번호판·출입증·평면도·속도계)은 `cr_components`.
- **Tailwind**: `ui/tailwind.css` 는 미리 컴파일해 커밋한다(Streamlit Cloud 에 Node 불필요). ui/*.py 의 클래스를 바꾸면 `npm install` 후 `npm run build:css`.
  preflight 끔 · `important: "#root"` · 테마 색(ink·asphalt·hazard·hwy·cobalt·flare·stop·grape)은 `ui/tailwind.config.js`, 공용 컴포넌트(`cr-card`·`cr-pill`·`cr-th`/`cr-td`…)는 `ui/tailwind.in.css`.
  클래스는 완전한 문자열로 쓸 것(f"bg-{tone}" 금지 — `cr_components.TONE`/`ICO_TONE` 맵 사용). space-*·divide-* 금지(꺾쇠가 생김).
- **theme.css**: Streamlit 위젯 재단장 + 반응형 셸 + 도로표지·번호판·출입증·검차 라인·경고등. `st.html` 로 주입되므로 **꺾쇠 문자를 쓰지 말 것**(DOMPurify 가 style 을 통째로 지움).
  빌드 후 `grep -c ">" ui/tailwind.css ui/theme.css` 가 둘 다 0 이어야 한다. 매 실행 다시 읽으므로 CSS 는 재시작 없이 반영.
- **HTML 은 `cr_components.show()`(= st.markdown)**. 인라인 SVG(평면도·게이지)가 지워지지 않게 st.html 은 스타일 주입에만 쓴다. 동적 텍스트는 `esc()`.
- 위젯이 들어가는 카드는 `st.container(key=...)` → CSS `.st-key-<키>`. 키: `pubnav`·`gate`·`role_`·`directlogin`(랜딩)
  `topbar`·`tb_lamps`·`shell`·`side`·`sidecard`·`nav`·`main`·`rail`·`suggest`(셸) `pick`·`card_*`(페이지).
- **sticky** 는 컨테이너가 아니라 감싼 래퍼에(`[data-testid=stLayoutWrapper]:has(.st-key-topbar)`), 최상위 블록 간격은 `:has(.st-key-topbar)` 로 0.
- **라디오 메뉴 아이콘**은 `nav_icons(key, icons)` 가 Font Awesome 유니코드로 `::before` CSS 를 만든다(`stRadioOption:has(input[value='n'])`) — 새 아이콘은 `FA_CODE` 에 추가.
- `/graph/query`·`/chat` 은 토큰 버킷 대상 — 화면이 다시 그려질 때마다 부르지 말고 결과를 세션에 둔다(`ss.gq`).
- **폰트·아이콘·사진**: 본문 SUIT Variable(눈누) · 제목 Paperlogy 8 ExtraBold(눈누 — Black Han Sans 는 작은 제목에서 속공간이 메워져 교체) · 숫자 Rajdhani · 코드 JetBrains Mono(구글) · Font Awesome 6.7.2 Free · 사진 Unsplash(`cr_components.IMG`).
- **스크린샷 검증**: `pip install playwright` 후 설치된 Chrome(`channel="chrome"`)으로 1440 · 900 · 390 폭 확인. `docs/images/` 10장은 1600×1000.
- **파이썬 UI 모듈을 고친 뒤에는 Streamlit 을 재시작**하고 확인할 것(cr_* 모듈은 다시 불러오지 않는다).
