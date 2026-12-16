"""FastAPI 리소스 서버. (Day006 구조, Day007 DI·Pydantic, Day008 SSE·WebSocket, Day010 제한·로그, Day011 PRM, Day016 step-up)

토큰 발급은 인가 서버(app.security.aserver, :8011)가 하고, 이 서버는 공개키로 검증만 한다.
실행: uvicorn app.main:app --port 8010   (인가 서버: uvicorn app.security.aserver:app --port 8011)

scope 와 엔드포인트
  kb:read      지식 검색·답변·매물·그래프        (모든 역할)
  pricing:read 감가 계산 도구                     (평가사·품질감사)
  audit:read   대화 감사 로그                     (품질감사 — 로그인 때는 받지 않고 필요할 때 step-up)
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from .answer.service import RagService
from .answer.tools import estimate_depreciation, vehicle_profile
from .config import ROOT, settings
from .graph.cypher import text2cypher
from .ingest.index import KnowledgeIndex
from .search.retriever import search
from .security import authlog
from .security.ratelimit import TokenBucket
from .security.tokens import ROLE_LABEL, TokenError, User, verify

log = logging.getLogger("carpick")
logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


class State:
    service: RagService | None = None
    index_ms: float = 0.0
    runner = None       # graph.neo4jstore.MemoryGraphRunner | Neo4jRunner — /graph/* 질의 실행기
    neo4j_synced = ""   # 'synced' | 'current' | '' — 이번 기동에서 Neo4j 동기화 결과


state = State()
bucket = TokenBucket(settings.bucket_capacity, settings.bucket_refill_per_sec)


def _setup_graph_runner(index):
    """NEO4J_URI 가 있고 연결되면 그래프를 동기화하고 Neo4j 실행기를, 아니면 메모리 실행기를 돌려준다."""
    from .graph.neo4jstore import MemoryGraphRunner, Neo4jRunner, connect_neo4j, sync_graph
    driver = connect_neo4j(settings.neo4j_uri, settings.neo4j_username, settings.neo4j_password)
    if driver is None:
        return MemoryGraphRunner(index.graph), ""
    try:
        result = sync_graph(driver, index.graph, index.fp, settings.neo4j_scope)
        return Neo4jRunner(driver, settings.neo4j_scope), result
    except Exception as e:
        log.warning(json.dumps({"event": "neo4j_sync_failed", "reason": type(e).__name__}))
        return MemoryGraphRunner(index.graph), ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    t = time.perf_counter()
    index = await KnowledgeIndex().build_async()
    state.runner, state.neo4j_synced = await asyncio.to_thread(_setup_graph_runner, index)
    state.service = RagService(index)
    state.index_ms = round((time.perf_counter() - t) * 1000)
    log.info(json.dumps({"event": "index_ready", "chunks": len(index.chunks), "ms": state.index_ms,
                         "index_store": index.backend, "graph_store": state.runner.backend}))
    yield


app = FastAPI(title="carpick-rag API", version="1.0.0", lifespan=lifespan,
              description="카픽모빌리티 평가사·상담원용 중고차 지식 챗봇 API (교육용 가상 데이터)")


@app.middleware("http")
async def access_log(request: Request, call_next):
    """JSON 구조화 로그 + 요청 ID (Day010). 질문 본문·토큰은 로그에 남기지 않는다."""
    rid = request.headers.get("x-request-id", uuid.uuid4().hex[:12])
    t = time.perf_counter()
    response = await call_next(request)
    response.headers["x-request-id"] = rid
    log.info(json.dumps({"event": "http", "rid": rid, "method": request.method, "path": request.url.path,
                         "status": response.status_code, "ms": round((time.perf_counter() - t) * 1000, 1)}))
    return response


# ---------------------------------------------------------------- 인가
PRM_PATH = "/.well-known/oauth-protected-resource"
SCOPES = ["kb:read", "pricing:read", "audit:read"]


def oauth_challenge(e: TokenError, prm_url: str) -> HTTPException:
    """401 invalid_token / 403 insufficient_scope 를 WWW-Authenticate 챌린지로 (Day011, Day016)."""
    parts = [f'resource_metadata="{prm_url}"', f'error="{e.error}"']
    if e.status == 403 and e.scope:
        parts.append(f'scope="{e.scope}"')
    return HTTPException(e.status, {"error": e.error, "error_description": e.desc, "scope": e.scope or None},
                         headers={"WWW-Authenticate": "Bearer " + ", ".join(parts)})


bearer = HTTPBearer(auto_error=False)


def require(*scopes: str):
    def dep(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
        prm_url = str(request.base_url).rstrip("/") + PRM_PATH
        if cred is None:
            raise oauth_challenge(TokenError("invalid_token", "Bearer 토큰이 필요합니다"), prm_url)
        try:
            return verify(cred.credentials, set(scopes))
        except TokenError as e:
            raise oauth_challenge(e, prm_url) from e
    return dep


def limited(user: User = Depends(require("kb:read"))) -> User:
    """사용자별 토큰 버킷. 비면 429 와 Retry-After."""
    if not bucket.allow(user.username):
        wait = max(1, round(bucket.retry_after(user.username)))
        raise HTTPException(429, "요청이 너무 많습니다. 잠시 후 다시 시도하세요", headers={"Retry-After": str(wait)})
    return user


def svc() -> RagService:
    if state.service is None:
        raise HTTPException(503, "색인을 준비 중입니다")
    return state.service


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=500, examples=["CP-1003 리콜 대상이야?"])


class CypherIn(BaseModel):
    cypher: str = Field(min_length=10, max_length=1000)
    params: dict = Field(default_factory=dict)


# ---------------------------------------------------------------- 공개
def _build_sig() -> str:
    try:
        from .buildsig import code_hash
        return code_hash()
    except Exception:
        return ""


@app.get("/health")
def health():
    s = state.service
    return {"status": "ok" if s else "starting", "chunks": len(s.index.chunks) if s else 0,
            "docs": len(s.index.docs) if s else 0, "model": s.llm.name if s else None,
            "memory": s.store.backend if s else None, "embedder": s.index.embedder.name if s else None,
            "index_store": s.index.backend if s else None, "postgres": (s.index.pg or None) if s else None,
            "graph_store": state.runner.backend if state.runner else None, "neo4j_synced": state.neo4j_synced or None,
            "graph": s.index.graph.stats() if s else None, "index_ms": state.index_ms, "build": _build_sig()}


@app.get(PRM_PATH)
def protected_resource_metadata():
    """RFC 9728 PRM (Day011). 토큰 없이 읽을 수 있는 유일한 문서 — 클라이언트는 여기서 인가 서버를 찾는다."""
    return {"resource": settings.resource_uri, "authorization_servers": [settings.as_url],
            "scopes_supported": SCOPES, "bearer_methods_supported": ["header"],
            "resource_name": "카픽모빌리티 중고차 지식 API"}


# ---------------------------------------------------------------- kb:read
@app.get("/me")
def me(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    return {"username": user.username, "name": user.name, "role": user.role, "dept": user.dept,
            "role_label": ROLE_LABEL[user.role], "scope": sorted(user.scope),
            "rate_remaining": bucket.remaining(user.username), "cache": s.cache.stats()}


@app.get("/documents")
def documents(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    out = []
    for d in s.index.visible_docs(user.role):
        visible = [c for c in s.index.chunks if c.doc_id == d.doc_id and c.visible_to(user.role)]
        out.append({**d.__dict__, "visible_chunks": len(visible), "preview": visible[0].text if visible else ""})
    return {"total_in_system": len(s.index.docs), "visible": len(out), "documents": out}


@app.post("/search")
def search_api(body: AskIn, user: User = Depends(limited), s: RagService = Depends(svc)):
    r = search(s.index, body.question, user.role, k=settings.top_k)
    return {"allowed_chunks": r["allowed"], "before_rerank": r["before_rerank"],
            "results": [h.to_dict() for h in r["candidates"]]}


@app.post("/chat")
def chat(body: AskIn, user: User = Depends(limited), s: RagService = Depends(svc)):
    return s.ask(body.question, user.username, user.role, set(user.scope))


def _events(result: dict):
    meta = {k: v for k, v in result.items() if k != "answer"}
    yield "meta", meta
    text = result["answer"]
    for i in range(0, len(text), 4):
        yield "token", text[i:i + 4]
    yield "done", {}


@app.post("/chat/stream")
async def chat_stream(body: AskIn, user: User = Depends(limited), s: RagService = Depends(svc)):
    """SSE (Day008): meta → token × N → done. 인용 검증을 마친 답변만 흘려보낸다(검증 후 스트리밍)."""
    result = await asyncio.to_thread(s.ask, body.question, user.username, user.role, set(user.scope))

    async def gen():
        for ev, data in _events(result):
            yield f"event: {ev}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
            if ev == "token":
                await asyncio.sleep(0.01)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.websocket("/ws/chat")
async def ws_chat(ws: WebSocket):
    """WebSocket 채팅 (Day008). 브라우저 WebSocket 은 헤더를 못 붙이므로 첫 메시지로 토큰을 보낸다.

    첫 메시지: {"token": "...", "question": "..."} → 이후 {"question": "..."} 를 계속 보낼 수 있다.
    """
    await ws.accept()
    try:
        first = await ws.receive_json()
        user = verify(first.get("token", ""), {"kb:read"})
    except TokenError as e:
        await ws.send_json({"event": "error", "data": {"error": e.error, "error_description": e.desc}})
        await ws.close(code=4401)
        return
    msg = first
    try:
        while True:
            q = (msg.get("question") or "").strip()
            if len(q) >= 2:
                if not bucket.allow(user.username):
                    await ws.send_json({"event": "error", "data": {"error": "rate_limited"}})
                else:
                    result = await asyncio.to_thread(svc().ask, q, user.username, user.role, set(user.scope))
                    for ev, data in _events(result):
                        await ws.send_json({"event": ev, "data": data})
            msg = await ws.receive_json()
    except WebSocketDisconnect:
        return


@app.get("/vehicles")
def vehicles(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    rows = []
    for c in s.index.chunks:
        if c.doc_id == "LST-2027Q1" and c.visible_to(user.role):
            cells = dict(p.split(": ", 1) for p in c.text.split(" / "))
            rows.append(cells)
    return {"vehicles": rows}


@app.get("/vehicles/{vid}")
def vehicle(vid: str, user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    prof = vehicle_profile(s.index, vid.upper(), user.role)
    if not prof:
        raise HTTPException(404, "매물을 찾을 수 없습니다")
    prof["graph_dot"] = s.index.graph.to_dot([f"Vehicle:{vid.upper()}"], user.role, hops=2,
                                             highlight={p for it in prof["recalls"]["items"] for p in it["path"]})
    return prof


@app.post("/graph/query")
def graph_query(body: AskIn, user: User = Depends(limited), s: RagService = Depends(svc)):
    """자연어 → Text2Cypher → 실행 (Day037). 해당 의도가 없으면 matched=False."""
    out = []
    for intent, cy, params in text2cypher(body.question):
        r = state.runner.run(cy, params, user.role)
        out.append({"intent": intent, "cypher": cy, "params": params, "columns": r.columns, "rows": r.rows,
                    "evidence": r.evidence, "error": r.error, "paths": r.paths})
    focus = sorted({n for q in out for p in q["paths"] for n in p})
    dot = s.index.graph.to_dot(focus or None, user.role, hops=0 if focus else 1, highlight=set(focus))
    return {"matched": bool(out), "queries": out, "dot": dot}


@app.post("/graph/cypher")
def graph_cypher(body: CypherIn, user: User = Depends(limited), s: RagService = Depends(svc)):
    """직접 입력한 Cypher 실행 — 읽기 전용 검사(쓰기 절·스키마 밖·LIMIT)를 통과해야 한다."""
    r = state.runner.run(body.cypher, body.params, user.role)
    return {"columns": r.columns, "rows": r.rows, "evidence": r.evidence, "error": r.error}


@app.get("/graph/overview")
def graph_overview(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    g = s.index.graph
    return {"stats": g.stats(), "rejected": g.rejected, "dot": g.to_dot(None, user.role)}


@app.get("/graph/export.cypher", response_class=PlainTextResponse)
def graph_export(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    """Neo4j 에 붙여 넣을 MERGE 스크립트 (Day019)."""
    return s.index.graph.to_cypher_script()


# ---------------------------------------------------------------- pricing:read
@app.get("/tools/depreciation/{vid}")
def depreciation(vid: str, user: User = Depends(require("kb:read", "pricing:read")), s: RagService = Depends(svc)):
    out = estimate_depreciation(s.index, vid.upper(), user.role, set(user.scope))
    if out.get("error"):
        raise HTTPException(404 if out["error"] == "not_found" else 403, out)
    return out


# ---------------------------------------------------------------- audit:read (step-up)
@app.get("/audit/conversations")
def audit_conversations(user: User = Depends(require("audit:read")), s: RagService = Depends(svc)):
    """품질감사 전용 (Day016). audit:read 없는 토큰은 403 insufficient_scope + 필요 scope 힌트를 받는다.
    화면은 그 힌트로 인가 서버에 더 넓은 scope 를 다시 요청(step-up)한 뒤 재시도한다."""
    return {"auditor": user.username, "activity": s.store.all_activity(), "cache": s.cache.stats(),
            "auth": authlog.recent()}  # 로그인·권한 상승 기록(인가 서버가 남긴 파일)


@app.get("/history")
def history(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    return {"turns": s.store.get(user.username)}


@app.delete("/history")
def clear_history(user: User = Depends(require("kb:read")), s: RagService = Depends(svc)):
    s.store.clear(user.username)
    return {"cleared": True}


@app.get("/eval/report")
def eval_report(user: User = Depends(require("kb:read"))):
    p = ROOT / "eval" / "report.json"
    if not p.exists():
        raise HTTPException(404, "평가 리포트가 없습니다. python -m eval.run_eval 을 먼저 실행하세요")
    return json.loads(p.read_text(encoding="utf-8"))
