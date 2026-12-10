"""도구(tool) 3종. (Day003 tool use 루프, Day023 ReAct, Day049 Tool 연동)

계산·조회는 LLM 이 하지 않고 도구가 한다. LLM 은 숫자를 지어내기 쉽지만 도구는 같은 입력에 늘 같은 값을 낸다.
도구도 권한을 지킨다: 근거 청크를 찾을 때 사용자 역할로 보이는 청크만 쓰고, 필요한 scope 가 없으면 실행하지 않는다.

- recall_check(vid)          : 그래프 2단계 질의로 매물의 리콜 대상 여부와 조치 여부 판정 (Text2Cypher 템플릿)
- estimate_depreciation(vid) : 감가 산정 기준(HWPX)·매물대장(XLSX)·제원(MD)으로 추정 시세 계산 — pricing:read 필요
- vehicle_profile(vid)       : 화면용 매물 카드(외판 상태·스캔 품질·리콜·정비 기록)
"""
from __future__ import annotations

import re

from ..graph.cypher import TEMPLATES, run
from ..ingest.index import Chunk, KnowledgeIndex

TOOL_SPECS = {  # LLM 에 tool 정의로 넘기는 형태(JSON Schema 축약). 모의 모드에서는 규칙 플래너가 고른다.
    "recall_check": {"description": "매물ID 로 리콜 대상 여부와 조치 완료 여부를 조회한다",
                     "parameters": {"vid": "매물ID (예: CP-1003)"}, "scope": "kb:read"},
    "estimate_depreciation": {"description": "감가 산정 기준으로 매물의 추정 시세를 계산한다",
                              "parameters": {"vid": "매물ID"}, "scope": "pricing:read"},
}
BASE_YEAR = 2027


def _cells(text: str) -> dict:
    return dict(p.split(": ", 1) for p in text.split(" / ") if ": " in p)


def _find(index: KnowledgeIndex, role: str, doc_id: str, pred) -> Chunk | None:
    return next((c for c in index.chunks if c.doc_id == doc_id and c.visible_to(role) and pred(c)), None)


def listing_row(index: KnowledgeIndex, vid: str, role: str) -> Chunk | None:
    return _find(index, role, "LST-2027Q1", lambda c: f"매물ID: {vid} " in c.text + " ")


# ---------------------------------------------------------------- 리콜 조회
def recall_check(index: KnowledgeIndex, vid: str, role: str) -> dict:
    applicable = run(index.graph, TEMPLATES["vehicle_recalls"], {"vid": vid}, role)
    done = run(index.graph, TEMPLATES["vehicle_recalls_done"], {"vid": vid}, role)
    done_ids = {r["r.id"] for r in done.rows}
    items = []
    for row, ev, path in zip(applicable.rows, applicable.evidence, applicable.paths):
        rid = row["r.id"]
        d_ev = next((e for r, e in zip(done.rows, done.evidence) if r["r.id"] == rid), [])
        items.append({"recall": rid, "part": row["r.part"], "model": row["m.name"], "year": row["v.year"],
                      "done": rid in done_ids, "evidence": ev + d_ev, "path": path})
    return {"vid": vid, "items": items, "queries": [applicable.cypher, done.cypher],
            "evidence": sorted({e for it in items for e in it["evidence"]})}


# ---------------------------------------------------------------- 감가 계산
def estimate_depreciation(index: KnowledgeIndex, vid: str, role: str, scopes: set[str] | None = None) -> dict:
    if scopes is not None and "pricing:read" not in scopes:
        return {"error": "scope", "need": "pricing:read"}
    row = listing_row(index, vid, role)
    if not row:
        return {"error": "not_found"}
    cells = _cells(row.text)
    model, year, km, accident = cells["모델"], int(cells["연식"]), int(cells["주행거리(km)"]), cells["사고판정"]
    spec = _find(index, role, "SPEC-MODELS", lambda c: c.heading == model and "신차가" in c.text)
    age = BASE_YEAR - year
    age_key = f"{age}년" if age < 6 else "6년 이상"
    residual = _find(index, role, "RULE-DEPREC", lambda c: c.heading == f"잔존율 표 — {age_key}")
    km_rule = _find(index, role, "RULE-DEPREC", lambda c: c.heading.startswith("제3조"))
    acc_rule = _find(index, role, "RULE-DEPREC", lambda c: c.heading == f"사고판정 표 — {accident}")
    if not (spec and residual and km_rule and acc_rule):
        return {"error": "permission"}  # 감가 기준 문서를 볼 수 없는 역할 — 계산하지 않는다
    new_price = int(re.search(r"신차가는 ([\d,]+)만 원", spec.text).group(1).replace(",", ""))
    rate = int(re.search(r"잔존율: (\d+)%", residual.text).group(1)) / 100
    acc_rate = int(re.search(r"감가율: (\d+)%", acc_rule.text).group(1)) / 100
    base = round(new_price * rate)
    excess = km - 15000 * age
    km_steps = max(excess, 0) // 10000
    km_cut = round(base * 0.02 * km_steps)
    acc_cut = round(base * acc_rate)
    estimate = base - km_cut - acc_cut
    recalls = recall_check(index, vid, role)
    pending = [it for it in recalls["items"] if not it["done"]]
    rule5 = _find(index, role, "RULE-DEPREC", lambda c: c.heading.startswith("제5조")) if pending else None
    steps = [
        {"label": "기준가", "formula": f"신차가 {new_price:,}만 원 x 잔존율 {rate:.0%} (경과 {age}년)", "value": base,
         "evidence": [spec.chunk_id, residual.chunk_id]},
        {"label": "주행거리 감가", "formula": f"초과 {max(excess, 0):,}km → 1만km 단위 {km_steps}회 x 2%", "value": -km_cut,
         "evidence": [row.chunk_id, km_rule.chunk_id]},
        {"label": "사고 감가", "formula": f"{accident} {acc_rate:.0%}", "value": -acc_cut, "evidence": [acc_rule.chunk_id]},
    ]
    return {"vid": vid, "model": model, "year": year, "km": km, "accident": accident, "listing_price": int(cells["판매가(만원)"]),
            "base": base, "estimate": estimate, "steps": steps, "pending_recalls": [p["recall"] for p in pending],
            "hold": bool(pending), "evidence": sorted({e for s in steps for e in s["evidence"]} |
                                                       ({rule5.chunk_id} if rule5 else set()) |
                                                       ({e for p in pending for e in p["evidence"]}))}


# ---------------------------------------------------------------- 매물 카드
PANEL_RE = re.compile(r"교.?\(X\):\s*([^.]*)\.\s*판금·용접\(W\):\s*([^.]*)\.")


def _split(v: str) -> list[str]:
    return [] if not v or v.strip() in ("없음", "") else [x.strip() for x in v.split(",") if x.strip()]


def vehicle_profile(index: KnowledgeIndex, vid: str, role: str) -> dict | None:
    row = listing_row(index, vid, role)
    if not row:
        return None
    cells = _cells(row.text)
    replaced, repaired, source = _split(cells.get("교환 부위", "")), _split(cells.get("판금 부위", "")), "매물대장"
    scan = [c for c in index.chunks if c.doc_id == f"INS-{vid.replace('-', '')}" and c.visible_to(role)]
    for c in scan:  # 성능점검기록부가 있으면 그 기록이 우선이다(원본 증빙)
        if m := PANEL_RE.search(c.text):
            replaced, repaired, source = _split(m.group(1)), _split(m.group(2)), "성능·상태점검기록부"
    doc = index.docs.get(f"INS-{vid.replace('-', '')}")
    maint = [c.text for c in index.chunks if c.doc_id == "MNT-HISTORY" and vid in c.heading and c.visible_to(role)]
    return {"vid": vid, "cells": cells, "replaced": replaced, "repaired": repaired, "panel_source": source,
            "scan": (doc.ocr if doc and doc.visible_to(role) else None), "recalls": recall_check(index, vid, role),
            "maintenance": maint, "listing_chunk": row.chunk_id}
