"""비교 실험 모음. 같은 골든셋으로 설계 선택지를 숫자로 비교한다.

- Day028 청킹 4종(fixed·recursive·semantic·parent-child) hit@1
- Day030 임베딩 3종(word·bigram·synonym) recall@k
- Day032 리랭킹 전후 MRR
- Day038 GraphRAG 사용 판단: 단일 홉·다단계 질문의 근거 재현율 + 도입 판단표
- Day042 검색 방식(BM25·벡터·하이브리드·하이브리드+그래프+리랭킹) Top-1·Recall@4, 모델별 비용
"""
from __future__ import annotations

import copy

from app.answer.llm import PRICE_PER_1M, USD_KRW
from app.ingest import chunking
from app.ingest.parsers import parse_file
from app.search.embedding import HashEmbedder, cosine
from app.search.retriever import search


def answerable(golden: list[dict]) -> list[dict]:
    return [g for g in golden if not g.get("expect_refusal")]


# ---------------------------------------------------------------- Day042 검색 방식
def retrieval(index, golden) -> dict:
    out = {}
    for name in ("BM25 단독", "벡터 단독", "하이브리드(BM25+벡터)", "하이브리드+그래프+리랭킹"):
        top1 = rec4 = 0
        qs = answerable(golden)
        for g in qs:
            allowed = [i for i, c in enumerate(index.chunks) if c.visible_to(g["role"])]
            if name == "BM25 단독":
                order = sorted(allowed, key=lambda i: index.bm25.score(g["question"], i), reverse=True)
                docs = [index.chunks[i].doc_id for i in order[:4]]
            elif name == "벡터 단독":
                qv = index.embedder.embed(g["question"])
                order = sorted(allowed, key=lambda i: cosine(qv, index.chunks[i].vector), reverse=True)
                docs = [index.chunks[i].doc_id for i in order[:4]]
            else:
                full = name.endswith("리랭킹")
                r = search(index, g["question"], g["role"], k=4, use_graph=full, use_rerank=full)
                docs = [h.chunk.doc_id for h in r["hits"]]
            top1 += bool(docs) and docs[0] in g["expect_docs"]
            rec4 += any(d in g["expect_docs"] for d in docs)
        out[name] = {"top1": round(top1 / len(qs), 3), "recall@4": round(rec4 / len(qs), 3)}
    return out


# ---------------------------------------------------------------- Day028 청킹
def chunking_compare(index, golden) -> dict:
    emb = HashEmbedder("bigram")
    sections = []
    for d in index.docs.values():
        for el in parse_file(index.data_dir / "raw" / d.path):
            if el.indexable:
                sections.append(f"{el.heading}. {el.text}")
    text = "\n\n".join(sections)
    qs = [(g["question"], g["keywords"][0]) for g in answerable(golden)]
    strategies = {
        "fixed": chunking.fixed(text, 200, 30),
        "recursive": [c for s in sections for c in chunking.recursive(s, 200)],
        "semantic": [c for s in sections for c in chunking.semantic(s, emb.embed)],
    }
    vec = {}

    def top1(chunks: list[str], q: str) -> str:
        qv = emb.embed(q)
        return max(chunks, key=lambda c: cosine(qv, vec.setdefault(c, emb.embed(c))))

    out = {}
    for name, chunks in strategies.items():
        hit = sum(ans in top1(chunks, q) for q, ans in qs)
        out[name] = {"chunks": len(chunks), "avg_len": round(sum(map(len, chunks)) / len(chunks)),
                     "hit@1": round(hit / len(qs), 3)}
    pairs = [(p, c) for s in sections for p, kids in chunking.parent_child(s) for c in kids]
    children = [c for _, c in pairs]
    parent_of = {c: p for p, c in pairs}
    hit = sum(ans in parent_of[top1(children, q)] for q, ans in qs)
    out["parent_child"] = {"chunks": len(children), "avg_len": round(sum(map(len, children)) / len(children)),
                           "hit@1": round(hit / len(qs), 3)}
    return out


# ---------------------------------------------------------------- Day030 임베딩
# 문서와 '다른 표현'으로 물은 질문. 골든셋은 문서 표현을 그대로 쓰는 경우가 많아 임베딩 차이가 드러나지 않으므로
# 임베딩 비교에는 바꿔 말한 질문을 따로 쓴다(Day030 비교 하네스의 qrels 와 같은 역할).
PARAPHRASE = [
    {"question": "주행 중 엔진이 꺼질 수 있는 결함 공지", "expect_docs": ["RCL-NOTICE"]},
    {"question": "물에 잠겼던 차를 구별하는 법", "expect_docs": ["EDU-PARTS"]},
    {"question": "킬로수가 많은 차를 깎는 비율", "expect_docs": ["RULE-DEPREC"]},
    {"question": "사고 난 차는 몇 퍼센트 깎아?", "expect_docs": ["RULE-DEPREC"]},
    {"question": "반품 가능한 기간", "expect_docs": ["RULE-WARRANTY"]},
    {"question": "배터리 건강도 기준", "expect_docs": ["EDU-PARTS", "INS-CP1007"]},
    {"question": "무상으로 고친 매물 기록", "expect_docs": ["MNT-HISTORY"]},
    {"question": "차값을 약속하면 안 되는 규정", "expect_docs": ["RULE-DISCLOSE"]},
]


def embedding_compare(index, golden) -> dict:
    out = {}
    qs = [{**p, "role": "auditor"} for p in PARAPHRASE]
    for mode in ("word", "bigram", "synonym"):
        emb = HashEmbedder(mode)
        vecs = [emb.embed(f"{c.title} {c.heading} {c.text}") for c in index.chunks]
        r1 = r4 = 0
        for g in qs:
            qv = emb.embed(g["question"])
            allowed = [i for i, c in enumerate(index.chunks) if c.visible_to(g["role"])]
            docs = [index.chunks[i].doc_id for i in sorted(allowed, key=lambda i: cosine(qv, vecs[i]), reverse=True)[:4]]
            r1 += docs[0] in g["expect_docs"]
            r4 += any(d in g["expect_docs"] for d in docs)
        out[emb.name] = {"recall@1": round(r1 / len(qs), 3), "recall@4": round(r4 / len(qs), 3)}
    return out


# ---------------------------------------------------------------- Day032 리랭킹
def rerank_compare(index, golden) -> dict:
    def mrr(use_rerank: bool) -> float:
        total, qs = 0.0, answerable(golden)
        for g in qs:
            r = search(index, g["question"], g["role"], k=10, use_rerank=use_rerank)
            for rank, h in enumerate(r["candidates"], 1):
                if h.chunk.doc_id in g["expect_docs"]:
                    total += 1 / rank
                    break
        return round(total / len(qs), 3)
    return {"before": mrr(False), "after": mrr(True)}


# ---------------------------------------------------------------- Day038 GraphRAG
def should_use_graphrag(multi_hop_ratio: float, entity_density: float, relation_questions: bool,
                        update_freq_per_week: float) -> dict:
    reasons, score = [], 0
    if multi_hop_ratio >= 0.3:
        score += 2
        reasons.append(f"다단계 질문 비율 {multi_hop_ratio:.0%}")
    if entity_density >= 0.5:
        score += 1
        reasons.append(f"엔티티가 있는 청크 {entity_density:.0%}")
    if relation_questions:
        score += 1
        reasons.append("리콜 대상·미조치 같은 관계 질문 존재")
    if update_freq_per_week > 10:
        score -= 1
        reasons.append("문서 변경이 잦아 그래프 유지 비용 큼")
    else:
        reasons.append(f"주간 문서 변경 {update_freq_per_week}회로 유지 부담 낮음")
    return {"use": score >= 3, "score": score, "reasons": reasons}


def graphrag_compare(index, golden) -> dict:
    groups = {"단일 홉": [g for g in answerable(golden) if g["category"] == "정상"],
              "다단계": [g for g in answerable(golden) if g["category"] == "다단계"]}
    recall = {}
    for name, qs in groups.items():
        vec = gr = 0.0
        for g in qs:
            need = set(g["expect_docs"])
            v = search(index, g["question"], g["role"], k=4, use_graph=False)
            h = search(index, g["question"], g["role"], k=4, use_graph=True)
            vec += len(need & {x.chunk.doc_id for x in v["hits"]}) / len(need)
            gr += len(need & {x.chunk.doc_id for x in h["hits"]}) / len(need)
        recall[name] = {"vector": round(vec / len(qs), 3), "graph": round(gr / len(qs), 3)}
    qs = answerable(golden)
    relational = sum(g["category"] == "다단계" or "CP-" in g["question"] for g in qs) / len(qs)
    density = sum(bool(c.entities) for c in index.chunks) / len(index.chunks)
    return {"recall": recall, "decision": should_use_graphrag(relational, density, True, 3),
            "inputs": {"relational_ratio": round(relational, 3), "entity_density": round(density, 3)}}


# ---------------------------------------------------------------- Day042 비용
def cost_compare(svc, golden) -> dict:
    usages = []
    for g in answerable(golden):
        r = svc.ask(g["question"], "cost", g["role"], {"kb:read", "pricing:read"}, remember=False, use_cache=False)
        if r.get("usage"):
            usages.append(r["usage"])
    tin = sum(u["input_tokens"] for u in usages) / len(usages)
    tout = sum(u["output_tokens"] for u in usages) / len(usages)
    out = {}
    for model, (pin, pout) in PRICE_PER_1M.items():
        per_q = (tin * pin + tout * pout) / 1e6 * USD_KRW
        out[model] = {"per_q": round(per_q, 3), "monthly": round(per_q * 3000), "monthly_cached": round(per_q * 3000 * 0.7)}
    out["_tokens"] = {"avg_input": round(tin), "avg_output": round(tout)}
    return out


def run_all(index, golden, svc) -> dict:
    cost = cost_compare(svc, golden)
    tokens = cost.pop("_tokens")
    return {"retrieval": retrieval(index, golden), "chunking": chunking_compare(index, golden),
            "embedding": embedding_compare(copy.copy(index), golden), "rerank": rerank_compare(index, golden),
            "graphrag": graphrag_compare(index, golden), "cost": cost, "tokens": tokens}
