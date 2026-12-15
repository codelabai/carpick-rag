"""PostgreSQL 지식 색인 — 지문·벡터 리터럴·실DB 왕복·폴백.

실DB 는 CARPICK_TEST_POSTGRES_URL 또는 선택 설치된 pgserver 로 띄운다. 둘 다 없으면 실DB 테스트만 건너뛴다 —
로컬 기본 테스트는 Postgres 없이 돌아야 한다는 교육용 원칙을 유지한다.
"""
import json
import os

import pytest

from app.db import backend_info, normalize_database_url, vec_literal, vec_out
from app.ingest.index import KnowledgeIndex
from app.ingest.pgindex import fingerprint, load_index, save_index, stored_fingerprint
from app.search.embedding import HashEmbedder

PG_URL = os.environ.get("CARPICK_TEST_POSTGRES_URL", "")


@pytest.fixture(scope="module")
def pg_url(tmp_path_factory):
    if PG_URL:
        yield PG_URL
        return
    pgserver = pytest.importorskip("pgserver", reason="CARPICK_TEST_POSTGRES_URL 또는 pgserver 가 없으면 실제 Postgres 왕복은 건너뜀")
    pgdata = tmp_path_factory.mktemp("pgserver") / "data"
    server = pgserver.get_server(pgdata, cleanup_mode="delete")
    yield server.get_uri("postgres")
    server.cleanup()


@pytest.fixture()
def mini_data(tmp_path):
    """작은 합성 데이터 폴더 — 실제 data/ 를 쓰면 테스트가 느려진다."""
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "rules").mkdir()
    (raw / "rules" / "guide.md").write_text("# 매입 가이드\n\n## 감가 기준\n\n사고차는 감가가 크다. 침수차는 더 크다.\n\n## 리콜 확인\n\n리콜 여부는 반드시 확인한다.\n", encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps({"documents": [
        {"doc_id": "RULE-BUY", "title": "매입 가이드", "category": "규정", "date": "2027-01-01",
         "path": "rules/guide.md", "roles": ["appraiser", "counselor"]}]}, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_fingerprint_is_deterministic_and_sensitive(mini_data):
    fp1 = fingerprint(mini_data, HashEmbedder(), 200)
    assert fp1 == fingerprint(mini_data, HashEmbedder(), 200)
    assert fp1 != fingerprint(mini_data, HashEmbedder(mode="word"), 200)   # 임베딩 규칙이 다르면 다른 색인
    assert fp1 != fingerprint(mini_data, HashEmbedder(), 100)              # 청킹 규칙이 다르면 다른 색인
    (mini_data / "raw" / "rules" / "guide.md").write_text("# 매입 가이드 v2\n\n내용이 바뀌었다.\n", encoding="utf-8")
    assert fp1 != fingerprint(mini_data, HashEmbedder(), 200)              # 파일이 바뀌면 다른 색인


def test_vec_literal_roundtrip_both_types():
    vec = [0.123456789012345, -0.5, 0.0, 1e-07]
    for vtype in ("vector(768)", "double precision[]"):
        lit = vec_literal(vec, vtype)
        assert vec_out(lit) == pytest.approx(vec, abs=0)                   # 왕복 정확 — 반올림 없음
    assert vec_literal(vec, "vector(768)").startswith("[")
    assert vec_literal(vec, "double precision[]").startswith("{")
    assert vec_out([0.1, 0.2]) == [0.1, 0.2]                               # 배열 경로는 리스트로 돌아온다
    assert vec_out(None) == []


def test_backend_info_never_exposes_password():
    info = backend_info("postgresql://carpick:secret-password@db.example:6543/carpick")
    assert info["postgres"] and info["host"] == "db.example" and info["port"] == 6543 and info["database"] == "carpick"
    assert "secret-password" not in json.dumps(info)
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql://u:p@h/db"
    assert normalize_database_url("postgresql+psycopg://u:p@h/db") == "postgresql://u:p@h/db"


def test_unreachable_postgres_falls_back_to_files(mini_data):
    """설정은 됐지만 연결할 수 없으면 조용히 멈추지 않고 파일 모드로 전환한다 — 색인은 파생물이라 안전하다."""
    index = KnowledgeIndex(data_dir=mini_data, database_url="postgresql://127.0.0.1:1/nowhere").build()
    assert index.backend == "files" and index.chunks and not index.pg


def test_postgres_roundtrip_reloads_identical_index(pg_url, mini_data):
    first = KnowledgeIndex(data_dir=mini_data, database_url=pg_url).build()
    assert first.backend == "files"                                        # 비어 있으면 파일에서 만들고 쓰기 통과
    assert first.pg["vector_type"] in ("vector(768)", "double precision[]")

    second = KnowledgeIndex(data_dir=mini_data, database_url=pg_url).build()
    assert second.backend == "postgres"                                    # 지문이 같으면 Postgres 에서 적재
    a, b = {c.chunk_id: c for c in first.chunks}, {c.chunk_id: c for c in second.chunks}
    assert set(a) == set(b) and len(first.chunks) == len(second.chunks)
    for cid in a:
        assert a[cid].text == b[cid].text and a[cid].roles == b[cid].roles and a[cid].entities == b[cid].entities
        assert a[cid].vector == pytest.approx(b[cid].vector, abs=1e-6)     # fp32(pgvector) 대비 여유, fp64 는 정확히 일치
    assert [c.chunk_id for c in first.chunks] == [c.chunk_id for c in second.chunks]  # seq 순서 보존
    assert first.docs.keys() == second.docs.keys()

    # 검색 결과가 어느 경로든 같아야 한다 — 같은 질문, 같은 순위
    from app.search.retriever import search
    q = "사고차 감가"
    ra, rb = search(first, q, "appraiser"), search(second, q, "appraiser")
    assert [h.chunk.chunk_id for h in ra["hits"]] == [h.chunk.chunk_id for h in rb["hits"]]

    # 데이터가 바뀌면 지문이 달라져 다시 파일에서 만든다
    (mini_data / "raw" / "rules" / "guide.md").write_text("# 매입 가이드 v3\n\n완전히 새 내용이다.\n", encoding="utf-8")
    third = KnowledgeIndex(data_dir=mini_data, database_url=pg_url).build()
    assert third.backend == "files"


def test_save_and_load_units(pg_url, mini_data):
    """저장 단위 자체 — 같은 지문 두 번 저장은 덮어쓰기로 안전하다."""
    from app.db import connect_postgres, migrate
    conn = connect_postgres(pg_url)
    vtype = migrate(conn)
    index = KnowledgeIndex(data_dir=mini_data, database_url="").build()    # 파일 모드로 만든 색인을 저장
    save_index(conn, index, "fp-1", vtype)
    save_index(conn, index, "fp-1", vtype)                                 # 반복 실행 안전
    assert stored_fingerprint(conn) == "fp-1"
    docs, chunks = load_index(conn, vtype)
    assert len(chunks) == len(index.chunks) and docs.keys() == index.docs.keys()
    conn.close()
