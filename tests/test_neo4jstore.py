"""Neo4j 실행기 — canonical 렌더링·결과 매핑·동기화·폴백. 실제 Neo4j 서버 왕복은 미검증(서버 없음)."""
import pytest

from app.graph.cypher import TEMPLATES, run as mem_run
from app.graph.neo4jstore import MemoryGraphRunner, Neo4jRunner, connect_neo4j, render, sync_graph


# ---------------------------------------------------------------- 렌더링
def test_render_injects_role_predicate_and_evidence():
    text, params = render(TEMPLATES["vehicle_recalls"], {"vid": "CP-1003"}, "appraiser")
    assert "__crr1" in text and "__crr2" in text                                   # 관계 변수 주입
    assert "all(x IN [__crr1, __crr2] WHERE x.scope = $__cr_scope AND $__cr_role IN x.roles)" in text   # scope+역할 조건
    assert "all(n IN [v, m, r] WHERE n.scope = $__cr_scope)" in text                # 노드 scope 조건(공유 AuraDB 분리)
    assert params["__cr_scope"] == "carpickrag"
    assert params["__cr_role"] == "appraiser"
    assert "AS __cr_ev" in text and "AS __cr_path" in text                         # 근거·경로 수집
    assert "LIMIT 10" in text


def test_render_reparameterizes_props_injection_safe():
    evil = "CP-1003' OR 1=1 --"
    text, params = render(TEMPLATES["vehicle_recalls"], {"vid": evil}, "counselor")
    assert evil not in text                                                        # 값은 문자열 조립이 아니라 매개변수로
    assert params["__p0"] == evil and "{id: $__p0}" in text


def test_render_not_path_becomes_exists_with_role():
    text, _ = render(TEMPLATES["pending_recalls"], {}, "auditor")
    assert "NOT EXISTS { MATCH (v)-[__crx:RECALL_DONE]->(r) WHERE __crx.scope = $__cr_scope AND $__cr_role IN __crx.roles }" in text


def test_render_without_role_has_no_predicate():
    text, params = render(TEMPLATES["pending_recalls"], {}, None)
    assert "__cr_role" not in params and "roles" not in text
    assert "NOT EXISTS { MATCH (v)-[__crx:RECALL_DONE]->(r) WHERE __crx.scope = $__cr_scope }" in text  # 역할 없어도 scope 는 항상


def test_render_all_templates_are_canonical():
    for name, cy in TEMPLATES.items():
        params = {"vid": "CP-1003", "rid": "RC-2025-014", "part": "인버터", "model": "한결 아리아"}
        text, _ = render(cy, params, "appraiser")
        assert text.startswith("MATCH (") and " RETURN " in text and " LIMIT " in text, name


def test_render_rejects_unsupported_shape():
    with pytest.raises(Exception):
        render("MATCH (v:Vehicle) RETURN v", {}, None)                             # LIMIT 없음 — 파서 부적합


# ---------------------------------------------------------------- 실행기 매핑 (가짜 드라이버)
class FakeResult:
    def __init__(self, records):
        self._records = records

    def __iter__(self):
        return iter(self._records)

    def single(self):
        return self._records[0] if self._records else None


class FakeSession:
    def __init__(self, records=None):
        self.records = records or []
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def run(self, text, params=None, **kw):
        self.queries.append((text, params or kw))
        return FakeResult(self.records)


class FakeDriver:
    def __init__(self, records=None):
        self.session_obj = FakeSession(records)

    def session(self):
        return self.session_obj


def test_neo4j_runner_maps_rows_evidence_paths():
    # user 컬럼 2개 + __cr_ev + __cr_path 순서로 돌아온다고 가정(렌더링 규약)
    rec = ["CP-1003", "한결 아리아", ["LST-2027Q1#0.0", "RCL-NOTICE#1.0"], ["Vehicle:CP-1003", "Model:한결 아리아"]]
    cy = "MATCH (v:Vehicle {id: $vid})-[:IS_MODEL]->(m:Model) RETURN v.id, m.name LIMIT 10"
    r = Neo4jRunner(FakeDriver([rec])).run(cy, {"vid": "CP-1003"}, "appraiser")
    assert r.error is None and r.rows == [{"v.id": "CP-1003", "m.name": "한결 아리아"}]  # 별칭 없으면 v.id 형태 — 메모리 실행기와 동일
    assert r.evidence == [["LST-2027Q1#0.0", "RCL-NOTICE#1.0"]]
    assert r.paths == [["Vehicle:CP-1003", "Model:한결 아리아"]]


def test_neo4j_runner_blocks_writes_before_hitting_server():
    driver = FakeDriver([])
    r = Neo4jRunner(driver).run("MATCH (v:Vehicle) DELETE v LIMIT 5", {}, "appraiser")
    assert "쓰기" in (r.error or "") and driver.session_obj.queries == []


def test_neo4j_runner_dedupes_and_merges_evidence():
    rec1 = ["CP-1003", ["A#0.0"], ["Vehicle:CP-1003"]]
    rec2 = ["CP-1003", ["B#0.0"], ["Vehicle:CP-1003"]]                              # 같은 행 다른 근거
    cy = "MATCH (v:Vehicle {id: $vid})-[:RECALL_DONE]->(r:Recall) RETURN v.id LIMIT 10"
    r = Neo4jRunner(FakeDriver([rec1, rec2])).run(cy, {"vid": "CP-1003"}, "appraiser")
    assert len(r.rows) == 1 and r.evidence[0] == ["A#0.0", "B#0.0"]


def test_neo4j_runner_server_error_becomes_result_error():
    class Exploding(FakeSession):
        def run(self, text, params=None, **kw):
            raise RuntimeError("boom")

    class ExplodingDriver(FakeDriver):
        def session(self):
            return Exploding()

    cy = "MATCH (v:Vehicle {id: $vid})-[:IS_MODEL]->(m:Model) RETURN v.id, m.name LIMIT 10"
    r = Neo4jRunner(ExplodingDriver()).run(cy, {"vid": "CP-1003"}, "appraiser")
    assert r.error and "Neo4j" in r.error


def test_memory_runner_matches_direct_run(index):
    cy, params = TEMPLATES["vehicle_recalls"], {"vid": "CP-1003"}
    assert MemoryGraphRunner(index.graph).run(cy, params, "appraiser").rows == mem_run(index.graph, cy, params, "appraiser").rows


# ---------------------------------------------------------------- 연결·동기화
def test_connect_neo4j_unreachable_returns_none():
    assert connect_neo4j("", "", "") is None
    assert connect_neo4j("bolt://127.0.0.1:1/nowhere", "neo4j", "x", timeout=1.0) is None


class RecordingTx:
    def __init__(self):
        self.calls = []

    def run(self, text, **kw):
        self.calls.append((text, kw))
        return FakeResult([])


class SyncSession(FakeSession):
    def __init__(self, fp):
        super().__init__()
        self.fp = fp
        self.tx = RecordingTx()

    def run(self, text, params=None, **kw):
        return FakeResult([{"fp": self.fp}] if self.fp else [])

    def execute_write(self, work):
        work(self.tx)


class SyncDriver(FakeDriver):
    def __init__(self, fp):
        self.session_obj = SyncSession(fp)


def test_sync_graph_writes_nodes_edges_with_roles(index):
    driver = SyncDriver(fp=None)
    assert sync_graph(driver, index.graph, "fp-test") == "synced"
    calls = driver.session_obj.tx.calls
    # 삭제는 자기 scope 안에서만 — 공유 AuraDB 의 다른 프로젝트 그래프를 지우지 않는다
    assert calls[0][0] == "MATCH ()-[r]->() WHERE r.scope = $scope DELETE r"
    assert calls[1][0] == "MATCH (n) WHERE n.scope = $scope DELETE n"
    assert not any("DETACH DELETE" in c[0] or c[0] == "MATCH (n) DETACH DELETE n" for c in calls)
    creates = [c for c in calls if "UNWIND" in c[0] and "MERGE (n:" in c[0]]
    rels = [c for c in calls if "-[r:" in c[0]]
    assert creates and rels
    assert all("scope" in rows for _, rows in creates + rels)                       # 노드·관계에 scope 속성
    assert all("scope" in row.get("props", {}) for _, rows in creates for row in rows["rows"])
    assert all("roles" in row for _, rows in rels for row in rows["rows"])          # 모든 관계에 역할 목록
    assert any("_CarpickMeta" in c[0] for c in calls)


def test_sync_graph_skips_when_fingerprint_current(index):
    driver = SyncDriver(fp="fp-same")
    assert sync_graph(driver, index.graph, "fp-same") == "current"
    assert driver.session_obj.tx.calls == []
