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

from carviz import car_svg, conf_bar, lamp, plate  # noqa: E402

API = os.getenv("API_URL", "http://127.0.0.1:8010")  # localhost 는 Windows 에서 IPv6(::1) 시도로 호출마다 수 초 지연된다
AS_URL = os.getenv("AS_URL", "http://127.0.0.1:8011")
st.set_page_config(page_title="CARPICK 검차 데스크", page_icon="■", layout="wide")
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
    {"username": "kim.eval", "name": "김모란", "dept": "매입평가팀 · 평가사", "color": "#ff6b2c", "initial": "김",
     "scope": "openid kb:read pricing:read",
     "can": ["매물대장·성능점검기록부·정비이력", "감가 산정 기준(HWPX)·매입 원가", "감가 계산 도구 (pricing:read)", "정비 교육 자료(PPTX)"],
     "cannot": ["고객 상담 기록·응대 매뉴얼", "품질감사 보고서"]},
    {"username": "lee.cs", "name": "이오리", "dept": "고객상담센터 · 상담원", "color": "#1f8a70", "initial": "이",
     "scope": "openid kb:read",
     "can": ["매물대장·성능점검기록부·리콜 공지", "보증·고지 규정, 상담 매뉴얼", "고객 상담 기록 (개인정보 마스킹)"],
     "cannot": ["매입 원가·감가 산정 기준", "감가 계산 도구", "품질감사 보고서"]},
    {"username": "park.qa", "name": "박미금", "dept": "품질감사팀 · 감사", "color": "#1f3b57", "initial": "박",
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
def topbar() -> None:
    try:
        h = httpx.get(f"{API}/health", timeout=3).json()
    except httpx.HTTPError:
        h = {}
    g = h.get("graph") or {}
    lamps = [lamp("API", "ok" if h.get("status") == "ok" else "alert", f"boot: {BOOT}"),
             lamp("모델", "ok" if h.get("model") else "off", h.get("model") or "-"),
             lamp("색인", "ok" if h.get("chunks") else "off", f"{h.get('docs', 0)}종 · {h.get('chunks', 0)}청크"),
             lamp("그래프", "ok" if g else "off", f"노드 {g.get('nodes', 0)} · 관계 {g.get('edges', 0)}"),
             lamp("기록", "ok", h.get("memory") or "-")]
    st.markdown(f"<div class='topbar'><div class='brand'><span class='logo'>CAR<b>PICK</b></span>"
                f"<div class='tag'><strong>검차 데스크</strong>평가사·상담원용 중고차 지식 챗봇</div></div>"
                f"<div class='lamps'>{''.join(lamps)}</div></div>", unsafe_allow_html=True)


def fmt_answer(text: str) -> str:
    out = []
    for line in html.escape(text).splitlines():
        line = re.sub(r"\[(\d+)\]", r"<span class='cite'>\1</span>", line)
        line = re.sub(r"(CP-\d{4})", lambda m: plate(m.group(1), True), line)
        if line.startswith("▸"):
            line = f"<span class='result'>{line}</span>"
        elif line.startswith("※"):
            line = f"<span style='color:#7a8796;font-size:12px'>{line}</span>"
        out.append(line)
    return "<div class='answer'>" + "<br>".join(out) + "</div>"


def render_sources(cites: list[dict]) -> None:
    for c in cites:
        m = c.get("meta") or {}
        where = (f"시트 {m['sheet']} · {m['row']}행" if "sheet" in m else f"슬라이드 {m['slide']}" if "slide" in m
                 else f"스캔 p{m['page']} · {m['ocr']} · 신뢰도 {m['confidence']}" if "ocr" in m else c["heading"])
        lock = " <span class='chip lock'>문단 권한</span>" if c.get("restricted") else ""
        via = {"graph": "그래프 경로", "tool": "도구 근거", "policy": "규정", "search": f"관련도 {c.get('rerank')}"}.get(c.get("via"), "")
        st.markdown(f"<div class='src'><div class='head'><span><span class='cite'>{c['n']}</span> {html.escape(c['title'])}{lock}</span>"
                    f"<span class='cat'>{html.escape(c['category'])}</span></div>"
                    f"<div class='sub'>{html.escape(where)} · {c['chunk_id']} · {via}</div>"
                    f"<div class='body'>{html.escape(c['text'][:260])}</div></div>", unsafe_allow_html=True)


def render_result(meta: dict, answer: str) -> None:
    route = "cache" if meta.get("cached") else (meta.get("route") or "policy")
    label = "캐시 적중" if meta.get("cached") else ROUTE_LABEL.get(meta.get("route"), "정책")
    st.markdown(f"<span class='route {route}'>{label}</span><span style='font-size:12px;color:#5b6b7c'>{meta.get('ms', '')}ms</span>",
                unsafe_allow_html=True)
    if meta.get("rewritten"):
        st.markdown(f"<div class='rewrite'>대화 맥락으로 질문을 보완했어요 → <b>{html.escape(meta['rewritten'])}</b></div>",
                    unsafe_allow_html=True)
    rt = meta.get("refusal_type")
    if rt in ("conceal", "guarantee", "scope"):
        st.markdown(f"<div class='refuse {rt}'><div class='ttl'>{html.escape(meta.get('refusal_title', ''))}</div>"
                    f"{html.escape(answer).replace(chr(10), '<br>')}</div>", unsafe_allow_html=True)
    elif rt == "no_evidence":
        st.markdown(f"<div class='refuse none'><div class='ttl'>근거 없음 — 추측하지 않습니다</div>"
                    f"{html.escape(answer).replace(chr(10), '<br>')}</div>", unsafe_allow_html=True)
    else:
        st.markdown(fmt_answer(answer), unsafe_allow_html=True)
    if meta.get("citations"):
        with st.expander(f"근거 출처 {len(meta['citations'])}건", expanded=rt is None):
            render_sources(meta["citations"])
    if meta.get("cypher"):
        with st.expander("실행한 Cypher (Text2Cypher)"):
            for q in meta["cypher"]:
                st.code(q["cypher"], language="cypher", wrap_lines=True)
    u = meta.get("usage")
    if u:
        st.markdown(f"<div class='usage'>모델 {meta['model']} · 입력 {u['input_tokens']} / 출력 {u['output_tokens']} 토큰 · "
                    f"비용 {u['cost_krw']}원 (Gemini 사용 시 약 {u['cost_krw_if_gemini']}원)</div>", unsafe_allow_html=True)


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


# ======================================================================= 로그인 화면
def login_view() -> None:
    topbar()
    st.markdown("<div class='hero'><h1>사고·리콜 이력은 <em>빠짐없이</em>, 근거는 <em>원문으로</em></h1>"
                "<p>카픽모빌리티의 매물대장·성능점검기록부(스캔)·리콜 공지·감가 기준을 직무 권한에 맞게 찾아, "
                "출처와 함께 답합니다. 체험할 직원의 사원증을 고르세요. 같은 질문도 권한에 따라 답이 달라집니다.</p></div>",
                unsafe_allow_html=True)
    cols = st.columns(3, gap="large")
    for col, p in zip(cols, PERSONAS):
        with col:
            can = "".join(f"<li>{x}</li>" for x in p["can"])
            cannot = "".join(f"<li class='no'>{x}</li>" for x in p["cannot"])
            scopes = "".join(f"<span class='chip scope'>{s}</span>" for s in p["scope"].split())
            st.markdown(f"<div class='badge-card'><div class='stripe' style='background:{p['color']}'></div><div class='inner'>"
                        f"<div class='hole'></div><div class='who'><div class='avatar' style='background:{p['color']}'>{p['initial']}</div>"
                        f"<div><h3>{p['name']}</h3><div class='dept'>{p['dept']}</div></div></div>"
                        f"<ul>{can}{cannot}</ul><div>{scopes}</div></div></div>", unsafe_allow_html=True)
            if st.button(f"{p['name']}(으)로 로그인", key=p["username"], width="stretch", type="primary"):
                do_login(p["username"], p["scope"])
    with st.expander("직접 로그인 (OAuth 2.1 인가 코드 + PKCE)"):
        with st.form("login"):
            u = st.text_input("아이디", "lee.cs")
            pw = st.text_input("비밀번호", "demo1234", type="password")
            sc = st.text_input("요청 scope", "openid kb:read")
            if st.form_submit_button("로그인"):
                do_login(u, sc, pw)
    st.markdown("<div class='foot'>모든 회사·차량·인물·리콜 번호는 교육용 가상 데이터입니다. 로그인은 화면 서버가 PKCE 흐름을 대신 수행하는 데모 방식입니다.</div>",
                unsafe_allow_html=True)


# ======================================================================= 사이드바
def sidebar() -> None:
    u = ss.user
    p = next(x for x in PERSONAS if x["username"] == u["username"])
    with st.sidebar:
        st.markdown(f"<div style='display:flex;gap:10px;align-items:center'><div style='width:44px;height:44px;border-radius:10px;"
                    f"background:{p['color']};display:flex;align-items:center;justify-content:center;font-weight:900;font-size:19px'>"
                    f"{p['initial']}</div><div><b style='font-size:17px'>{u['name']}</b><br><span style='font-size:12px;opacity:.75'>"
                    f"{p['dept']}</span></div></div>", unsafe_allow_html=True)
        st.markdown("".join(f"<span class='chip scope'>{s}</span>" for s in ss.oauth["scope"].split()), unsafe_allow_html=True)
        with st.expander("로그인 과정 (OAuth 2.1 · OIDC)", expanded=False):
            for name, detail in ss.oauth["steps"]:
                st.markdown(f"<div style='font-size:12px;margin:4px 0'><b style='color:#ffb38a'>{name}</b><br>{html.escape(detail)}</div>",
                            unsafe_allow_html=True)
        try:
            me = api("GET", "/me").json()
            st.caption(f"요청 여유 {me['rate_remaining']}/10 (토큰 버킷) · 캐시 적중 {me['cache']['hits']}회")
        except Exception:
            pass
        st.markdown("**추천 질문**")
        for q in QUICK[u["role"]]:
            if st.button(q, key=f"q-{q}", width="stretch"):
                ss.pending = q
        c1, c2 = st.columns(2)
        if c1.button("대화 지우기", width="stretch"):
            api("DELETE", "/history")
            ss.messages, ss.last = [], None
            st.rerun()
        if c2.button("로그아웃", width="stretch"):
            for k in ("token", "user", "oauth", "last", "pending"):
                ss[k] = None
            ss.messages = []
            st.rerun()


# ======================================================================= 탭 ① 상담 챗
def chat_tab() -> None:
    board = st.container()  # 대화는 입력창 '위'에 쌓이도록 먼저 자리를 잡아 둔다
    q = st.chat_input("예: CP-1007 리콜 대상이야?")
    if ss.pending:
        q, ss.pending = ss.pending, None
    with board:
        if not ss.messages and not q:
            st.markdown("<div class='panel'>질문을 입력하거나 왼쪽 추천 질문을 눌러 보세요. 답변 경로가 "
                        "<span class='route search'>검색</span><span class='route graph'>그래프</span>"
                        "<span class='route tool'>도구</span><span class='route policy'>정책</span> 중 무엇이었는지 함께 보여 줍니다.</div>",
                        unsafe_allow_html=True)
        for m in ss.messages:
            with st.chat_message(m["role"]):
                if m["role"] == "user":
                    st.markdown(m["content"])
                else:
                    render_result(m["meta"], m["content"])
        if q:
            ask(q)


def ask(q: str) -> None:
    if q:
        ss.messages.append({"role": "user", "content": q})
        with st.chat_message("user"):
            st.markdown(q)
        with st.chat_message("assistant"):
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
    df = pd.DataFrame(rows)
    left, right = st.columns([1.05, 1.6], gap="large")
    with left:
        vid = st.selectbox("매물 선택", df["매물ID"].tolist(), index=2,
                           format_func=lambda v: f"{v} · {df.set_index('매물ID').loc[v, '모델']} {df.set_index('매물ID').loc[v, '연식']}년식")
        prof = api("GET", f"/vehicles/{vid}").json()
        c = prof["cells"]
        st.markdown(f"<div class='panel'>{plate(vid)} <b style='font-size:18px;margin-left:6px'>{c['모델']}</b>"
                    f"<div class='kv' style='margin-top:10px'><span>연식</span>{c['연식']}년식<span>주행거리</span>{int(c['주행거리(km)']):,}km"
                    f"<span>연료</span>{c['연료']}<span>판매가</span>{int(c['판매가(만원)']):,}만 원<span>사고판정</span><b>{c['사고판정']}</b>"
                    f"<span>지점</span>{c['지점']}</div></div>", unsafe_allow_html=True)
        st.markdown(f"<div style='text-align:center'>{car_svg(prof['replaced'], prof['repaired'])}</div>"
                    "<div class='legend' style='text-align:center'><span><i style='background:#e4572e'></i>교환(X)</span>"
                    "<span><i style='background:#f4a259'></i>판금(W)</span><span><i style='background:#d9dee5'></i>이상 없음</span></div>"
                    f"<div style='text-align:center;font-size:11.5px;color:#5b6b7c'>출처: {prof['panel_source']}</div>",
                    unsafe_allow_html=True)
    with right:
        items = prof["recalls"]["items"]
        st.markdown("<div class='panel'><h4>리콜 (그래프 2단계 질의: 매물 → 차종 ← 리콜)</h4>" + (
            "".join(f"<div class='recall {'done' if it['done'] else 'pending'}'>{lamp('', 'ok' if it['done'] else 'alert')}"
                    f"<div><b>{it['recall']}</b> {it['part']} · {'조치 완료' if it['done'] else '미조치 — 계약 전 서면 고지 필요'}"
                    f"<br><span style='font-size:11.5px;color:#5b6b7c'>근거 {', '.join(it['evidence'])}</span></div></div>" for it in items)
            or "<div style='font-size:13px;color:#5b6b7c'>리콜 공지의 대상 차종·연식에 해당하지 않습니다.</div>") + "</div>",
            unsafe_allow_html=True)
        if prof.get("scan"):
            pages = prof["scan"].get("pages", [])
            st.markdown("<div class='panel'><h4>성능·상태점검기록부 스캔 품질 (OCR 신뢰도 폴백, 기준 0.85)</h4>"
                        + "".join(conf_bar(p["page"], p["method"], p["confidence"]) for p in pages)
                        + (f"<div style='font-size:12px;color:#d62839;margin-top:6px'>p{', p'.join(map(str, prof['scan']['review']))}: "
                           "사람 검토 전까지 검색에서 제외</div>" if prof["scan"].get("review") else "") + "</div>",
                        unsafe_allow_html=True)
        if prof["maintenance"]:
            st.markdown("<div class='panel'><h4>정비이력</h4>" + "".join(f"<div style='font-size:13px'>{html.escape(m)}</div>"
                                                                     for m in prof["maintenance"]) + "</div>", unsafe_allow_html=True)
        st.graphviz_chart(prof["graph_dot"], width="stretch")
        st.markdown("<div class='panel'><h4>감가 계산 도구 <span class='chip scope'>pricing:read</span></h4>", unsafe_allow_html=True)
        if st.button("추정 시세 계산", key=f"dep-{vid}"):
            r = api("GET", f"/tools/depreciation/{vid}")
            if r.status_code == 200:
                d = r.json()
                lines = "".join(f"<div>{s['label']:<8} {s['formula']} = {s['value']:+,}만 원</div>" for s in d["steps"])
                hold = (f"<div style='color:#ff8f8f'>리콜 미조치({', '.join(d['pending_recalls'])}) — 조치 전 매입가 확정 보류 (감가 기준 제5조)</div>"
                        if d["hold"] else "")
                st.markdown(f"<div class='calc'>{lines}<div class='tot'>추정 시세 {d['estimate']:,}만 원 · 현재 판매가 {d['listing_price']:,}만 원</div>{hold}</div>",
                            unsafe_allow_html=True)
            else:
                detail = r.json().get("detail", {})
                st.markdown(f"<div class='refuse scope'><div class='ttl'>{r.status_code} {detail.get('error', '')}</div>"
                            f"{html.escape(str(detail.get('error_description', detail)))}<br>"
                            "<span style='font-size:12px'>상담원 역할은 인가 서버의 scope 상한에 pricing:read 가 없어 권한 상승도 불가합니다.</span></div>",
                            unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)


# ======================================================================= 탭 ③ 관계 그래프
def graph_tab() -> None:
    st.markdown("<div class='panel'>자연어 질문을 <b>Text2Cypher</b>로 그래프 질의로 바꿔 실행합니다. 질의는 실행 전에 "
                "읽기 전용 검사(쓰기 절 금지 · 스키마 밖 라벨 금지 · LIMIT 필수)를 통과해야 합니다.</div>", unsafe_allow_html=True)
    examples = ["리콜 미조치 매물", "RC-2025-014 대상 매물", "브레이크 호스 리콜 대상 차종", "스텔라EV 주요 부품", "라온 매물 목록"]
    cols = st.columns(len(examples))
    for col, ex in zip(cols, examples):
        if col.button(ex, key=f"gx-{ex}", width="stretch"):
            ss.gq = ex
    q = st.text_input("그래프 질문", ss.get("gq", "리콜 미조치 매물"))
    res = api("POST", "/graph/query", json={"question": q}).json()
    if not res["matched"]:
        st.info("관계 질문 유형이 아니라 그래프 질의를 만들지 않았습니다. 상담 챗에서는 일반 검색으로 답합니다.")
    g1, g2 = st.columns([1.1, 1], gap="large")
    with g1:
        st.graphviz_chart(res["dot"], width="stretch")
    with g2:
        for qq in res["queries"]:
            st.markdown(f"<span class='route graph'>{qq['intent']}</span>", unsafe_allow_html=True)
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
        if st.button("실행"):
            r = api("POST", "/graph/cypher", json={"cypher": cy}).json()
            st.error(f"거부: {r['error']}") if r["error"] else st.dataframe(pd.DataFrame(r["rows"]), hide_index=True)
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
        st.info("상담 챗에서 질문하면 그 질문이 처리된 과정(ReAct: 생각 → 행동 → 관찰)이 여기에 표시됩니다.")
        return
    st.markdown(f"**질문** {html.escape(meta['question'])}" + (f" → 보완: `{meta['rewritten']}`" if meta.get("rewritten") else ""))
    for i, s in enumerate(meta["trace"]["steps"], 1):
        st.markdown(f"<div class='step'><div class='n'>{i}</div><div class='c'><b>생각</b> {html.escape(s['thought'])}<br>"
                    f"<b>행동</b> <code>{html.escape(s['action'])}</code><br><b>관찰</b> {html.escape(s['observation'])}</div></div>",
                    unsafe_allow_html=True)
    cands = meta["trace"].get("candidates")
    if cands:
        st.markdown(f"권한 필터 후 열람 가능 **{meta['trace']['allowed_chunks']}청크** 중 후보 {len(cands)}개 — "
                    "세 채널 순위를 RRF 로 합친 뒤 리랭커가 다시 정렬했습니다.")
        before = {cid: i for i, cid in enumerate(meta["trace"]["before_rerank"], 1)}
        st.dataframe(pd.DataFrame([{"최종": i, "RRF 순위": before.get(c["chunk_id"]), "BM25": c["bm25_rank"], "벡터": c["vector_rank"],
                                    "그래프": c["graph_rank"], "리랭크 점수": c["rerank"], "청크": c["chunk_id"], "제목": c["heading"][:30]}
                                   for i, c in enumerate(cands, 1)]), hide_index=True, width="stretch")
        st.caption("빈 칸은 그 채널의 상위 10위 안에 없었다는 뜻입니다. 그래프 칸만 채워진 청크는 키워드·의미 검색이 놓친 것을 관계로 찾은 경우입니다.")
    if meta.get("tool"):
        st.json(meta["tool"], expanded=False)
    if meta.get("issues"):
        st.warning("인용 검증 이슈: " + " / ".join(meta["issues"]))


# ======================================================================= 탭 ⑤ 품질·감사
def gauge(label: str, v: float, target: float = 0.85) -> str:
    return (f"<div class='gauge {'fail' if v < target else ''}'><div class='v'>{v:.3f}</div><div class='l'>{label}</div>"
            f"<div class='bar'><i style='width:{min(v, 1) * 100:.0f}%'></i><em></em></div></div>")


def quality_tab() -> None:
    r = api("GET", "/eval/report")
    if r.status_code != 200:
        st.info("평가 리포트가 없습니다. `python -m eval.run_eval` 을 실행하세요.")
    else:
        rep = r.json()
        s, c = rep["summary"], rep["compare"]
        st.markdown(f"**골든셋 {s['golden_size']}문항 중 {s['passed']}문항 통과** · 유형별 {s['by_category']} · "
                    f"품질 게이트(0.85) **{'전체 통과' if s['quality_gate']['all_pass'] else '미달 있음'}** · "
                    f"유출 {s['leak_count']}건 · p95 {s['latency_ms']['p95']}ms · {s['generated_at']}")
        cols = st.columns(4)
        for col, (k, lbl) in zip(cols, [("faithfulness", "Faithfulness"), ("answer_relevancy", "Answer relevancy"),
                                        ("context_precision", "Context precision"), ("context_recall", "Context recall")]):
            col.markdown(gauge(lbl, s[k]), unsafe_allow_html=True)
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**검색 방식 비교 (Day042)**")
            st.dataframe(pd.DataFrame(c["retrieval"]).T, width="stretch")
            st.markdown("**임베딩 비교 — 바꿔 말한 질문 8개 (Day030)**")
            st.dataframe(pd.DataFrame(c["embedding"]).T, width="stretch")
            st.markdown(f"**리랭킹 MRR (Day032)** {c['rerank']['before']} → **{c['rerank']['after']}**")
        with b:
            st.markdown("**청킹 전략 비교 (Day028)**")
            st.dataframe(pd.DataFrame(c["chunking"]).T, width="stretch")
            gr = c["graphrag"]
            st.markdown("**GraphRAG 사용 판단 (Day038)** — 근거 재현율")
            st.dataframe(pd.DataFrame(gr["recall"]).T.rename(columns={"vector": "벡터·BM25만", "graph": "+그래프"}),
                         width="stretch")
            st.caption(("도입 권장 · " if gr["decision"]["use"] else "보류 · ") + " / ".join(gr["decision"]["reasons"]))
        cal = rep["calibration"]
        st.markdown(f"**평가자 보정 (Day039)** 사람 평가자 2명 kappa {cal['human_kappa']} · 모의 judge 기준값 {cal['best_threshold']}에서 "
                    f"사람 라벨과 kappa **{cal['judge_kappa']}** · 평가 질문의 프롬프트 예시 중복 {len(rep['eval_leakage'])}건")
        st.markdown("**비용 (Day042)** — 질문당 원가와 월 3,000건 추정(원)")
        st.dataframe(pd.DataFrame(c["cost"]).T.rename(columns={"per_q": "질문당", "monthly": "월", "monthly_cached": "캐시 30% 적중"}),
                     width="stretch")
        with st.expander("문항별 결과"):
            st.dataframe(pd.DataFrame([{k: row.get(k) for k in ("id", "category", "role", "question", "route", "refused", "pass")}
                                       for row in rep["rows"]]), hide_index=True, width="stretch")
    st.divider()
    st.markdown("### 대화 감사 로그 <span class='chip scope'>audit:read</span>", unsafe_allow_html=True)
    if st.button("감사 로그 열기"):
        ss.audit_try = True
    if ss.get("audit_try"):
        r = api("GET", "/audit/conversations")
        if r.status_code == 200:
            st.success("audit:read 권한으로 조회했습니다.")
            act = pd.DataFrame(r.json()["activity"])
            if not act.empty:
                act["last_active"] = pd.to_datetime(act["last_active"], unit="s").dt.strftime("%m-%d %H:%M:%S")
            st.dataframe(act, hide_index=True, width="stretch")
        elif r.status_code == 403:
            need = r.json()["detail"].get("scope") or "audit:read"
            st.markdown(f"<div class='stepup'><b>403 insufficient_scope</b> — 필요한 scope: <code>{html.escape(need)}</code><br>"
                        f"<span style='font-size:12.5px'>WWW-Authenticate: <code>{html.escape(r.headers.get('www-authenticate', ''))[:160]}…</code></span>"
                        "<br>최소 권한 원칙에 따라 로그인 때는 받지 않은 권한입니다. 필요한 지금, 인가 서버에 더 넓은 scope 를 요청합니다(step-up).</div>",
                        unsafe_allow_html=True)
            if st.button("권한 상승 요청 (step-up)"):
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
    topbar()
    sidebar()
    t1, t2, t3, t4, t5 = st.tabs(["상담 챗", "매물 점검", "관계 그래프", "검색 과정", "품질·감사"])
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
