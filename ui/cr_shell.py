"""본 화면(로그인 후) — 상단 고정 계기판(경고등·계정) + 왼쪽 출입증·BAY 메뉴 + 가운데 작업 화면 + (상담 데스크) 오른쪽 도우미 레일.

채팅 렌더링(도로표지 경로 배지 · 번호판 · 근거 출처 · 정지/주의 안내 · Cypher)도 여기에 둔다. 나머지 메뉴는 cr_pages.
"""
from __future__ import annotations

import html
import re

import httpx
import streamlit as st

import cr_pages
from cr_client import QUICK, ROLE_KO, api, health, logout, persona, ss, stream_chat
from cr_components import (ASSETS, ROUTES, avatar_img, brand, callout, card_head, empty_state, esc, icon, lamps, nav_icons,
                           page_head, pill, plate, route_badge, route_cards, route_sign, scope_chip, show, unsplash)

BOT_AVATAR = str(ASSETS / "avatar_bot.png")
PAGES = {  # 메뉴 → (아이콘, 아이브로우, 설명)
    "상담 데스크": ("fa-headset", "BAY 01 · ASK", "차량 번호(CP-0000)와 함께 물어보세요. 권한 안의 문서로 답하고, 어떤 경로로 답했는지 도로표지로 보여 줘요."),
    "매물 점검": ("fa-car-side", "BAY 02 · LIFT", "검차 리프트 위 차체 평면도 · 리콜 · 스캔 품질 · 정비 이력 · 관계 그래프 · 추정 시세(pricing:read)."),
    "관계 그래프": ("fa-diagram-project", "BAY 03 · GRAPH", "자연어 질문을 Text2Cypher 로 바꿔 읽기 전용 검사 후 그래프에서 실행해요."),
    "지식 창고": ("fa-warehouse", "BAY 04 · DOCS", "내 역할로 열람할 수 있는 문서만 보여요. 형식·OCR 품질·마스킹·문단 권한을 함께 표시해요."),
    "검색 과정": ("fa-route", "BAY 05 · TRACE", "마지막 질문이 지나간 경로(생각 → 행동 → 관찰)와 3채널 검색 후보를 보여 줘요."),
    "품질·감사": ("fa-gauge-high", "BAY 06 · QA", "골든셋·Ragas·유출 검사·비교 실험과 감사 로그(audit:read step-up)."),
}


def system_popover(h: dict) -> None:
    ok = h.get("status") == "ok"
    with st.container(key="sys_ok" if ok else "sys_warn"), st.popover("정상 운행" if ok else "점검 필요", width="stretch"):
        g = h.get("graph") or {}
        model = str(h.get("model") or "-")
        rows = [("fa-server", "리소스 API", ok, f"boot: {ss.get('boot', '-')}"),
                ("fa-robot", "언어 모델", not model.startswith("mock"), model + (" (모의 모드)" if model.startswith("mock") else "")),
                ("fa-database", "검색 색인", bool(h.get("chunks")), f"문서 {h.get('docs', 0)}종 · 청크 {h.get('chunks', 0)}개 · {h.get('index_store') or '-'}"),
                ("fa-diagram-project", "지식 그래프", bool(g), f"노드 {g.get('nodes', 0)} · 관계 {g.get('edges', 0)} · {h.get('graph_store') or '-'}"),
                ("fa-clock-rotate-left", "대화 기록", True, h.get("memory") or "-")]
        show("<div class='mb-2 text-[.95rem] font-extrabold text-ink'>시스템 상태</div>" + "".join(
            f"<div class='flex items-center justify-between gap-3 border-0 border-b border-dashed border-line py-2'>"
            f"<div class='flex items-center gap-2.5'><span class='text-muted'>{icon(ico)}</span><div><div class='text-[.84rem] font-bold text-ink'>{label}</div>"
            f"<div class='text-[.72rem] text-sub'>{esc(sub)}</div></div></div>{pill('정상' if state else '대체 동작', 'hwy' if state else 'hazard')}</div>"
            for ico, label, state, sub in rows))


# ======================================================================= 셸
def app_shell() -> None:
    h = health()
    if not h:
        show(empty_state("fa-plug-circle-xmark", "API 서버에 연결하지 못했어요", "잠시 후 새로고침해 주세요. 로컬이라면 run.bat 으로 서버를 띄웠는지 확인하세요."))
        return
    ss.setdefault("menu", "상담 데스크")
    topbar(h)
    page = ss.menu
    with st.container(key="shell"):
        if page == "상담 데스크":
            left, center, right = st.columns([1.05, 3.6, 1.3], gap="medium")
            with right, st.container(key="rail"):  # 추천 질문 클릭이 같은 실행에서 반영되도록 레일을 가운데보다 먼저 그린다
                rail()
        else:
            left, center = st.columns([1.05, 4.9], gap="medium")
        with left, st.container(key="side"):
            sidebar()
        with center, st.container(key="main"):
            ico, eyebrow, desc = PAGES[page]
            show(page_head(page, desc, eyebrow, ico))
            {"상담 데스크": chat_page, "매물 점검": cr_pages.vehicle_page, "관계 그래프": cr_pages.graph_page, "지식 창고": cr_pages.docs_page,
             "검색 과정": cr_pages.trace_page, "품질·감사": cr_pages.quality_page}[page]()


def topbar(h: dict) -> None:
    u = ss.user
    with st.container(key="topbar"):
        a, b, c = st.columns([1.3, 4.6, 1.6], vertical_alignment="center")
        show(brand(34, dark=True), a)
        with b, st.container(key="tb_lamps"):
            show("<div class='flex items-center gap-3'><span class='hidden flex-none text-[.66rem] font-bold uppercase tracking-widest text-white/40 xl:block'>"
                 f"계기판</span>{lamps(h, ss.get('boot', '-'))}</div>")
        with c, st.popover(f"{u['name']} · {ROLE_KO.get(u['role'], '')}", icon=":material/account_circle:", width="stretch"):
            account_menu()


def account_menu() -> None:
    u = ss.user
    p = persona()
    show(f"<div class='flex items-center gap-3'>{avatar_img(p['avatar'], 48)}<div><b class='text-[1rem] text-ink'>{esc(u['name'])}</b>"
         f"<div class='text-[.76rem] text-sub'>{esc(p['dept'])}</div></div></div>"
         "<div class='mt-3 text-[.7rem] font-bold uppercase tracking-widest text-muted'>허용 범위 (scope)</div>"
         f"<div class='mt-1.5 flex flex-wrap gap-1'>{''.join(scope_chip(s) for s in ss.oauth['scope'].split())}</div>")
    try:
        me = api("GET", "/me").json()
        show(f"<div class='mt-2 text-[.76rem] text-sub'>요청 여유 {me['rate_remaining']} (토큰 버킷) · 답변 캐시 적중 {me['cache']['hits']}회</div>")
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    with st.expander("로그인 경로 · PKCE · OIDC", icon=":material/route:"):
        show("".join(f"<div class='flex gap-2 py-1 text-[.78rem] leading-relaxed text-ink-2'><span class='font-num font-bold text-hwy'>{i}</span>"
                     f"<div><b>{esc(name)}</b> — {esc(detail)}</div></div>" for i, (name, detail) in enumerate(ss.oauth["steps"], 1)))
    a, b = st.columns(2)
    if a.button("대화 지우기", width="stretch", icon=":material/ink_eraser:"):
        api("DELETE", "/history")
        ss.messages, ss.last = [], None
        st.rerun()
    if b.button("로그아웃", type="primary", width="stretch", icon=":material/logout:"):
        logout()
        st.rerun()


def sidebar() -> None:
    u = ss.user
    p = persona()
    with st.container(key="sidecard"):
        show(f"<div class='pass' style='--c:{'#F06A1D' if u['role'] == 'appraiser' else '#2E6BD9' if u['role'] == 'counselor' else '#D7262E'}'>"
             "<div class='pass-vest'></div>"
             f"<div class='flex items-center gap-3 px-3.5 py-3'>{avatar_img(p['avatar'], 44, 'ring-2 ring-white shadow-soft')}"
             f"<div class='min-w-0 leading-tight'><div class='text-[1rem] font-extrabold text-ink'>{esc(u['name'])}</div>"
             f"<div class='truncate text-[.74rem] text-sub'>{esc(u['dept'])} · {ROLE_KO.get(u['role'], '')}</div></div></div></div>")
        show("<div class='px-1 pt-2 text-[.66rem] font-bold uppercase tracking-[.2em] text-muted'>Bays</div>")
        with st.container(key="nav"):
            st.radio("메뉴", list(PAGES), key="menu", label_visibility="collapsed")
        nav_icons("nav", [v[0] for v in PAGES.values()])
    can = "".join(f"<li class='flex items-start gap-1.5'>{icon('fa-circle-check', 'mt-0.5 text-hwy-bright')}<span>{esc(x)}</span></li>" for x in p["can"])
    cannot = "".join(f"<li class='flex items-start gap-1.5 text-muted'>{icon('fa-lock', 'mt-0.5')}<span>{esc(x)}</span></li>" for x in p["cannot"])
    show("<div class='rounded-2xl border border-solid border-line bg-white p-3.5'>"
         "<div class='text-[.7rem] font-bold uppercase tracking-widest text-muted'>내 권한으로 보이는 범위</div>"
         f"<div class='mt-2 flex flex-wrap gap-1'>{''.join(scope_chip(s) for s in ss.oauth['scope'].split() if s != 'openid')}</div>"
         f"<ul class='m-0 mt-2 flex list-none flex-col gap-1 p-0 text-[.74rem] leading-snug text-ink-2'>{can}{cannot}</ul></div>")


def rail() -> None:
    with st.container(key="suggest"):
        show(card_head("추천 질문", "fa-lightbulb", tone="hazard"))
        for q in QUICK[ss.user["role"]]:
            if st.button(q, key=f"q-{q}", width="stretch"):
                ss.pending = q
    show("<div class='cr-card p-4'>" + card_head("답변 경로 표지판", "fa-traffic-light", tone="night")
         + "".join(f"<div class='flex items-start gap-2.5 py-1.5'>{route_sign(k, 26)}<div class='text-[.76rem] leading-snug text-sub'>"
                   f"<b class='text-ink'>{k_label}</b> · {esc(d)}</div></div>"
                   for (k, d), k_label in zip(ROUTES, ("검색", "그래프", "계산 도구", "정책")))
         + "</div>")
    show(f"<div class='relative overflow-hidden rounded-2xl bg-asphalt p-4'><img src='{unsplash('tools', 600, 300)}' alt='' "
         "class='absolute inset-0 block h-full w-full object-cover opacity-25'><div class='relative'>"
         f"<div class='flex items-center gap-2 text-[.86rem] font-extrabold text-hazard'>{icon('fa-triangle-exclamation')}고지 의무</div>"
         "<p class='mb-0 mt-1.5 text-[.76rem] leading-relaxed text-white/80'>사고·리콜·침수 이력은 고객에게 빠짐없이 서면 고지해야 해요. "
         "이력을 빼 달라는 요청은 버디가 고지 준칙을 인용해 멈춰요.</p></div></div>")


# ======================================================================= BAY 01 상담 데스크
CITE = re.compile(r"\[(\d+)\]")
VID = re.compile(r"(CP-\d{4})")


def fmt_answer(text: str) -> str:
    """'▸' 도구·그래프 결과 줄 · ※ 꼬리말 · [n] 인용 번호 · CP-0000 번호판을 구분해 그린다."""
    out = []
    for raw in text.splitlines():
        line = VID.sub(lambda m: plate(m.group(1)), CITE.sub(r"<sup>\1</sup>", html.escape(raw)))
        if raw.startswith("▸"):
            out.append(f"<span class='res'>{line}</span>")
        elif raw.startswith("※"):
            out.append(f"<span class='foot2'>{line}</span>")
        elif raw.strip():
            out.append(f"{line}<br>")
    return "<div class='ans'>" + "".join(out) + "</div>"


def sources_html(cites: list[dict]) -> str:
    rows = []
    for c in cites:
        m = c.get("meta") or {}
        where = (f"시트 {m['sheet']} · {m['row']}행" if "sheet" in m else f"슬라이드 {m['slide']}" if "slide" in m
                 else f"스캔 p{m['page']} · {m['ocr']} · 신뢰도 {m['confidence']}" if "ocr" in m else c["heading"])
        lock = pill("문단 권한", "stop", "fa-lock") if c.get("restricted") else ""
        via = {"graph": "그래프 경로", "tool": "도구 근거", "policy": "규정", "search": f"관련도 {c.get('rerank')}"}.get(c.get("via"), "")
        rows.append(f"<div class='flex gap-3 border-0 border-b border-dashed border-line py-3 last:border-b-0'>"
                    f"<span class='flex h-6 w-6 flex-none items-center justify-center rounded-lg bg-hwy-soft font-num text-[.8rem] font-bold text-hwy'>{c['n']}</span>"
                    f"<div class='min-w-0 flex-1'><div class='flex flex-wrap items-center gap-1.5 text-[.86rem] font-extrabold text-ink'>{esc(c['title'])}"
                    f"{pill(c['category'], 'outline')}{lock}</div>"
                    f"<div class='mt-0.5 text-[.72rem] text-muted'>{esc(where)} · <span class='font-mono'>{esc(c['chunk_id'])}</span> · {esc(via)}"
                    "</div>"
                    f"<div class='mt-1 text-[.8rem] leading-relaxed text-ink-2'>{esc(c['text'][:260])}</div></div></div>")
    return "".join(rows)


def render_result(meta: dict, answer: str) -> None:
    route = "cache" if meta.get("cached") else (meta.get("route") or "policy")
    show(f"<div class='mb-2 flex flex-wrap items-center gap-2'>{route_badge(route)}"
         f"<span class='font-num text-[.8rem] text-muted'>{meta.get('ms', '')}ms · {esc(meta.get('model', ''))}</span></div>")
    if meta.get("rewritten"):
        show(f"<div class='mb-2 inline-flex flex-wrap items-center gap-1.5 rounded-full border border-dashed border-line bg-white px-3 py-1 text-[.76rem] text-sub'>"
             f"{icon('fa-link', 'text-hwy')}대화 맥락으로 질문을 보완했어요 · <code>{esc(meta['rewritten'])}</code></div>")
    rt = meta.get("refusal_type")
    body = html.escape(answer).replace("\n", "<br>")
    if rt in ("conceal", "guarantee", "scope"):
        show(f"<div class='notice stop'>{route_sign('policy', 40)}<div><div class='ttl'>{esc(meta.get('refusal_title', ''))}</div>{body}</div></div>")
    elif rt == "no_evidence":
        show(f"<div class='notice warn'><span class='tri'>{icon('fa-exclamation')}</span><div><div class='ttl'>근거가 없어 답하지 않았어요</div>{body}</div></div>")
    else:
        show(fmt_answer(answer))
    if meta.get("citations"):
        with st.expander(f"근거 출처 {len(meta['citations'])}건", expanded=rt is None, icon=":material/format_quote:"):
            show(sources_html(meta["citations"]))
    if meta.get("cypher"):
        with st.expander("실행한 그래프 질의 (Text2Cypher)", icon=":material/account_tree:"):
            for q in meta["cypher"]:
                st.code(q["cypher"], language="cypher", wrap_lines=True)
    u = meta.get("usage")
    if u:
        show(f"<div class='mt-1 text-[.72rem] text-muted'>{icon('fa-coins')} 입력 {u['input_tokens']} · 출력 {u['output_tokens']} 토큰 · 비용 {u['cost_krw']}원 "
             f"(Gemini 사용 시 약 {u['cost_krw_if_gemini']}원)</div>")


def chat_page() -> None:
    board = st.container()
    q = st.chat_input("예: CP-1007 리콜 대상이야?")
    if ss.pending:
        q, ss.pending = ss.pending, None
    with board:
        if not ss.messages and not q:
            show("<div class='relative mb-4 overflow-hidden rounded-3xl bg-asphalt'>"
                 f"<img src='{unsplash('wrench', 1400, 520)}' alt='' class='absolute inset-0 block h-full w-full object-cover opacity-30'>"
                 "<div class='relative p-7 md:p-9'>"
                 f"{pill(ss.user['name'] + ' · ' + ROLE_KO.get(ss.user['role'], ''), 'glass', 'fa-id-card')}"
                 "<div class='cr-title mt-3 text-[1.6rem] text-white md:text-[2rem]'>무엇을 확인해 드릴까요?</div>"
                 "<p class='mb-0 mt-2 max-w-xl text-[.9rem] leading-relaxed text-white/75'>차량 번호(CP-0000)와 함께 물어보면 더 정확해요. "
                 "질문 유형에 따라 네 가지 경로 중 하나로 답하고, 모든 문장에 출처 번호를 달아요.</p></div><div class='cr-lane'></div></div>"
                 + route_cards("grid-cols-1 sm:grid-cols-2 2xl:grid-cols-4"))
        for m in ss.messages:
            with st.chat_message(m["role"], avatar=BOT_AVATAR if m["role"] == "assistant" else None):
                if m["role"] == "user":
                    st.markdown(m["content"])
                else:
                    render_result(m["meta"], m["content"])
        if q:
            ask(q)


def ask(q: str) -> None:
    ss.messages.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        gen, holder = stream_chat(q)
        box = st.empty()
        text = ""
        with st.spinner("권한 안의 문서를 검차 라인에 올리는 중…"):
            for piece in gen():
                text += piece
                box.markdown(f"<div class='ans'>{html.escape(text)}</div>", unsafe_allow_html=True)
        box.empty()
        if "error" in holder:
            ss.messages.pop()
            code, detail = holder["error"]
            show(callout("stop", f"답변을 받지 못했어요{f' · {code}' if code else ''}", esc(detail[:300])))
            return
        meta = holder.get("meta", {})
        render_result(meta, text)
    ss.messages.append({"role": "assistant", "content": text, "meta": meta})
    ss.last = meta

