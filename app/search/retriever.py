"""하이브리드 검색 + 리랭킹 + 권한 필터. (Day031 Vector+BM25+Graph, Day032 리랭킹, Day033~034 권한)

순서가 핵심이다.
1) 권한 필터를 '가장 먼저' 적용한다. 순위를 매긴 뒤 거르면 점수·개수로 정보가 샐 수 있다.
2) BM25(코드·약어) · 벡터(비슷한 표현) · 그래프(사실 관계) 세 채널 순위를 RRF 로 합친다.
3) 상위 후보만 리랭커로 다시 정렬한다. 리랭커는 비싸므로 후보를 줄인 뒤에 쓴다.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import find_models, find_vehicles
from ..ingest.index import Chunk, KnowledgeIndex
from .embedding import cosine
from .textutil import bigrams, words

RRF_K = 60


@dataclass
class Hit:
    chunk: Chunk
    bm25_rank: int | None
    vector_rank: int | None
    graph_rank: int | None
    rrf: float
    rerank: float = 0.0

    def to_dict(self) -> dict:
        c = self.chunk
        return {"chunk_id": c.chunk_id, "doc_id": c.doc_id, "title": c.title, "heading": c.heading, "text": c.text,
                "category": c.category, "date": c.date, "kind": c.kind, "meta": c.meta, "restricted": c.restricted,
                "bm25_rank": self.bm25_rank, "vector_rank": self.vector_rank, "graph_rank": self.graph_rank,
                "rrf": round(self.rrf, 4), "rerank": round(self.rerank, 3)}


def graph_channel(index: KnowledgeIndex, query: str, allowed: set[int], role: str) -> dict[int, int]:
    """질문에 나온 엔티티(매물·차종·리콜·부품)에서 1단계 관계를 따라가 근거 청크를 순위로 돌려준다.

    관계의 evidence 는 벡터 인덱스와 같은 chunk_id 라 바로 연결된다(공유 ID).
    키워드도 의미도 아닌 '사실 관계'로 찾는 경로라서, 앞의 두 채널이 놓치는 청크를 끌어온다.
    예) 'CP-1003 리콜' → CP-1003 -IS_MODEL→ 한결 아리아 ←AFFECTS- RC-2025-014 : 리콜 공지 청크
    """
    if index.graph is None:
        return {}
    pos = {c.chunk_id: i for i, c in enumerate(index.chunks)}
    ranking: dict[int, int] = {}
    frontier = index.graph.find_entities_in(query)
    for hop in range(2):  # 2단계까지: 매물 → 차종 → 리콜
        nxt = []
        for ent in frontier:
            for e in index.graph.neighbors(ent, role):
                if hop and e.type == "IS_MODEL":  # 2단계에서 같은 차종의 '다른 매물'로 퍼지는 것은 잡음이다
                    continue
                i = pos.get(e.evidence)
                if i is not None and i in allowed and i not in ranking:
                    ranking[i] = len(ranking) + 1
                other = e.dst if e.src == ent else e.src
                if hop == 0 and other.startswith(("Model:", "Recall:")):
                    nxt.append(other)
        frontier = nxt
    return ranking


def rerank_score(query: str, chunk: Chunk, vec_sim: float) -> float:
    """가벼운 교차 점수 리랭커. 실제 서비스에서는 BGE-Reranker 같은 cross-encoder 로 바꾼다.

    = 0.55 x 질문 핵심어 포함 비율 + 0.20 x 벡터 유사도 + 0.25 x 엔티티 일치
    엔티티 일치: 질문의 매물ID·차종이 청크와 같으면 1, 다른 매물·차종 이야기면 0, 엔티티가 없으면 0.5(중립)
    """
    body = f"{chunk.title} {chunk.heading} {chunk.text}"
    q_words = [w for w in words(query) if len(w) >= 2]
    q_grams, b_grams = set(bigrams(query)), set(bigrams(body))
    word_hit = sum(1 for w in q_words if w in body.lower()) / max(len(q_words), 1)
    gram_hit = len(q_grams & b_grams) / max(len(q_grams), 1)
    coverage = 0.5 * word_hit + 0.5 * gram_hit
    q_ent = set(find_vehicles(query)) or set(find_models(query))
    c_ent = {e for e in chunk.entities if e.startswith("CP-")} if find_vehicles(query) else \
            {e for e in chunk.entities if e in set(find_models(body))}
    entity = 0.5 if not q_ent or not c_ent else (1.0 if q_ent & c_ent else 0.0)
    return 0.55 * coverage + 0.20 * max(vec_sim, 0.0) + 0.25 * entity


def search(index: KnowledgeIndex, query: str, role: str, k: int = 4, candidates: int = 10,
           use_graph: bool = True, use_rerank: bool = True) -> dict:
    allowed = [i for i, c in enumerate(index.chunks) if c.visible_to(role)]
    if not allowed:
        return {"hits": [], "candidates": [], "allowed": 0, "before_rerank": []}
    qv = index.embedder.embed(query)
    bm = sorted(((index.bm25.score(query, i), i) for i in allowed), reverse=True)
    vs = sorted(((cosine(qv, index.chunks[i].vector), i) for i in allowed), reverse=True)
    bm_rank = {i: r for r, (s, i) in enumerate(bm[:candidates], 1) if s > 0}
    vec_rank = {i: r for r, (_, i) in enumerate(vs[:candidates], 1)}
    vec_sim = {i: s for s, i in vs}
    g_rank = graph_channel(index, query, set(allowed), role) if use_graph else {}
    g_rank = {i: r for i, r in g_rank.items() if r <= candidates}
    fused: dict[int, float] = {}
    for ranks in (bm_rank, vec_rank, g_rank):
        for i, r in ranks.items():
            fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + r)
    pool = sorted(fused, key=fused.get, reverse=True)[:candidates]
    hits = [Hit(index.chunks[i], bm_rank.get(i), vec_rank.get(i), g_rank.get(i), fused[i]) for i in pool]
    before = [h.chunk.chunk_id for h in hits]
    for h, i in zip(hits, pool):
        h.rerank = rerank_score(query, h.chunk, vec_sim[i])
    if use_rerank:
        hits.sort(key=lambda h: h.rerank, reverse=True)
    return {"hits": hits[:k], "candidates": hits, "before_rerank": before, "allowed": len(allowed)}
