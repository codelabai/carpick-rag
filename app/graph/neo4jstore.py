"""Neo4j 그래프 저장소·질의 실행기. (Day018~019 Neo4j 5, Day036~037 GraphRAG)

NEO4J_URI·NEO4J_USERNAME·NEO4J_PASSWORD 가 있고 연결되면 그래프를 Neo4j 에 동기화하고
/graph/query · /graph/cypher 를 실제 Neo4j 에서 실행한다. 없거나 실패하면 인메모리 실행기로 자동 전환한다.

메모리 실행기와 같은 답을 내기 위한 장치:
- 관계에 roles 속성을 심는다 — 근거 청크를 볼 수 있는 역할 목록. 메모리의 edge_visible 과 같다.
- 사용자 Cypher 를 파싱해 canonical Cypher 로 다시 만든다. 관계에 변수를 붙여 역할 조건을 넣고,
  근거 청크·지나간 노드를 결과 뒤에 붙여 가져온다. 행 합치기·정렬·LIMIT 는 cypher.finish_rows 가
  양쪽 실행기에서 동일하게 처리한다.
- 쓰기 절 검사(validate)는 메모리와 동일하게 먼저 통과해야 한다.

무료 AuraDB 인스턴스는 DB 가 하나라 여러 예시 프로젝트가 나눠 쓴다. 그래서 모든 노드·관계에
scope 속성(프로젝트명)을 달고, 동기화는 자기 scope 안에서만 지우고 다시 쓰며, 질의에는 항상
scope 조건을 붙인다. 다른 프로젝트의 그래프는 절대 건드리지 않는다.
"""
from __future__ import annotations

import json
import logging
import re

from .cypher import QUERY_RE, NOT_PATH_RE, QueryResult, _parse_pattern, finish_rows, validate

log = logging.getLogger("carpick")

META_LABEL = "_CarpickMeta"


def connect_neo4j(uri: str, user: str, password: str, timeout: float = 4.0):
    """드라이버를 만들어 연결을 확인한다. 실패하면 None — 그래프는 파생물이라 메모리로 전환해도 안전하다."""
    if not uri:
        return None
    driver = None
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(uri, auth=(user or "neo4j", password or ""), connection_timeout=timeout)
        driver.verify_connectivity()
        return driver
    except Exception as e:
        log.warning(json.dumps({"event": "neo4j_fallback", "reason": type(e).__name__}))
        if driver is not None:
            driver.close()
        return None


# ---------------------------------------------------------------- 동기화
def sync_graph(driver, graph, fp: str, scope: str = "carpickrag") -> str:
    """지문이 다르면 자기 scope 안의 그래프만 한 트랜잭션으로 교체한다. 반환: 'current' | 'synced'.

    다른 프로젝트(scope 가 다른 노드·관계)는 절대 지우지 않는다 — 무료 AuraDB 를 나눠 쓰기 때문이다.
    """
    with driver.session() as s:
        cur = s.run(f"MATCH (m:{META_LABEL} {{key: 'graph', scope: $scope}}) RETURN m.fp AS fp", scope=scope).single()
        if cur and cur["fp"] == fp:
            return "current"

        def work(tx):
            tx.run("MATCH ()-[r]->() WHERE r.scope = $scope DELETE r", scope=scope)
            tx.run("MATCH (n) WHERE n.scope = $scope DELETE n", scope=scope)
            by_label: dict[str, list] = {}
            for n in graph.nodes.values():
                by_label.setdefault(n["label"], []).append({"key": n["key"], "props": {"scope": scope, **n["props"]}})
            for label, rows in sorted(by_label.items()):
                tx.run(f"UNWIND $rows AS row MERGE (n:{label} {{key: row.key, scope: $scope}}) SET n += row.props",
                       rows=rows, scope=scope)
            by_shape: dict[tuple, list] = {}
            for e in graph.edges:
                sl, sk = e.src.split(":", 1)
                dl, dk = e.dst.split(":", 1)
                roles = sorted(graph.visible.get(e.evidence, {"auditor"}))
                by_shape.setdefault((sl, e.type, dl), []).append({"sk": sk, "dk": dk, "ev": e.evidence, "roles": roles})
            for (sl, t, dl), rows in sorted(by_shape.items()):
                tx.run(f"UNWIND $rows AS row MATCH (a:{sl} {{key: row.sk, scope: $scope}}), (b:{dl} {{key: row.dk, scope: $scope}}) "
                       f"MERGE (a)-[r:{t} {{evidence: row.ev, scope: $scope}}]->(b) SET r.roles = row.roles", rows=rows, scope=scope)
            tx.run(f"MERGE (m:{META_LABEL} {{key: 'graph', scope: $scope}}) SET m.fp = $fp", scope=scope, fp=fp)

        s.execute_write(work)
    log.info(json.dumps({"event": "neo4j_synced", "nodes": len(graph.nodes), "edges": len(graph.edges), "scope": scope}))
    return "synced"


# ---------------------------------------------------------------- canonical Cypher 렌더링
class RenderError(ValueError):
    pass


def render(cypher: str, params: dict, role: str | None, scope: str = "carpickrag") -> tuple[str, dict]:
    """지원 부분집합의 Cypher 를 Neo4j 에서 실행할 canonical 형태로 다시 만든다.

    - 노드 속성 조건은 $__p0 처럼 새 매개변수로 옮긴다(문자열 조립이 없어 주입 여지가 없다)
    - 모든 노드·관계에 scope 조건을 건다 — 공유 AuraDB 에서 다른 프로젝트 노드를 절대 읽지 않게
    - 역할이 있으면 모든 관계에 '$__cr_role IN roles' 조건을 건다
    - NOT 경로는 NOT EXISTS 서브쿼리로 옮기고 같은 scope·역할 조건을 건다(메모리 실행기와 같은 의미)
    - RETURN 뒤에 근거 청크(__cr_ev)·노드 경로(__cr_path)를 덧붙여 가져온다
    """
    m = QUERY_RE.match(cypher)
    if not m:
        raise RenderError("지원하지 않는 Cypher 형태입니다 (MATCH … RETURN … LIMIT n)")
    try:
        steps = _parse_pattern(m.group("pattern"), params or {})
    except (ValueError, KeyError) as e:
        raise RenderError(str(e)) from e
    if any(s.var.startswith("__cr") for s in steps if s.var):
        raise RenderError("__cr 로 시작하는 변수명은 예약어입니다")

    cparams = dict(params or {})
    cparams["__cr_scope"] = scope
    if role is not None:
        cparams["__cr_role"] = role
    pieces, relvars, nodevars, node_exprs = [], [], [], []
    count = 0
    for i, st in enumerate(steps):
        var = st.var or f"__crn{i}"
        nodevars.append(var)
        label = f":{st.label}" if st.label else ""
        props = ""
        if st.props:
            pairs = []
            for k, v in st.props.items():
                pn = f"__p{count}"
                count += 1
                cparams[pn] = v
                pairs.append(f"{k}: ${pn}")
            props = " {" + ", ".join(pairs) + "}"
        node = f"({var}{label}{props})"
        if i == 0:
            pieces.append(node)
        else:
            rv = f"__crr{i}"
            relvars.append(rv)
            pieces.append((f"-[{rv}:{st.rel}]->" if st.forward else f"<-[{rv}:{st.rel}]-") + node)
        node_exprs.append(f"labels({var})[0] + ':' + {var}.key")

    conds = [c.strip() for c in re.split(r"\s+AND\s+", m.group("where") or "", flags=re.I) if c.strip()]
    out_conds = [f"all(n IN [{', '.join(nodevars)}] WHERE n.scope = $__cr_scope)"]
    if relvars:
        rel_filter = "x.scope = $__cr_scope" + (" AND $__cr_role IN x.roles" if role is not None else "")
        out_conds.append(f"all(x IN [{', '.join(relvars)}] WHERE {rel_filter})")
    for cond in conds:
        if NOT_PATH_RE.match(cond):
            pat = cond[4:]
            inner_filter = "__crx.scope = $__cr_scope" + (" AND $__cr_role IN __crx.roles" if role is not None else "")
            inner = re.sub(r"\[:(\w+)\]", lambda mm: f"[__crx:{mm.group(1)}]", pat, count=1)
            out_conds.append(f"NOT EXISTS {{ MATCH {inner} WHERE {inner_filter} }}")
        else:
            out_conds.append(cond)  # 비교 조건은 그대로 — 이미 표준 Cypher 다
    where = (" WHERE " + " AND ".join(out_conds)) if out_conds else ""

    ev = f"[x IN [{', '.join(relvars)}] | x.evidence]" if relvars else "[]"
    ret = f"{m.group('ret')}, {ev} AS __cr_ev, [{', '.join(node_exprs)}] AS __cr_path"
    tail = ""
    if m.group("order"):
        tail += f" ORDER BY {m.group('order')}" + (f" {m.group('dir')}" if m.group("dir") else "")
    tail += f" LIMIT {m.group('limit')}"
    return f"MATCH {''.join(pieces)}{where} RETURN {ret}{tail}", cparams


# ---------------------------------------------------------------- 실행기
class MemoryGraphRunner:
    """인메모리 부분집합 실행기 — Neo4j 가 없을 때 기본."""
    backend = "memory"

    def __init__(self, graph):
        self.graph = graph

    def run(self, cypher: str, params: dict | None, role: str | None) -> QueryResult:
        from .cypher import run as mem_run
        return mem_run(self.graph, cypher, params, role)


class Neo4jRunner:
    """Neo4j 실행기 — 같은 질의를 canonical Cypher 로 바꿔 실제 Neo4j 에서 실행한다."""
    backend = "neo4j"

    def __init__(self, driver, scope: str = "carpickrag"):
        self.driver = driver
        self.scope = scope

    def run(self, cypher: str, params: dict | None, role: str | None) -> QueryResult:
        params = params or {}
        m = QUERY_RE.match(cypher)
        cols = [c.strip() for c in m.group("ret").split(",")] if m else []
        res = QueryResult(cypher, [c.split(" AS ")[-1].strip() for c in cols])
        if problems := validate(cypher):
            res.error = "; ".join(problems)
            return res
        try:
            text, cparams = render(cypher, params, role, self.scope)
        except RenderError as e:
            res.error = str(e)
            return res
        try:
            with self.driver.session() as s:
                records = list(s.run(text, cparams))
        except Exception as e:
            res.error = f"Neo4j 실행 오류: {type(e).__name__}"
            return res
        items = []
        ncols = len(cols)
        for rec in records:
            row = {name: rec[j] for j, name in enumerate(res.columns)}
            ev = sorted({x for x in (rec[ncols] or []) if x})
            path = list(dict.fromkeys(x for x in (rec[ncols + 1] or []) if x))
            items.append((row, ev, path))
        finish_rows(res, cols, items, m.group("order"), m.group("dir"), int(m.group("limit")))
        return res
