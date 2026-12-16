"""Day009·010·012·013: OAuth 2.1 + PKCE 인가 서버, OIDC id_token"""
import jwt
import pytest

from app.security import aserver, authlog
from app.security.oidc import OIDCError, validate_id_token
from app.security.tokens import TokenError, verify
from tests.conftest import REDIRECT, pkce_flow


def test_full_flow_issues_access_and_id_token(as_client):
    _, r, t = pkce_flow(as_client, "kim.eval", "openid kb:read pricing:read", nonce="n-42")
    assert r.status_code == 302 and t.status_code == 200
    body = t.json()
    user = verify(body["access_token"], {"kb:read", "pricing:read"})
    assert user.role == "appraiser"
    claims = validate_id_token(body["id_token"], as_client.get("/jwks.json").json(), aserver.ISSUER,
                               aserver.CLIENT_ID, "n-42")
    assert claims["sub"] == "kim.eval"


def test_id_token_nonce_and_audience(as_client):
    _, _, t = pkce_flow(as_client, nonce="real")
    jwks = as_client.get("/jwks.json").json()
    with pytest.raises(OIDCError, match="nonce"):
        validate_id_token(t.json()["id_token"], jwks, aserver.ISSUER, aserver.CLIENT_ID, "attacker")
    with pytest.raises(OIDCError, match="aud"):  # access_token 을 id_token 자리에 넣으면 aud 가 다르다
        validate_id_token(t.json()["access_token"], jwks, aserver.ISSUER, aserver.CLIENT_ID, "real")


def test_no_openid_no_id_token(as_client):
    _, _, t = pkce_flow(as_client, scope="kb:read")
    assert "id_token" not in t.json()


def test_metadata(as_client):
    m = as_client.get("/.well-known/openid-configuration").json()
    assert m["code_challenge_methods_supported"] == ["S256"] and m["grant_types_supported"] == ["authorization_code"]


def test_wrong_verifier_and_code_reuse(as_client):
    from urllib.parse import parse_qs, urlparse

    from app.security.pkce import make_challenge, make_verifier
    v = make_verifier()
    r = as_client.post("/authorize", follow_redirects=False, data={
        "response_type": "code", "client_id": aserver.CLIENT_ID, "redirect_uri": REDIRECT, "state": "s",
        "code_challenge": make_challenge(v), "scope": "kb:read", "username": "lee.cs", "password": "demo1234"})
    code = parse_qs(urlparse(r.headers["location"]).query)["code"][0]
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT, "client_id": aserver.CLIENT_ID}
    bad = as_client.post("/token", data={**form, "code_verifier": make_verifier()})
    assert bad.json()["detail"]["error"] == "invalid_grant"  # 가로챈 코드 + 다른 verifier
    again = as_client.post("/token", data={**form, "code_verifier": v})
    assert again.json()["detail"]["error"] == "invalid_grant"  # 실패한 시도로도 코드는 이미 소모됐다


def test_authorize_rejections(as_client):
    _, r, _ = pkce_flow(as_client, redirect_uri="http://evil.example/cb")
    assert r.status_code == 400 and "location" not in r.headers
    _, r, _ = pkce_flow(as_client, username="lee.cs", scope="kb:read pricing:read")
    assert r.json()["detail"]["error"] == "invalid_scope"  # 상담원은 pricing:read 상한 밖
    _, r, _ = pkce_flow(as_client, resource="https://other-api.example")
    assert r.json()["detail"]["error"] == "invalid_target"
    _, r, _ = pkce_flow(as_client, password="wrong")
    assert r.status_code == 401


def test_stepup_scope_is_issued_only_to_auditor(as_client):
    _, _, t = pkce_flow(as_client, "park.qa", "openid kb:read pricing:read audit:read")
    assert "audit:read" in t.json()["scope"]
    with pytest.raises(TokenError) as e:
        verify(pkce_flow(as_client, "park.qa", "openid kb:read")[2].json()["access_token"], {"audit:read"})
    assert e.value.status == 403 and "audit:read" in e.value.scope


# ---------------------------------------------------------------- 로그인 보호 (Day010 제한 · Day016 step-up)
@pytest.fixture()
def fresh_fails():
    aserver.FAILS.clear()
    yield
    aserver.FAILS.clear()


def test_lockout_after_repeated_failures(as_client, fresh_fails):
    n = aserver.settings.login_max_fails
    for _ in range(n - 1):
        _, r, _ = pkce_flow(as_client, username='kim.eval', password='wrong')
        assert r.status_code == 401
    _, r, _ = pkce_flow(as_client, username='kim.eval', password='wrong')
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0       # n 번째 실패에서 잠긴다
    _, r, _ = pkce_flow(as_client, username='kim.eval')                                                     # 잠긴 동안은 맞는 비밀번호도 거부
    assert r.status_code == 429
    aserver.FAILS['kim.eval']["until"] = 0                                 # 잠금 시간이 지나면
    _, r, _ = pkce_flow(as_client, username='kim.eval')
    assert r.status_code == 302


def test_success_resets_failure_count(as_client, fresh_fails):
    for _ in range(aserver.settings.login_max_fails - 1):
        pkce_flow(as_client, username='lee.cs', password='wrong')
    _, r, _ = pkce_flow(as_client, username='lee.cs')
    assert r.status_code == 302 and 'lee.cs' not in aserver.FAILS
    _, r, _ = pkce_flow(as_client, username='lee.cs', password='wrong')
    assert r.status_code == 401                                              # 다시 1회부터 센다


def test_password_hash_salted_per_account():
    (s1, h1), (s2, h2) = aserver.CREDENTIALS['kim.eval'], aserver.CREDENTIALS['lee.cs']
    assert s1 != s2 and h1 != h2                                             # 같은 비밀번호라도 해시가 다르다
    assert aserver.authenticate('kim.eval', aserver.settings.demo_password)["name"]
    assert aserver.authenticate("nobody", aserver.settings.demo_password) is None
    assert all("pw" not in u for u in aserver.USERS.values())                # 계정 원장에 해시를 두지 않는다


def test_empty_scope_gets_role_default_login_scope(as_client, fresh_fails):
    """scope 를 비우면 역할별 기본 로그인 scope — 권한 상승 scope 는 들어가지 않는다."""
    _, r, t = pkce_flow(as_client, username='park.qa', scope='')
    assert t.status_code == 200 and set(t.json()["scope"].split()) == {'kb:read', 'openid', 'pricing:read'} and t.json()["expires_in"] == aserver.TOKEN_TTL


def test_step_up_token_is_short_lived_and_audited(as_client, fresh_fails):
    _, r, t = pkce_flow(as_client, username='park.qa', scope='openid kb:read pricing:read audit:read')
    assert t.status_code == 200 and t.json()["expires_in"] == aserver.STEPUP_TTL
    c = jwt.decode(t.json()["access_token"], options={"verify_signature": False})
    assert c["exp"] - c["iat"] == aserver.STEPUP_TTL and 'audit:read' in c["scope"].split()
    pkce_flow(as_client, username='lee.cs', password='wrong')
    events = [(a["event"], a["user"]) for a in authlog.recent(20)]
    assert ("step_up", 'park.qa') in events and ("login_failed", 'lee.cs') in events
    assert all("password" not in a and "pw" not in a for a in authlog.recent(20))
