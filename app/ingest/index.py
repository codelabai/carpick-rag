"""지식 색인: 파일 → Element → 마스킹 → 청킹 → 메타데이터 → 임베딩·BM25·그래프. (Day002 비동기, Day024~031)

문서 15종을 asyncio.gather + to_thread 로 병렬 파싱한다(파일 I/O·OCR 이 서로를 기다리지 않게).
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path

from ..config import settings
from ..domain import entities_in
from ..search.bm25 import BM25
from ..search.embedding import HashEmbedder
from .chunking import recursive
from .masking import mask_pii
from .parsers import parse_file

ROLES = ("appraiser", "counselor", "auditor")
ROLE_LABEL = {"appraiser": "평가사", "counselor": "상담원", "auditor": "품질감사"}
AUDITOR = "auditor"  # 품질감사는 감사 목적으로 전체 열람 (마스킹된 상태로만)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    heading: str
    text: str
    category: str
    date: str
    roles: list[str]
    kind: str = "section"
    meta: dict = field(default_factory=dict)
    entities: list[str] = field(default_factory=list)
    restricted: bool = False  # 문단 단위 권한이 붙은 청크인가
    vector: list[float] = field(default_factory=list, repr=False)

    def visible_to(self, role: str) -> bool:
        return role == AUDITOR or role in self.roles

    def public(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "vector"}


@dataclass
class DocInfo:
    doc_id: str
    title: str
    category: str
    date: str
    path: str
    roles: list[str]
    format: str = ""
    chunks: int = 0
    restricted_chunks: int = 0
    masked: dict = field(default_factory=dict)
    ocr: dict = field(default_factory=dict)       # 스캔 문서: 페이지별 OCR 방법·신뢰도, 검토 대기 페이지
    image_notes: int = 0                          # PPTX 이미지 '설명 필요' 표시 수

    def visible_to(self, role: str) -> bool:
        return role == AUDITOR or role in self.roles


class KnowledgeIndex:
    def __init__(self, data_dir: Path | None = None, embedder: HashEmbedder | None = None):
        self.data_dir = data_dir or settings.data_dir
        self.embedder = embedder or HashEmbedder()
        self.chunks: list[Chunk] = []
        self.docs: dict[str, DocInfo] = {}
        self.bm25: BM25 | None = None
        self.graph = None  # graph.store.KnowledgeGraph — build 후 채워진다

    async def _load_doc(self, m: dict) -> tuple[DocInfo, list[Chunk]]:
        path = self.data_dir / "raw" / m["path"]
        elements = await asyncio.to_thread(parse_file, path)
        info = DocInfo(m["doc_id"], m["title"], m["category"], m["date"], m["path"], m["roles"], path.suffix[1:].upper())
        chunks: list[Chunk] = []
        for e_i, el in enumerate(elements):
            if el.kind == "ocr_page":
                info.ocr.setdefault("pages", []).append({"page": el.meta["page"], "method": el.meta["ocr"],
                                                         "confidence": el.meta["confidence"], "cost": el.meta["cost"]})
            info.image_notes += el.meta.get("images", 0)
            if not el.indexable:
                info.ocr.setdefault("review", []).append(el.meta.get("page"))
                continue  # 사람 검토 전에는 검색되면 안 된다 — 품질 낮은 근거가 답변에 섞이는 것을 막는다
            body, counts = mask_pii(el.text)  # 색인 '전'에 가린다: 이후 어떤 단계도 원문을 보지 못한다
            for k, v in counts.items():
                info.masked[k] = info.masked.get(k, 0) + v
            roles = el.roles if el.roles is not None else m["roles"]
            pieces = [body] if el.kind in ("table_row", "slide") else recursive(body, settings.chunk_max_chars)
            for c_i, piece in enumerate(pieces):
                ents = entities_in(f"{m['title']} {el.heading} {piece}")
                chunks.append(Chunk(f"{m['doc_id']}#{e_i}.{c_i}", m["doc_id"], m["title"], el.heading, piece,
                                    m["category"], m["date"], roles, el.kind, el.meta, ents, el.roles is not None))
                info.restricted_chunks += el.roles is not None
        info.chunks = len(chunks)
        return info, chunks

    async def build_async(self) -> "KnowledgeIndex":
        manifest = json.loads((self.data_dir / "manifest.json").read_text(encoding="utf-8"))
        results = await asyncio.gather(*(self._load_doc(m) for m in manifest["documents"]))
        self.docs, self.chunks = {}, []
        for info, chunks in results:
            self.docs[info.doc_id] = info
            self.chunks.extend(chunks)
        for c in self.chunks:
            c.vector = self.embedder.embed(f"{c.title} {c.heading} {c.text}")
        self.bm25 = BM25([f"{c.title} {c.heading} {c.text}" for c in self.chunks])
        from ..graph.store import build_graph  # 그래프는 청크(같은 chunk_id)를 근거로 만든다
        self.graph = build_graph(self.chunks)
        return self

    def build(self) -> "KnowledgeIndex":
        return asyncio.run(self.build_async())

    def visible_docs(self, role: str) -> list[DocInfo]:
        return [d for d in self.docs.values() if d.visible_to(role)]

    def by_id(self) -> dict[str, Chunk]:
        return {c.chunk_id: c for c in self.chunks}
