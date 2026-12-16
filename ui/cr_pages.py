"""본 화면의 BAY 페이지 — 02 매물 점검(검차 리프트) · 03 관계 그래프 · 04 지식 창고 · 05 검색 과정 · 06 품질·감사."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from cr_client import DEMO, DEMO_PASSWORD, ROLE_KO, api, detail_of, ss, step_up
from cr_components import (ROUTES, callout, car_svg, card_head, conf_bar, empty_state, esc, fmt_badge, icon, kpi, kpis, limit_sign, pill,
                           plate, route_badge, scope_chip, show, speedo, tbl)

GRAPH_EXAMPLES = ["리콜 미조치 매물", "RC-2025-014 대상 매물", "브레이크 호스 리콜 대상 차종", "스텔라EV 주요 부품", "라온 매물 목록"]
CYPHER_SAMPLES = ["MATCH (m:Model)<-[:AFFECTS]-(r:Recall) RETURN m.name, r.id, r.part LIMIT 10",
                  "MATCH (v:Vehicle) DETACH DELETE v RETURN v.id LIMIT 1",
                  "MATCH (c:Customer)-[:INTERESTED_IN]->(v:Vehicle) RETURN v.id LIMIT 5",
                  "MATCH (v:Vehicle) RETURN v.id"]


# ======================================================================= BAY 02 매물 점검
def vehicle_page() -> None:
    rows = api("GET", "/vehicles").json()["vehicles"]
    if not rows:
        show(empty_state("fa-car-side", "열람할 수 있는 매물이 없어요"))
        return
    df = pd.DataFrame(rows).set_index("매물ID", drop=False)
    ids = df["매물ID"].tolist()
    with st.container(key="pick"):
        a, b = st.columns([1.4, 3], vertical_alignment="center")
        vid = a.selectbox("매물 선택", ids, index=ids.index("CP-1003") if "CP-1003" in ids else 0,
                          format_func=lambda v: f"{v} · {df.loc[v, '모델']} {df.loc[v, '연식']}년식", label_visibility="collapsed")
        show(f"<div class='flex flex-wrap items-center gap-2 text-[.8rem] text-sub'>{icon('fa-car-on', 'text-hwy')}"
             f"리프트에 올릴 매물을 고르세요 · 매물 {len(ids)}대 · 차체 상태는 성능·상태점검기록부가 있으면 그 기록이 우선이에요</div>", b)
    prof = api("GET", f"/vehicles/{vid}").json()
    c = prof["cells"]
    pending = [it for it in prof["recalls"]["items"] if not it["done"]]
    scan = prof.get("scan") or {}
    acc = str(c["사고판정"])
    badges = (pill(f"사고판정 {acc}", "hwy" if acc in ("무사고", "없음") else "hazard", dot=True)
              + (pill(f"리콜 미조치 {len(pending)}건", "hazard", "fa-triangle-exclamation") if pending else pill("리콜 해당 없음·조치 완료", "hwy", "fa-circle-check"))
              + (pill("스캔 검토 대기", "stop", "fa-file-image") if scan.get("review") else ""))
    specs = [("연식", f"{c['연식']}년식"), ("주행거리", f"{int(c['주행거리(km)']):,}km"), ("연료", c["연료"]),
             ("교환 부위", f"{len(prof['replaced'])}곳"), ("판금 부위", f"{len(prof['repaired'])}곳"), ("지점", c["지점"])]
    show("<div class='cr-card mb-4 overflow-hidden p-0'><div class='cr-hazard'></div><div class='flex flex-wrap items-start justify-between gap-5 p-5'>"
         f"<div class='min-w-0'>{plate(vid, 'lg')}<div class='cr-title mt-3 text-[1.7rem]'>{esc(c['모델'])}</div>"
         f"<div class='mt-2 flex flex-wrap gap-1.5'>{badges}</div></div>"
         f"<div class='text-right'><div class='text-[.74rem] font-bold text-muted'>판매가</div>"
         f"<div class='font-num text-[2.2rem] font-bold leading-none text-ink'>{int(c['판매가(만원)']):,}<span class='ml-1 text-[1rem] text-sub'>만 원</span></div></div></div>"
         "<div class='grid grid-cols-2 gap-px border-0 border-t border-solid border-line bg-line sm:grid-cols-3 xl:grid-cols-6'>"
         + "".join(f"<div class='bg-white px-5 py-3'><div class='text-[.7rem] font-bold text-muted'>{k}</div><div class='font-num text-[1.15rem] font-bold text-ink'>{esc(v)}</div></div>"
                   for k, v in specs) + "</div></div>")
    left, right = st.columns([1, 1.45], gap="medium")
    with left, st.container(key="card_lift"):
        show(card_head("검차 리프트 · 외판 상태", "fa-car-side", pill(prof["panel_source"], "outline"), "night")
             + f"<div class='flex justify-center'>{car_svg(prof['replaced'], prof['repaired'], 250)}</div>"
             "<div class='mt-3 flex flex-wrap justify-center gap-3 text-[.76rem] text-sub'>"
             "<span class='inline-flex items-center gap-1.5'><i class='inline-block h-3 w-3 rounded bg-stop'></i>교환(X)</span>"
             "<span class='inline-flex items-center gap-1.5'><i class='inline-block h-3 w-3 rounded bg-hazard'></i>판금(W)</span>"
             "<span class='inline-flex items-center gap-1.5'><i class='inline-block h-3 w-3 rounded border border-solid border-line bg-white'></i>이상 없음</span></div>")
    with right:
        items = prof["recalls"]["items"]
        show("<div class='cr-card mb-3'>" + card_head("리콜", "fa-triangle-exclamation", pill("그래프: 매물 → 차종 ← 리콜", "outline"), "hazard") + (
            "".join(f"<div class='mb-2 flex items-start gap-3 rounded-xl p-3 {'bg-hwy-soft' if it['done'] else 'bg-hazard-soft'}'>"
                    f"{icon('fa-circle-check text-hwy' if it['done'] else 'fa-triangle-exclamation text-hazard-dark', 'mt-0.5 text-lg')}"
                    f"<div class='min-w-0 text-[.84rem] text-ink-2'><b class='font-mono text-ink'>{esc(it['recall'])}</b> {esc(it['part'])} · "
                    f"<b class='{'text-hwy' if it['done'] else 'text-stop'}'>{'조치 완료' if it['done'] else '미조치'}</b>"
                    f"{'' if it['done'] else ' — 계약 전 서면 고지 필요'}<div class='mt-0.5 text-[.72rem] text-muted'>근거 {esc(', '.join(it['evidence']))}</div></div></div>"
                    for it in items) or "<div class='text-[.84rem] text-sub'>리콜 공지의 대상 차종·연식에 해당하지 않아요.</div>") + "</div>")
        if scan:
            show("<div class='cr-card mb-3'>" + card_head("점검기록부 스캔 품질", "fa-file-image", pill("OCR 신뢰도 · 기준선 0.85", "outline"), "grape")
                 + "".join(conf_bar(p["page"], p["method"], p["confidence"]) for p in scan.get("pages", []))
                 + (f"<div class='mt-2 text-[.78rem] font-bold text-stop'>{icon('fa-hand')} p{', p'.join(map(str, scan['review']))} 은(는) 사람 검토 전까지 검색에서 제외돼요</div>"
                    if scan.get("review") else "") + "</div>")
        if prof["maintenance"]:
            show("<div class='cr-card'>" + card_head("정비 이력", "fa-oil-can", tone="flare")
                 + "".join(f"<div class='relative border-0 border-l-2 border-solid border-line py-1.5 pl-4 text-[.82rem] text-ink-2'>"
                           f"<i class='absolute -left-[5px] top-3 h-2 w-2 rounded-full bg-flare'></i>{esc(m)}</div>" for m in prof["maintenance"]) + "</div>")
    g1, g2 = st.columns([1.45, 1], gap="medium")
    with g1, st.container(key="card_vgraph"):
        show(card_head("관계 그래프", "fa-diagram-project", pill("이 매물에서 2단계", "outline")))
        st.graphviz_chart(prof["graph_dot"], width="stretch")
    with g2, st.container(key="card_quote"):
        show(card_head("추정 시세 계산", "fa-calculator", scope_chip("pricing:read"), "flare")
             + "<p class='mb-3 mt-0 text-[.8rem] leading-relaxed text-sub'>감가 산정 기준(HWPX)대로 도구가 계산해요. 모델은 숫자를 만들지 않아요.</p>")
        dep = ss.setdefault("dep", {})
        if st.button("추정 시세 계산", key=f"dep-{vid}", type="primary", width="stretch", icon=":material/calculate:"):
            r = api("GET", f"/tools/depreciation/{vid}")
            dep[vid] = (r.status_code, r.json() if r.status_code == 200 else detail_of(r))
        if vid in dep:
            code, d = dep[vid]
            if code == 200:
                lines = "".join(f"<div class='flex items-start justify-between gap-3 border-0 border-b border-dashed border-line py-2'>"
                                f"<div class='text-[.8rem] text-ink-2'>{esc(s['label'])}<div><code>{esc(s['formula'])}</code></div></div>"
                                f"<b class='font-num text-[1.05rem] {'text-stop' if s['value'] < 0 else 'text-ink'}'>{s['value']:+,}만 원</b></div>" for s in d["steps"])
                hold = (callout("warn", "매입가 확정 보류", f"리콜 미조치({esc(', '.join(d['pending_recalls']))}) — 조치 전 확정 보류 (감가 기준 제5조)") if d["hold"] else "")
                show(f"{lines}<div class='mt-3 flex items-end justify-between rounded-xl bg-asphalt p-4'><span class='text-[.74rem] text-white/60'>추정 시세 · 판매가 {d['listing_price']:,}만 원</span>"
                     f"<b class='font-num text-[1.9rem] leading-none text-hazard'>{d['estimate']:,}<span class='ml-1 text-[.9rem] text-white/70'>만 원</span></b></div>{hold}")
            else:
                show(callout("stop", f"{code} · 계산할 수 없어요", f"{esc(d)}<div class='mt-1 text-[.74rem] text-sub'>상담원 역할은 인가 서버의 scope 상한에 pricing:read 가 없어 권한 상승도 불가해요.</div>"))


# ======================================================================= BAY 03 관계 그래프
def graph_page() -> None:
    with st.container(key="card_gq"):
        show(card_head("자연어로 그래프 질의", "fa-diagram-project", pill("Text2Cypher → 읽기 전용 검사 → 실행", "outline")))
        pick = st.pills("예시 질문", GRAPH_EXAMPLES, default=GRAPH_EXAMPLES[0], label_visibility="collapsed")
        q = st.text_input("그래프 질문", pick or GRAPH_EXAMPLES[0], label_visibility="collapsed", icon=":material/search:")
    if q not in ss.gq:  # /graph/query 는 토큰 버킷을 쓴다 — 같은 질문은 화면을 다시 그려도 다시 부르지 않는다
        r = api("POST", "/graph/query", json={"question": q})
        if r.status_code != 200:
            show(callout("stop", f"그래프 질의 실패 · {r.status_code}", esc(detail_of(r))))
            return
        ss.gq[q] = r.json()
    res = ss.gq[q]
    if not res["matched"]:
        show(callout("info", "관계 질문 유형이 아니에요", "그래프 질의를 만들지 않았어요. 상담 데스크에서는 일반 검색 경로로 답해요."))
    g1, g2 = st.columns([1.1, 1], gap="medium")
    with g1, st.container(key="card_gviz"):
        show(card_head("결과 그래프", "fa-diagram-project", pill("노란 테두리 = 질의 결과", "hazard")))
        st.graphviz_chart(res["dot"], width="stretch")
    with g2, st.container(key="card_gcy"):
        show(card_head("생성된 Cypher", "fa-code", tone="night"))
        for qq in res["queries"]:
            show(route_badge("graph") + f" <span class='text-[.8rem] font-bold text-ink'>{esc(qq['intent'])}</span>")
            st.code(qq["cypher"] + (f"\n// params: {json.dumps(qq['params'], ensure_ascii=False)}" if qq["params"] else ""), language="cypher", wrap_lines=True)
            if qq["rows"]:
                st.dataframe(pd.DataFrame(qq["rows"]).assign(근거=[", ".join(e) for e in qq["evidence"]]), hide_index=True, width="stretch")
            elif qq["error"]:
                show(callout("stop", "실행 오류", esc(qq["error"])))
    with st.expander("Cypher 콘솔 — 직접 실행 (읽기 전용 검사 시연)", icon=":material/terminal:"):
        sample = st.selectbox("예시", CYPHER_SAMPLES)
        cy = st.text_area("Cypher", sample, height=80)
        if st.button("실행", type="primary", icon=":material/play_arrow:"):
            r = api("POST", "/graph/cypher", json={"cypher": cy})
            ss.cy_result = r.json() if r.status_code == 200 else {"error": detail_of(r), "rows": []}
        out = ss.get("cy_result")
        if out:
            if out["error"]:
                show(callout("stop", "실행 거부", esc(out["error"])))
            else:
                st.dataframe(pd.DataFrame(out["rows"]), hide_index=True, width="stretch")
    ov = api("GET", "/graph/overview").json()
    with st.expander(f"그래프 스키마와 추출 검증 — 노드 {ov['stats']['nodes']} · 관계 {ov['stats']['edges']} · 버린 항목 {ov['stats']['rejected']}",
                     icon=":material/schema:"):
        st.markdown("`(Vehicle)-[:IS_MODEL]->(Model)-[:MADE_BY]->(Maker)` · `(Model)-[:HAS_PART]->(Part)` · "
                    "`(Recall)-[:AFFECTS]->(Model)` · `(Recall)-[:TARGETS]->(Part)` · `(Vehicle)-[:RECALL_DONE]->(Recall)`")
        st.dataframe(pd.DataFrame([{"항목": json.dumps(r["item"], ensure_ascii=False)[:90], "청크": r["chunk"], "버린 이유": r["reason"][:60]}
                                   for r in ov["rejected"]]), hide_index=True, width="stretch")
        st.download_button("Neo4j 용 MERGE 스크립트 받기 (.cypher)", api("GET", "/graph/export.cypher").text, file_name="carpick_graph.cypher",
                           icon=":material/download:")


# ======================================================================= BAY 04 지식 창고
def docs_page() -> None:
    d = api("GET", "/documents").json()
    docs = d["documents"]
    show(kpis([kpi("fa-warehouse", "열람 가능 문서", f"{d['visible']} / {d['total_in_system']}", f"{ROLE_KO.get(ss.user['role'], '')} 역할 기준", "hwy"),
               kpi("fa-layer-group", "열람 가능 청크", f"{sum(x['visible_chunks'] for x in docs)}", "권한 필터 후 검색 후보", "cobalt"),
               kpi("fa-lock", "문단 권한 청크", f"{sum(x['restricted_chunks'] for x in docs)}", "문서 안에서 역할을 더 좁힌 문단", "stop"),
               kpi("fa-mask", "가린 개인정보", f"{sum(sum(x['masked'].values()) for x in docs)}건", "색인 전 마스킹", "grape")]))
    cats = sorted({x["category"] for x in docs})
    a, b = st.columns([3, 1.4], vertical_alignment="bottom")
    with a:
        pick = st.pills("분류", ["전체", *cats], default="전체", key="doc_cat", label_visibility="collapsed")
    with b:
        kw = st.text_input("문서 검색", placeholder="제목으로 찾기", key="doc_kw", label_visibility="collapsed", icon=":material/search:")
    shown = [x for x in docs if (pick in (None, "전체") or x["category"] == pick) and (kw or "").strip().lower() in x["title"].lower()]
    if not shown:
        show(empty_state("fa-warehouse", "조건에 맞는 문서가 없어요", "분류나 검색어를 바꿔 보세요."))
        return
    cards = []
    for x in shown:
        tags = [pill(ROLE_KO.get(r, r), "outline") for r in x["roles"]]
        if x["restricted_chunks"]:
            tags.append(pill(f"문단 권한 {x['restricted_chunks']}", "stop", "fa-lock"))
        if x["masked"]:
            tags.append(pill("가림 " + ", ".join(f"{k} {v}" for k, v in x["masked"].items()), "grape", "fa-mask"))
        if x.get("image_notes"):
            tags.append(pill(f"이미지 설명 필요 {x['image_notes']}", "hazard", "fa-image"))
        ocr = x.get("ocr") or {}
        bars = "".join(conf_bar(p["page"], p["method"], p["confidence"]) for p in ocr.get("pages", []))
        cards.append(f"<div class='cr-card flex flex-col p-4 transition hover:-translate-y-0.5 hover:shadow-lift'>"
                     f"<div class='flex items-center justify-between gap-2'>{fmt_badge(x['format'])}{pill(x['category'], 'outline')}</div>"
                     f"<div class='mt-3 text-[1rem] font-extrabold leading-snug text-ink'>{esc(x['title'])}</div>"
                     f"<div class='mt-1 font-num text-[.8rem] text-muted'>{esc(x['date'])} · 청크 {x['visible_chunks']} / {x['chunks']} · <span class='font-mono'>{esc(x['doc_id'])}</span></div>"
                     f"<p class='mb-0 mt-2 line-clamp-2 text-[.8rem] leading-relaxed text-sub'>{esc(x['preview'][:140])}</p>"
                     + (f"<div class='mt-2 rounded-xl bg-paper px-3 py-1'>{bars}</div>" if bars else "")
                     + f"<div class='mt-auto flex flex-wrap gap-1 pt-3'>{''.join(tags)}</div></div>")
    show(f"<div class='grid grid-cols-1 gap-3 md:grid-cols-2 2xl:grid-cols-3'>{''.join(cards)}</div>")


# ======================================================================= BAY 05 검색 과정
def trace_page() -> None:
    meta = ss.last
    if not meta:
        show(empty_state("fa-route", "아직 안내할 경로가 없어요", "상담 데스크에서 질문하면 그 질문이 지나간 경로(생각 → 행동 → 관찰)가 여기에 표시돼요."))
        show("<div class='mt-4'>" + "".join(
            f"<div class='mb-2 flex items-start gap-3 rounded-xl bg-white p-3 ring-1 ring-inset ring-line'>{route_badge(k)}<span class='text-[.8rem] text-sub'>{esc(dsc)}</span></div>"
            for k, dsc in ROUTES) + "</div>")
        return
    steps = meta["trace"]["steps"]
    route = "cache" if meta.get("cached") else (meta.get("route") or "policy")
    node = "relative flex gap-4 pb-4"
    out = [f"<div class='{node}'><span class='cr-ico h-10 w-10 bg-hwy text-white'>{icon('fa-car-on')}</span><div class='cr-card flex-1 p-3.5'>"
           f"<div class='text-[.7rem] font-bold uppercase tracking-widest text-muted'>출발 · 질문</div><div class='font-bold text-ink'>{esc(meta['question'])}</div>"
           + (f"<div class='mt-1 text-[.76rem] text-sub'>대화 맥락 보완 → <code>{esc(meta['rewritten'])}</code></div>" if meta.get("rewritten") else "") + "</div></div>"]
    out += [f"<div class='{node}'><span class='cr-ico h-10 w-10 bg-white font-num text-[1rem] font-bold text-ink ring-2 ring-inset ring-hazard'>{i}</span>"
            f"<div class='cr-card flex-1 p-3.5 text-[.84rem] leading-relaxed text-ink-2'><div class='text-[.7rem] font-bold uppercase tracking-widest text-muted'>경유지 {i} / {len(steps)}</div>"
            f"<div><b class='mr-1.5 text-[.72rem] text-hwy'>생각</b>{esc(s['thought'])}</div>"
            f"<div><b class='mr-1.5 text-[.72rem] text-cobalt'>행동</b><code>{esc(s['action'])}</code></div>"
            f"<div><b class='mr-1.5 text-[.72rem] text-grape'>관찰</b>{esc(s['observation'])}</div></div></div>" for i, s in enumerate(steps, 1)]
    out.append(f"<div class='relative flex gap-4'><span class='cr-ico h-10 w-10 bg-asphalt text-hazard'>{icon('fa-flag-checkered')}</span>"
               f"<div class='cr-card flex flex-1 flex-wrap items-center gap-2 p-3.5'><span class='text-[.7rem] font-bold uppercase tracking-widest text-muted'>도착 · 답변</span>"
               f"{route_badge(route)}<span class='font-num text-[.8rem] text-muted'>{meta.get('ms', '')}ms</span></div></div>")
    left, right = st.columns([1, 1.25], gap="large")
    with left:
        show("<div class='mb-3 text-[1rem] font-extrabold text-ink'>경로 안내</div>" + "".join(out))
    with right:
        cands = meta["trace"].get("candidates")
        if cands:
            with st.container(key="card_cands"):
                show(card_head(f"검색 후보 {len(cands)}개", "fa-ranking-star",
                               pill(f"권한 필터 후 {meta['trace']['allowed_chunks']}청크 → 3채널 RRF → 리랭킹", "outline", "fa-filter"), "cobalt"))
                before = {cid: i for i, cid in enumerate(meta["trace"]["before_rerank"], 1)}

                def dash(x):
                    return "–" if x is None else x
                st.dataframe(pd.DataFrame([{"최종": i, "RRF": dash(before.get(c["chunk_id"])), "BM25": dash(c["bm25_rank"]), "벡터": dash(c["vector_rank"]),
                                            "그래프": dash(c["graph_rank"]), "리랭크": c["rerank"], "청크": c["chunk_id"], "제목": c["heading"][:24]}
                                           for i, c in enumerate(cands, 1)]), hide_index=True, width="stretch", height=390)
                st.caption("빈 칸은 그 채널 상위 10위 밖이라는 뜻이에요. 그래프 칸만 채워진 청크는 키워드·의미 검색이 놓친 것을 관계로 찾은 경우예요.")
        if meta.get("tool"):
            with st.container(key="card_tool"):
                show(card_head("도구 호출 결과", "fa-calculator", tone="flare"))
                st.json(meta["tool"], expanded=2)
        if meta.get("issues"):
            show(callout("warn", "인용 검증 이슈", esc(" / ".join(meta["issues"]))))
        if not cands and not meta.get("tool"):
            show(callout("info", f"{'정책' if route == 'policy' else '그래프'} 경로는 검색 후보가 없어요",
                         "그래프 경로는 Text2Cypher 결과가, 정책 경로는 규정 조항이 근거예요. 상담 데스크 답변의 '근거 출처'에서 확인하세요."))


# ======================================================================= BAY 06 품질·감사
def quality_page() -> None:
    r = api("GET", "/eval/report")
    if r.status_code != 200:
        show(callout("info", "평가 리포트가 없어요", "<code>python -m eval.run_eval</code> 을 실행하면 생겨요."))
    else:
        rep = r.json()
        s, c = rep["summary"], rep["compare"]
        gate_ok = s["quality_gate"]["all_pass"]
        show(kpis([kpi("fa-flag-checkered", "골든셋", f"{s['passed']} / {s['golden_size']}", "정상·다단계·근거없음·권한·형식", "hwy"),
                   kpi("", "품질 게이트", "통과" if gate_ok else "미달", "Ragas 4지표 모두 0.85 이상", visual=limit_sign("85", 48)),
                   kpi("fa-eye-slash", "권한 밖 정보 유출", f"{s['leak_count']}건", "역할별 탐침 질문 검사", "stop"),
                   kpi("fa-bolt", "응답 지연 p95", f"{s['latency_ms']['p95']}ms", f"모의 모델 · {esc(s['generated_at'][:10])}", "cobalt")]))
        show("<div class='mb-4 grid grid-cols-2 gap-3 xl:grid-cols-4'>" + "".join(
            speedo(lbl, s[k]) for k, lbl in (("faithfulness", "Faithfulness"), ("answer_relevancy", "Answer relevancy"),
                                             ("context_precision", "Context precision"), ("context_recall", "Context recall"))) + "</div>")
        with st.container(key="card_cmp"):
            show(card_head("비교 실험", "fa-flask", pill("Day028 · 030 · 032 · 038 · 042", "outline"), "grape"))
            t1, t2, t3, t4 = st.tabs(["검색 방식", "임베딩·리랭킹", "청킹", "GraphRAG 판단"])
            t1.dataframe(pd.DataFrame(c["retrieval"]).T, width="stretch")
            t2.dataframe(pd.DataFrame(c["embedding"]).T, width="stretch")
            t2.caption(f"리랭킹 MRR (Day032) {c['rerank']['before']} → {c['rerank']['after']} · 바꿔 말한 질문 8개 기준 임베딩 비교(Day030)")
            t3.dataframe(pd.DataFrame(c["chunking"]).T, width="stretch")
            gr = c["graphrag"]
            t4.dataframe(pd.DataFrame(gr["recall"]).T.rename(columns={"vector": "벡터·BM25만", "graph": "+그래프"}), width="stretch")
            t4.caption(("도입 권장 · " if gr["decision"]["use"] else "보류 · ") + " / ".join(gr["decision"]["reasons"]))
        cal = rep["calibration"]
        with st.container(key="card_cost"):
            show(card_head("비용과 평가자 보정", "fa-coins", pill("Day039 · Day042", "outline"), "flare")
                 + f"<p class='mb-3 mt-0 text-[.8rem] leading-relaxed text-sub'>사람 평가자 2명 kappa {cal['human_kappa']} · 모의 judge 기준값 "
                 f"{cal['best_threshold']}에서 사람 라벨과 kappa <b class='text-ink'>{cal['judge_kappa']}</b> · 평가 질문의 프롬프트 예시 중복 "
                 f"{len(rep['eval_leakage'])}건 · 질문당 원가와 월 3,000건 추정(원)</p>")
            st.dataframe(pd.DataFrame(c["cost"]).T.rename(columns={"per_q": "질문당", "monthly": "월", "monthly_cached": "캐시 30% 적중"}), width="stretch")
            with st.expander("문항별 결과", icon=":material/table_rows:"):
                st.dataframe(pd.DataFrame([{k: row.get(k) for k in ("id", "category", "role", "question", "route", "refused", "pass")}
                                           for row in rep["rows"]]), hide_index=True, width="stretch")
    audit_card()


def audit_card() -> None:
    with st.container(key="card_audit"):
        show(card_head("대화 감사 로그", "fa-user-shield", scope_chip("audit:read"), "grape")
             + "<p class='mb-3 mt-0 text-[.8rem] leading-relaxed text-sub'>최소 권한 원칙: 로그인 때는 받지 않은 권한이에요. 필요할 때 인가 서버에 다시 요청해요(step-up). "
             "품질감사 역할만 scope 상한에 audit:read 가 있어요.</p>")
        if st.button("감사 로그 열기", icon=":material/lock_open:"):
            ss.audit_try = True
        if not ss.audit_try:
            return
        r = api("GET", "/audit/conversations")
        if r.status_code == 200:
            show(callout("ok", "열람 허용", "audit:read 권한으로 조회했어요."))
            act = pd.DataFrame(r.json()["activity"])
            if act.empty:
                show("<div class='text-[.8rem] text-sub'>아직 기록된 대화가 없어요.</div>")
            else:
                act["last_active"] = (pd.to_datetime(act["last_active"], unit="s", utc=True).dt.tz_convert("Asia/Seoul").dt.strftime("%m-%d %H:%M:%S"))
                st.dataframe(act.rename(columns={"user": "사용자", "turns": "대화 수", "refused": "거절", "recent_questions": "최근 질문",
                                                 "last_active": "마지막 활동(KST)"}), hide_index=True, width="stretch")
            auth_table(r.json().get("auth", []))
        elif r.status_code == 403:
            need = (r.json().get("detail") or {}).get("scope") or "audit:read"
            show(callout("stop", "권한이 더 필요해요 · 403 insufficient_scope",
                         f"필요한 scope: <code>{esc(need)}</code><div class='mt-1 break-all font-mono text-[.7rem] text-sub'>"
                         f"WWW-Authenticate: {esc(r.headers.get('www-authenticate', '')[:150])}…</div>"))
            extra = " ".join(sorted(set(need.split()) - set(ss.oauth["scope"].split()))) or need   # 이번에 더 받는 scope
            with st.form("stepup"):
                pw = st.text_input(f"비밀번호 다시 입력 — {extra} 권한 상승(10분 유효)", type="password",
                                   placeholder=f"시연 모드 비밀번호 {DEMO_PASSWORD}" if DEMO else "")
                sent = st.form_submit_button(f"권한 상승 ({extra})", type="primary", icon=":material/verified_user:")
            if sent and step_up(need, pw):
                st.rerun()
        else:
            show(callout("info", f"조회 실패 · {r.status_code}", esc(detail_of(r))))


AUTH_EVENT = {"login": ("로그인", "hwy"), "step_up": ("권한 상승", "grape"), "login_failed": ("실패", "flare"), "login_locked": ("잠금 중 시도", "stop")}


def auth_table(rows: list[dict]) -> None:
    """인가 서버가 남긴 로그인·권한 상승 기록(비밀번호·토큰은 남기지 않는다)."""
    show("<div class='mt-4 mb-1 text-[.86rem] font-bold text-ink'>로그인 · 권한 상승 기록 <span class='text-[.74rem] font-medium text-sub'>· 인가 서버</span></div>")
    if not rows:
        show("<div class='text-[.8rem] text-sub'>아직 기록이 없어요.</div>")
        return
    show(tbl(["시각", "아이디", "이벤트", "내용"], [
        [esc(x["ts"]), esc(x["user"]), pill(*AUTH_EVENT.get(x["event"], (x["event"], "gray"))),
         esc(x.get("scope", "")) + (pill("이번 실패로 잠김", "stop") if x.get("locked") else "")] for x in rows[:60]]))
