"""지식 색인의 PostgreSQL 저장소. (Day014 PostgreSQL + pgvector, Day015 캐시 계층)

data/raw 문서를 파싱·마스킹·청킹·임베딩한 결과는 '지문(fingerprint)'이 같은 한 그대로 다시 쓸 수 있는
파생물이다. Postgres 가 설정되어 있으면

- 부팅 때 지문이 같으면: 파일 파싱·OCR·임베딩을 건너뛰고 Postgres 에서 적재한다(빠른 기동, 인스턴스 간 공유)
- 다르거나 비어 있으면: 파일에서 만든 뒤 Postgres 에 덮어쓴다(쓰기 통과, write-through)

검색은 어느 경로든 같은 인메모리 하이브리드라 결과가 같다. pgvector 의 vector 형은 fp32 라
배열(fp64) 경로와 소수점 끝자리가 다를 수 있지만 순위에 영향은 없다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

from ..db import jsonb_dumps, vec_cast, vec_literal, vec_out
from .index import Chunk, DocInfo

log = logging.getLogger("carpick")

INDEX_FORMAT_VERSION = "1"  # 파서·마스킹·청킹 규칙이 바뀌면 올린다 — 저장된 색인을 무효화한다


def fingerprint(data_dir: Path, embedder, chunk_max_chars: int) -> str:
    """원천 데이터와 색인 규칙의 해시. 파일이 하나라도 바뀌면 값이 달라진다."""
    h = hashlib.sha256()
    h.update(INDEX_FORMAT_VERSION.encode())
    h.update(embedder.name.encode())
    h.update(str(chunk_max_chars).encode())
    h.update((data_dir / "manifest.json").read_bytes())
    for p in sorted((data_dir / "raw").rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(data_dir / "raw")).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def _insert_chunks(conn, chunks: list[Chunk], vtype: str) -> None:
    cast = vec_cast(vtype)
    sql = ("INSERT INTO chunks(chunk_id, seq, doc_id, title, heading, text, category, date, roles, kind, meta, entities, restricted, embedding)"
           " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s," + cast + ")")
    for i, c in enumerate(chunks):
        conn.execute(sql, (c.chunk_id, i, c.doc_id, c.title, c.heading, c.text, c.category, c.date,
                           jsonb_dumps(c.roles), c.kind, jsonb_dumps(c.meta), jsonb_dumps(c.entities),
                           c.restricted, vec_literal(c.vector, vtype)))


def save_index(conn, index, fp: str, vtype: str) -> None:
    """색인 전체를 한 트랜잭션으로 교체한다. 부분 갱신은 없다 — 지문이 다르면 전부 다시 만든 것이므로."""
    t = time.perf_counter()
    with conn.transaction():
        conn.execute("TRUNCATE chunks, documents")
        for d in index.docs.values():
            conn.execute(
                "INSERT INTO documents(doc_id, title, category, date, path, roles, format, chunks, restricted_chunks, masked, ocr, image_notes)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (d.doc_id, d.title, d.category, d.date, d.path, jsonb_dumps(d.roles), d.format, d.chunks,
                 d.restricted_chunks, jsonb_dumps(d.masked), jsonb_dumps(d.ocr), d.image_notes))
        _insert_chunks(conn, index.chunks, vtype)
        conn.execute("INSERT INTO index_meta(key, value) VALUES ('fingerprint', %s) "
                     "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (fp,))
    log.info(json.dumps({"event": "index_saved", "chunks": len(index.chunks), "ms": round((time.perf_counter() - t) * 1000)}))


def stored_fingerprint(conn) -> str | None:
    try:
        row = conn.execute("SELECT value FROM index_meta WHERE key = 'fingerprint'").fetchone()
        return row[0] if row else None
    except Exception:
        return None


def load_index(conn, vtype: str) -> tuple[dict[str, DocInfo], list[Chunk]]:
    """Postgres 에 적재된 문서·청크를 seq 순으로 읽어 인메모리 객체로 만든다."""
    docs: dict[str, DocInfo] = {}
    for r in conn.execute("SELECT doc_id, title, category, date, path, roles, format, chunks, restricted_chunks, masked, ocr, image_notes"
                          " FROM documents ORDER BY doc_id").fetchall():
        info = DocInfo(r[0], r[1], r[2], r[3], r[4], list(r[5]), r[6])
        info.chunks, info.restricted_chunks, info.masked, info.ocr, info.image_notes = r[7], r[8], dict(r[9]), dict(r[10]), r[11]
        docs[r[0]] = info
    chunks: list[Chunk] = []
    for r in conn.execute("SELECT chunk_id, doc_id, title, heading, text, category, date, roles, kind, meta, entities, restricted, embedding"
                          " FROM chunks ORDER BY seq").fetchall():
        c = Chunk(r[0], r[1], r[2], r[3], r[4], r[5], r[6], list(r[7]), r[8], dict(r[9]), list(r[10]), r[11])
        c.vector = vec_out(r[12])
        chunks.append(c)
    return docs, chunks
