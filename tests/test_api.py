"""Day007·008·010·011·016·022: API, 인증 실패 6종, PRM, step-up, SSE·WebSocket, 토큰 버킷"""
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.config import settings
from app.security.aserver import ISSUER, KID, PRIVATE_KEY, RESOURCE
from tests.conftest import mint

Q = {"question": "CP-1003 리콜 대상이야?"}


def forge(**over):
    now = int(time.time())
    claims = {"sub": "lee.cs", "name": "이오리", "role": "counselor", "dept": "고객상담센터", "scope": "kb:read",
              "iss": ISSUER, "aud": RESOURCE, "iat": now, "exp": now + 600, **over}
    return jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": KID})


def test_auth_failures_six(client):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    bad_sig = jwt.encode({"sub": "lee.cs", "scope": "kb:read", "aud": RESOURCE, "iss": ISSUER, "exp": time.time() + 60},
                         other, algorithm="RS256", headers={"kid": KID})
    cases = [None, "abc", bad_sig, forge(exp=int(time.time()) - 5), forge(aud="https://other-api.example"),
             forge(iss="https://evil.example")]
    for tok in cases:  # 없음 · 형식 오류 · 서명 위조 · 만료 · aud 불일치(토큰 무단 전달) · iss 불일치
        h = {"Authorization": f"Bearer {tok}"} if tok else {}
        assert client.post("/chat", json=Q, headers=h).status_code == 401


def test_prm_discovery_chain(client):
    r = client.get("/me")
    assert r.status_code == 401 and "resource_metadata=" in r.headers["www-authenticate"]
    prm = client.get("/.well-known/oauth-protected-resource").json()
    assert prm["resource"] == RESOURCE and prm["authorization_servers"] == [settings.as_url]


def test_stepup_audit(client, auth):
    r = client.get("/audit/conversations", headers=auth("park.qa"))  # 로그인 기본 scope 에는 audit:read 가 없다
    assert r.status_code == 403
    assert 'error="insufficient_scope"' in r.headers["www-authenticate"] and "audit:read" in r.json()["detail"]["scope"]
    client.post("/chat", json=Q, headers=auth("lee.cs"))
    ok = client.get("/audit/conversations", headers=auth("park.qa", "openid kb:read pricing:read audit:read"))
    assert ok.status_code == 200 and any(a["user"] == "lee.cs" for a in ok.json()["activity"])
    assert isinstance(ok.json()["auth"], list)   # 인가 서버가 남긴 로그인·권한 상승 기록도 함께 본다


def test_pricing_scope(client, auth):
    assert client.get("/tools/depreciation/CP-1003", headers=auth("lee.cs")).status_code == 403
    r = client.get("/tools/depreciation/CP-1003", headers=auth("kim.eval"))
    assert r.status_code == 200 and r.json()["estimate"] == 1488


def test_documents_by_role(client, auth):
    assert client.get("/documents", headers=auth("lee.cs")).json()["visible"] == 11
    assert client.get("/documents", headers=auth("kim.eval")).json()["visible"] == 12
    assert client.get("/documents", headers=auth("park.qa")).json()["visible"] == 15


def test_validation_error(client, auth):
    assert client.post("/chat", json={"question": "x"}, headers=auth()).status_code == 422


def test_sse_order(client, auth):
    r = client.post("/chat/stream", json=Q, headers=auth())
    events = [l.split(": ", 1)[1] for l in r.text.splitlines() if l.startswith("event:")]
    assert events[0] == "meta" and events[-1] == "done" and events.count("token") > 5


def test_websocket_chat(client, auth):
    with client.websocket_connect("/ws/chat") as ws:
        ws.send_json({"token": mint("lee.cs"), "question": "단순 변심 환불 조건은?"})
        events = []
        while not events or events[-1] != "done":
            events.append(ws.receive_json()["event"])
        assert events[0] == "meta" and "token" in events


def test_websocket_rejects_bad_token(client):
    with client.websocket_connect("/ws/chat") as ws:
        ws.send_json({"token": "nope", "question": "안녕하세요"})
        assert ws.receive_json()["data"]["error"] == "invalid_token"


def test_token_bucket_429(client, auth):
    h = auth("kim.eval")
    codes = [client.post("/search", json=Q, headers=h).status_code for _ in range(settings.bucket_capacity + 1)]
    assert codes[0] == 200 and codes[-1] == 429


def test_vehicle_profile_and_graph(client, auth):
    p = client.get("/vehicles/CP-1007", headers=auth()).json()
    assert p["replaced"] == ["뒤범퍼", "트렁크리드"] and p["panel_source"] == "성능·상태점검기록부"
    assert p["recalls"]["items"][0]["done"] is False and "digraph" in p["graph_dot"]
    q = client.post("/graph/query", json={"question": "리콜 미조치 매물"}, headers=auth()).json()
    assert q["matched"] and len(q["queries"][0]["rows"]) == 4


def test_cypher_console_is_read_only(client, auth):
    r = client.post("/graph/cypher", json={"cypher": "MATCH (v:Vehicle) DETACH DELETE v RETURN v.id LIMIT 1"},
                    headers=auth()).json()
    assert r["error"] and not r["rows"]


def test_history_roundtrip(client, auth):
    h = auth("kim.eval")
    client.delete("/history", headers=h)
    client.post("/chat", json=Q, headers=h)
    assert len(client.get("/history", headers=h).json()["turns"]) == 1
