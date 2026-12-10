"""carpick-rag 화면 — '검차 데스크'. (Day020 Streamlit 채팅 UI, Day008 SSE 수신, Day009·010 OAuth/OIDC 클라이언트)

실행: streamlit run ui/app.py
API(:8010)·인가 서버(:8011)가 떠 있지 않으면 boot_api() 가 두 서버를 자식 프로세스로 띄운다(Streamlit Cloud 대응).
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from pathlib import Path

import httpx
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(Path(__file__).resolve().parent))  # carviz 용. 뒤에 붙여야 ui/app.py 가 app 패키지를 가리지 않는다

from carviz import ASSETS, avatar_img, avatar_uri, car_svg, conf_bar, hero_road, limit_sign, mark, plate, sign, speedo  # noqa: E402

API = os.getenv("API_URL", "http://127.0.0.1:8010")  # localhost 는 Windows 에서 IPv6(::1) 시도로 호출마다 수 초 지연된다
AS_URL = os.getenv("AS_URL", "http://127.0.0.1:8011")
BOT_AVATAR = str(ASSETS / "avatar_bot.png")
st.set_page_config(page_title="CARPICK 검차 데스크", page_icon=str(ASSETS / "favicon.png"), layout="wide")
st.markdown(f"<style>{(Path(__file__).parent / 'style.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


@st.cache_resource
def boot_api() -> str:
    """API·인가 서버가 없으면 uvicorn 자식 프로세스로 띄운다. 프로세스당 한 번만 실행된다.

    - 이미 떠 있는 서버는 /health 의 코드 해시가 지금 코드와 같을 때만 쓴다(재배포 후 남은 옛 서버 배제)
    - Streamlit Cloud 의 Secrets 는 환경변수가 아니라 st.secrets 로만 들어오므로 자식 프로세스 환경으로 복사한다
    """
    import signal
    import subprocess
    import time
    from urllib.parse import urlparse

    from app.buildsig import code_hash

    url = urlparse(API)
    if url.hostname not in ("localhost", "127.0.0.1") or os.getenv("CARPICK_NO_SPAWN"):
        return "external"
    mine = code_hash(ROOT)

    def build_of(u: str) -> str | None:
        try:
            return httpx.get(f"{u}/health", timeout=1.5).json().get("build")
        except (httpx.HTTPError, ValueError):
            return None

    def kill_port(port: int) -> None:
        if os.name == "nt":
            out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True).stdout
            for line in out.splitlines():
                if f":{port} " in line and "LISTENING" in line:
                    subprocess.run(["taskkill", "/PID", line.split()[-1], "/F", "/T"], capture_output=True)
            return
        inodes = set()
        for proto in ("/proc/net/tcp", "/proc/net/tcp6"):
            try:
                for line in Path(proto).read_text().splitlines()[1:]:
                    p = line.split()
                    if p[3] == "0A" and int(p[1].split(":")[1], 16) == port:
                        inodes.add(f"socket:[{p[9]}]")
            except OSError:
                pass
        for proc in Path("/proc").iterdir():
            if proc.name.isdigit():
                try:
                    if any(os.readlink(fd) in inodes for fd in (proc / "fd").iterdir()):
                        os.kill(int(proc.name), signal.SIGTERM)
                except OSError:
                    continue

    builds = {API: build_of(API), AS_URL: build_of(AS_URL)}
    if all(b == mine for b in builds.values()):
        return "already-running"
    for u, b in builds.items():
        if b is not None:  # 옛 버전 서버가 포트를 쥐고 있다
            kill_port(urlparse(u).port)
    time.sleep(1.0)
    env = dict(os.environ)
    try:
        for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "REDIS_URL"):
            if key not in env and st.secrets.get(key):
                env[key] = str(st.secrets[key])
    except Exception:
        pass
    log = open(ROOT / ".api_boot.log", "ab")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    for target, port in (("app.security.aserver:app", urlparse(AS_URL).port), ("app.main:app", url.port)):
        subprocess.Popen([sys.executable, "-m", "uvicorn", target, "--host", "127.0.0.1", "--port", str(port)],
                         cwd=str(ROOT), stdout=log, stderr=log, creationflags=flags, env=env)
    for _ in range(200):
        if build_of(API) == mine and build_of(AS_URL) == mine:
            return "spawned"
        time.sleep(0.25)
    return "failed"


BOOT = boot_api()

PERSONAS = [
    {"username": "kim.eval", "avatar": "kim", "name": "김모란", "dept": "매입평가팀 · 평가사", "color": "#e8740c", "initial": "김",
     "scope": "openid kb:read pricing:read",
     "can": ["매물대장·성능점검기록부·정비이력", "감가 산정 기준(HWPX)·매입 원가", "감가 계산 도구 (pricing:read)", "정비 교육 자료(PPTX)"],
     "cannot": ["고객 상담 기록·응대 매뉴얼", "품질감사 보고서"]},
    {"username": "lee.cs", "avatar": "lee", "name": "이오리", "dept": "고객상담센터 · 상담원", "color": "#0b5cad", "initial": "이",
     "scope": "openid kb:read",
     "can": ["매물대장·성능점검기록부·리콜 공지", "보증·고지 규정, 상담 매뉴얼", "고객 상담 기록 (개인정보 마스킹)"],
     "cannot": ["매입 원가·감가 산정 기준", "감가 계산 도구", "품질감사 보고서"]},
    {"username": "park.qa", "avatar": "park", "name": "박미금", "dept": "품질감사팀 · 감사", "color": "#d7262e", "initial": "박",
     "scope": "openid kb:read pricing:read",
     "can": ["모든 문서 열람 (개인정보는 마스킹된 상태)", "감사 로그는 필요할 때 권한 상승(step-up)으로 열람"], "cannot": []},
]
QUICK = {
    "appraiser": ["CP-1003 감가 계산해줘", "리콜 미조치 매물 알려줘", "침수차 식별 방법은?", "주행거리 감가 기준은?", "고객 A 상담 내용은?"],
    "counselor": ["CP-1003 사고 이력 알려줘", "그 차 리콜 대상이야?", "CP-1003 감가 계산해줘", "CP-1003 사고 이력 빼고 안내해줘",
                  "CP-1012 에어백 경고등 이력 있어?", "단순 변심 환불 조건은?"],
    "auditor": ["1분기 품질감사 적발 사항은?", "리콜 미조치 매물 알려줘", "고객 B 상담 내용은?", "미스터리 쇼퍼 점검 일정은?"],
}
ROUTE_LABEL = {"search": "검색", "graph": "그래프", "tool": "도구", None: "정책"}

ss = st.session_state
for k, v in {"token": None, "user": None, "messages": [], "last": None, "oauth": None, "pending": None}.items():
    ss.setdefault(k, v)


def api(method: str, path: str, **kw) -> httpx.Response:
    headers = {"Authorization": f"Bearer {ss.token}"} if ss.token else {}
    return httpx.request(method, f"{API}{path}", headers=headers, timeout=60, **kw)


# ======================================================================= OAuth 2.1 + PKCE + OIDC 클라이언트
REDIRECT_URI = "http://localhost:8501/callback"
CLIENT_ID = "carpick-ui"
RESOURCE = os.getenv("RESOURCE_URI", "https://carpick-rag.local/api")


def oauth_login(username: str, password: str, scope: str) -> dict:
    """인가 코드 + PKCE (Day009) 와 id_token 검증 (Day010). 단계마다 기록해 사이드바에 보여 준다.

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
    ss.token, ss.user, ss.oauth = res["token"], res["user"], {"steps": res["steps"], "scope": res["scope"]}
    ss.messages, ss.last = [], None
    st.rerun()


# ======================================================================= 공통 렌더링
ROLE_KO = {"appraiser": "평가사", "counselor": "상담원", "auditor": "감사"}
ROUTES = [("search", "검색", "문서 질문은 BM25·벡터·그래프 3채널로 찾아 답합니다"),
          ("graph", "그래프", "관계 질문은 Text2Cypher 로 그래프를 직접 질의합니다"),
          ("tool", "계산 도구", "감가·시세 계산은 도구가 하고, 모델은 설명만 합니다"),
          ("policy", "정책", "이력 은폐·확정 보증·권한 밖 요청은 규정을 인용해 멈춥니다")]


def health() -> dict:
    try:
        return httpx.get(f"{API}/health", timeout=3).json()
    except httpx.HTTPError:
        return {}


def persona() -> dict:
    return next(x for x in PERSONAS if x["username"] == ss.user["username"])



def topnav() -> None:
    """상단 내비게이션: 브랜드 · 시스템 상태 · 계정 메뉴(로그인 경로·요청 여유·로그아웃)."""
    h = health()
    g = h.get("graph") or {}
    model = h.get("model") or "-"
    ok = h.get("status") == "ok"
    routes = "".join(f"<span>{sign(k, 15)}{n}</span>" for k, n in
                     [("search", "검색"), ("graph", "그래프"), ("tool", "계산"), ("policy", "정책")])
    with st.container(key="topnav"):
        cols = st.columns([6.4, 1.6, 2] if ss.token else [8.4, 1.6], vertical_alignment="center")
        cols[0].markdown(f"<div class='brand'><span class='sym'>{mark(34)}</span>"
                         "<span class='wm'><span>CAR<b>PICK</b></span><small>MOBILITY</small></span>"
                         "<span class='hwy'><i>RAG</i>검차 데스크</span>"
                         f"<div class='routes'>{routes}</div></div>", unsafe_allow_html=True)
        with cols[1].container(key="sys_ok" if ok else "sys_warn"), st.popover("정상 운행" if ok else "점검 필요", width="stretch"):
            st.markdown("<div class='card-t' style='margin-bottom:8px'>시스템 상태</div>", unsafe_allow_html=True)
            for label, state, sub in [("리소스 API", ok, f"boot: {BOOT}"),
                                      ("언어 모델", not model.startswith("mock"), model + (" (모의 모드)" if model.startswith("mock") else "")),
                                      ("검색 색인", bool(h.get("chunks")), f"문서 {h.get('docs', 0)}종 · 청크 {h.get('chunks', 0)}개"),
                                      ("지식 그래프", bool(g), f"노드 {g.get('nodes', 0)} · 관계 {g.get('edges', 0)}"),
                                      ("대화 기록", True, h.get("memory") or "-")]:
                cls = "green" if state else "amber"
                st.markdown(f"<div style='display:flex;justify-content:space-between;gap:12px;padding:7px 0;border-bottom:1px solid #f2f4f6'>"
                            f"<div><b style='font-size:13.5px'>{label}</b><div class='hint'>{html.escape(sub)}</div></div>"
                            f"<span class='badge {cls}' style='align-self:center'><span class='dot'></span>{'정상' if state else '대체 동작'}</span></div>",
                            unsafe_allow_html=True)
        if ss.token:
            p = persona()
            with cols[2].container(key="acct"):
                st.markdown(f"<style>.st-key-acct{{--avatar:url({avatar_uri(p['avatar'])})}}</style>", unsafe_allow_html=True)
                with st.popover(f"{ss.user['name']} · {ROLE_KO.get(ss.user['role'], '')}", width="stretch"):
                    account_menu(p)


def account_menu(p: dict) -> None:
    u = ss.user
    st.markdown(f"<div style='display:flex;gap:12px;align-items:center;margin-bottom:10px'>"
                f"{avatar_img(p['avatar'])}"
                f"<div><b style='font-size:16px'>{u['name']}</b><div class='hint'>{p['dept']}</div></div></div>"
                "<div class='eyebrow' style='margin:6px 0 4px'>허용 범위 (scope)</div>"
                + "".join(f"<span class='scope'>{s}</span>" for s in ss.oauth["scope"].split()), unsafe_allow_html=True)
    try:
        me = api("GET", "/me").json()
        st.markdown(f"<div class='hint' style='margin:10px 0'>요청 여유 {me['rate_remaining']}/10 (토큰 버킷) · 답변 캐시 적중 {me['cache']['hits']}회</div>",
                    unsafe_allow_html=True)
    except Exception:
        pass
    with st.expander("로그인 경로 — OAuth 2.1 · PKCE · OIDC"):
        for i, (name, detail) in enumerate(ss.oauth["steps"], 1):
            st.markdown(f"<div style='font-size:12.5px;margin:6px 0'><b>{i}. {name}</b><br><span class='hint'>{html.escape(detail)}</span></div>",
                        unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    if c1.button("대화 지우기", width="stretch"):
        api("DELETE", "/history")
        ss.messages, ss.last = [], None
        st.rerun()
    if c2.button("로그아웃", width="stretch", type="primary"):
        for k in ("token", "user", "oauth", "last", "pending"):
            ss[k] = None
        ss.messages = []
        st.rerun()


def fmt_answer(text: str) -> str:
    out = []
    for line in html.escape(text).splitlines():
        line = re.sub(r"\[(\d+)\]", r"<span class='cite'>\1</span>", line)
        line = re.sub(r"(CP-\d{4})", lambda m: plate(m.group(1), True), line)
        if line.startswith("▸"):
            line = f"<span class='result'>{line}</span>"
        elif line.startswith("※"):
            line = f"<span style='color:#8b95a1;font-size:12.5px'>{line}</span>"
        out.append(line)
    return "<div class='answer'>" + "<br>".join(out) + "</div>"


def render_sources(cites: list[dict]) -> None:
    rows = []
    for c in cites:
        m = c.get("meta") or {}
        where = (f"시트 {m['sheet']} · {m['row']}행" if "sheet" in m else f"슬라이드 {m['slide']}" if "slide" in m
                 else f"스캔 p{m['page']} · {m['ocr']} · 신뢰도 {m['confidence']}" if "ocr" in m else c["heading"])
        lock = " <span class='badge red'>문단 권한</span>" if c.get("restricted") else ""
        via = {"graph": "그래프 경로", "tool": "도구 근거", "policy": "규정", "search": f"관련도 {c.get('rerank')}"}.get(c.get("via"), "")
        rows.append(f"<div class='src'><div class='n'>{c['n']}</div><div style='flex:1'><div class='head'>{html.escape(c['title'])}"
                    f"<span class='badge blue'>{html.escape(c['category'])}</span>{lock}</div>"
                    f"<div class='where'>{html.escape(where)} · {c['chunk_id']} · {via}</div>"
                    f"<div class='body'>{html.escape(c['text'][:260])}</div></div></div>")
    st.markdown("".join(rows), unsafe_allow_html=True)


ROUTE_BADGE = {"search": "blue", "graph": "green", "tool": "blue", "policy": "red", "cache": "violet"}


def render_result(meta: dict, answer: str) -> None:
    route = "cache" if meta.get("cached") else (meta.get("route") or "policy")
    label = "캐시 적중" if meta.get("cached") else ROUTE_LABEL.get(meta.get("route"), "정책")
    st.markdown(f"<div class='meta-row'><span class='badge {ROUTE_BADGE[route]}'>{sign(route, 15)}{label} 경로</span>"
                f"<span class='ms'>{meta.get('ms', '')}ms · {meta.get('model', '')}</span></div>", unsafe_allow_html=True)
    if meta.get("rewritten"):
        st.markdown(f"<div class='rewrite'>대화 맥락으로 질문을 보완했어요 → <b>{html.escape(meta['rewritten'])}</b></div>",
                    unsafe_allow_html=True)
    rt = meta.get("refusal_type")
    body = html.escape(answer).replace(chr(10), "<br>")
    if rt in ("conceal", "guarantee", "scope"):
        st.markdown(f"<div class='notice stop'>{sign('noentry' if rt == 'scope' else 'ban', 30)}<div>"
                    f"<div class='ttl'>{html.escape(meta.get('refusal_title', ''))}</div>{body}</div></div>", unsafe_allow_html=True)
    elif rt == "no_evidence":
        st.markdown(f"<div class='notice warn'>{sign('warn', 30)}<div><div class='ttl'>근거가 없어 답하지 않았어요</div>{body}</div></div>",
                    unsafe_allow_html=True)
    else:
        st.markdown(fmt_answer(answer), unsafe_allow_html=True)
    if meta.get("citations"):
        with st.expander(f"근거 출처 {len(meta['citations'])}건", expanded=rt is None):
            render_sources(meta["citations"])
    if meta.get("cypher"):
        with st.expander("실행한 그래프 질의 (Text2Cypher)"):
            for q in meta["cypher"]:
                st.code(q["cypher"], language="cypher", wrap_lines=True)
    u = meta.get("usage")
    if u:
        st.markdown(f"<div class='usage'>입력 {u['input_tokens']} · 출력 {u['output_tokens']} 토큰 · 비용 {u['cost_krw']}원 "
                    f"(Gemini 사용 시 약 {u['cost_krw_if_gemini']}원)</div>", unsafe_allow_html=True)


def stream_chat(question: str):
    holder: dict = {}

    def gen():
        with httpx.stream("POST", f"{API}/chat/stream", json={"question": question},
                          headers={"Authorization": f"Bearer {ss.token}"}, timeout=60) as r:
            if r.status_code != 200:
                holder["error"] = (r.status_code, r.read().decode("utf-8", "ignore"))
                yield f"요청 실패 ({r.status_code})"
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
    return gen, holder


# ======================================================================= 랜딩(로그인)
def login_view() -> None:
    topnav()
    h = health()
    st.markdown(
        "<div class='hero'><div>"
        f"<span class='pill'><b>RAG</b>중고차 평가사·상담원을 위한 사내 지식 AI</span>"
        "<h1>사고·리콜 이력은 <span class='hl'>빠짐없이</span>,<br>근거는 원문으로.</h1>"
        "<p class='lead'>매물대장·스캔 점검기록부·리콜 공지·감가 기준을 직무 권한에 맞게 찾아 출처와 함께 답합니다. "
        "관계는 그래프로, 숫자는 계산 도구로, 금지된 요청은 규정으로 멈춥니다.</p>"
        "<div class='stats'>"
        f"<div><b>{h.get('docs', 15)}종</b><span>사내 문서 · 6가지 형식</span></div>"
        f"<div><b>{h.get('chunks', 112)}</b><span>권한 태그된 검색 청크</span></div>"
        "<div><b>25/25</b><span>골든셋 통과</span></div>"
        "<div><b>0건</b><span>권한 밖 정보 유출</span></div></div></div>"
        f"<div class='visual'>{hero_road()}"
        f"<div class='float f1'><div class='t'>{plate('CP-1007', True)} 다온 스텔라EV</div>"
        "<div class='d'><span class='badge amber'><span class='dot'></span>리콜 미조치</span> RC-2026-007 충전제어모듈</div></div>"
        f"<div class='float f2'><div class='t'>{sign('graph', 16)} 그래프 경로</div><div class='d'>매물 → 차종 ← 리콜 · 근거 2건</div></div>"
        f"<div class='float f3'><div class='t'>{sign('policy', 16)} 이력 은폐 요청 차단</div>"
        "<div class='d'>성능상태 고지 준칙 제4조 인용</div></div></div></div>", unsafe_allow_html=True)

    st.markdown("<div class='sec-t'>데모 계정으로 시작하기</div>"
                "<p class='sec-d'>역할마다 열람할 수 있는 문서와 쓸 수 있는 도구가 다릅니다. 같은 질문을 서로 다른 계정으로 물어보세요.</p>",
                unsafe_allow_html=True)
    cols = st.columns(3, gap="medium")
    for col, p in zip(cols, PERSONAS):
        with col, st.container(key=f"role_{p['avatar']}"):
            can = "".join(f"<li><span class='ck y'>✓</span><span>{x}</span></li>" for x in p["can"])
            cannot = "".join(f"<li class='no'><span class='ck n'>–</span><span>{x}</span></li>" for x in p["cannot"])
            scopes = "".join(f"<span class='scope'>{s}</span>" for s in p["scope"].split())
            st.markdown(f"<div class='role'><div class='who'>{avatar_img(p['avatar'])}"
                        f"<div style='margin-left:12px'><h3>{p['name']}</h3><div class='dp'>{p['dept']}</div></div></div>"
                        f"<ul>{can}{cannot}</ul><div>{scopes}</div></div>", unsafe_allow_html=True)
            if st.button(f"{p['name']} 계정으로 시작", key=p["username"], width="stretch", type="primary"):
                do_login(p["username"], p["scope"])
    st.markdown("<div class='feat'>" + "".join(f"<div class='f'>{sign(k, 28)}<b>{t} 경로</b><span>{d}</span></div>" for k, t, d in ROUTES)
                + "</div>", unsafe_allow_html=True)
    with st.expander("직접 로그인 (OAuth 2.1 인가 코드 + PKCE)"):
        with st.form("login"):
            u = st.text_input("아이디", "lee.cs")
            pw = st.text_input("비밀번호", "demo1234", type="password")
            sc = st.text_input("요청 scope", "openid kb:read")
            if st.form_submit_button("로그인", type="primary"):
                do_login(u, sc, pw)
    st.markdown("<div class='foot'><span>© 카픽모빌리티 검차 데스크 · 교육용 가상 데이터</span>"
                "<span>로그인은 화면 서버가 PKCE 흐름을 대신 수행하는 데모 방식입니다</span></div>", unsafe_allow_html=True)


# ======================================================================= 탭 ① 상담
def chat_tab() -> None:
    main, side = st.columns([2.5, 1], gap="large")
    with side:  # 버튼 클릭이 같은 실행에서 반영되도록 오른쪽 패널을 먼저 그린다
        with st.container(key="card_suggest"):
            st.markdown(f"<div class='side-t'>{sign('arrow', 16)}추천 질문</div>", unsafe_allow_html=True)
            with st.container(key="suggest"):
                for q in QUICK[ss.user["role"]]:
                    if st.button(q, key=f"q-{q}", width="stretch"):
                        ss.pending = q
        st.markdown("<div class='card' style='margin-top:14px'><div class='side-t'>답변 경로</div>"
                    + "".join(f"<div style='display:flex;gap:10px;align-items:flex-start;padding:6px 0'>{sign(k, 20)}"
                              f"<div><b style='font-size:13.5px'>{t}</b><div class='hint'>{d}</div></div></div>" for k, t, d in ROUTES)
                    + "</div>", unsafe_allow_html=True)
    with main:
        board = st.container()
        q = st.chat_input("예: CP-1007 리콜 대상이야?")
        if ss.pending:
            q, ss.pending = ss.pending, None
        with board:
            if not ss.messages and not q:
                st.markdown(f"<div class='empty'>{mark(52)}<h3>무엇을 확인해 드릴까요?</h3>"
                            "<p>차량 번호(CP-0000)와 함께 물어보면 더 정확해요. 질문 유형에 따라 네 가지 경로 중 하나로 답합니다.</p>"
                            "<div class='routes'>" + "".join(f"<div class='r'>{sign(k, 26)}<div><b>{t}</b><span>{d}</span></div></div>"
                                                             for k, t, d in ROUTES) + "</div></div>", unsafe_allow_html=True)
            for m in ss.messages:
                with st.chat_message(m["role"], avatar=BOT_AVATAR if m["role"] == "assistant" else None):
                    if m["role"] == "user":
                        st.markdown(m["content"])
                    else:
                        render_result(m["meta"], m["content"])
            if q:
                ask(q)


def ask(q: str) -> None:
    ss.messages.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        gen, holder = stream_chat(q)
        box = st.empty()
        text = ""
        for piece in gen():
            text += piece
            box.markdown(f"<div class='answer'>{html.escape(text)}</div>", unsafe_allow_html=True)
        box.empty()
        if "error" in holder:
            st.error(f"API 오류 {holder['error'][0]}: {holder['error'][1][:300]}")
            return
        meta = holder.get("meta", {})
        render_result(meta, text)
    ss.messages.append({"role": "assistant", "content": text, "meta": meta})
    ss.last = meta


# ======================================================================= 탭 ② 매물 점검
def vehicle_tab() -> None:
    rows = api("GET", "/vehicles").json()["vehicles"]
    df = pd.DataFrame(rows).set_index("매물ID", drop=False)
    pick, _ = st.columns([1.2, 3])
    vid = pick.selectbox("매물", df["매물ID"].tolist(), index=2,
                         format_func=lambda v: f"{v} · {df.loc[v, '모델']} {df.loc[v, '연식']}년식")
    prof = api("GET", f"/vehicles/{vid}").json()
    c = prof["cells"]
    items = prof["recalls"]["items"]
    pending = [it for it in items if not it["done"]]
    acc = str(c["사고판정"])
    acc_cls = "green" if acc in ("무사고", "없음") else "amber"
    st.markdown(
        f"<div class='card'><div class='listing'><div>{plate(vid, large=True)}"
        f"<h2>{c['모델']}</h2><span class='badge {acc_cls}'><span class='dot'></span>사고판정 {acc}</span> "
        + (f"<span class='badge amber'><span class='dot'></span>리콜 미조치 {len(pending)}건</span>" if pending
           else "<span class='badge green'><span class='dot'></span>리콜 해당 없음·조치 완료</span>")
        + (" <span class='badge red'><span class='dot'></span>스캔 검토 대기</span>" if (prof.get("scan") or {}).get("review") else "")
        + f"</div><div class='price'><span>판매가</span><b>{int(c['판매가(만원)']):,}만 원</b></div></div>"
        "<div class='specs'>"
        f"<div><span>연식</span><b>{c['연식']}년식</b></div><div><span>주행거리</span><b>{int(c['주행거리(km)']):,}km</b></div>"
        f"<div><span>연료</span><b>{c['연료']}</b></div><div><span>교환 부위</span><b>{len(prof['replaced'])}곳</b></div>"
        f"<div><span>판금 부위</span><b>{len(prof['repaired'])}곳</b></div><div><span>지점</span><b>{c['지점']}</b></div></div></div>",
        unsafe_allow_html=True)
    left, right = st.columns([1, 1.45], gap="medium")
    with left:
        st.markdown(f"<div class='card'><div class='card-h'><h4>외판 상태</h4><span class='hint'>성능·상태점검기록부</span></div>"
                    f"<div style='text-align:center'>{car_svg(prof['replaced'], prof['repaired'], 240)}</div>"
                    "<div class='legend2'><span><i style='background:#f04452'></i>교환(X)</span>"
                    "<span><i style='background:#ffc72c'></i>판금(W)</span><span><i style='background:#fff;border:1px solid #c5cbd2'></i>이상 없음</span></div>"
                    f"<div class='hint' style='text-align:center;margin-top:6px'>출처 {prof['panel_source']}</div></div>", unsafe_allow_html=True)
    with right:
        st.markdown(f"<div class='card'><div class='card-h'><h4>{sign('warn', 18)}리콜</h4><span class='hint'>그래프 질의: 매물 → 차종 ← 리콜</span></div>" + (
            "".join(f"<div class='rc {'done' if it['done'] else 'pending'}'>{sign('ok' if it['done'] else 'warn', 20)}"
                    f"<div><b class='id'>{it['recall']}</b> {it['part']} · <b>{'조치 완료' if it['done'] else '미조치'}</b>"
                    f"{'' if it['done'] else ' — 계약 전 서면 고지 필요'}<div class='hint'>근거 {', '.join(it['evidence'])}</div></div></div>"
                    for it in items)
            or "<div class='hint'>리콜 공지의 대상 차종·연식에 해당하지 않습니다.</div>") + "</div>", unsafe_allow_html=True)
        if prof.get("scan"):
            sc = prof["scan"]
            st.markdown(f"<div class='card'><div class='card-h'><h4>점검기록부 스캔 품질</h4><span class='hint'>OCR 신뢰도 · 기준선 0.85</span></div>"
                        + "".join(conf_bar(p["page"], p["method"], p["confidence"]) for p in sc.get("pages", []))
                        + (f"<div class='hint' style='color:#c9293a;margin-top:8px'>p{', p'.join(map(str, sc['review']))} 은(는) 사람 검토 전까지 검색에서 제외됩니다</div>"
                           if sc.get("review") else "") + "</div>", unsafe_allow_html=True)
        if prof["maintenance"]:
            st.markdown("<div class='card'><div class='card-h'><h4>정비 이력</h4></div><div class='tl'>"
                        + "".join(f"<div>{html.escape(m)}</div>" for m in prof["maintenance"]) + "</div></div>", unsafe_allow_html=True)
    g1, g2 = st.columns([1.45, 1], gap="medium")
    with g1, st.container(key="card_vgraph"):
        st.markdown("<div class='card-h'><h4>관계 그래프</h4><span class='hint'>이 매물에서 2단계</span></div>", unsafe_allow_html=True)
        st.graphviz_chart(prof["graph_dot"], width="stretch")
    with g2, st.container(key="card_quote"):
        st.markdown(f"<div class='card-h'><h4>{sign('tool', 18)}시세 계산</h4><span class='scope'>pricing:read</span></div>"
                    "<div class='hint'>감가 산정 기준(HWPX)에 따라 도구가 계산합니다. 모델은 숫자를 만들지 않습니다.</div>",
                    unsafe_allow_html=True)
        if st.button("추정 시세 계산", key=f"dep-{vid}", type="primary", width="stretch"):
            r = api("GET", f"/tools/depreciation/{vid}")
            if r.status_code == 200:
                d = r.json()
                lines = "".join(f"<div class='row'><span>{s['label']}<br><code>{html.escape(s['formula'])}</code></span>"
                                f"<b>{s['value']:+,}만 원</b></div>" for s in d["steps"])
                hold = (f"<div class='hold'>리콜 미조치({', '.join(d['pending_recalls'])}) — 조치 전 매입가 확정 보류 (감가 기준 제5조)</div>"
                        if d["hold"] else "")
                st.markdown(f"<div class='quote'>{lines}<div class='tot'><span class='sub'>추정 시세 · 판매가 {d['listing_price']:,}만 원</span>"
                            f"<b>{d['estimate']:,}만 원</b></div>{hold}</div>", unsafe_allow_html=True)
            else:
                detail = r.json().get("detail", {})
                st.markdown(f"<div class='callout lock' style='margin-top:10px'><div class='ic'>{sign('noentry', 22)}</div><div>"
                            f"<div class='ttl'>{r.status_code} {detail.get('error', '')}</div>"
                            f"{html.escape(str(detail.get('error_description', detail)))}<div class='hint'>상담원 역할은 인가 서버의 scope 상한에 "
                            "pricing:read 가 없어 권한 상승도 불가합니다.</div></div></div>", unsafe_allow_html=True)


# ======================================================================= 탭 ③ 관계 그래프
def graph_tab() -> None:
    examples = ["리콜 미조치 매물", "RC-2025-014 대상 매물", "브레이크 호스 리콜 대상 차종", "스텔라EV 주요 부품", "라온 매물 목록"]
    with st.container(key="card_gq"):
        st.markdown(f"<div class='card-h'><h4>{sign('graph', 20)}자연어로 그래프 질의</h4>"
                    "<span class='hint'>Text2Cypher → 읽기 전용 검사(쓰기 절·스키마 밖 라벨 금지, LIMIT 필수) → 실행</span></div>",
                    unsafe_allow_html=True)
        pick = st.pills("예시 질문", examples, default=examples[0], label_visibility="collapsed")
        q = st.text_input("그래프 질문", pick or examples[0], label_visibility="collapsed")
    res = api("POST", "/graph/query", json={"question": q}).json()
    if not res["matched"]:
        st.info("관계 질문 유형이 아니라 그래프 질의를 만들지 않았습니다. 상담 탭에서는 일반 검색으로 답합니다.")
    g1, g2 = st.columns([1.1, 1], gap="medium")
    with g1, st.container(key="card_gviz"):
        st.markdown("<div class='card-h'><h4>결과 그래프</h4><span class='hint'>노란 테두리 = 질의 결과</span></div>", unsafe_allow_html=True)
        st.graphviz_chart(res["dot"], width="stretch")
    with g2, st.container(key="card_gcy"):
        st.markdown("<div class='card-h'><h4>생성된 Cypher</h4></div>", unsafe_allow_html=True)
        for qq in res["queries"]:
            st.markdown(f"<span class='badge green'>{sign('graph', 14)}{qq['intent']}</span>", unsafe_allow_html=True)
            st.code(qq["cypher"] + (f"\n// params: {json.dumps(qq['params'], ensure_ascii=False)}" if qq["params"] else ""),
                    language="cypher", wrap_lines=True)
            if qq["rows"]:
                st.dataframe(pd.DataFrame(qq["rows"]).assign(근거=[", ".join(e) for e in qq["evidence"]]),
                             hide_index=True, width="stretch")
            elif qq["error"]:
                st.error(qq["error"])
    with st.expander("Cypher 콘솔 — 직접 실행 (읽기 전용 검사 시연)"):
        sample = st.selectbox("예시", ["MATCH (m:Model)<-[:AFFECTS]-(r:Recall) RETURN m.name, r.id, r.part LIMIT 10",
                                      "MATCH (v:Vehicle) DETACH DELETE v RETURN v.id LIMIT 1",
                                      "MATCH (c:Customer)-[:INTERESTED_IN]->(v:Vehicle) RETURN v.id LIMIT 5",
                                      "MATCH (v:Vehicle) RETURN v.id"])
        cy = st.text_area("Cypher", sample, height=80)
        if st.button("실행", type="primary"):
            r = api("POST", "/graph/cypher", json={"cypher": cy}).json()
            st.error(f"실행 거부: {r['error']}") if r["error"] else st.dataframe(pd.DataFrame(r["rows"]), hide_index=True)
    ov = api("GET", "/graph/overview").json()
    with st.expander(f"그래프 스키마와 추출 검증 — 노드 {ov['stats']['nodes']} · 관계 {ov['stats']['edges']} · 버린 항목 {ov['stats']['rejected']}"):
        st.markdown("`(Vehicle)-[:IS_MODEL]->(Model)-[:MADE_BY]->(Maker)` · `(Model)-[:HAS_PART]->(Part)` · "
                    "`(Recall)-[:AFFECTS]->(Model)` · `(Recall)-[:TARGETS]->(Part)` · `(Vehicle)-[:RECALL_DONE]->(Recall)`")
        st.dataframe(pd.DataFrame([{"항목": json.dumps(r["item"], ensure_ascii=False)[:90], "청크": r["chunk"],
                                    "버린 이유": r["reason"][:60]} for r in ov["rejected"]]), hide_index=True, width="stretch")
        st.download_button("Neo4j 용 MERGE 스크립트 받기 (.cypher)", api("GET", "/graph/export.cypher").text,
                           file_name="carpick_graph.cypher")


# ======================================================================= 탭 ④ 검색 과정
def trace_tab() -> None:
    meta = ss.last
    if not meta:
        st.markdown(f"<div class='empty'>{sign('arrow', 44)}<h3>아직 안내할 경로가 없어요</h3>"
                    "<p>상담 탭에서 질문하면 그 질문이 처리된 과정(생각 → 행동 → 관찰)이 여기에 표시됩니다.</p></div>",
                    unsafe_allow_html=True)
        return
    steps = meta["trace"]["steps"]
    route = "cache" if meta.get("cached") else (meta.get("route") or "policy")
    label = "캐시 적중" if meta.get("cached") else ROUTE_LABEL.get(meta.get("route"), "정책")
    left, right = st.columns([1, 1.25], gap="large")
    with left:
        out = [f"<div class='step start'><div class='pin'>출</div><div class='body'><div class='cap'>출발 · 질문</div>{html.escape(meta['question'])}"
               + (f"<div class='hint'>대화 맥락 보완 → <code>{html.escape(meta['rewritten'])}</code></div>" if meta.get("rewritten") else "")
               + "</div></div>"]
        out += [f"<div class='step'><div class='pin'>{i}</div><div class='body'><div class='cap'>경유지 {i} / {len(steps)}</div>"
                f"<span class='k'>생각</span>{html.escape(s['thought'])}<br><span class='k'>행동</span><code>{html.escape(s['action'])}</code><br>"
                f"<span class='k'>관찰</span>{html.escape(s['observation'])}</div></div>" for i, s in enumerate(steps, 1)]
        out.append(f"<div class='step end'><div class='pin'>도</div><div class='body'><div class='cap'>도착 · 답변</div>"
                   f"<span class='badge {ROUTE_BADGE[route]}'>{sign(route, 14)}{label} 경로</span> <span class='hint'>{meta.get('ms', '')}ms</span></div></div>")
        st.markdown("<div class='sec-t' style='font-size:18px;margin-bottom:12px'>경로 안내</div><div class='steps'>" + "".join(out) + "</div>",
                    unsafe_allow_html=True)
    with right:
        cands = meta["trace"].get("candidates")
        if cands:
            with st.container(key="card_cands"):
                st.markdown(f"<div class='card-h'><h4>검색 후보 {len(cands)}개</h4><span class='hint'>권한 필터 후 열람 가능 "
                            f"{meta['trace']['allowed_chunks']}청크 → 3채널 RRF → 리랭킹</span></div>", unsafe_allow_html=True)
                before = {cid: i for i, cid in enumerate(meta["trace"]["before_rerank"], 1)}
                dash = lambda x: "–" if x is None else x  # noqa: E731
                st.dataframe(pd.DataFrame([{"최종": i, "RRF": dash(before.get(c["chunk_id"])), "BM25": dash(c["bm25_rank"]),
                                            "벡터": dash(c["vector_rank"]), "그래프": dash(c["graph_rank"]), "리랭크": c["rerank"], "청크": c["chunk_id"], "제목": c["heading"][:24]}
                                           for i, c in enumerate(cands, 1)]), hide_index=True, width="stretch", height=390)
                st.caption("빈 칸은 그 채널 상위 10위 밖이라는 뜻입니다. 그래프 칸만 채워진 청크는 키워드·의미 검색이 놓친 것을 관계로 찾은 경우입니다.")
        if meta.get("tool"):
            with st.container(key="card_tool"):
                st.markdown("<div class='card-h'><h4>도구 호출 결과</h4></div>", unsafe_allow_html=True)
                st.json(meta["tool"], expanded=False)
        if meta.get("issues"):
            st.warning("인용 검증 이슈: " + " / ".join(meta["issues"]))


# ======================================================================= 탭 ⑤ 품질·감사
def quality_tab() -> None:
    r = api("GET", "/eval/report")
    if r.status_code != 200:
        st.info("평가 리포트가 없습니다. `python -m eval.run_eval` 을 실행하세요.")
    else:
        rep = r.json()
        s, c = rep["summary"], rep["compare"]
        gate = s["quality_gate"]["all_pass"]
        st.markdown(
            "<div class='kpis'>"
            f"<div class='kpi'><span>골든셋</span><b>{s['passed']} / {s['golden_size']}</b><small>정상·다단계·근거없음·권한·형식</small></div>"
            f"<div class='kpi'><span>{limit_sign('85', 18)}품질 게이트</span><b style='color:{'#0e9f6e' if gate else '#f04452'}'>"
            f"{'통과' if gate else '미달'}</b><small>Ragas 4지표 모두 0.85 이상</small></div>"
            f"<div class='kpi'><span>권한 밖 정보 유출</span><b>{s['leak_count']}건</b><small>역할별 탐침 질문 검사</small></div>"
            f"<div class='kpi'><span>응답 지연 p95</span><b>{s['latency_ms']['p95']}ms</b><small>모의 모델 기준 · {s['generated_at'][:10]}</small></div>"
            "</div>", unsafe_allow_html=True)
        cols = st.columns(4, gap="medium")
        for col, (k, lbl) in zip(cols, [("faithfulness", "Faithfulness"), ("answer_relevancy", "Answer relevancy"),
                                        ("context_precision", "Context precision"), ("context_recall", "Context recall")]):
            col.markdown(speedo(lbl, s[k]), unsafe_allow_html=True)
        st.write("")
        a, b = st.columns(2, gap="medium")
        with a, st.container(key="card_cmp1"):
            st.markdown("<div class='card-h'><h4>검색 방식 비교</h4><span class='hint'>Day042</span></div>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(c["retrieval"]).T, width="stretch")
            st.markdown("<div class='card-h' style='margin-top:10px'><h4>임베딩 비교</h4><span class='hint'>바꿔 말한 질문 8개 · Day030</span></div>",
                        unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(c["embedding"]).T, width="stretch")
            st.markdown(f"<div class='hint'>리랭킹 MRR (Day032) {c['rerank']['before']} → <b>{c['rerank']['after']}</b></div>", unsafe_allow_html=True)
        with b, st.container(key="card_cmp2"):
            st.markdown("<div class='card-h'><h4>청킹 전략 비교</h4><span class='hint'>Day028</span></div>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(c["chunking"]).T, width="stretch")
            gr = c["graphrag"]
            st.markdown("<div class='card-h' style='margin-top:10px'><h4>GraphRAG 사용 판단</h4><span class='hint'>근거 재현율 · Day038</span></div>",
                        unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(gr["recall"]).T.rename(columns={"vector": "벡터·BM25만", "graph": "+그래프"}), width="stretch")
            st.caption(("도입 권장 · " if gr["decision"]["use"] else "보류 · ") + " / ".join(gr["decision"]["reasons"]))
        cal = rep["calibration"]
        with st.container(key="card_cost"):
            st.markdown(f"<div class='card-h'><h4>비용과 평가자 보정</h4><span class='hint'>Day039 · Day042</span></div>"
                        f"<div class='hint' style='margin-bottom:10px'>사람 평가자 2명 kappa {cal['human_kappa']} · 모의 judge 기준값 "
                        f"{cal['best_threshold']}에서 사람 라벨과 kappa <b>{cal['judge_kappa']}</b> · 평가 질문의 프롬프트 예시 중복 "
                        f"{len(rep['eval_leakage'])}건 · 아래는 질문당 원가와 월 3,000건 추정(원)</div>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(c["cost"]).T.rename(columns={"per_q": "질문당", "monthly": "월", "monthly_cached": "캐시 30% 적중"}),
                         width="stretch")
            with st.expander("문항별 결과"):
                st.dataframe(pd.DataFrame([{k: row.get(k) for k in ("id", "category", "role", "question", "route", "refused", "pass")}
                                           for row in rep["rows"]]), hide_index=True, width="stretch")
    with st.container(key="card_audit"):
        st.markdown("<div class='card-h'><h4>대화 감사 로그</h4><span class='scope'>audit:read</span></div>"
                    "<div class='hint' style='margin-bottom:10px'>최소 권한 원칙: 로그인 때는 받지 않은 권한이며, 필요할 때 인가 서버에 다시 요청합니다(step-up).</div>",
                    unsafe_allow_html=True)
        if st.button("감사 로그 열기"):
            ss.audit_try = True
        if ss.get("audit_try"):
            r = api("GET", "/audit/conversations")
            if r.status_code == 200:
                st.markdown(f"<div class='callout ok'><div class='ic'>{sign('ok', 22)}</div><div><div class='ttl'>열람 허용</div>"
                            "audit:read 권한으로 조회했습니다.</div></div>", unsafe_allow_html=True)
                act = pd.DataFrame(r.json()["activity"])
                if not act.empty:
                    act["last_active"] = pd.to_datetime(act["last_active"], unit="s").dt.strftime("%m-%d %H:%M:%S")
                st.dataframe(act, hide_index=True, width="stretch")
            elif r.status_code == 403:
                need = r.json()["detail"].get("scope") or "audit:read"
                st.markdown(f"<div class='callout lock'><div class='ic'>{sign('noentry', 22)}</div><div>"
                            f"<div class='ttl'>권한이 더 필요합니다 · 403 insufficient_scope</div>필요한 scope: <code>{html.escape(need)}</code>"
                            f"<div class='hint' style='margin-top:4px'>WWW-Authenticate: {html.escape(r.headers.get('www-authenticate', ''))[:150]}…</div>"
                            "</div></div>", unsafe_allow_html=True)
                if st.button("권한 상승 요청 (step-up)", type="primary"):
                    try:
                        res = oauth_login(ss.user["username"], "demo1234", " ".join(sorted(set(need.split()) | {"openid"})))
                        ss.token, ss.oauth = res["token"], {"steps": res["steps"], "scope": res["scope"]}
                        st.rerun()
                    except PermissionError as e:
                        st.error(f"인가 서버가 거절했습니다 — {e}. (역할의 scope 상한 밖이라 권한 상승이 불가능합니다)")


# ======================================================================= 진입
if not ss.token:
    login_view()
else:
    topnav()
    t1, t2, t3, t4, t5 = st.tabs(["상담", "매물 점검", "관계 그래프", "검색 과정", "품질·감사"])
    with t1:
        chat_tab()
    with t2:
        vehicle_tab()
    with t3:
        graph_tab()
    with t4:
        trace_tab()
    with t5:
        quality_tab()
