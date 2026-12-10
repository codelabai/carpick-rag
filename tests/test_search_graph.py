"""Day030~038: 토큰화, 권한 사전 필터, 하이브리드·그래프 채널, 리랭킹, 그래프 스키마·Text2Cypher·실행기"""
import json

from app.config import ROOT
from app.graph.cypher import TEMPLATES, run, text2cypher, validate
from app.search.retriever import search
from app.search.textutil import tokens

SECRET_DOCS = {"counselor": {"CST-PURCHASE", "RULE-DEPREC", "EDU-PARTS", "QA-AUDIT"},
               "appraiser": {"CS-MANUAL", "CS-LOG", "QA-AUDIT"}}


def test_ids_are_single_tokens():
    t = tokens("CP-1003 RC-2025-014 리콜")
    assert "cp-1003" in t and "rc-2025-014" in t


def test_acl_prefilter_never_ranks_forbidden_chunks(index):
    golden = [json.loads(l) for l in (ROOT / "eval" / "golden.jsonl").read_text(encoding="utf-8").splitlines()]
    for role, secret in SECRET_DOCS.items():
        for g in golden:
            r = search(index, g["question"], role, k=10)
            assert not {h.chunk.doc_id for h in r["candidates"]} & secret, (role, g["question"])


def test_graph_channel_reaches_recall_notice(index):
    r = search(index, "CP-1003 리콜 공지", "counselor")
    by_id = {h.chunk.chunk_id: h for h in r["candidates"]}
    assert by_id["RCL-NOTICE#1.0"].graph_rank is not None  # 매물 → 차종 ← RC-2025-014, 2단계 관계로 도달
    assert by_id["LST-2027Q1#2.0"].bm25_rank is None and by_id["LST-2027Q1#2.0"].graph_rank == 1  # 그래프만 찾은 청크


def test_rerank_prefers_asked_vehicle(index):
    top = search(index, "CP-1007 고전압 배터리 상태", "counselor")["hits"][0]
    assert top.chunk.doc_id == "INS-CP1007"


def test_graph_schema_rejects_off_schema(index):
    g = index.graph
    s = g.stats()
    assert s["by_label"] == {"Vehicle": 20, "Model": 4, "Recall": 4, "Part": 9, "Maker": 3}
    reasons = {r["item"].get("type") or r["item"].get("label") for r in g.rejected}
    assert reasons == {"INTERESTED_IN", "Branch"}  # 고객·지점은 스키마 밖 — 개인정보를 그래프에 남기지 않는다
    assert all(e.evidence in index.by_id() for e in g.edges)  # 공유 ID: 모든 관계가 원문 청크로 이어진다


def test_text2cypher_intents():
    assert [i for i, *_ in text2cypher("CP-1003 리콜 대상이야?")] == ["vehicle_recalls", "vehicle_recalls_done"]
    assert text2cypher("리콜 미조치 매물")[0][0] == "pending_recalls"
    assert text2cypher("RC-2025-014 대상 매물")[0][0] == "recall_vehicles"
    assert text2cypher("브레이크 호스 리콜 대상 차종")[0][0] == "part_recalls"
    assert text2cypher("단순 변심 환불 조건은?") == []  # 관계 질문이 아니면 일반 검색으로


def test_pending_recalls_with_not_path(index):
    r = run(index.graph, TEMPLATES["pending_recalls"], role="counselor")
    assert [row["v.id"] for row in r.rows] == ["CP-1003", "CP-1007", "CP-1012", "CP-1013"]
    assert all(ev for ev in r.evidence)


def test_year_boundary(index):
    rows = run(index.graph, TEMPLATES["recall_vehicles"], {"rid": "RC-2026-007"}).rows
    assert {r["v.id"] for r in rows} == {"CP-1007", "CP-1011"}  # 2021년식 CP-1017, 2024년식은 대상 밖


def test_cypher_guard():
    assert validate("MATCH (v:Vehicle) DETACH DELETE v RETURN v.id LIMIT 1")
    assert validate("MATCH (c:Customer) RETURN c.name LIMIT 5")
    assert validate("MATCH (v:Vehicle) RETURN v.id")  # LIMIT 없음
    assert validate("MATCH (v:Vehicle) RETURN v.id LIMIT 500")
    assert not validate(TEMPLATES["pending_recalls"])


def test_graph_respects_role(index):
    assert index.graph.edges_for("counselor") and len(index.graph.edges_for("counselor")) == len(index.graph.edges)
    hidden = {e.evidence for e in index.graph.edges} - set(index.graph.visible)
    assert not hidden


def test_cypher_export(index):
    script = index.graph.to_cypher_script()
    assert script.count("MERGE (:Vehicle") == 20 and "RECALL_DONE {evidence:" in script
