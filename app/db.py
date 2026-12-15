"""PostgreSQL 연결·스키마 마이그레이션. (Day014 PostgreSQL + pgvector)

지식 색인은 data/raw 파일에서 언제든 다시 만들 수 있는 '파생물'이다. 그래서 CARPICK_DATABASE_URL
(또는 DATABASE_URL)이 없거나 연결에 실패해도 파일에서 직접 만드는 교육용 기본 경로로 자동 전환한다.
원장(ledger)이 아니라서 두 저장소가 갈라져도 데이터가 유실되지 않는다 — 대신 /health 와 화면에
현재 backend 를 표시해 어느 쪽으로 돌고 있는지 항상 보이게 한다.

벡터 열은 pgvector 확장이 있으면 vector(768), 없으면 double precision[] 로 만든다.
검색은 어느 쪽이든 인메모리 하이브리드(BM25+벡터+그래프)라 결과가 같다 — pgvector 열은
SQL 에서 직접 유사도를 재는 실습·운영 전환을 위한 저장 형태다.
"""
from __future__ import annotations

import json
import logging
from urllib.parse import urlsplit

log = logging.getLogger("carpick")

ADVISORY_LOCK_KEY = 20270115  # carpick-rag 지식 색인 마이그레이션 동시 실행 방지
EMBEDDING_DIM = 768           # HashEmbedder 기본 차원 — embed() 결과 길이와 반드시 같아야 한다


def normalize_database_url(url: str) -> str:
    """postgres://, postgresql+psycopg:// 같은 별칭을 psycopg 가 받는 postgresql:// 로 통일한다."""
    for prefix in ("postgres://", "postgresql+psycopg://"):
        if url.startswith(prefix):
            return "postgresql://" + url[len(prefix):]
    return url


def backend_info(url: str) -> dict:
    """화면·로그용 연결 정보. 비밀번호는 절대 노출하지 않는다."""
    try:
        u = urlsplit(normalize_database_url(url))
        return {"postgres": True, "host": u.hostname or "", "port": u.port or 5432, "database": u.path.lstrip("/")}
    except Exception:
        return {"postgres": True, "host": "", "port": 0, "database": ""}


def connect_postgres(url: str, timeout: int = 4):
    """psycopg 연결. 실패하면 예외를 던진다 — 호출부에서 파일 모드 전환 여부를 결정한다."""
    import psycopg
    conn = psycopg.connect(normalize_database_url(url), connect_timeout=timeout, autocommit=True)
    conn.execute("SELECT 1")
    return conn


def vector_column_type(conn) -> str:
    """pgvector 확장을 켤 수 있으면 vector(768), 없으면 double precision[]. 자체 트랜잭션에서 확인한다."""
    try:
        with conn.transaction():
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        return f"vector({EMBEDDING_DIM})"
    except Exception:
        return "double precision[]"


def _schema_v1(vtype: str) -> list[str]:
    return [
        "CREATE TABLE IF NOT EXISTS index_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
        """
        CREATE TABLE IF NOT EXISTS documents (
          doc_id TEXT PRIMARY KEY,
          title TEXT NOT NULL,
          category TEXT NOT NULL,
          date TEXT NOT NULL,
          path TEXT NOT NULL,
          roles JSONB NOT NULL,
          format TEXT NOT NULL DEFAULT '',
          chunks INTEGER NOT NULL DEFAULT 0,
          restricted_chunks INTEGER NOT NULL DEFAULT 0,
          masked JSONB NOT NULL DEFAULT '{}'::jsonb,
          ocr JSONB NOT NULL DEFAULT '{}'::jsonb,
          image_notes INTEGER NOT NULL DEFAULT 0
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS chunks (
          chunk_id TEXT PRIMARY KEY,
          seq INTEGER NOT NULL,
          doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
          title TEXT NOT NULL,
          heading TEXT NOT NULL,
          text TEXT NOT NULL,
          category TEXT NOT NULL,
          date TEXT NOT NULL,
          roles JSONB NOT NULL,
          kind TEXT NOT NULL DEFAULT 'section',
          meta JSONB NOT NULL DEFAULT '{{}}'::jsonb,
          entities JSONB NOT NULL DEFAULT '[]'::jsonb,
          restricted BOOLEAN NOT NULL DEFAULT FALSE,
          embedding {vtype}
        )
        """,
        "CREATE INDEX IF NOT EXISTS chunks_doc_seq_idx ON chunks(doc_id, seq)",
    ]


def migrate(conn) -> str:
    """스키마가 없으면 만든다. advisory lock 으로 여러 인스턴스가 동시에 켜져도 한 쪽만 만든다.

    반환값은 벡터 열의 실제 형태('vector(768)' 또는 'double precision[]')다.
    """
    # vector 확장 확인은 DDL 트랜잭션과 분리한다 — 확장이 없어 실패해도 배열 형태로 대체할 수 있게
    vtype = vector_column_type(conn)
    conn.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_KEY,))  # 세션 수준 잠금 — 끝나면 반드시 푼다
    try:
        with conn.transaction():
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at DOUBLE PRECISION NOT NULL)")
            row = conn.execute("SELECT max(version) AS v FROM schema_migrations").fetchone()
            version = row[0] or 0
            if version < 1:
                import time
                for stmt in _schema_v1(vtype):
                    conn.execute(stmt)
                conn.execute("INSERT INTO schema_migrations(version, applied_at) VALUES (1, %s) "
                             "ON CONFLICT (version) DO NOTHING", (time.time(),))
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_KEY,))
    meta = conn.execute("SELECT value FROM index_meta WHERE key = 'vector_type'").fetchone()
    if meta is None:
        with conn.transaction():
            conn.execute("INSERT INTO index_meta(key, value) VALUES ('vector_type', %s) "
                         "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (vtype,))
    else:
        vtype = meta[0]  # 스키마를 만든 시점의 형태가 진짜다 — 나중에 확장이 생겨도 열 형태는 안 바뀐다
    return vtype


def vec_literal(vec: list[float], vtype: str) -> str:
    """벡터를 SQL 문자열 리터럴로 — pgvector 는 '[...]', 배열은 '{...}' 입력 문법을 쓴다."""
    body = ",".join(repr(x) for x in vec)  # repr 은 왕복 정확 — 반올림하면 파일 모드와 검색 점수가 어긋난다
    return f"[{body}]" if vtype.startswith("vector") else "{" + body + "}"


def vec_out(val) -> list[float]:
    """pgvector 는 문자열로, double precision[] 는 리스트로 돌아온다 — 둘 다 list[float] 로 통일."""
    if val is None:
        return []
    if isinstance(val, str):
        return [float(x) for x in val.strip("[]{}").split(",") if x.strip()]
    return [float(x) for x in val]


def vec_cast(vtype: str) -> str:
    """INSERT 자리에 넣을 캐스트 — psycopg 가 문자열을 보내면 Postgres 가 파싱한다. CAST 형태는 여러 단어 형명에도 안전하다."""
    return f"CAST(%s AS {vtype})"


def jsonb_dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)
