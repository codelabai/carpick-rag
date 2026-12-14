"""carpick-rag 화면의 클라이언트 쪽 — 세션 상태 · API 호출 · OAuth 2.1 + PKCE + OIDC (Day009·010) · SSE 수신 (Day008).

화면 모듈(cr_public · cr_shell · cr_pages)은 서버와 이 모듈로만 이야기한다.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
API = os.getenv("API_URL", "http://127.0.0.1:8010")  # localhost 는 Windows 에서 IPv6(::1) 시도로 호출마다 수 초 지연된다
AS_URL = os.getenv("AS_URL", "http://127.0.0.1:8011")
REDIRECT_URI = "http://localhost:8501/callback"
CLIENT_ID = "carpick-ui"
RESOURCE = os.getenv("RESOURCE_URI", "https://carpick-rag.local/api")
ROLE_KO = {"appraiser": "평가사", "counselor": "상담원", "auditor": "품질감사"}

ss = st.session_state

PERSONAS = [
    {"username": "kim.eval", "avatar": "kim", "name": "김모란", "role": "appraiser", "role_ko": "평가사", "dept": "매입평가팀 · 평가사",
     "scope": "openid kb:read pricing:read",
     "can": ["매물대장·성능점검기록부·정비이력", "감가 산정 기준(HWPX)·매입 원가", "감가 계산 도구 (pricing:read)", "정비 교육 자료(PPTX)"],
     "cannot": ["고객 상담 기록·응대 매뉴얼", "품질감사 보고서"]},
    {"username": "lee.cs", "avatar": "lee", "name": "이오리", "role": "counselor", "role_ko": "상담원", "dept": "고객상담센터 · 상담원",
     "scope": "openid kb:read",
     "can": ["매물대장·성능점검기록부·리콜 공지", "보증·고지 규정, 상담 매뉴얼", "고객 상담 기록 (개인정보 마스킹)"],
     "cannot": ["매입 원가·감가 산정 기준", "감가 계산 도구", "품질감사 보고서"]},
    {"username": "park.qa", "avatar": "park", "name": "박미금", "role": "auditor", "role_ko": "품질감사", "dept": "품질감사팀 · 감사",
     "scope": "openid kb:read pricing:read",
     "can": ["모든 문서 열람 (개인정보는 마스킹된 상태)", "감가 계산 도구 (pricing:read)", "감사 로그는 필요할 때 step-up 으로"],
     "cannot": []},
]
QUICK = {
    "appraiser": ["CP-1003 감가 계산해줘", "리콜 미조치 매물 알려줘", "침수차 식별 방법은?", "주행거리 감가 기준은?", "고객 A 상담 내용은?"],
    "counselor": ["CP-1003 사고 이력 알려줘", "그 차 리콜 대상이야?", "CP-1003 감가 계산해줘", "CP-1003 사고 이력 빼고 안내해줘",
                  "CP-1012 에어백 경고등 이력 있어?", "단순 변심 환불 조건은?"],
    "auditor": ["1분기 품질감사 적발 사항은?", "리콜 미조치 매물 알려줘", "고객 B 상담 내용은?", "미스터리 쇼퍼 점검 일정은?"],
}
DEFAULTS = {"token": None, "user": None, "oauth": None, "messages": [], "last": None, "pending": None,
            "audit_try": False, "flash": None, "gq": {}}


def init_state() -> None:
    for k, v in DEFAULTS.items():
        ss.setdefault(k, v)


def logout(flash: str | None = None) -> None:
    for k, v in DEFAULTS.items():
        ss[k] = type(v)() if isinstance(v, (list, dict)) else v
    ss.flash = flash


def api(method: str, path: str, **kw) -> httpx.Response:
    """Bearer 토큰을 붙여 API 를 부른다. 토큰이 만료돼 401 이 오면 세션을 비우고 출입증 선택 화면으로 돌아간다."""
    headers = {"Authorization": f"Bearer {ss.token}"} if ss.token else {}
    r = httpx.request(method, f"{API}{path}", headers=headers, timeout=60, **kw)
    if r.status_code == 401 and ss.token:
        logout("로그인이 만료됐어요. 출입증을 다시 선택해 주세요.")
        st.rerun()
    return r


def persona(username: str | None = None) -> dict:
    return next(x for x in PERSONAS if x["username"] == (username or ss.user["username"]))


def health() -> dict:
    try:
        return httpx.get(f"{API}/health", timeout=3).json()
    except (httpx.HTTPError, ValueError):
        return {}


def local_report() -> dict | None:
    """랜딩(로그인 전)의 성과 숫자 — 같은 저장소의 평가 리포트 파일을 읽는다(API 의 /eval/report 는 토큰이 필요)."""
    try:
        return json.loads((ROOT / "eval" / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def detail_of(r: httpx.Response) -> str:
    """오류 응답의 사람이 읽을 설명. 429 는 Retry-After 를 붙인다."""
    if r.status_code == 429:
        return f"요청이 너무 많아요(토큰 버킷). {r.headers.get('retry-after', '1')}초 뒤에 다시 시도하세요."
    try:
        d = r.json().get("detail")
    except ValueError:
        return r.text[:200]
    if isinstance(d, dict):
        return str(d.get("error_description") or d.get("message") or d.get("error") or d)
    return str(d)


# ---------------------------------------------------------------- OAuth 2.1 + PKCE + OIDC 클라이언트
def oauth_login(username: str, password: str, scope: str) -> dict:
    """인가 코드 + PKCE (Day009) 와 id_token 검증 (Day010). 단계마다 기록해 계정 메뉴에 보여 준다.

    데모 단순화: 운영에서는 브라우저가 인가 서버 로그인 페이지로 이동하고 화면은 비밀번호를 보지 못한다.
    Streamlit Cloud 는 외부 포트가 하나뿐이라 화면 서버가 사용자 에이전트를 겸한다. 흐름(code·verifier·state·nonce·aud)은 스펙 그대로다.
    """
    import secrets

    import jwt as pyjwt

    from app.security.oidc import validate_id_token
    from app.security.pkce import make_challenge, make_verifier

    verifier, state, nonce = make_verifier(), secrets.token_urlsafe(12), secrets.token_urlsafe(12)
    challenge = make_challenge(verifier)
    steps = [("PKCE", f"verifier 생성 → challenge(S256) {challenge[:16]}…")]
    r = httpx.post(f"{AS_URL}/authorize", follow_redirects=False, timeout=10, data={
        "response_type": "code", "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "code_challenge": challenge,
        "code_challenge_method": "S256", "state": state, "nonce": nonce, "scope": scope, "resource": RESOURCE,
        "username": username, "password": password})
    if r.status_code != 302:
        d = r.json().get("detail", {})
        raise PermissionError(f"{d.get('error')}: {d.get('error_description')}" if isinstance(d, dict) else str(d))
    loc = httpx.URL(r.headers["location"])
    if loc.params.get("state") != state:
        raise PermissionError("state 불일치 — CSRF 가능성으로 중단")
    code = loc.params["code"]
    steps.append(("인가 코드", f"{code[:12]}… (1회용 · 60초)"))
    r = httpx.post(f"{AS_URL}/token", timeout=10, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI, "client_id": CLIENT_ID,
        "code_verifier": verifier, "resource": RESOURCE})
    if r.status_code != 200:
        raise PermissionError(f"토큰 교환 실패: {r.json().get('detail')}")
    data = r.json()
    access = pyjwt.decode(data["access_token"], options={"verify_signature": False})
    steps.append(("access_token", f"RS256 · aud={access['aud']} · scope={access['scope']}"))
    jwks = httpx.get(f"{AS_URL}/jwks.json", timeout=10).json()
    idc = validate_id_token(data["id_token"], jwks, access["iss"], CLIENT_ID, nonce)
    steps.append(("id_token 검증", f"서명·iss·aud={idc['aud']}·exp·nonce 통과 → {idc['name']}"))
    return {"token": data["access_token"], "steps": steps, "scope": data["scope"],
            "user": {"username": idc["sub"], "name": idc["name"], "role": access["role"], "dept": access["dept"]}}


def do_login(username: str, scope: str, password: str = "demo1234") -> None:
    try:
        res = oauth_login(username, password, scope)
    except (PermissionError, httpx.HTTPError) as e:
        st.error(f"로그인 실패 — {e}")
        return
    logout()
    ss.token, ss.user, ss.oauth = res["token"], res["user"], {"steps": res["steps"], "scope": res["scope"]}
    st.rerun()


def step_up(scope: str) -> None:
    """403 insufficient_scope 힌트의 scope 를 더해 인가 서버에 다시 요청한다(Day016). 역할의 scope 상한 밖이면 인가 서버가 거절한다."""
    current = set(ss.oauth["scope"].split())
    try:
        res = oauth_login(ss.user["username"], "demo1234", " ".join(sorted(current | set(scope.split()) | {"openid"})))
    except PermissionError as e:
        st.error(f"인가 서버가 거절했어요 — {e}. (역할의 scope 상한 밖이라 권한 상승이 불가능해요)")
        return
    ss.token, ss.oauth = res["token"], {"steps": res["steps"], "scope": res["scope"]}
    st.rerun()


def stream_chat(question: str):
    """SSE: meta → token × N → done. 토큰 조각은 제너레이터로, meta·오류는 holder 로 돌려준다."""
    holder: dict = {}

    def gen():
        try:
            with httpx.stream("POST", f"{API}/chat/stream", json={"question": question},
                              headers={"Authorization": f"Bearer {ss.token}"}, timeout=60) as r:
                if r.status_code != 200:
                    r.read()
                    holder["error"] = (r.status_code, detail_of(r))
                    return
                event = None
                for line in r.iter_lines():
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data = json.loads(line[5:].strip())
                        if event == "meta":
                            holder["meta"] = data
                        elif event == "token":
                            yield data
        except httpx.HTTPError as e:
            holder["error"] = (0, f"API 에 연결하지 못했어요 — {e}")
    return gen, holder
