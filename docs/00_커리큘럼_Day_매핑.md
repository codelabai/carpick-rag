# 커리큘럼 Day 매핑 — carpick-rag

RAG 프로젝트(Day044~055) 전에 배운 Day002~043 기술을 이 프로젝트의 어느 코드에서 쓰는지 정리했습니다.
"검증" 열은 그 동작을 확인하는 테스트·평가 위치입니다. LangGraph·MCP 는 RAG 프로젝트 범위 밖이라 쓰지 않습니다.

## 백엔드 · 인증 (Day002~022)

| Day | 주제 | carpick-rag 적용 | 코드 | 검증 |
|---|---|---|---|---|
| 002 | 비동기 Python | 문서 15종을 `asyncio.gather` + `to_thread` 로 병렬 파싱(OCR 포함) | `app/ingest/index.py` `build_async()` | 서버 기동 로그 `index_ready` |
| 003 | LLM API·tool use·캐싱 | 모의/실제 겸용 LLM, 도구 정의(`TOOL_SPECS`)와 도구 호출, 답변 캐시 | `app/answer/llm.py` `app/answer/tools.py` | `test_routes` |
| 004 | 골든셋·비용 계산 | 답변마다 토큰·원화 비용, 골든셋 자동 채점 | `estimate_usage()` `eval/run_eval.py` | `eval/report.md` |
| 005 | AI 거버넌스·OWASP LLM | 이력 은폐·시세 보장 거부, Cypher 쓰기 금지(과도한 권한), 토큰 버킷(무제한 소비) | `app/answer/policy.py` `app/graph/cypher.py` | `test_refusal_detection` `test_cypher_guard` |
| 006 | FastAPI 구조 | 단계별 패키지 `ingest/ search/ graph/ answer/ security/` | `app/` | - |
| 007 | DI·Pydantic v2 | `require(*scopes)` 의존성, 요청 스키마 검증, 그래프 스키마 검증 | `app/main.py` `app/graph/schema.py` | `test_validation_error` |
| 008 | SSE·WebSocket | `/chat/stream` SSE + `/ws/chat` WebSocket(첫 메시지 토큰 인증) | `app/main.py` | `test_sse_order` `test_websocket_chat` |
| 009 | OAuth 2.1 + PKCE | 미니 인가 서버: 인가 코드만, S256 필수, 코드 1회용 60초, redirect_uri 정확히 일치 | `app/security/aserver.py` `pkce.py` | `test_oauth.py` |
| 010 | OIDC·Rate Limit·구조화 로그 | id_token(nonce) 발급·검증, 사용자별 토큰 버킷, JSON 접근 로그 | `oidc.py` `ratelimit.py` `access_log` | `test_id_token_nonce_and_audience` `test_token_bucket_*` |
| 011 | PRM (RFC 9728) | `/.well-known/oauth-protected-resource`, 401 `WWW-Authenticate: resource_metadata=` | `app/main.py` | `test_prm_discovery_chain` |
| 012 | Resource Indicator (RFC 8707) | `resource=` → access_token `aud` 바인딩, 미등록 리소스 `invalid_target` | `aserver.py` | `test_authorize_rejections` |
| 013 | Confused Deputy 차단 | 다른 API용 토큰(aud 불일치)·id_token 을 access_token 자리에 넣기 거절 | `tokens.py` `oidc.py` | `test_auth_failures_six` |
| 014 | PostgreSQL + pgvector | **선택적 적용** — `CARPICK_DATABASE_URL` 이 있으면 청크·문서·벡터(vector(768), 확장 없으면 배열)를 Postgres 에 저장하고 지문이 같은 다음 기동에 그대로 적재. 비우거나 실패하면 파일 생성(기본) | `app/db.py` `app/ingest/pgindex.py` | `test_pgindex.py` — pgserver 실DB 왕복 |
| 015 | Redis 대화·캐시 | 대화 기록 30분 TTL, (역할,질문) 답변 캐시 10분 TTL. URL 없거나 연결 실패면 메모리 | `app/answer/memory.py` | `test_ttl_expiry_with_fake_clock` `test_cache_hit_and_role_isolation` |
| 016 | Scope challenge·Step-up | 품질감사는 로그인 때 `audit:read` 를 받지 않고, 감사 로그를 열 때 403 힌트를 받아 권한 상승 | `/audit/conversations`, 화면 `quality_tab` | `test_stepup_audit` |
| 017 | OBO | **해당 없음** — 하위 서비스 호출이 없음. 최종 프로젝트 carpick(MCP 도구 호출)에서 적용 | - | - |
| 019 | Neo4j·compose healthcheck | 그래프 모델(라벨·관계·속성), Neo4j 용 MERGE 스크립트, **선택적 적용** — `NEO4J_URI` 연결 시 그래프 동기화(roles 속성) 후 `/graph/query`·`/graph/cypher` 를 canonical Cypher 로 실제 Neo4j 에서 실행, compose healthcheck | `app/graph/store.py` `app/graph/neo4jstore.py` `docker-compose.yml` | `test_neo4jstore.py` (실제 Neo4j 서버 연결은 미검증) |
| 020 | Streamlit 채팅 UI | '검차 베이' 레이아웃: 랜딩(작업자 출입증 로그인), 상단 고정 계기판, BAY 메뉴 6개 = `st.radio`(Font Awesome 아이콘), 계정 메뉴의 로그인 과정·요청 여유·캐시. Tailwind 반응형 | `ui/app.py` `ui/cr_*.py` | 화면 캡처 10장 (1600×1000) |
| 021 | 백엔드 통합 | 인가 서버 + 리소스 API + 화면을 한 컨테이너에서 자식 프로세스로 기동 | `boot_api()` | 클라우드 배포 |
| 022 | 인증 실패 6종 | 없음·형식 오류·서명 위조·만료·aud 불일치·iss 불일치 → 401 | `tests/test_api.py` | `test_auth_failures_six` |

## 문서 인입 (Day023~029)

| Day | 주제 | carpick-rag 적용 | 코드 | 검증 |
|---|---|---|---|---|
| 023 | 프롬프트 CoT·Few-shot·ReAct | 시스템 프롬프트 + Few-shot 예시 + CoT 지시, 계획 단계의 생각→행동→관찰 기록(BAY 05 검색 과정) | `llm.py` `service.py` | 화면 '검색 과정' |
| 024 | 공통 Element 스키마 | 6개 파서가 같은 `Element(kind, heading, text, roles, meta)` 를 돌려줌 | `app/ingest/parsers.py` | `test_six_formats_to_common_elements` |
| 025 | HWPX | 감가 산정 기준: '제n조' 단위 + 표 2개(잔존율·사고 감가) | `parse_hwpx()` | `test_hwpx_articles_and_tables` |
| 026 | XLSX·PPTX·HTML | 매물대장(시트·행 위치 보존), 정비 교육 PPTX(이미지 '설명 필요' 표시), 리콜 공지 게시판 HTML | `parse_xlsx/pptx/html()` | `test_xlsx_keeps_cell_reference` `test_pptx_marks_images_for_review` |
| 027 | 스캔 OCR 신뢰도 폴백 | 성능점검기록부 3건: 빠른 OCR → 정확한 OCR → 사람 검토(색인 제외), 답변에서 검토 대기 안내 | `app/ingest/ocr.py` `parse_scan()` | `test_ocr_fallback_chain_three_outcomes` `test_ocr_review_notice` |
| 028 | 청킹 4종 | fixed·recursive·semantic·parent-child 구현과 hit@1 비교 | `app/ingest/chunking.py` `eval/compare.py` | 리포트 '청킹 전략 비교' |
| 029 | 개인정보 마스킹·메타데이터 | 주민번호·전화·이메일·계좌 + **차량번호** 마스킹, 청크 메타데이터(엔티티·권한·원본 위치) | `masking.py` `Chunk` | `test_masking_includes_plate_numbers` |

## 검색 · 권한 · GraphRAG (Day030~038)

| Day | 주제 | carpick-rag 적용 | 코드 | 검증 |
|---|---|---|---|---|
| 030 | 임베딩 비교 | 해시 임베딩 3종(word·bigram·synonym), 바꿔 말한 질문 8개로 recall@k | `embedding.py` `compare.py` | 리포트 '임베딩 비교' |
| 031 | 하이브리드 Vector+BM25+Graph | 세 채널 순위를 RRF 로 결합, 매물ID·리콜번호는 한 토큰 | `app/search/retriever.py` | `test_graph_channel_reaches_recall_notice` |
| 032 | 리랭킹 | 교차 점수 리랭커(핵심어·벡터·엔티티 일치), 전후 MRR | `rerank_score()` | 리포트 MRR |
| 033 | 문서 단위 ACL | manifest 의 roles — 상담원은 원가·감가 기준을, 평가사는 상담 기록을 못 봄 | `data/manifest.json` | `test_acl_prefilter_never_ranks_forbidden_chunks` |
| 034 | 청크 단위 권한 | `<!-- acl: -->` 문단 권한 2곳(미스터리 쇼퍼 계획, 정비 공임 단가) | `parse_markdown()` | `test_chunk_level_acl` |
| 035 | 거부 정책·인용 무결성 | 근거 없음·이력 은폐·시세 보장·권한 부족 거부, 위조 번호·미지지 문장 검출 | `policy.py` | `test_citation_integrity` |
| 036 | GraphRAG 1 — 제약 스키마 추출 | 라벨 5종·관계 6종, 방향까지 스키마로 검증, 스키마 밖(고객·지점) 거부 기록 | `app/graph/schema.py` `extract.py` | `test_graph_schema_rejects_off_schema` |
| 037 | GraphRAG 2 — Text2Cypher·공유 ID | 의도 → Cypher 템플릿, 읽기 전용 검사, MATCH/WHERE/NOT 경로 실행기, 행마다 근거 청크 | `app/graph/cypher.py` | `test_pending_recalls_with_not_path` `test_year_boundary` |
| 038 | GraphRAG 평가·사용 판단 | 단일 홉 vs 다단계 근거 재현율 비교 + 도입 판단표 | `graphrag_compare()` | 리포트 'GraphRAG 사용 판단' |

## 평가 (Day039~043)

| Day | 주제 | carpick-rag 적용 | 코드 | 검증 |
|---|---|---|---|---|
| 039 | 골든셋 25문항·평가자 보정 | 유형 할당(정상10·다단계4·근거없음4·권한4·형식3) 검사, 사람 평가자 kappa, 모의 judge 기준값 보정, 평가 질문-프롬프트 중복 검사 | `eval/golden.jsonl` `calibration.jsonl` `run_eval.py` | `test_golden_gate_and_leakage` |
| 040 | Ragas 4지표 | faithfulness·answer relevancy·context precision·recall 을 같은 정의로 오프라인 계산 | `eval/ragas_lite.py` | 리포트 |
| 041 | 지식 인프라 통합·유출 0건 | 문서 15종·청크 112개 권한 포함 색인, 유출 탐침 7종 + 골든셋 금지 문서 검사 | `LEAK_PROBES` | `leak_count == 0` |
| 042 | 검색·권한·비용 비교 | 검색 방식 4종, 모델별 질문당 원가·월 추정·캐시 효과 | `compare.py` | 리포트 |
| 043 | 품질 게이트 0.85 | 4지표 모두 0.85 이상이어야 통과 | `quality_gate` | `test_golden_gate_and_leakage` |

## 정직하게 밝히는 단순화

| 항목 | 이 프로젝트 | 실제 서비스라면 |
|---|---|---|
| 벡터 저장소 (Day014) | 인메모리가 기본, `CARPICK_DATABASE_URL` 을 넣으면 PostgreSQL + pgvector 에 저장·적재 | 같은 코드를 Neon 등 상용 PostgreSQL 로 |
| 그래프 DB (Day019) | 인메모리 실행기가 기본, `NEO4J_URI` 를 넣으면 Neo4j 에 동기화·실제 질의 | 같은 코드를 AuraDB 로 |
| 임베딩·리랭커 (Day030·032) | 해시 임베딩·규칙 리랭커 | 한국어 임베딩 모델·cross-encoder |
| 엔티티 추출 (Day036) | 규칙 추출기 + 스키마 검증 | LLM 추출 + 같은 스키마 검증 |
| OAuth 로그인 화면 (Day009) | 화면 서버가 사용자 에이전트를 겸함 | 브라우저가 인가 서버 로그인 페이지로 이동 |
| OCR 엔진 (Day027) | 같은 인터페이스의 모의 엔진 | Tesseract·PaddleOCR → 클라우드 OCR |
