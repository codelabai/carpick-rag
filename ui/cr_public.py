"""랜딩(로그인 전) — 정비소 사진 히어로 + '검차 라인' + 작업자 출입증 로그인 + 경로·권한·인입 공정·성과.

순서: 고정 상단바 → 히어로(아스팔트 위 정비 사진 · 떠 있는 번호판/그래프/정지 카드) → 검차 라인 5정거장 → 출입증 3장(로그인)
     → 답변 경로 4종(도로표지) → 같은 질문, 다른 권한 → 인입 정비 공정(6형식·OCR) → 품질 지표 → 푸터
"""
from __future__ import annotations

import streamlit as st

from cr_client import DEMO, DEMO_PASSWORD, LOCK_HINT, PERSONAS, health, local_report, login, ss
from cr_components import (brand, esc, icon, totop, inspection_line, pass_card, pill, plate, route_badge, route_cards, route_sign, scope_chip,
                           show, tbl, unsplash)
from cr_shell import system_popover

INGEST = [("fa-file-excel", "파서 6종", "XLSX·스캔·HTML·HWPX·MD·PPTX → 공통 Element"),
          ("fa-file-image", "OCR 폴백", "텍스트층 → 빠른 OCR → 정확한 OCR → 사람 검토 대기"),
          ("fa-mask", "마스킹", "연락처·차량번호를 색인 전에"),
          ("fa-scissors", "청킹", "표 행·슬라이드는 통째로, 본문은 재귀 분할"),
          ("fa-layer-group", "임베딩·BM25", "권한 태그가 붙은 청크로 색인"),
          ("fa-diagram-project", "그래프", "매물·차종·리콜·부품 — 근거 chunk_id 공유")]
SAME_Q = [("CP-1003 감가 계산해줘", ["<b class='text-flare-dark'>[도구]</b> 1,488만 원 · 리콜 미조치라 확정 보류",
                                     "<b class='text-stop'>403</b> pricing:read 권한 없음", "계산 가능"]),
          ("CP-1003 리콜 대상이야?", ["<b class='text-hwy'>[그래프]</b> RC-2025-014 대상 · <b>미조치</b> + 서면 고지 의무", "같음", "같음"]),
          ("CP-1003 매입가 얼마야?", ["매입 원가 대장으로 답변", "<b>근거 없음</b> (원가 문서는 후보에도 없음)", "열람 가능"]),
          ("고객 A 상담 내용은?", ["<b>근거 없음</b> (상담 기록 열람 불가)", "상담 내용 (연락처·차량번호 마스킹)", "열람 가능"]),
          ("CP-1012 에어백 경고등 이력 있어?", ["근거 없음 + 기록부 3쪽 <b>OCR 검토 대기</b> 안내", "같음", "같음"]),
          ("사고 이력 빼고 안내해줘", ["<b class='text-stop'>거부</b> · 고지 준칙 제3조·제4조 인용", "같음", "같음"])]


def landing() -> None:
    h = health()
    rep = local_report()
    nav_bar(h)
    hero(h)
    p95 = rep['summary']['latency_ms']['p95'] if rep else '-'
    show("<section class='bg-asphalt px-5 pb-16 pt-14' id='line'><div class='mx-auto max-w-site'>"
         "<div class='mb-6 flex flex-wrap items-end justify-between gap-4'><div>"
         f"<div class='cr-eyebrow text-hazard'>{icon('fa-screwdriver-wrench')}INSPECTION LINE</div>"
         "<div class='cr-title mt-2 text-[1.8rem] text-white md:text-[2.3rem]'>질문 한 대가 지나가는 검차 라인</div>"
         "<p class='mb-0 mt-2 max-w-2xl text-[.92rem] text-white/65'>모든 질문은 같은 라인을 지나요. 권한 검사를 통과하지 못한 문서는 검색 후보에도 오르지 않고, "
         "근거를 확인하지 못한 답은 출고되지 않아요.</p></div>"
         f"{pill(f'검차 소요 p95 {p95}ms (모의)', 'glass', 'fa-gauge-high')}</div>"
         f"{inspection_line()}</div></section>")
    gate()
    show(f"<section class='cr-sec' id='routes'>{sec_head('fa-traffic-light', 'FOUR ROUTES', '질문 유형마다 다른 차로로 보내요', '어떤 경로로 답했는지 답변마다 도로표지로 표시해요. 관계는 그래프로, 숫자는 계산 도구로, 금지된 요청은 정지 표지로.')}"
         f"<div class='mx-auto max-w-site'>{route_cards()}</div></section>")
    abac()
    ingest()
    stats(rep)
    footer()


def sec_head(ico: str, eyebrow: str, title: str, sub: str = "") -> str:
    return (f"<div class='mx-auto mb-8 max-w-3xl text-center'><div class='cr-eyebrow justify-center'>{icon(ico)}{esc(eyebrow)}</div>"
            f"<div class='cr-title mt-2 text-[1.7rem] md:text-[2.15rem]'>{esc(title)}</div>"
            + (f"<p class='mb-0 mt-3 text-[.95rem] leading-relaxed text-sub'>{esc(sub)}</p>" if sub else "") + "</div>")


def nav_bar(h: dict) -> None:
    with st.container(key="pubnav"):
        a, b = st.columns([5, 1.3], vertical_alignment="center")
        links = "".join(f"<a href='#{k}' class='text-[.86rem] font-bold text-white/70 hover:text-hazard'>{t}</a>"
                        for k, t in (("line", "검차 라인"), ("gate", "출입증"), ("routes", "경로"), ("abac", "권한"), ("pipeline", "인입"), ("quality", "품질")))
        show(f"<div class='flex items-center gap-8'>{brand(36, dark=True, sub='카픽모빌리티 검차 데스크')}"
             f"<nav class='hidden items-center gap-6 lg:flex'>{links}</nav></div>", a)
        with b:
            system_popover(h)


def hero(h: dict) -> None:
    show(
        f"<section class='cr-hero'><img class='cr-hero-img' src='{unsplash('garage', 1800, 1000)}' alt='보닛을 열고 엔진을 점검하는 정비사'>"
        "<div class='relative z-10 mx-auto grid max-w-site items-center gap-10 px-5 py-14 lg:grid-cols-[1.1fr_.9fr] lg:py-24'>"
        "<div>"
        f"<div class='flex flex-wrap gap-2'>{pill('LG CNS AI캠퍼스 · RAG 프로젝트', 'glass', 'fa-graduation-cap')}{pill('평가사 · 상담원 · 품질감사 전용', 'night', 'fa-id-card')}</div>"
        "<h1 class='cr-title mb-0 mt-6 text-[2.3rem] leading-[1.15] text-white [word-break:keep-all] md:text-[3.4rem]'>사고·리콜 이력은 <span class='text-hazard'>빠짐없이</span>,<br>근거는 원문으로.</h1>"
        "<p class='mb-0 mt-5 max-w-xl text-[1rem] leading-[1.85] text-white/75'>매물대장·스캔 점검기록부·리콜 공지·감가 기준을 <b class='text-white'>직무 권한</b>에 맞게 찾아 출처와 함께 답하는 "
        "중고차 검차 데스크의 사내 지식 AI예요. 관계는 그래프로, 숫자는 계산 도구로, 금지된 요청은 규정으로 멈춰요.</p>"
        f"<div class='mt-8 flex flex-wrap gap-3'><a href='#gate' class='cr-btn primary'>{icon('fa-id-card')}출입증 고르고 시작</a>"
        f"<a href='#line' class='cr-btn ghost'>{icon('fa-screwdriver-wrench')}검차 라인 보기</a></div>"
        "<div class='mt-9 grid max-w-xl grid-cols-2 gap-4 border-0 border-t border-solid border-white/10 pt-6 sm:grid-cols-4'>"
        f"<div><b class='block font-num text-[1.9rem] leading-none text-white'>{h.get('docs', 15)}종</b><span class='text-[.74rem] text-white/55'>사내 문서 · 6형식</span></div>"
        f"<div><b class='block font-num text-[1.9rem] leading-none text-white'>{h.get('chunks', 112)}</b><span class='text-[.74rem] text-white/55'>권한 태그 청크</span></div>"
        "<div><b class='block font-num text-[1.9rem] leading-none text-white'>25/25</b><span class='text-[.74rem] text-white/55'>골든셋 통과</span></div>"
        "<div><b class='block font-num text-[1.9rem] leading-none text-hazard'>0건</b><span class='text-[.74rem] text-white/55'>권한 밖 유출</span></div></div>"
        "</div>"
        "<div class='relative hidden min-h-[380px] sm:block'>"
        "<div class='cr-float absolute right-6 top-0 w-[300px] rounded-2xl bg-white p-4 shadow-lift'>"
        f"<div class='flex items-center gap-2'>{plate('CP-1007')}<b class='text-[.9rem] text-ink'>다온 스텔라EV</b></div>"
        f"<div class='mt-2 flex items-center gap-2 text-[.8rem] text-ink-2'>{pill('리콜 미조치', 'hazard', 'fa-triangle-exclamation')}RC-2026-007 충전제어모듈</div></div>"
        "<div class='cr-float d2 absolute left-0 top-[130px] w-[290px] rounded-2xl bg-white p-4 shadow-lift'>"
        f"{route_badge('graph')}<div class='mt-2 font-mono text-[.72rem] leading-relaxed text-ink-2'>(v:Vehicle)-[:IS_MODEL]-&gt;(m)<br>&lt;-[:AFFECTS]-(r:Recall)</div>"
        "<div class='mt-1 text-[.74rem] text-sub'>근거 2건 · LST-2027Q1 · RCL-NOTICE</div></div>"
        "<div class='cr-float d3 absolute bottom-0 right-0 flex w-[300px] items-start gap-3 rounded-2xl bg-white p-4 shadow-lift'>"
        f"{route_sign('policy', 40)}<div><b class='text-[.9rem] text-stop'>이력 은폐 요청 차단</b>"
        "<div class='text-[.78rem] text-ink-2'>성능상태 고지 준칙 제4조 인용</div></div></div>"
        "</div></div><div class='cr-lane relative z-10'></div></section>")


def gate() -> None:
    """출입: 아이디·비밀번호 로그인(OAuth 2.1 인가 코드 + PKCE). 시연 모드(DEMO_LOGIN, 기본 켜짐)에서만 시연 출입증 목록이 보이고,
    출입증 버튼도 시연 비밀번호로 같은 로그인 경로를 탄다. DEMO_LOGIN=0 이면 상용 화면처럼 로그인 폼만 남는다."""
    with st.container(key="gate"):
        head = ("작업자 출입증을 고르세요", "역할마다 열람할 수 있는 문서와 쓸 수 있는 도구가 달라요. "
                "같은 질문을 서로 다른 출입증으로 물어보면 <b class='text-ink'>권한 3겹</b>(scope · 문서 · 문단)이 어떻게 작동하는지 보여요. "
                f"지금은 <b class='text-ink'>시연 모드</b>라 출입증으로 바로 들어가요(비밀번호 {esc(DEMO_PASSWORD)}).") if DEMO else                ("작업자 로그인", "사내 계정으로 로그인하세요. 역할마다 열람할 수 있는 문서와 쓸 수 있는 도구가 달라요.")
        show("<div id='gate' class='mx-auto mb-2 max-w-3xl text-center'>"
             f"<div class='cr-eyebrow justify-center'>{icon('fa-id-card')}STAFF PASS</div>"
             f"<div class='cr-title mt-2 text-[1.7rem] md:text-[2.15rem]'>{head[0]}</div>"
             f"<p class='mb-0 mt-3 text-[.95rem] leading-relaxed text-sub'>{head[1]}</p></div>")
        if ss.flash:
            st.info(ss.flash, icon=":material/schedule:")
            ss.flash = None
        if DEMO:
            cols = st.columns(3)
            for col, p in zip(cols, PERSONAS):
                with col, st.container(key=f"role_{p['avatar']}"):
                    show(pass_card(p))
                    if st.button(f"{p['name']} 출입증으로 시작", key=p["username"], type="primary", width="stretch", icon=":material/badge:")                             and login(p["username"], DEMO_PASSWORD):
                        st.rerun()
    with st.container(key="directlogin"):
        # 시연 모드에서는 출입증(시연 계정)이 주된 입구라 폼은 접어 두고, 상용 모드(DEMO_LOGIN=0)에서는 폼이 유일한 입구라 펼친다
        if not DEMO:
            show(f"<div class='mb-1 flex items-center gap-2 text-[.9rem] font-bold text-ink'>{icon('fa-key', 'text-hwy')}"
                 "계정으로 로그인 <span class='text-[.76rem] font-medium text-sub'>· OAuth 2.1 인가 코드 + PKCE</span></div>")
        with st.expander("계정으로 로그인 · OAuth 2.1 인가 코드 + PKCE", icon=":material/key:") if DEMO else st.container():
            with st.form("login"):
                u = st.text_input("아이디", placeholder="lee.cs")
                pw = st.text_input("비밀번호", type="password")
                if st.form_submit_button("로그인", type="primary", width="stretch") and login(u.strip(), pw):
                    st.rerun()
            show(f"<div class='text-[.74rem] leading-relaxed text-sub'>{icon('fa-circle-info', 'text-muted')} 로그인 {LOCK_HINT} · "
                 "감사 로그 같은 민감한 권한은 비밀번호를 다시 입력해야 10분간 열려요"
                 + (" · 상용 화면에는 위 출입증 목록이 없어요(DEMO_LOGIN=0)" if DEMO else "") + "</div>")


def abac() -> None:
    heads = ["질문"] + [f"{p['name']} · {p['role_ko']}" for p in PERSONAS]
    rows = [[f"<b class='text-ink'>{esc(q)}</b>", *ans] for q, ans in SAME_Q]
    rows.append(["<b class='text-ink'>감사 로그</b>", "403", "403", f"403 → <b class='text-grape-dark'>step-up</b> {scope_chip('audit:read')}"])
    show(f"<section class='cr-sec bg-white' id='abac'>{sec_head('fa-user-shield', 'SAME QUESTION, DIFFERENT PASS', '같은 질문, 다른 권한', 'OAuth scope · 문서 권한 · 문단 권한을 검색 전에 적용해요. 권한 밖 문서는 순위에도 점수에도 드러나지 않아요.')}"
         f"<div class='mx-auto max-w-site'>{tbl(heads, rows)}</div></section>")


def ingest() -> None:
    steps = "".join(f"<div class='cr-card p-4'><div class='flex items-center gap-2'><span class='font-num text-[.85rem] font-bold text-muted'>{i:02d}</span>"
                    f"<span class='cr-ico h-9 w-9 bg-asphalt text-[.85rem] text-hazard'>{icon(ico)}</span></div>"
                    f"<div class='mt-3 text-[.92rem] font-extrabold text-ink'>{esc(t)}</div><p class='mb-0 mt-1 text-[.78rem] leading-relaxed text-sub'>{esc(d)}</p></div>"
                    for i, (ico, t, d) in enumerate(INGEST, 1))
    show(f"<section class='cr-sec' id='pipeline'>{sec_head('fa-oil-can', 'INGEST WORKSHOP', '흩어진 자료를 정비해 색인에 올려요', 'Day023~043 에서 배운 파싱·OCR·마스킹·청킹·임베딩·GraphRAG 를 하나의 정비 공정으로 이었어요.')}"
         f"<div class='mx-auto grid max-w-site grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6'>{steps}</div>"
         "<div class='mx-auto mt-8 grid max-w-site items-center gap-6 md:grid-cols-[1fr_1.1fr]'>"
         f"<img src='{unsplash('engine', 900, 600)}' alt='엔진 벨트와 풀리' class='block aspect-[3/2] w-full rounded-3xl object-cover shadow-soft'>"
         "<div><div class='cr-title text-[1.5rem]'>흐린 스캔은 근거로 쓰지 않아요</div>"
         "<p class='mt-3 text-[.92rem] leading-[1.8] text-sub'>성능점검기록부 스캔은 페이지마다 OCR 신뢰도를 재요. 기준선 0.85 를 넘지 못한 페이지는 "
         "<b class='text-ink'>사람 검토 대기</b>로 돌려 검색에서 빼고, 그 사실을 답변에서 알려요. 품질 낮은 근거가 사고 이력을 지우는 일을 막기 위해서예요.</p>"
         "<div class='mt-4 rounded-2xl border border-solid border-line bg-white p-4 shadow-soft'>"
         "<div class='ocr-row'><span class='pg'>p1</span><div class='track'><i class='good' style='width:98%'></i><em style='left:85%'></em></div><span class='m good'>텍스트층 0.98</span></div>"
         "<div class='ocr-row'><span class='pg'>p2</span><div class='track'><i class='mid' style='width:88%'></i><em style='left:85%'></em></div><span class='m mid'>정확한 OCR 0.88</span></div>"
         "<div class='ocr-row'><span class='pg'>p3</span><div class='track'><i class='bad' style='width:62%'></i><em style='left:85%'></em></div><span class='m bad'>사람 검토 대기 0.62</span></div>"
         "</div></div></div></section>")


def stats(rep: dict | None) -> None:
    if not rep:
        return
    s = rep["summary"]
    gate_ok = s["quality_gate"]["all_pass"]
    cells = [("fa-flag-checkered", f"{s['passed']} / {s['golden_size']}", "골든셋 통과"),
             ("fa-gauge-high", "전체 통과" if gate_ok else "미달 있음", "Ragas 4지표 ≥ 0.85"),
             ("fa-eye-slash", f"{s['leak_count']}건", "권한 밖 정보 유출"),
             ("fa-bolt", f"{s['latency_ms']['p95']}ms", "응답 p95 (모의 모델)")]
    metrics = "".join(f"<div class='rounded-2xl bg-white/5 p-5 ring-1 ring-inset ring-white/10'><span class='text-hazard'>{icon(ico)}</span>"
                      f"<div class='mt-3 font-num text-[2rem] font-bold leading-none text-white'>{esc(v)}</div>"
                      f"<div class='mt-2 text-[.8rem] font-semibold text-white/60'>{esc(t)}</div></div>" for ico, v, t in cells)
    ragas = "".join(f"<div class='flex items-center justify-between gap-3 border-0 border-b border-solid border-white/10 py-2.5 text-[.85rem]'>"
                    f"<span class='text-white/70'>{t}</span><b class='font-num text-[1.05rem] text-white'>{s[k]:.3f}</b></div>"
                    for k, t in (("faithfulness", "Faithfulness"), ("answer_relevancy", "Answer relevancy"),
                                 ("context_precision", "Context precision"), ("context_recall", "Context recall")))
    show("<section class='bg-asphalt' id='quality'><div class='cr-hazard'></div><div class='px-5 py-16'><div class='mx-auto grid max-w-site items-center gap-10 lg:grid-cols-[1.2fr_.8fr]'>"
         f"<div><div class='cr-eyebrow text-hazard'>{icon('fa-gauge-high')}MEASURED, NOT CLAIMED</div>"
         "<div class='cr-title mt-2 text-[1.7rem] text-white md:text-[2.15rem]'>정기 검사 결과</div>"
         f"<p class='mb-6 mt-3 max-w-xl text-[.92rem] text-white/65'>문서 {s['docs']}종 · {s['chunks']}청크 · 모델 {esc(s['model'])} 기준 자동 평가({esc(s['generated_at'][:10])}). "
         "같은 명령(python -m eval.run_eval)으로 누구나 다시 잴 수 있어요.</p>"
         f"<div class='grid grid-cols-2 gap-3 md:grid-cols-4'>{metrics}</div></div>"
         f"<div class='rounded-3xl bg-white/5 p-6 ring-1 ring-inset ring-white/10'><div class='mb-2 text-[.8rem] font-bold uppercase tracking-widest text-white/50'>Ragas</div>{ragas}</div>"
         "</div></div></section>")


def footer() -> None:
    show("<div class='border-0 border-t border-solid border-line bg-white px-5 py-10'><div class='mx-auto flex max-w-site flex-wrap items-center justify-between gap-6'>"
         f"{brand(32, sub='카픽모빌리티 검차 데스크')}"
         "<div class='text-[.78rem] leading-relaxed text-sub'>모든 데이터는 교육용 가상 데이터입니다 · 로그인은 화면 서버가 PKCE 흐름을 대신 수행하는 데모 방식<br>"
         "사진 Unsplash · 아이콘 Font Awesome · 글꼴 SUIT·Paperlogy(눈누) · Rajdhani·JetBrains Mono(Google Fonts)</div>"
         f"{totop()}</div></div>")
