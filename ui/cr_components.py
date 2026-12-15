"""carpick-rag 화면 부품 — 디자인 자산 · 도로표지 경로 · 번호판 · 계기판 경고등 · 차체 평면도 · 속도계. 동적 텍스트는 esc() 를 거친다(OWASP LLM05).

디자인 콘셉트 '검차 베이(Inspection Bay)': 질문 하나를 차 한 대처럼 검차 라인에 올린다.
  - 랜딩은 정비소 사진 히어로 + '검차 라인'(입고 → 권한 검사 → 경로 선택 → 근거 확인 → 출고) + 작업자 출입증 로그인
  - 본 화면은 상단 고정 '계기판'(시스템 경고등) + 왼쪽 BAY 메뉴 + 작업 화면, 답변 경로는 실제 도로표지 모양(원·사각·팔각)
  - 매물 점검은 검차 리프트 위 차체 평면도(교환 X · 판금 W)와 윈도 스티커형 제원표
- load_assets(): 웹폰트(눈누 SUIT, 눈누 Paperlogy, 구글 Rajdhani·JetBrains Mono)·Font Awesome → theme.css → tailwind.css
- show(): HTML 조각을 그린다(st.markdown). 인라인 SVG(평면도·게이지)를 지우지 않도록 st.html 대신 마크다운 경로를 쓴다.
"""
from __future__ import annotations

import base64
import html
import math
from pathlib import Path

import streamlit as st

UI = Path(__file__).resolve().parent
ASSETS = UI / "assets"
WEB_FONTS = ("https://cdn.jsdelivr.net/gh/sun-typeface/SUIT@2/fonts/variable/woff2/SUIT-Variable.css",   # 눈누 · SUIT(본문)
             "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css",
             "https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=JetBrains+Mono:wght@500;700&display=swap",
             "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.7.2/css/all.min.css")
INK, HAZARD = "#0F141A", "#FFC72C"

# ---------------------------------------------------------------- 사진 (Unsplash 무료 라이선스)
IMG = {"garage": "1625047509248-ec889cbff17f", "tools": "1530046339160-ce3e530c7d2f", "engine": "1486262715619-67b85e0b08d3",
       "wrench": "1619642751034-765dfdf7c58e", "oil": "1487754180451-c456f719a1fc", "drive": "1449965408869-eaa3f722e40d"}


def unsplash(key: str, w: int = 1200, h: int | None = None, q: int = 75) -> str:
    return f"https://images.unsplash.com/photo-{IMG[key]}?auto=format&fit=crop&w={w}{f'&h={h}' if h else ''}&q={q}"


# 맨 위로 버튼(푸터의 data-totop) — Streamlit 은 window 가 아니라 stMain 이 스크롤하므로 가장 가까운 스크롤 컨테이너를 올린다.
# DOMPurify 가 onclick 속성을 지우므로 문서에 위임 리스너를 한 번만 심는다(세션마다 window 플래그로 중복 방지). 담긴 요소는 theme.css 가 숨긴다.
TOTOP_JS = """<script id="totop-js">(() => {
  if (window.__totop) return; window.__totop = true;
  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest && ev.target.closest("[data-totop]");
    if (!btn) return;
    ev.preventDefault();
    const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    for (let n = btn.parentElement; n && n !== document.documentElement; n = n.parentElement) {
      const oy = getComputedStyle(n).overflowY;
      if ((oy === "auto" || oy === "scroll" || oy === "overlay") && n.scrollHeight > n.clientHeight + 1) { n.scrollTo({top: 0, behavior}); return; }
    }
    window.scrollTo({top: 0, behavior});
  });
})();</script>"""


def load_assets() -> None:
    """웹폰트·아이콘(@import) → 디자인 시스템(theme.css) → Tailwind 유틸리티. 스타일만 있는 st.html 은 공간을 차지하지 않는다."""
    st.html("<style>" + "".join(f'@import url("{u}");' for u in WEB_FONTS) + "</style>")
    st.html(UI / "theme.css")
    st.html(UI / "tailwind.css")
    st.html(TOTOP_JS, unsafe_allow_javascript=True)


def totop() -> str:
    """푸터의 맨 위로 버튼 — 꾸밈은 theme.css 의 .cr-top, 동작은 TOTOP_JS."""
    return ('<button type="button" class="cr-top" data-totop aria-label="맨 위로 이동" title="맨 위로"><span class="cr-top-ar" aria-hidden="true"><i class="fa-solid fa-arrow-up"></i></span><span class="cr-top-tx"><b>맨 위로</b><small>TOP · 상행</small></span></button>')


def show(markup: str, container=None) -> None:
    """HTML 조각을 그린다. 줄바꿈은 &#10; 로 바꿔 한 줄 HTML 블록으로 만든다(마크다운이 문단·코드 블록으로 해석하지 않게)."""
    (container or st).markdown("<div class='cr-html'>" + markup.replace("\n", "&#10;") + "</div>", unsafe_allow_html=True)


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def icon(name: str, cls: str = "") -> str:
    style = "fa-regular" if name.startswith("r:") else "fa-brands" if name.startswith("b:") else "fa-solid"
    return f"<i class='{style} {name.split(':')[-1]} {cls}' aria-hidden='true'></i>"


def mark_img(size: int = 34) -> str:
    b = base64.b64encode((ASSETS / "mark.svg").read_bytes()).decode()
    return f"<img src='data:image/svg+xml;base64,{b}' width='{size}' height='{size}' alt='CARPICK' style='display:block'/>"


def brand(size: int = 36, dark: bool = False, sub: str = "") -> str:
    tc = "text-white" if dark else "text-ink"
    return (f"<div class='flex items-center gap-2.5'>{mark_img(size)}<div class='leading-none'>"
            f"<div class='font-num text-[1.45rem] font-bold tracking-wide {tc}'>CAR<span class='text-hazard-dark'>PICK</span>"
            f"<span class='ml-1.5 rounded bg-hwy px-1.5 py-0.5 align-middle font-sans text-[.6rem] font-extrabold tracking-widest text-white'>RAG</span></div>"
            + (f"<div class='mt-1 text-[.64rem] font-bold tracking-wide {'text-white/60' if dark else 'text-sub'}'>{esc(sub)}</div>" if sub else "")
            + "</div></div>")


def avatar_uri(name: str) -> str:
    return "data:image/png;base64," + base64.b64encode((ASSETS / f"avatar_{name}.png").read_bytes()).decode()


def avatar_img(name: str, size: int = 44, ring: str = "") -> str:
    return (f"<img src='{avatar_uri(name)}' width='{size}' height='{size}' alt='' class='block flex-none rounded-full {ring}' "
            f"style='width:{size}px;height:{size}px'>")


TONE = {"gray": "bg-cloud text-ink-2", "hwy": "bg-hwy-soft text-hwy-dark", "hazard": "bg-hazard-soft text-hazard-deep",
        "cobalt": "bg-cobalt-soft text-cobalt-dark", "flare": "bg-flare-soft text-flare-dark", "stop": "bg-stop-soft text-stop-dark",
        "grape": "bg-grape-soft text-grape-dark", "night": "bg-asphalt text-hazard", "outline": "bg-white text-sub ring-1 ring-inset ring-line",
        "glass": "bg-white/10 text-white ring-1 ring-inset ring-white/20"}
ICO_TONE = {"hwy": "bg-hwy-soft text-hwy-dark", "hazard": "bg-hazard-soft text-hazard-deep", "cobalt": "bg-cobalt-soft text-cobalt-dark",
            "flare": "bg-flare-soft text-flare-dark", "stop": "bg-stop-soft text-stop-dark", "grape": "bg-grape-soft text-grape-dark",
            "gray": "bg-cloud text-ink-2", "night": "bg-asphalt text-hazard"}


def pill(text: str, tone: str = "gray", ico: str = "", dot: bool = False) -> str:
    lead = "<i class='cr-dot'></i>" if dot else icon(ico, "text-[.7em]") if ico else ""
    return f"<span class='cr-pill {TONE.get(tone, TONE['gray'])}'>{lead}{esc(text)}</span>"


def scope_chip(s: str) -> str:
    tone = {"pricing:read": "flare", "audit:read": "grape", "openid": "outline"}.get(s, "cobalt")
    return pill(s, tone, "fa-key")


# ---------------------------------------------------------------- 답변 경로 = 도로표지
ROUTE = {"search": ("검색", "fa-magnifying-glass", "cobalt"), "graph": ("그래프", "fa-diagram-project", "hwy"),
         "tool": ("계산 도구", "fa-calculator", "flare"), "policy": ("정책", "fa-hand", "stop"), "cache": ("캐시 적중", "fa-bolt", "grape")}
ROUTES = [("search", "문서 질문은 BM25·벡터·그래프 3채널로 찾아 리랭킹한 뒤 출처와 함께 답해요"),
          ("graph", "'리콜 대상이야?' 같은 관계 질문은 Text2Cypher 로 그래프를 직접 질의해요"),
          ("tool", "감가·시세는 도구가 기준표대로 계산하고, 모델은 숫자를 만들지 않아요"),
          ("policy", "이력 은폐·시세 보장·권한 밖 요청은 고지 준칙을 인용해 멈춰요")]


def route_sign(route: str, size: int = 28) -> str:
    """도로표지 모양 아이콘 — 검색 파란 원(지시) · 그래프 녹색 사각(안내) · 도구 주황 사각 · 정책 빨간 팔각(정지) · 캐시 보라 원."""
    _, ico, _ = ROUTE.get(route, ROUTE["policy"])
    return f"<span class='rsign {route}' style='--s:{size}px'>{icon(ico)}</span>"


def route_badge(route: str) -> str:
    label, _, tone = ROUTE.get(route, ROUTE["policy"])
    return f"<span class='cr-pill {TONE[tone]} pl-1'>{route_sign(route, 18)}{esc(label)} 경로</span>"


def route_cards(cols: str = "grid-cols-1 sm:grid-cols-2 xl:grid-cols-4") -> str:
    return (f"<div class='grid gap-3 {cols}'>" + "".join(
        f"<div class='cr-card p-4 transition hover:-translate-y-0.5 hover:shadow-lift'>{route_sign(k, 40)}"
        f"<div class='mt-3 text-[.95rem] font-extrabold text-ink'>{ROUTE[k][0]} 경로</div><p class='mb-0 mt-1 text-[.8rem] leading-relaxed text-sub'>{esc(d)}</p></div>"
        for k, d in ROUTES) + "</div>")


# ---------------------------------------------------------------- 검차 라인 (질문 하나의 여정)
LINE = [("fa-car-on", "입고", "질문 접수 · 대화 맥락 보완"), ("fa-user-shield", "권한 검사", "scope · 문서 · 문단 권한 3겹"),
        ("fa-traffic-light", "경로 선택", "검색 · 그래프 · 도구 · 정책"), ("fa-magnifying-glass-chart", "근거 확인", "인용 번호 · OCR 신뢰도 검사"),
        ("fa-flag-checkered", "출고", "검증된 답변만 SSE 로 전달")]


def inspection_line(dark: bool = True) -> str:
    cells = "".join(f"<div class='bay-st'><span class='bay-no'>{i:02d}</span><span class='bay-ic'>{icon(ico)}</span>"
                    f"<b>{esc(t)}</b><small>{esc(d)}</small></div>" for i, (ico, t, d) in enumerate(LINE, 1))
    return f"<div class='bay-line {'dark' if dark else ''}'>{cells}</div>"


# ---------------------------------------------------------------- 번호판 · 출입증
def plate(vid: str, size: str = "") -> str:
    return f"<span class='plate {size}'><i></i>{esc(vid)}</span>"


ROLE_TONE = {"appraiser": "#F06A1D", "counselor": "#2E6BD9", "auditor": "#D7262E"}


def pass_card(p: dict) -> str:
    """작업자 출입증: 반사띠(하이비즈) · 사진 · 이름 · 소속 · scope · 할 수 있는 것/없는 것."""
    can = "".join(f"<li class='flex items-start gap-2'>{icon('fa-circle-check', 'mt-0.5 text-hwy-bright')}<span>{esc(x)}</span></li>" for x in p["can"])
    cannot = "".join(f"<li class='flex items-start gap-2 text-muted'>{icon('fa-lock', 'mt-0.5')}<span>{esc(x)}</span></li>" for x in p["cannot"])
    return (f"<div class='pass' style='--c:{ROLE_TONE[p['role']]}'><div class='pass-top'><span class='pass-hole'></span>"
            f"<span class='font-num text-[.8rem] font-bold tracking-[.25em]'>CARPICK MOBILITY</span><span class='pass-role'>{esc(p['role_ko'])}</span></div>"
            f"<div class='pass-vest'></div>"
            f"<div class='flex items-center gap-3.5 px-5 pt-4'>{avatar_img(p['avatar'], 62, 'ring-4 ring-white shadow-soft')}"
            f"<div class='min-w-0'><div class='font-display text-[1.35rem] text-ink'>{esc(p['name'])}</div>"
            f"<div class='text-[.8rem] font-semibold text-sub'>{esc(p['dept'])}</div></div></div>"
            f"<div class='mt-3 flex flex-wrap gap-1 px-5'>{''.join(scope_chip(s) for s in p['scope'].split() if s != 'openid')}</div>"
            f"<ul class='m-0 mt-3 flex min-h-[10.2rem] list-none flex-col gap-1 px-5 text-[.78rem] leading-snug text-ink-2'>{can}{cannot}</ul>"
            f"<div class='pass-foot'><span class='font-mono text-[.72rem] font-bold text-sub'>{esc(p['username'])}</span>"
            f"<span class='font-mono text-[.66rem] text-muted'>PW demo1234</span></div></div>")


# ---------------------------------------------------------------- 계기판 경고등 (시스템 상태)
def lamps(h: dict, boot: str = "-") -> str:
    ok = h.get("status") == "ok"
    model = str(h.get("model") or "-")
    g = h.get("graph") or {}
    items = [("fa-server", "API", ok, f"리소스 API · boot {boot}"), ("fa-robot", "LLM", not model.startswith("mock"), f"언어 모델 · {model}"),
             ("fa-database", "색인", bool(h.get("chunks")), f"검색 색인 · 문서 {h.get('docs', 0)}종 · 청크 {h.get('chunks', 0)}개 · {h.get('index_store') or '-'}"),
             ("fa-diagram-project", "그래프", bool(g), f"지식 그래프 · 노드 {g.get('nodes', 0)} · 관계 {g.get('edges', 0)} · {h.get('graph_store') or '-'}"),
             ("fa-clock-rotate-left", "기록", True, f"대화 기록 · {h.get('memory') or '-'}")]
    return "<div class='lamps'>" + "".join(
        f"<span class='lamp {'on' if state else 'warn'}' title='{esc(tip)} — {'정상' if state else '대체 동작(모의·메모리)'}'>{icon(ico)}<em>{label}</em></span>"
        for ico, label, state, tip in items) + "</div>"


# ---------------------------------------------------------------- 차체 평면도 (성능·상태점검기록부)
PANELS = {  # 부위 이름 → (x, y, w, h, rx). 위쪽이 차 앞, 그림의 왼쪽이 차의 왼쪽(운전석)
    "앞범퍼": (60, 18, 140, 26, 12), "후드": (66, 48, 128, 92, 10),
    "앞휀더(좌)": (34, 52, 28, 88, 8), "앞휀더(우)": (198, 52, 28, 88, 8),
    "앞도어(좌)": (30, 146, 30, 92, 6), "앞도어(우)": (200, 146, 30, 92, 6), "루프": (70, 176, 120, 150, 14),
    "뒤도어(좌)": (30, 244, 30, 92, 6), "뒤도어(우)": (200, 244, 30, 92, 6),
    "뒤휀더(좌)": (34, 342, 28, 86, 8), "뒤휀더(우)": (198, 342, 28, 86, 8),
    "트렁크리드": (66, 344, 128, 70, 10), "리어패널": (66, 418, 128, 16, 4), "뒤범퍼": (60, 438, 140, 26, 12),
}
PANEL_FILL = {"replaced": "#D7262E", "repaired": HAZARD, "ok": "#ffffff"}


def car_svg(replaced: list[str], repaired: list[str], width: int = 250) -> str:
    """검차 리프트(아스팔트 + 리프트 암 + 황색 정지선) 위에 놓인 차체 평면도."""
    rep, fix = {p.replace(" ", "") for p in replaced}, {p.replace(" ", "") for p in repaired}
    shapes = []
    for name, (x, y, w, h, rx) in PANELS.items():
        key = name.replace(" ", "")
        state = "replaced" if key in rep else "repaired" if key in fix else "ok"
        tag = {"replaced": " · 교환(X)", "repaired": " · 판금(W)", "ok": ""}[state]
        stroke = INK if state != "ok" else "#c5cbd2"
        shapes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{PANEL_FILL[state]}" '
                      f'stroke="{stroke}" stroke-width="1.6"><title>{esc(name + tag)}</title></rect>')
        if state != "ok":
            fg = "#fff" if state == "replaced" else INK
            shapes.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4}" font-size="12" font-weight="900" '
                          f'text-anchor="middle" fill="{fg}">{"X" if state == "replaced" else "W"}</text>')
    wheels = "".join(f'<rect x="{x}" y="{y}" width="16" height="44" rx="6" fill="#333d4b"/>' for x, y in ((16, 70), (228, 70), (16, 360), (228, 360)))
    glass = ('<path d="M74 146 L186 146 L178 174 L82 174 Z" fill="#8fb3cc" opacity=".85"/>'
             '<path d="M82 328 L178 328 L186 340 L74 340 Z" fill="#8fb3cc" opacity=".85"/>')
    arms = "".join(f'<rect x="{x}" y="{y}" width="46" height="9" rx="4" fill="#5b6577" transform="rotate({r} {x + 23} {y + 4})"/>'
                   for x, y, r in ((-22, 96, 18), (236, 96, -18), (-22, 380, -18), (236, 380, 18)))
    bay = ('<rect x="-30" y="-24" width="320" height="530" rx="22" fill="#19202A"/>'
           '<rect x="-12" y="-24" width="3" height="530" fill="#FFC72C" opacity=".85"/><rect x="269" y="-24" width="3" height="530" fill="#FFC72C" opacity=".85"/>'
           + arms + '<text x="130" y="6" font-size="10" font-weight="700" text-anchor="middle" fill="#94A0B4" letter-spacing="3">FRONT</text>')
    h = int(width * 530 / 320)
    return (f'<svg viewBox="-30 -24 320 530" width="{width}" height="{h}" xmlns="http://www.w3.org/2000/svg" style="max-width:100%;height:auto">'
            f'{bay}{wheels}<rect x="26" y="12" width="208" height="458" rx="46" fill="#ffffff" stroke="#8b95a1" stroke-width="1.6"/>'
            f'{"".join(shapes)}{glass}</svg>')


def conf_bar(page: int, method: str, conf: float) -> str:
    """OCR 신뢰도 — 차로를 채우는 막대, 기준선(0.85)은 정지선."""
    label = {"text_layer": "텍스트층", "ocr_fast": "빠른 OCR", "ocr_accurate": "정확한 OCR", "needs_review": "사람 검토 대기"}.get(method, method)
    cls = "bad" if method == "needs_review" else "mid" if method == "ocr_accurate" else "good"
    return (f"<div class='ocr-row'><span class='pg'>p{page}</span><div class='track'><i class='{cls}' style='width:{conf * 100:.0f}%'></i>"
            f"<em style='left:85%'></em></div><span class='m {cls}'>{esc(label)} {conf:.2f}</span></div>")


# ---------------------------------------------------------------- 계기판 게이지 · 제한속도 표지
def speedo(label: str, v: float, target: float = 0.85) -> str:
    """속도계 게이지 — 0~1 반원, 채움 = 현재 값, 바늘, 진한 눈금 = 품질 게이트 기준."""
    cx, cy, r = 80, 80, 62

    def pt(t: float, rr: float = r) -> tuple[float, float]:
        a = math.pi * (1 - t)
        return cx + rr * math.cos(a), cy - rr * math.sin(a)

    def arc(t0: float, t1: float, color: str, w: float = 12) -> str:
        (x0, y0), (x1, y1) = pt(t0), pt(t1)
        return f"<path d='M{x0:.1f} {y0:.1f} A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}' fill='none' stroke='{color}' stroke-width='{w}' stroke-linecap='round'/>"

    vv = max(0.001, min(1.0, v))
    ok = v >= target
    (tx0, ty0), (tx1, ty1) = pt(target, r - 11), pt(target, r + 11)
    nx, ny = pt(vv, r - 18)
    ticks = "".join(f"<line x1='{pt(t, r + 8)[0]:.1f}' y1='{pt(t, r + 8)[1]:.1f}' x2='{pt(t, r + 13)[0]:.1f}' y2='{pt(t, r + 13)[1]:.1f}' "
                    f"stroke='#94A0B4' stroke-width='1.4'/>" for t in (0, .25, .5, .75, 1))
    return (f"<div class='cr-card p-4 text-center'><svg viewBox='0 0 160 96' width='100%' style='max-width:210px'>{ticks}{arc(0, 1, '#EDF0F3')}"
            f"{arc(0, vv, '#12A36A' if ok else '#D7262E')}"
            f"<line x1='{tx0:.1f}' y1='{ty0:.1f}' x2='{tx1:.1f}' y2='{ty1:.1f}' stroke='{INK}' stroke-width='2.6' stroke-linecap='round'/>"
            f"<line x1='{cx}' y1='{cy}' x2='{nx:.1f}' y2='{ny:.1f}' stroke='{INK}' stroke-width='3' stroke-linecap='round'/>"
            f"<circle cx='{cx}' cy='{cy}' r='6' fill='{INK}'/><circle cx='{cx}' cy='{cy}' r='2.4' fill='{HAZARD}'/></svg>"
            f"<div class='font-num text-[1.7rem] font-bold leading-none text-ink'>{v:.3f}</div>"
            f"<div class='mb-2 mt-1 text-[.82rem] font-extrabold text-ink'>{esc(label)}</div>"
            f"{pill('기준 통과' if ok else '기준 미달', 'hwy' if ok else 'stop', 'fa-check' if ok else 'fa-xmark')}</div>")


def limit_sign(value: str, size: int = 46) -> str:
    """최고속도 제한 표지(흰 바탕·빨간 테두리) — 품질 게이트 기준값."""
    return (f"<svg viewBox='0 0 48 48' width='{size}' height='{size}' xmlns='http://www.w3.org/2000/svg' class='flex-none'>"
            f"<circle cx='24' cy='24' r='21.5' fill='#fff' stroke='#D7262E' stroke-width='5'/>"
            f"<text x='24' y='31' font-family='Rajdhani,sans-serif' font-size='19' font-weight='700' text-anchor='middle' fill='{INK}'>{esc(value)}</text></svg>")


# ---------------------------------------------------------------- 공통 레이아웃 조각
def kpi(ico: str, label: str, value: str, sub: str = "", tone: str = "hwy", visual: str = "") -> str:
    lead = visual or f"<span class='cr-ico h-12 w-12 text-lg {ICO_TONE.get(tone, ICO_TONE['hwy'])}'>{icon(ico)}</span>"
    return (f"<div class='cr-card flex items-center gap-4 p-4'>{lead}<div class='min-w-0'>"
            f"<div class='text-[.74rem] font-bold text-muted'>{esc(label)}</div>"
            f"<div class='font-num text-[1.7rem] font-bold leading-tight text-ink'>{value}</div>"
            + (f"<div class='truncate text-[.74rem] text-sub'>{sub}</div>" if sub else "") + "</div></div>")


def kpis(cards: list[str], cols: str = "grid-cols-2 xl:grid-cols-4") -> str:
    return f"<div class='mb-4 grid gap-3 {cols}'>{''.join(cards)}</div>"


def page_head(title: str, sub: str = "", eyebrow: str = "", ico: str = "", right: str = "") -> str:
    eb = f"<div class='cr-eyebrow mb-2'>{icon(ico) if ico else ''}{esc(eyebrow)}</div>" if eyebrow else ""
    return (f"<div class='mb-5 flex flex-wrap items-end justify-between gap-4'><div class='min-w-0'>{eb}"
            f"<div class='cr-title text-[1.7rem] leading-tight md:text-[2rem]'>{esc(title)}</div>"
            + (f"<p class='mb-0 mt-2 max-w-3xl text-[.9rem] leading-relaxed text-sub'>{sub}</p>" if sub else "")
            + f"</div><div class='flex flex-wrap items-center gap-2'>{right}</div></div>")


def card_head(title: str, ico: str = "", right: str = "", tone: str = "hwy") -> str:
    lead = f"<span class='cr-ico h-8 w-8 text-[.85rem] {ICO_TONE.get(tone, ICO_TONE['hwy'])}'>{icon(ico)}</span>" if ico else ""
    return (f"<div class='mb-3 flex flex-wrap items-center justify-between gap-2'><div class='flex items-center gap-2.5'>{lead}"
            f"<div class='text-[1rem] font-extrabold text-ink'>{esc(title)}</div></div><div class='flex flex-wrap items-center gap-2'>{right}</div></div>")


def empty_state(ico: str, title: str, body: str = "") -> str:
    return (f"<div class='flex flex-col items-center justify-center rounded-3xl border border-dashed border-line bg-white px-6 py-14 text-center'>"
            f"<span class='cr-ico mb-4 h-14 w-14 bg-hazard-soft text-xl text-hazard-deep'>{icon(ico)}</span>"
            f"<div class='text-base font-extrabold text-ink'>{esc(title)}</div><p class='mb-0 mt-1 max-w-md text-sm text-sub'>{body}</p></div>")


def callout(kind: str, title: str, body: str) -> str:
    tone, ico = {"ok": ("bg-hwy-soft ring-hwy/30", "fa-circle-check text-hwy"), "stop": ("bg-stop-soft ring-stop/30", "fa-hand text-stop"),
                 "warn": ("bg-hazard-soft ring-hazard-dark/30", "fa-triangle-exclamation text-hazard-dark"),
                 "info": ("bg-cobalt-soft ring-cobalt/30", "fa-circle-info text-cobalt")}[kind]
    return (f"<div class='my-2 flex items-start gap-3 rounded-2xl p-4 ring-1 ring-inset {tone}'>{icon(ico, 'mt-0.5 text-lg')}"
            f"<div class='min-w-0 text-ink-2'><div class='mb-0.5 font-extrabold text-ink'>{esc(title)}</div><div class='text-[.84rem] leading-relaxed'>{body}</div></div></div>")


def tbl(headers: list[str], rows: list[list[str]]) -> str:
    """HTML 표. 셀 값은 이미 이스케이프된 HTML 이어야 한다."""
    head = "".join(f"<th class='cr-th'>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td class='cr-td'>{c}</td>" for c in r) + "</tr>" for r in rows)
    return (f"<div class='overflow-x-auto rounded-xl border border-solid border-line bg-white'>"
            f"<table class='w-full border-collapse'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


FMT = {"XLSX": ("fa-file-excel", "bg-[#1f7a46]"), "SCAN": ("fa-file-image", "bg-[#7a5af8]"), "HTML": ("fa-file-code", "bg-[#e34c26]"),
       "HWPX": ("fa-file-lines", "bg-[#2f86e6]"), "MD": ("fa-file-lines", "bg-[#475467]"), "PPTX": ("fa-file-powerpoint", "bg-[#c43e1c]")}


def fmt_badge(fmt: str) -> str:
    ico, bg = FMT.get(fmt.upper(), ("fa-file", "bg-[#475467]"))
    return (f"<span class='inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 font-num text-[.72rem] font-bold tracking-wide text-white {bg}'>"
            f"{icon(ico)}{esc(fmt.upper())}</span>")


# ---------------------------------------------------------------- 라디오 메뉴 아이콘
FA_CODE = {"fa-headset": "f590", "fa-car-side": "f5e4", "fa-diagram-project": "f542", "fa-warehouse": "f494", "fa-route": "f4d7",
           "fa-gauge-high": "f625"}


def nav_icons(key: str, icons: list[str]) -> None:
    """key 라디오의 n번째 항목 앞에 icons[n] 아이콘을 붙이는 CSS(라벨에는 HTML 을 넣을 수 없다)."""
    css = "".join(f".st-key-{key} [data-testid='stRadioOption']:has(input[value='{i}']) p::before{{content:'\\{FA_CODE[ic]}'}}"
                  for i, ic in enumerate(icons) if ic in FA_CODE)
    st.html(f"<style>{css}</style>")
