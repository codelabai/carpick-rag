import os
import tempfile

# 테스트는 항상 모의 LLM·메모리 저장소로 — 환경에 키·URL 이 있어도 실제 서비스를 부르지 않는다(결과가 결정적이어야 한다).
# load_dotenv 는 이미 있는 환경 변수를 덮지 않으므로, app 을 import 하기 전에 빈 값으로 고정한다.
for _k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "CARPICK_DATABASE_URL", "DATABASE_URL",
           "NEO4J_URI", "NEO4J_USERNAME", "NEO4J_USER", "NEO4J_PASSWORD", "REDIS_URL"):
    os.environ[_k] = ""
os.environ["STATE_DIR"] = tempfile.mkdtemp(prefix="auth-test-")  # 로그인 감사 기록을 저장소 data/state 에 남기지 않게

from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from fastapi.testclient import TestClient
from jwt import PyJWK

from app.answer.memory import AnswerCache, ConversationStore
from app.answer.service import RagService
from app.ingest.index import KnowledgeIndex
from app.main import app, bucket
from app.security import aserver
from app.security.aserver import KID, PUBLIC_KEY, USERS, issue_token
from app.security.pkce import make_challenge, make_verifier
from app.security.tokens import inject_test_keys

REDIRECT = "http://localhost:8501/callback"
RESOURCE = aserver.RESOURCE
DEFAULT_SCOPE = {"kim.eval": "openid kb:read pricing:read", "lee.cs": "openid kb:read", "park.qa": "openid kb:read pricing:read"}


@pytest.fixture(scope="session", autouse=True)
def jwks_keys():
    """리소스 서버 검증기에 인가 서버 공개키를 심는다(공개키는 공개값이다)."""
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(PUBLIC_KEY, as_dict=True) | {"kid": KID, "use": "sig", "alg": "RS256"}
    inject_test_keys({KID: PyJWK.from_dict(jwk)})


@pytest.fixture(scope="session")
def index():
    return KnowledgeIndex().build()


@pytest.fixture()
def service(index):
    return RagService(index, store=ConversationStore(redis_url=""), cache=AnswerCache(redis_url=""))


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def as_client():
    return TestClient(aserver.app)


def mint(username: str, scope: str | None = None) -> str:
    rec = USERS[username]
    user = {"username": username, "name": rec["name"], "role": rec["role"], "dept": rec["dept"]}
    return issue_token(user, aserver.CLIENT_ID, scope or DEFAULT_SCOPE[username])


@pytest.fixture()
def auth():
    bucket.reset()

    def _h(username="lee.cs", scope=None):
        return {"Authorization": f"Bearer {mint(username, scope)}"}
    return _h


def pkce_flow(as_client, username="lee.cs", scope="openid kb:read", nonce="n-1", verifier=None, **over):
    """인가 코드 + PKCE 전체 흐름. (verifier, 인가 응답, 토큰 응답) 을 돌려준다."""
    v = verifier or make_verifier()
    data = {"response_type": "code", "client_id": aserver.CLIENT_ID, "redirect_uri": REDIRECT, "state": "s",
            "code_challenge": make_challenge(v), "code_challenge_method": "S256", "scope": scope,
            "resource": RESOURCE, "username": username, "password": "demo1234", "nonce": nonce, **over}
    r = as_client.post("/authorize", data=data, follow_redirects=False)
    if r.status_code != 302:
        return v, r, None
    code = parse_qs(urlparse(r.headers["location"]).query)["code"][0]
    t = as_client.post("/token", data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
                                       "client_id": aserver.CLIENT_ID, "code_verifier": v, "resource": RESOURCE})
    return v, r, t
