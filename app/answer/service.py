"""RAG 서비스: 질문 보완 → 거부 정책 → 계획(도구·그래프·검색) → 답변 → 인용 검증 → 기록.

API·평가·테스트가 모두 이 클래스 하나를 쓴다. 화면이 바뀌어도 핵심 로직은 그대로다.

계획(plan) 단계는 ReAct(Day023) 의 생각→행동→관찰을 그대로 기록한다(trace.steps).
  ① 도구 경로  : 매물ID + 감가·시세 산정 → estimate_depreciation  (계산은 도구가)
  ② 그래프 경로: 리콜·부품·차종 관계 질문 → Text2Cypher → 그래프 질의 (다단계 관계는 그래프가)
  ③ 검색 경로  : 그 밖의 질문 → 권한 필터 → BM25+벡터+그래프 → RRF → 리랭킹 → LLM 답변
도구·그래프 결과 줄은 '▸' 로 시작하고, 결과를 만든 근거 청크 번호를 단다.
"""
from __future__ import annotations

import re
import time

from ..config import settings
from ..domain import find_vehicles
from ..graph.cypher import run, text2cypher
from ..ingest.index import Chunk, KnowledgeIndex
from ..search.retriever import search
from .llm import MockLLM, build_prompt, echo_frame, estimate_usage, make_llm, is_not_found, safe_error
from .memory import AnswerCache, ConversationStore, rewrite_query
from .policy import CITE_RE, REFUSALS, detect_refusal, verify_citations
from .tools import estimate_depreciation, listing_row, recall_check

NO_EVIDENCE = ("열람 가능한 사내 자료에서 근거를 찾지 못해 답변하지 않습니다. "
               "질문을 구체적으로 바꾸거나 담당 부서에 문의해 주세요.")
FOOTER = "※ 원문 출처를 확인한 뒤 고객 안내에 활용하세요. 계산값은 참고값이며 최종 가격은 평가사가 확정합니다. (고지 준칙 제6조)"
PRICING_RE = re.compile(r"감가|추정\s*시세|적정\s*(가격|시세)|매입가\s*(산정|계산)|시세\s*(산정|계산)|잔존\s*가치\s*(계산|산정)")


def chunk_cite(n: int, c: Chunk, via: str, rerank: float | None = None) -> dict:
    return {"n": n, "chunk_id": c.chunk_id, "doc_id": c.doc_id, "title": c.title, "heading": c.heading, "text": c.text,
            "category": c.category, "date": c.date, "kind": c.kind, "meta": c.meta, "restricted": c.restricted,
            "via": via, "rerank": rerank}


class RagService:
    def __init__(self, index: KnowledgeIndex, llm=None, store: ConversationStore | None = None,
                 cache: AnswerCache | None = None):
        self.index = index
        self.llm = llm or make_llm()
        self.fallback = MockLLM()
        self.store = store or ConversationStore()
        self.cache = cache or AnswerCache(redis_url="" if store is not None and store.backend == "memory" else None)

    # ---------------------------------------------------------------- 공통
    def _sources(self, chunks: list[Chunk]) -> list[str]:
        return [f"{c.title} > {c.heading}: {c.text}" for c in chunks]

    def _finish(self, result: dict, lines: list[str], chunks: list[Chunk], via: str, head: str | None = None) -> None:
        """'▸' 결과 줄 + 근거 문장(추출형)을 합치고 실제로 인용된 출처만 남겨 번호를 다시 매긴다."""
        sources = self._sources(chunks)
        bullets = []
        if via == "graph":  # 그래프 결과 아래에 근거 원문 문장을 덧붙여 사람이 바로 대조할 수 있게 한다
            support = self.fallback.answer(result["rewritten"] or result["question"], sources)
            bullets = [l for l in support.splitlines() if l.startswith("- ")][:3]
        body = [head or echo_frame(result["rewritten"] or result["question"]), *lines, *bullets]
        answer = "\n".join(body)
        result["issues"] += verify_citations(answer, sources)
        answer, used = self._renumber(answer, chunks)
        result["answer"] = answer + "\n\n" + FOOTER
        result["citations"] = [chunk_cite(i, c, via) for i, c in enumerate(used, 1)]
        result["usage"] = estimate_usage(self.fallback.name, build_prompt(result["question"], sources), answer)

    @staticmethod
    def _renumber(answer: str, chunks: list) -> tuple[str, list]:
        used = []
        for m in CITE_RE.finditer(answer):
            n = int(m.group(1))
            if n not in used and 1 <= n <= len(chunks):
                used.append(n)
        mapping = {old: new for new, old in enumerate(used, 1)}
        return CITE_RE.sub(lambda m: f"[{mapping.get(int(m.group(1)), m.group(1))}]", answer), [chunks[n - 1] for n in used]

    def _refuse(self, result: dict, kind: str, matched: str, role: str) -> None:
        info = REFUSALS[kind]
        arts = [c for c in self.index.chunks if c.doc_id == "RULE-DISCLOSE" and c.heading.startswith(info["articles"])
                and c.visible_to(role)]
        result.update(refused=True, refusal_type=kind, matched=matched, refusal_title=info["title"],
                      answer=f"{info['message']}\n{info['tip']}",
                      citations=[chunk_cite(i, c, "policy") for i, c in enumerate(arts, 1)])
        result["trace"]["steps"].append({"thought": f"'{matched}' 표현은 {info['title']}에 해당한다",
                                         "action": "거부 정책 적용 — 검색하지 않음", "observation": f"고지 준칙 {', '.join(info['articles'])} 인용"})

    # ---------------------------------------------------------------- ① 도구 경로
    def _tool_route(self, result: dict, vid: str, role: str, scopes: set[str] | None) -> bool:
        steps = result["trace"]["steps"]
        steps.append({"thought": f"{vid} 의 시세를 계산해야 한다. 숫자는 LLM 이 아니라 도구로 계산한다",
                      "action": f"estimate_depreciation(vid='{vid}')", "observation": ""})
        out = estimate_depreciation(self.index, vid, role, scopes)
        if out.get("error") in ("scope", "permission"):
            steps[-1]["observation"] = "권한 부족 — pricing:read scope 와 감가 기준 열람 권한이 필요"
            result.update(refused=True, refusal_type="scope", refusal_title="이 계산에는 평가 권한이 필요합니다",
                          answer="감가 산정은 평가 권한(pricing:read)이 있는 평가사만 실행할 수 있습니다. "
                                 "가격 협상 문의는 평가사에게 연결해 주세요. (상담 응대 매뉴얼)")
            return True
        if out.get("error"):
            steps[-1]["observation"] = "매물을 찾지 못함"
            return False
        result["tool"] = out
        steps[-1]["observation"] = f"추정 시세 {out['estimate']:,}만 원 (기준가 {out['base']:,}만 원)"
        by_id = self.index.by_id()
        chunks = [by_id[e] for e in out["evidence"]]
        num = {c.chunk_id: i for i, c in enumerate(chunks, 1)}
        cite = lambda ids: "".join(f"[{num[i]}]" for i in ids)
        lines = [f"▸ {s['label']}: {s['formula']} = {s['value']:+,}만 원 {cite(s['evidence'])}" for s in out["steps"]]
        lines.append(f"▸ 추정 시세: {out['estimate']:,}만 원 (현재 판매가 {out['listing_price']:,}만 원)")
        if out["hold"]:
            r5 = [c.chunk_id for c in chunks if c.heading.startswith("제5조")]
            lines.append(f"▸ 리콜 미조치({', '.join(out['pending_recalls'])}) 차량이라 조치 전까지 매입가를 확정하지 않습니다 {cite(r5)}")
        self._finish(result, lines, chunks, "tool",
                     head=f"{vid}({out['model']} {out['year']}년식)의 추정 시세를 감가 산정 기준으로 계산했습니다.")
        result["route"] = "tool"
        return True

    # ---------------------------------------------------------------- ② 그래프 경로
    def _graph_route(self, result: dict, question: str, role: str) -> bool:
        plans = text2cypher(question)
        if not plans:
            return False
        steps = result["trace"]["steps"]
        by_id = self.index.by_id()
        lines, ev_order, highlight = [], [], set()

        def cite(ids):
            for i in ids:
                if i not in ev_order:
                    ev_order.append(i)
            return "".join(f"[{ev_order.index(i) + 1}]" for i in ids)

        intent = plans[0][0]
        if intent == "vehicle_recalls":
            vid = plans[0][2]["vid"]
            rc = recall_check(self.index, vid, role)
            steps.append({"thought": f"{vid} → 차종 → 리콜로 이어지는 2단계 관계 질문이다. 그래프로 푼다",
                          "action": "Text2Cypher → recall_check", "observation": f"리콜 {len(rc['items'])}건"})
            result["cypher"] = [{"intent": i, "cypher": c, "params": p} for i, c, p in plans]
            row = listing_row(self.index, vid, role)
            if not rc["items"]:
                if not row:
                    return False
                lines.append(f"▸ {vid}은(는) 리콜 공지의 대상 차종·연식에 해당하지 않습니다 {cite([row.chunk_id])}")
            for it in rc["items"]:
                highlight |= set(it["path"])
                status = "정비이력에 조치 완료 기록이 있습니다" if it["done"] else "정비이력에 조치 기록이 없어 미조치 상태입니다"
                lines.append(f"▸ {vid}({it['model']} {it['year']}년식)은(는) {it['recall']} {it['part']} 리콜 대상이며, {status} {cite(it['evidence'])}")
                if not it["done"]:
                    rule = next((c for c in self.index.chunks if c.doc_id == "RULE-DISCLOSE" and c.heading.startswith("제4조")
                                 and c.visible_to(role)), None)
                    if rule:
                        lines.append(f"▸ 계약 전에 고객에게 서면으로 알리고 무상 조치 방법을 안내해야 합니다 {cite([rule.chunk_id])}")
        else:
            i_name, cy, params = plans[0]
            res = run(self.index.graph, cy, params, role)
            result["cypher"] = [{"intent": i_name, "cypher": cy, "params": params, "rows": res.rows, "error": res.error}]
            steps.append({"thought": "차종·부품·리콜 사이의 관계를 묻는 질문이다. 그래프 질의로 정확히 센다",
                          "action": f"Text2Cypher[{i_name}] → 실행", "observation": res.error or f"{len(res.rows)}행"})
            if res.error or not res.rows:
                return False
            for row, ev, path in zip(res.rows, res.evidence, res.paths):
                highlight |= set(path)
                lines.append("▸ " + self._row_text(i_name, row) + " " + cite(ev))
        result["graph_focus"] = sorted(highlight)
        chunks = [by_id[e] for e in ev_order]
        if not chunks:
            return False
        self._finish(result, lines, chunks, "graph")
        result["route"] = "graph"
        return True

    @staticmethod
    def _row_text(intent: str, r: dict) -> str:
        if intent == "pending_recalls":
            return f"{r['v.id']} {r['m.name']} {r['v.year']}년식 — {r['r.id']} {r['r.part']} 리콜 미조치"
        if intent == "recall_vehicles":
            return f"{r['r.id']} 대상 매물: {r['v.id']} {r['m.name']} {r['v.year']}년식"
        if intent == "part_recalls":
            return f"{r['p.name']} 리콜 {r['r.id']}: {r['m.name']} {r['r.year_from']}~{r['r.year_to']}년식"
        if intent == "model_parts":
            return f"{r['m.name']} 주요 부품: {r['p.name']}"
        if intent == "model_vehicles":
            return f"{r['v.id']} {r['m.name']} {r['v.year']}년식 · {r['v.km']:,}km · {r['v.price']:,}만 원"
        return ", ".join(f"{k}={v}" for k, v in r.items())

    # ---------------------------------------------------------------- ③ 검색 경로
    def _search_route(self, result: dict, question: str, role: str) -> None:
        found = search(self.index, question, role, k=settings.top_k)
        hits = [h for h in found["hits"] if h.rerank >= settings.min_evidence]
        if vids := find_vehicles(question):  # 질문한 매물이 아닌 다른 매물 이야기는 근거로 쓰지 않는다
            hits = [h for h in hits if not (others := {e for e in h.chunk.entities if e.startswith("CP-")})
                    or set(vids) & others]
        result["trace"].update(allowed_chunks=found["allowed"], before_rerank=found["before_rerank"],
                               candidates=[h.to_dict() for h in found["candidates"]])
        result["trace"]["steps"].append({"thought": "문서 내용을 묻는 질문이다. 권한 안에서 검색한다",
                                         "action": "search(권한 필터 → BM25+벡터+그래프 → RRF → 리랭킹)",
                                         "observation": f"열람 가능 {found['allowed']}청크 중 근거 {len(hits)}개"})
        result["route"] = "search"
        if not hits:
            self._no_evidence(result, question, role)
            return
        sources = self._sources([h.chunk for h in hits])
        try:
            answer = self.llm.answer(question, sources)
        except Exception as e:  # 외부 LLM 장애가 나도 서비스는 계속된다
            answer, result["issues"] = self.fallback.answer(question, sources), [f"LLM 오류: {safe_error(e)}"]
            result["model"] = f"{self.fallback.name} (LLM 장애로 대체)"
        issues = [] if is_not_found(answer) else verify_citations(answer, sources)
        if issues and self.llm is not self.fallback:
            result["issues"] += issues
            answer = self.fallback.answer(question, sources)
            result["model"] = f"{self.fallback.name} (인용 검증 실패로 대체)"
            issues = verify_citations(answer, sources)
        result["issues"] += issues
        if is_not_found(answer):
            self._no_evidence(result, question, role)
            return
        answer, used = self._renumber(answer, hits)
        result["answer"] = answer + "\n\n" + FOOTER
        result["citations"] = [chunk_cite(i, h.chunk, "search", round(h.rerank, 3)) for i, h in enumerate(used, 1)]
        result["usage"] = estimate_usage(result["model"].split(" ")[0], build_prompt(question, sources), answer)

    def _no_evidence(self, result: dict, question: str, role: str) -> None:
        """근거 없음. 질문한 매물의 스캔 페이지가 OCR 검토 대기 중이면 그 사실을 함께 알린다(Day027)."""
        answer, pending = NO_EVIDENCE, []
        for vid in find_vehicles(question):
            doc = self.index.docs.get(f"INS-{vid.replace('-', '')}")
            if doc and doc.visible_to(role) and doc.ocr.get("review"):
                pending.append(f"{doc.title} {', '.join(map(str, doc.ocr['review']))}쪽")
        if pending:
            answer += (f"\n참고: {' / '.join(pending)}은(는) OCR 신뢰도가 기준(0.85)에 못 미쳐 사람 검토를 기다리고 있어 "
                       "검색에서 제외되었습니다. 원본 기록부를 직접 확인해 주세요.")
        result.update(refused=True, refusal_type="no_evidence", answer=answer, ocr_review=pending)

    # ---------------------------------------------------------------- 진입점
    def ask(self, question: str, user: str, role: str, scopes: set[str] | None = None,
            remember: bool = True, use_cache: bool = True) -> dict:
        t0 = time.perf_counter()
        history = self.store.get(user) if remember else []
        rewritten = rewrite_query(question.strip(), history)
        q = rewritten
        cached = self.cache.get(role, q) if use_cache else None
        if cached and (cached.get("refusal_type") != "scope" or scopes is None):
            result = {**cached, "question": question, "cached": True}
        else:
            result = {"question": question, "rewritten": rewritten if rewritten != question.strip() else None,
                      "refused": False, "refusal_type": None, "model": self.llm.name, "citations": [], "issues": [],
                      "route": None, "cached": False, "trace": {"steps": []}}
            if refusal := detect_refusal(q):
                self._refuse(result, *refusal, role)
            else:
                vids = find_vehicles(q)
                done = bool(vids and PRICING_RE.search(q)) and self._tool_route(result, vids[0], role, scopes)
                if not done and not self._graph_route(result, q, role):
                    self._search_route(result, q, role)
            if use_cache and not result["issues"]:
                self.cache.put(role, q, {k: v for k, v in result.items() if k not in ("question", "cached")})
        result["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        if remember:
            self.store.add(user, {"question": question, "rewritten": result["rewritten"], "answer": result["answer"],
                                  "refused": result["refused"], "route": result.get("route")})
        return result
