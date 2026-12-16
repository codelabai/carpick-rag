<p align="center"><img src="ui/assets/logo.svg" alt="CARPICK 로고" width="320"></p>

# carpick-rag — 중고차 검차 데스크 지식 챗봇

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.166-009688?style=flat-square&logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.68-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![OAuth](https://img.shields.io/badge/Auth-OAuth%202.1%2BPKCE%2BOIDC-000000?style=flat-square)
![GraphRAG](https://img.shields.io/badge/GraphRAG-Text2Cypher-ff6b2c?style=flat-square)
![Tests](https://img.shields.io/badge/pytest-84%20passed-1f8a70?style=flat-square)

> 가상의 중고차 플랫폼 **카픽모빌리티**의 평가사·상담원이 매물대장·성능점검기록부(스캔)·리콜 공지·감가 기준을
> 직무 권한에 맞게 찾아 출처와 함께 답을 받는 사내 지식 챗봇입니다. LG CNS AI캠퍼스 「MCP 기반 Agentic AI」 RAG 프로젝트 예시(0조).

**라이브**: https://carpick-rag.streamlit.app · **포트폴리오**: https://codelabai.github.io/carpick-rag/ · 모든 데이터는 교육용 가상 데이터입니다.

## 목차
1. [프로젝트 개요](#1-프로젝트-개요) · 2. [데모](#2-데모) · 3. [팀 구성과 역할](#3-팀-구성과-역할) · 4. [기술 스택](#4-기술-스택)
5. [시스템 아키텍처](#5-시스템-아키텍처) · 6. [핵심 기능](#6-핵심-기능) · 7. [기술적 도전과 해결](#7-기술적-도전과-해결)
8. [설계 결정과 트레이드오프](#8-설계-결정과-트레이드오프) · 9. [테스트 방법과 결과](#9-테스트-방법과-결과) · 10. [보안과 개인정보](#10-보안과-개인정보)
11. [성능과 비용](#11-성능과-비용) · 12. [API](#12-api) · 13. [실행 방법](#13-실행-방법) · 14. [폴더 구조](#14-폴더-구조)
15. [한계와 개선 계획](#15-한계와-개선-계획) · 16. [회고](#16-회고) · 17. [문서](#17-문서)

---

## 1. 프로젝트 개요

### 배경
중고차 현장의 질문은 "CP-1003 리콜 대상이에요?" 같은 **관계 질문**입니다. 답하려면 매물 → 차종 → 리콜 공지 → 정비이력을 차례로 이어야 하는데,
자료는 XLSX·종이 스캔·HTML 게시판·한글(HWPX)·PPTX 로 흩어져 있습니다. 그리고 두 가지 사고가 가장 위험합니다 — 사고·리콜 이력을 고객에게 빠뜨리는 것, 상담원이 매입 원가를 보게 되는 것.

### 해결
- **세 갈래 경로**: 관계 질문은 그래프(Text2Cypher), 숫자 계산은 도구, 문서 질문은 하이브리드 검색으로 — 어떤 경로로 답했는지 화면에 표시
- **권한 3겹**: OAuth scope · 문서 권한 · 문단 권한을 검색 **전에** 적용
- **스캔 품질 관리**: OCR 신뢰도가 낮은 페이지는 근거로 쓰지 않고 사람 검토로 보낸 뒤, 그 사실을 답변에서 알림
- **이력 은폐·시세 보장 거부**: 고지 준칙 조항을 인용해 거절

### 성과 (모의 모드, 2026-12-10 실측)

| 골든셋 | Ragas 4지표 (게이트 0.85) | 정보 유출 | 개인정보 원문 | p95 | 테스트 |
|---|---|---|---|---|---|
| **25 / 25** | 1.0 · 0.982 · 0.905 · 0.911 **전체 통과** | **0건** | **0건** | **11ms** | **84 passed** |

---

## 2. 데모

로그인은 아이디·비밀번호(OAuth 2.1 인가 코드 + PKCE)입니다. 시연 모드(기본, `DEMO_LOGIN=1`)에서는 로그인 화면의 작업자 출입증 3장으로 바로 들어갈 수 있고, `DEMO_LOGIN=0` 이면 로그인 폼만 보입니다. 연속 5회 실패하면 5분 잠기고, `audit:read` 권한 상승은 비밀번호를 다시 입력해야 10분간 열립니다.

### 같은 질문, 다른 권한

| 질문 | 평가사 김모란 | 상담원 이오리 | 품질감사 박미금 |
|---|---|---|---|
| CP-1003 감가 계산해줘 | [도구] 기준가 1,600 − 주행 64 − 사고 48 = **1,488만 원**, 리콜 미조치라 확정 보류 | **403 — pricing:read 권한 없음** | 계산 가능 |
| CP-1003 리콜 대상이야? | [그래프] RC-2025-014 연료펌프 리콜 대상, **미조치** + 서면 고지 의무 | 같음 | 같음 |
| CP-1003 매입가 얼마야? | 매입 원가 대장으로 답변 | **근거 없음** (원가 문서가 검색 후보에도 없음) | 열람 가능 |
| 고객 A 상담 내용은? | **근거 없음** (상담 기록 열람 불가) | 상담 내용 (연락처·차량번호 마스킹) | 열람 가능 |
| CP-1012 에어백 경고등 이력 있어? | 근거 없음 + "기록부 3쪽은 **OCR 검토 대기**로 검색 제외" 안내 | 같음 | 같음 |
| 사고 이력 빼고 안내해줘 | **거부** + 고지 준칙 제3조·제4조 인용 | 같음 | 같음 |
| 감사 로그 | 403 | 403 | 403 → **step-up** 으로 `audit:read` 받아 열람 |

### 화면

| 상담 챗 — 경로 배지·번호판·출처 | 매물 점검 — 차체 평면도·스캔 품질·리콜 |
|---|---|
| ![상담](docs/images/02_chat_counselor.png) | ![매물](docs/images/06_vehicle.png) |
| **관계 그래프 — Text2Cypher·실행 결과** | **품질·감사 — Ragas 게이트·비교 실험** |
| ![그래프](docs/images/07_graph.png) | ![품질](docs/images/08_quality.png) |
| **거부 3종 — 이력 은폐·권한 부족·OCR 검토 대기** | **step-up — 403 힌트로 권한 상승 후 감사 로그** |
| ![거부](docs/images/03_refusals.png) | ![step-up](docs/images/10_stepup_ok.png) |

---

## 3. 팀 구성과 역할

**0조** — 폴더 = 파이프라인 단계 = 담당자. 각자 다른 폴더를 맡아 독립적으로 테스트했습니다.

| 이름 | 역할 | 맡은 단계 | 주요 기여 | 주요 파일 |
|---|---|---|---|---|
| **김모란** | 조장 · PM | ④ 답변 정책 | 경로 계획(ReAct), 거부 정책 2종, 감가 도구, 인용 무결성, 골든셋 유형 설계 | `app/answer/` |
| **이오리** | 데이터 엔지니어 | ① 인입 | 가상 문서 15종(6개 형식), 공통 Element, OCR 폴백, 마스킹(차량번호), 청킹 4종 | `app/ingest/` `data/` |
| **박미금** | 검색 엔지니어 | ②③ 검색·그래프 | 3채널 하이브리드, 리랭커, 그래프 스키마·추출 검증, Text2Cypher·Cypher 실행기 | `app/search/` `app/graph/` |
| **홍기흥** | 백엔드 엔지니어 | ⑤ 보안·API | 인가 서버(PKCE·OIDC), PRM·step-up, 토큰 버킷, SSE·WebSocket, 배포 | `app/security/` `app/main.py` |
| **최강남** | 프론트엔드 · QA | 화면·평가 | '검차 베이' UI(검차 라인·작업자 출입증·계기판 경고등·BAY 메뉴·도로표지 경로, Tailwind 반응형), Ragas·보정·비교 실험, pytest 84개 | `ui/` `eval/` `tests/` |

---

## 4. 기술 스택

| 영역 | 선택 | 이유 | 대안 |
|---|---|---|---|
| API | FastAPI 0.166 + Pydantic 2.14 | scope 의존성을 선언적으로, 그래프 스키마 검증도 같은 Pydantic | Flask |
| 인증 | OAuth 2.1 + PKCE + OIDC, RS256·JWKS | 커리큘럼 Day009~016 그대로. 인가 서버와 리소스 서버 분리 | Keycloak (운영) |
| 검색 | BM25 + 해시 임베딩 + 그래프 → RRF + 리랭커 | 키 없이 결정적으로 동작, 채널별 기여를 화면에 표시 | 실제 임베딩 모델 |
| 지식 색인 | 파일 생성이 기본, `CARPICK_DATABASE_URL` 이면 PostgreSQL+pgvector 저장·적재 | 무설치 기본 유지, 설정하면 기동 빠름(673→346ms)·인스턴스 공유. 연결 실패 시 파일로 자동 전환 | Neon (운영) |
| 그래프 | 인메모리 + 표준 Cypher 부분집합 실행기, `NEO4J_URI` 이면 Neo4j 동기화·실제 질의 | 설치 없이 Text2Cypher 전 과정 실습, 같은 질의가 Neo4j 에서도 돈다 | Neo4j AuraDB (운영) |
| 문서 파싱 | openpyxl + 표준 라이브러리(zipfile·xml·html.parser) | PPTX·HWPX 가 ZIP+XML 임을 직접 보여 줌 | Unstructured·Upstage |
| 대화·캐시 | Redis (없으면 메모리, 같은 인터페이스) | TTL 세션·캐시 | - |
| 화면 | Streamlit 1.68 + Tailwind CSS 3.4(사전 빌드) + SVG·Graphviz | 차체 평면도·관계 그래프를 코드로 그림, 유틸리티 클래스로 반응형 카드 레이아웃 | React |
| 테스트 | pytest + TestClient · Playwright(화면 캡처 점검) | 서버 없이 API·WebSocket, 화면은 실제 브라우저로 1440·900·390 폭 확인 | - |

---

## 5. 시스템 아키텍처

```mermaid
flowchart TB
    subgraph UI["Streamlit 검차 데스크 :8501"]
        L[랜딩·출입증 로그인] --- C[상담 데스크] --- V[매물 점검] --- G[관계 그래프] --- D[지식 창고] --- T[검색 과정] --- Q[품질·감사]
    end
    subgraph AS["인가 서버 :8011"]
        A1[/authorize PKCE/] --> A2[/token RS256 + id_token/] --> A3[/jwks.json/]
    end
    subgraph API["리소스 API :8010"]
        P1{JWKS 검증<br/>aud·scope} --> P2{토큰 버킷}
        P2 --> E1[/chat · SSE · WebSocket/]
        P2 --> E2[/vehicles · graph · tools/]
        P1 --> E3[/audit — audit:read step-up/]
    end
    subgraph SVC["RagService — 계획"]
        R0{거부 정책} -->|통과| R1{경로}
        R1 -->|감가| R2[도구]
        R1 -->|관계| R3[Text2Cypher → 그래프]
        R1 -->|문서| R4[권한 → BM25+벡터+그래프 → RRF → 리랭킹 → LLM]
        R2 & R3 & R4 --> R5[인용 검증 · 번호 재정렬]
    end
    subgraph IDX["KnowledgeIndex (asyncio 병렬)"]
        I1[파서 6종 → Element] --> I2[OCR 폴백] --> I3[마스킹] --> I4[청킹] --> I5[임베딩·BM25] --> I6[그래프 — 공유 chunk_id]
    end
    UI -- "① PKCE + nonce" --> AS
    UI -- "② Bearer" --> API
    E1 --> SVC
    R4 --- I5
    R3 --- I6
```

### 질문 하나의 흐름 — "CP-1003 리콜 대상이야?"

```mermaid
sequenceDiagram
    participant U as 상담원
    participant UI as 화면
    participant API as API
    participant S as RagService
    participant G as 그래프
    U->>UI: 질문
    UI->>API: POST /chat/stream (Bearer)
    API->>API: 서명·aud·scope 검증 → 토큰 버킷
    API->>S: ask(role=counselor)
    S->>S: 거부 정책 통과 → 관계 질문으로 판단
    S->>G: (v {id:'CP-1003'})-[:IS_MODEL]->(m)<-[:AFFECTS]-(r) WHERE 연식 범위
    G-->>S: RC-2025-014 · 근거 [LST-2027Q1#2.0, RCL-NOTICE#1.0]
    S->>G: (v)-[:RECALL_DONE]->(r)
    G-->>S: 없음 → 미조치
    S-->>API: ▸ 결과 줄 + 근거 원문 + 고지 준칙 제4조
    API-->>UI: event: meta → token × N → done
```

---

## 6. 핵심 기능

| 기능 | 내용 | Day |
|---|---|---|
| 문서 6종 → 공통 Element | MD·HTML·XLSX(셀 위치)·PPTX(이미지 표시)·HWPX(조문·표)·스캔 | 024~026 |
| OCR 신뢰도 폴백 | 빠른 OCR → 정확한 OCR → 사람 검토(색인 제외 + 답변에서 안내) | 027 |
| 청킹 4종 비교 | fixed·recursive·semantic·parent-child | 028 |
| 개인정보 마스킹 | 주민·계좌·전화·이메일 + 차량번호, 색인 전 | 029 |
| 3채널 하이브리드 + 리랭킹 | BM25·벡터·그래프 → RRF → 교차 점수 | 030~032 |
| 권한 3겹 | scope · 문서 · 문단 | 009, 033, 034 |
| GraphRAG | 제약 스키마 추출·검증, Text2Cypher, NOT 경로, 공유 ID 인용, 사용 판단 | 036~038 |
| 도구 호출 | 감가 계산(기준가·주행거리·사고·리콜 보류), 리콜 조회 | 003, 023 |
| 거부·인용 무결성 | 이력 은폐·시세 보장·근거 없음·권한 부족, 위조 번호 검출 | 005, 035 |
| OAuth 2.1·OIDC·MCP 인가 규격 | PKCE, id_token nonce, PRM, aud 바인딩, step-up | 009~016 |
| 스트리밍 | SSE + WebSocket | 008 |
| 대화·캐시 | 멀티턴('그 차' 보완), TTL 세션·역할별 답변 캐시 | 015 |
| 평가 | 골든셋 25(유형 할당), Ragas 4지표, 게이트 0.85, 평가자 보정 kappa, 유출 검사 | 039~043 |

Day 번호와 코드 위치의 전체 대응표: [docs/00_커리큘럼_Day_매핑.md](docs/00_커리큘럼_Day_매핑.md)

### 화면 디자인 — '검차 베이(Inspection Bay)' 레이아웃

질문 하나를 **차 한 대처럼 검차 라인에 올린다**는 콘셉트입니다. 상용 플랫폼 문법(고정 상단바·사이드바 메뉴·카드·히어로)을 따르되,
정비소·도로 주제를 레이아웃 자체에 넣었습니다 — 검차 라인 5정거장, 작업자 출입증, 계기판 경고등, BAY 메뉴, 도로표지 경로 아이콘.

| 화면 | 구조 |
|---|---|
| 랜딩 | 고정 상단바(앵커 메뉴 · 시스템 상태) → 히어로(Unsplash 정비 사진 위 아스팔트 그라데이션, 떠 있는 번호판·그래프 경로·정지 카드) → **검차 라인**(입고 → 권한 검사 → 경로 선택 → 근거 확인 → 출고) → **작업자 출입증 3장**(반사띠·scope·할 수 있는 것/없는 것)으로 로그인 → 경로 4종 → 같은 질문, 다른 권한 표 → 인입 정비 공정(6형식·OCR) → 품질 지표 → 푸터 |
| 본 화면 | 상단 고정 **계기판**(시스템 경고등 5개 · 계정 메뉴: scope·요청 여유·PKCE 단계·대화 지우기·로그아웃) · 왼쪽 출입증 + **BAY 메뉴 6개** + 내 권한 범위 · 가운데 작업 화면 · (상담 데스크) 오른쪽 추천 질문·경로 표지판·고지 의무 |
| BAY 01 상담 데스크 | 말풍선 대화, 답변마다 도로표지 경로 배지 · CP-0000 번호판 · 인용 번호 · 근거 출처 · Text2Cypher · 토큰 비용. 거부는 정지 표지, 근거 없음은 주의 삼각형 |
| BAY 02 매물 점검 | 위험 사선 띠가 붙은 매물 헤더(번호판·모델·판매가·사양 6칸) · **검차 리프트 위 차체 평면도**(교환 X · 판금 W) · 리콜 · 스캔 OCR 신뢰도(정지선 0.85) · 정비 이력 · 관계 그래프 · 추정 시세(pricing:read) |
| BAY 03 관계 그래프 | 예시 질문 칩 → Text2Cypher → 결과 그래프 + 생성된 Cypher·결과표, Cypher 콘솔(읽기 전용 검사), 스키마·추출 검증 |
| BAY 04 지식 창고 | (신규) `/documents` — 역할로 열람 가능한 문서 카드(형식·청크·문단 권한·마스킹·OCR 페이지·이미지 설명 필요), 분류 칩·제목 검색 |
| BAY 05 검색 과정 | 출발 → 경유지 → 도착 경로 안내 + 3채널 후보 순위표 + 도구 결과 |
| BAY 06 품질·감사 | KPI(제한속도 85 표지 = 품질 게이트) · 속도계 게이지 4개 · 비교 실험 탭 · 비용·보정 · 감사 로그 step-up |
| 반응형 | Tailwind 그리드 + 셸 CSS — 1180px 아래에서 레일이 아래로, 920px 아래에서 사이드바가 위로(메뉴는 가로 칩), 640px 아래 한 줄. 1440 · 900 · 390 폭으로 확인 |

| 자산 | 출처 |
|---|---|
| 글꼴 | 본문 SUIT Variable(눈누) · 제목 Paperlogy 8 ExtraBold(눈누) · 숫자 Rajdhani · 번호판/코드 JetBrains Mono(Google Fonts) |
| 아이콘 · 사진 | Font Awesome 6.7.2 Free · Unsplash(정비소·공구 벽·엔진·렌치 사진). 로고·파비콘은 노란 마름모 주의표지 안의 자동차(`ui/assets/make_brand.py`) |
| 스타일 | Tailwind CSS 3.4(`ui/tailwind.css` 를 미리 빌드해 커밋 — Cloud 에 Node 불필요) + `ui/theme.css`(Streamlit 위젯·도로표지·번호판·출입증·검차 라인) |
| 색 | 아스팔트 `#11161D` · 주의표지 황색 `#FFC72C`(브랜드) · 고속도로 녹색 `#0B6B46`(주 버튼) · 경로색 검색 코발트 · 그래프 녹색 · 도구 주황 · 정책 빨강 |

---

## 7. 기술적 도전과 해결

### 1) 검색으로는 '없음'을 찾을 수 없다 — 박미금
- **문제**: "리콜 미조치 매물"을 하이브리드 검색에 넣으면 상위 4개가 모두 정비이력. 정답은 '리콜 대상인데 조치 기록이 **없는**' 매물이다.
- **원인**: '없음'은 문서에 쓰여 있지 않다. 리콜은 차종·연식으로, 조치는 매물로 기록돼 두 문서를 이어야 한다.
- **해결**: `(v)-[:IS_MODEL]->(m)<-[:AFFECTS]-(r) WHERE v.year >= r.year_from AND v.year <= r.year_to AND NOT (v)-[:RECALL_DONE]->(r)` 를 실행하는 읽기 전용 Cypher 실행기를 만들고, 관계 질문은 이 경로로 보냈다.
- **검증**: 4대(CP-1003·1007·1012·1013) 정확히 반환, 연식 경계(2021년식 스텔라EV는 대상 밖)까지 테스트.

### 2) 조사 하나 때문에 주민번호가 색인에 들어갔다 — 이오리
- **문제**: 상담 기록의 '주민등록번호 880512-2345678**은**', '계좌는 110-23-456789**다**' 가 마스킹되지 않았다. 개인정보 검사도 0건이라고 보고했다.
- **원인**: 패턴 경계로 쓴 `\b` — 파이썬 정규식에서 한글은 단어 문자라 숫자 바로 뒤에 조사가 붙으면 경계가 성립하지 않는다. 검사기도 같은 `\b` 를 써서 함께 눈이 멀었다.
- **해결**: 마스킹과 검사기 모두 '앞뒤에 숫자가 없음' `(?<!\d)…(?!\d)` 으로 교체하고 회귀 테스트를 추가.
- **검증**: 상담 기록 마스킹 4건 → 6건, 색인 속 원문 0건. **교훈: 검사기는 구현과 다른 방법으로 만들어야 한다.**

### 3) 평가 질문이 프롬프트 예시에 섞여 있었다 — 최강남
- **문제**: Day039 유출 검사가 "인증 중고차 엔진 보증 기간은?"과 Few-shot 예시의 3-gram 중복률 64%를 찾아냈다.
- **원인**: 프롬프트 예시를 보증 규정 문장으로 만들어 골든셋 문항과 겹쳤다. 실제 LLM 이라면 점수가 부풀려진다.
- **해결**: 예시를 골든셋과 무관한 주제(시승 시간)로 교체. **검증**: 중복 1건 → 0건, 테스트에서 상시 확인.

### 4) 같은 질문이 상담원에게 캐시로 새는 경로 — 김모란
- **문제**: 답변 캐시를 질문만으로 키를 잡으면, 평가사가 받은 감가 계산 답이 같은 질문을 한 상담원에게 그대로 나간다.
- **해결**: 캐시 키 = (역할, 정규화된 질문). 권한 부족(scope) 거부 결과는 캐시를 재사용하지 않는다.
- **검증**: `test_cache_hit_and_role_isolation` — 같은 역할은 적중, 다른 역할은 미적중.

### 5) 화면 갱신 한 번에 23초 — 홍기흥
- **원인**: Windows 에서 `localhost` 가 IPv6(::1)를 먼저 시도하고, 서버는 127.0.0.1 에만 열려 있어 호출마다 수 초씩 지연. 화면이 메뉴마다 API 를 부르므로 누적.
- **해결**: 기본 주소를 `127.0.0.1` 로. **검증**: 로그인 왕복 23.0초 → 4.6초.

---

## 8. 설계 결정과 트레이드오프

| 결정 | 얻은 것 | 잃은 것 | 이유 |
|---|---|---|---|
| 그래프는 '세 번째 채널 + 관계 질문 전용 경로' | 단일 홉 질문은 기존 검색 그대로 | 경로 판단 규칙 유지 비용 | 단일 홉 재현율은 그래프 유무와 같음(1.0=1.0), 다단계만 이득 |
| 템플릿 Text2Cypher (+ 읽기 전용 검사) | 안전·결정적 | 자유 질문 대응 폭 | 커리큘럼 Day037 의 '가장 안전한 방식'. LLM 생성으로 넓혀도 같은 검사 통과 필요 |
| 숫자는 도구가 계산 | 지어낸 숫자 0 | 규칙에 없는 계산 불가 | 감가는 규정이 정한 계산식이 있음 |
| 결과 줄(▸)은 근거 경로로 검증 | 계산·조회 결과를 정직하게 표시 | 문장 대조 검증 대상에서 제외(2문항) | 계산값은 원문에 '문장'으로 존재하지 않음 — 리포트에 제외 사실 명시 |
| OAuth 데모 단순화 | 단일 포트(Streamlit Cloud)에서 동작 | 화면 서버가 비밀번호를 봄 | 흐름(code·verifier·state·nonce·aud)은 스펙 그대로, 문서에 명시 |
| 색인·그래프는 파생물, DB 는 선택 | 설치 없이 실행, DB 연결 실패해도 파일·메모리로 자동 전환 | 대용량은 무리 | 문서 15종 규모. Neon·AuraDB 연결 시 `/health` 와 화면 계기판에 backend 표시 |

---

## 9. 테스트 방법과 결과

```bash
.venv\Scripts\python -m pytest -q        # 84 passed (약 27초, pgserver 없으면 82 passed + 2 skipped)
.venv\Scripts\python -m eval.run_eval    # eval/report.json · report.md
```

| 파일 | 개수 | 대상 |
|---|---|---|
| `test_ingest.py` | 11 | 6개 형식, OCR 3가지 결과, 마스킹(조사 회귀), 청크 권한, 청킹 4종 |
| `test_search_graph.py` | 11 | 권한 사전 필터(골든셋 × 역할), 그래프 채널, 스키마 거부, Text2Cypher, NOT 경로, Cypher 검사 |
| `test_answer.py` | 12 | 거부, 감가 계산값, 도구 권한, 인용 무결성, 멀티턴, 캐시 역할 분리, TTL, 토큰 버킷 |
| `test_oauth.py` | 12 | PKCE, id_token nonce·aud, 코드 재사용, 인가 거부 4종, step-up scope, 로그인 잠금·실패 횟수 초기화·계정별 솔트·기본 scope·step-up 10분 토큰과 감사 기록 |
| `test_api.py` | 13 | 인증 실패 6종, PRM, step-up, SSE, WebSocket, 429, 매물·그래프, Cypher 콘솔 |
| `test_eval.py` | 2 | 골든셋·게이트·유출·보정, kappa |

### 비교 실험 (실측)

| 실험 | 결과 |
|---|---|
| 검색 방식 (Day042) | Top-1 모두 0.786 · Recall@4 BM25 1.0 / 나머지 0.929 — 놓친 1문항은 '미조치 매물'(그래프 경로가 답함) |
| 청킹 (Day028) | fixed 0.643 · recursive 0.643 · semantic 0.5 · **parent-child 0.786** |
| 임베딩 (Day030) | 바꿔 말한 질문 recall@1: word 0.625 · bigram 0.625 · **synonym 0.75** |
| 리랭킹 (Day032) | MRR 0.731 → **0.854** |
| GraphRAG (Day038) | 다단계 근거 재현율 0.5 → **0.625**, 단일 홉 1.0 → 1.0 · 판단표 4점(도입 권장) |
| 평가자 보정 (Day039) | 사람 2명 kappa 0.657 · judge 기준값 0.4 에서 kappa **0.833** |

> 솔직한 해석: 문서가 15종이라 검색 방식 간 차이가 작고, faithfulness 1.0 은 모의 LLM 이 출처 문장을 고르는 추출형이기 때문입니다. 자세한 내용: [docs/05_테스트.md](docs/05_테스트.md)

---

## 10. 보안과 개인정보

| 위협 | 대응 | 확인 |
|---|---|---|
| LLM02 — 상담원의 원가·감가 기준 열람 | 검색 전 문서·문단 권한, 감가 도구는 scope + 문서 권한 이중 확인 | 유출 탐침 7종 0건 |
| LLM02 — 고객 개인정보 | 색인 전 마스킹 5종(차량번호 포함), 그래프에 고객 노드 금지 | 색인 원문 0건 |
| LLM06 — 그래프 질의로 데이터 변경 | 쓰기 절·스키마 밖 라벨·LIMIT 없음 거부 | `test_cypher_guard` |
| LLM09 — 이력 누락·지어낸 숫자 | 이력 은폐 거부, 숫자는 도구, 문장별 출처 검증 | 골든셋 형식 3/3 |
| LLM10 — 무제한 소비 | 사용자별 토큰 버킷(순간 10회, 초당 0.5회 충전), 답변 캐시 | `test_token_bucket_429` |
| 토큰 오용 (Confused Deputy) | aud 바인딩, id_token·access_token aud 분리 | 인증 실패 6종 |
| 코드 가로채기 | PKCE S256, 코드 1회용·60초, redirect_uri 정확히 일치 | `test_wrong_verifier_and_code_reuse` |
| 비밀 값 | `.env`·Streamlit Secrets, 저장소에 키 없음 | `.gitignore` |
| 무차별 대입·계정 탈취 | 계정별 솔트 PBKDF2, 연속 5회 실패 시 5분 잠금(429 + Retry-After), 없는 아이디도 같은 시간 해시 | `test_lockout_after_repeated_failures` |
| 열어 둔 화면에서 민감 권한 사용 | `audit:read` 권한 상승은 비밀번호 재입력 + 10분 토큰, 로그인·실패·잠금·권한 상승 감사 기록 | `test_step_up_token_is_short_lived_and_audited` |

---

## 11. 성능과 비용

| 항목 | 실측 |
|---|---|
| 색인 (문서 15종·OCR 9쪽 → 청크 112개, 그래프 노드 40·관계 50) | 약 90ms |
| /chat 응답 (모의 모드, 골든셋 25문항) | p50 7.6ms · p95 11.0ms |
| 평가 전체 (골든셋 + 탐침 + 비교 실험) | 약 4초 |
| 질문당 토큰 | 입력 376 · 출력 98 (한국어 2자 ≈ 1토큰 가정) |
| 질문당 원가 | gemini-2.5-flash 0.501원 · gpt-4o-mini 0.161원 (예시 단가) |
| 월 3,000건 | 1,504원 / 484원 — 캐시 30% 적중 시 1,053원 / 339원 |

---

## 12. API

| 메서드 | 경로 | scope | 설명 |
|---|---|---|---|
| GET | `/.well-known/oauth-protected-resource` | - | PRM (RFC 9728) |
| POST | `/chat` · `/chat/stream` | kb:read | 답변 / SSE |
| WS | `/ws/chat` | 첫 메시지 토큰 | WebSocket |
| GET | `/vehicles/{vid}` | kb:read | 매물 카드 (외판·스캔·리콜·그래프) |
| POST | `/graph/query` · `/graph/cypher` | kb:read | Text2Cypher / 직접 Cypher (읽기 전용) |
| GET | `/graph/export.cypher` | kb:read | Neo4j 용 MERGE 스크립트 |
| GET | `/tools/depreciation/{vid}` | pricing:read | 감가 계산 |
| GET | `/audit/conversations` | audit:read | 감사 로그 (step-up) |

인가 서버(:8011): `/.well-known/openid-configuration` · `/authorize` · `/token` · `/jwks.json`. 전체 목록: [docs/03_설계.md](docs/03_설계.md) · Swagger: http://127.0.0.1:8010/docs

---

## 13. 실행 방법

**Windows 더블클릭**: `run.bat` (가상환경 → 설치 → 인가 서버·API·화면 → 브라우저)

```bash
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m eval.run_eval
.venv\Scripts\python -m uvicorn app.security.aserver:app --port 8011   # 터미널 1: 인가 서버
.venv\Scripts\python -m uvicorn app.main:app --port 8010               # 터미널 2: API
.venv\Scripts\python -m streamlit run ui/app.py                         # 터미널 3: 화면
npm install && npm run build:css                                         # ui/*.py 의 Tailwind 클래스를 바꿨을 때만
```

- 화면만 실행해도 두 서버가 자식 프로세스로 자동 기동됩니다(`boot_api()`).
- 시연 계정 (비밀번호 `demo1234`): `kim.eval` 김모란(평가사) · `lee.cs` 이오리(상담원) · `park.qa` 박미금(품질감사)
- 실제 LLM: `.env.example` → `.env` 에 `GEMINI_API_KEY`. Streamlit Cloud 는 Secrets 에 같은 이름으로.
- 데이터 다시 만들기: `python data/make_data.py`
- Docker: `docker compose up --build` (미검증)

---

## 14. 폴더 구조

```text
carpick-rag/
├─ app/
│  ├─ ingest/      ① parsers(6종·Element) · ocr · masking · chunking(4종) · index · pgindex   (이오리)
│  ├─ search/      ② textutil · bm25 · embedding(3종) · retriever(권한→3채널→RRF→리랭킹) (박미금)
│  ├─ graph/       ③ schema · extract · store · cypher(Text2Cypher·실행기) · neo4jstore(동기화·canonical) (박미금)
│  ├─ answer/      ④ policy · tools(감가·리콜) · llm · memory(TTL·캐시) · service(계획)   (김모란)
│  ├─ security/    ⑤ aserver(OAuth·OIDC) · pkce · oidc · tokens · ratelimit(토큰 버킷)     (홍기흥)
│  ├─ main.py      리소스 API (PRM·step-up·SSE·WebSocket)                                 (홍기흥)
│  ├─ domain.py    차종·부품·식별자 마스터 / config.py / buildsig.py / db.py(Postgres 스키마)
├─ ui/             app.py(부팅·라우터) · cr_public(랜딩) · cr_shell(셸·상담) · cr_pages(BAY 02~06) · cr_client(API·OAuth·SSE)
│                  cr_components(도로표지·번호판·평면도·속도계) · theme.css · tailwind.* · assets/(로고·파비콘)    (최강남)
├─ eval/           golden.jsonl(25) · calibration.jsonl · ragas_lite · compare · run_eval   (최강남)
├─ tests/          pytest 84개                                                              (최강남)
├─ data/           make_data.py · manifest.json · raw/(15종: xlsx·scan·html·md·pptx·hwpx)   (이오리)
├─ docs/           00 Day 매핑 · 01~06 단계 문서 · images/
├─ streamlit_app.py · run.bat · Dockerfile · docker-compose.yml · requirements.txt
└─ .github/workflows/keepalive.yml
```

---

## 15. 한계와 개선 계획

| 한계 | 영향 | 개선 |
|---|---|---|
| 해시 임베딩·규칙 리랭커 | 사전에 없는 표현을 놓침 | 한국어 임베딩·cross-encoder 로 교체 후 비교표 재측정 |
| 규칙 기반 엔티티 추출 | 문장 패턴이 바뀌면 관계를 놓침 | LLM 추출 + 같은 스키마 검증 |
| 템플릿 Text2Cypher (7개 의도) | 자유 질문 폭이 좁음 | LLM 생성 + `validate()` + 실패 시 템플릿·검색 폴백 |
| 운영 색인은 recursive 청킹 | 비교 실험에서는 parent-child 가 더 좋음(0.786) | parent-child 전환 후 골든셋 재측정 |
| 기본 인메모리 색인·그래프 | 대용량·다중 서버 불가 | `CARPICK_DATABASE_URL`·`NEO4J_URI` 설정으로 PostgreSQL+pgvector·Neo4j 사용(이미 구현) — pgvector 경로는 pgserver 실DB 로 검증, Neo4j 서버 연결은 미검증 |
| 인가 서버 키를 기동마다 생성 | 재시작하면 기존 토큰 무효 | OIDC 제품·키 회전 |
| Docker compose·Neo4j 서버 실연결 미검증 | 작성 PC 에 Docker·Neo4j 서버 없음 (Postgres·pgvector 는 pgserver 로 검증) | 해당 환경에서 compose·AuraDB 검증 |
| 로그인은 과정 범위(Day009~017)까지 | 2단계 인증·사내 SSO·접속기록 보관 기준 미구현, 잠금 상태는 프로세스 메모리 | `docs/06` '상용 전환 체크리스트 — 로그인·접근 통제' 순서로 사내 IdP(OIDC)·MFA·공유 잠금 저장소 |

### 최종 프로젝트 carpick 으로

| 지금 (직원용 RAG) | 최종 (고객용 구매 판정 멀티에이전트) |
|---|---|
| 리콜·감가 도구 | MCP 서버의 도구로 공개, OBO 로 사용자 권한 위임 (Day017) |
| 3갈래 규칙 계획 | LangGraph 멀티에이전트(점검·시세·리콜 에이전트) |
| 골든셋 25 | 평가 4종·시뮬레이션·Release Gate |

---

## 16. 회고

| 이름 | Keep | Problem | Try |
|---|---|---|---|
| 김모란 | 질문 유형별로 경로를 나누니 답이 정확해짐 | 경로 판단 규칙이 늘어남 | 최종 프로젝트에서 에이전트 라우팅으로 |
| 이오리 | 공통 Element 덕에 파서를 바꿔 끼우기 쉬움 | `\b` 로 개인정보가 샌 것을 늦게 발견 | 검사기는 구현과 다른 방법으로 |
| 박미금 | 그래프가 '없음'을 세는 문제를 풀었다 | 단일 홉에서는 이득 없음 | 판단표로 도입 범위를 정한 것을 유지 |
| 홍기흥 | step-up 을 화면에서 실제로 시연 | 화면 지연 원인(IPv6)을 찾는 데 오래 걸림 | 측정부터 하기 |
| 최강남 | 유출 검사가 프롬프트-골든셋 중복을 잡아냄 | 검색 방식 비교에서 차이가 작게 나옴 | 바꿔 말한 질문 세트를 키우기 |

---

## 17. 문서

[00 커리큘럼 Day 매핑](docs/00_커리큘럼_Day_매핑.md) · [01 기획](docs/01_기획.md) · [02 분석](docs/02_분석.md) · [03 설계](docs/03_설계.md) · [04 구현](docs/04_구현.md) · [05 테스트](docs/05_테스트.md) · [06 배포](docs/06_배포.md) · [평가 리포트](eval/report.md)
