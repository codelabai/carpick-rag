"""화면용 그림 — '도로·교통' 디자인 언어.

- 차체 평면도: 성능·상태점검기록부의 교환(X)·판금(W) 부위를 검차 리프트 위 차량에 칠한다
- 도로표지: 답변 경로(검색·그래프·도구·정책)와 거절 유형을 실제 표지판 모양으로 구분한다
- 신호등: 서비스 상태, 속도계·제한속도 표지: 품질 지표와 게이트 기준
위쪽이 차 앞, 그림의 왼쪽이 차의 왼쪽(운전석)이다.
"""
from __future__ import annotations

import html
import math
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"
INK, YELLOW, GREEN, BLUE, RED = "#1b1f24", "#ffc72c", "#0b6b46", "#0b5cad", "#d7262e"

# 부위 이름 → SVG 도형 (x, y, w, h, rx)
PANELS = {
    "앞범퍼": (60, 18, 140, 26, 12),
    "후드": (66, 48, 128, 92, 10),
    "앞휀더(좌)": (34, 52, 28, 88, 8), "앞휀더(우)": (198, 52, 28, 88, 8),
    "앞도어(좌)": (30, 146, 30, 92, 6), "앞도어(우)": (200, 146, 30, 92, 6),
    "루프": (70, 176, 120, 150, 14),
    "뒤도어(좌)": (30, 244, 30, 92, 6), "뒤도어(우)": (200, 244, 30, 92, 6),
    "뒤휀더(좌)": (34, 342, 28, 86, 8), "뒤휀더(우)": (198, 342, 28, 86, 8),
    "트렁크리드": (66, 344, 128, 70, 10),
    "리어패널": (66, 418, 128, 16, 4),
    "뒤범퍼": (60, 438, 140, 26, 12),
}
COLORS = {"replaced": "#f04452", "repaired": "#ffc72c", "ok": "#ffffff"}


def mark(size: int = 40) -> str:
    """브랜드 심볼(노란 마름모 주의표지 + 자동차)."""
    return (ASSETS / "mark.svg").read_text(encoding="utf-8").replace('width="64" height="64"', f'width="{size}" height="{size}"')


def car_svg(replaced: list[str], repaired: list[str], width: int = 250) -> str:
    """검차 리프트(아스팔트 + 주차선) 위에 놓인 차체 평면도."""
    def norm(p: str) -> str:
        return p.replace(" ", "")

    rep, fix = {norm(p) for p in replaced}, {norm(p) for p in repaired}
    shapes = []
    for name, (x, y, w, h, rx) in PANELS.items():
        state = "replaced" if norm(name) in rep else "repaired" if norm(name) in fix else "ok"
        tag = {"replaced": " · 교환(X)", "repaired": " · 판금(W)", "ok": ""}[state]
        stroke = INK if state != "ok" else "#c5cbd2"
        shapes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{COLORS[state]}" '
                      f'stroke="{stroke}" stroke-width="1.6"><title>{html.escape(name + tag)}</title></rect>')
        if state != "ok":
            fg = "#fff" if state == "replaced" else INK
            shapes.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4}" font-size="12" font-weight="900" '
                          f'text-anchor="middle" fill="{fg}">{"X" if state == "replaced" else "W"}</text>')
    wheels = "".join(f'<rect x="{x}" y="{y}" width="16" height="44" rx="6" fill="#333d4b"/>'
                     for x, y in ((16, 70), (228, 70), (16, 360), (228, 360)))
    glass = ('<path d="M74 146 L186 146 L178 174 L82 174 Z" fill="#8fb3cc" opacity=".85"/>'
             '<path d="M82 328 L178 328 L186 340 L74 340 Z" fill="#8fb3cc" opacity=".85"/>')
    bay = ('<rect x="-30" y="-24" width="320" height="530" rx="22" fill="#f3f5f7"/>'
           '<rect x="-12" y="-24" width="3" height="530" fill="#d1d6db"/><rect x="269" y="-24" width="3" height="530" fill="#d1d6db"/>'
           + "".join(f'<rect x="128" y="{y}" width="4" height="16" rx="2" fill="{YELLOW}"/>' for y in (-16, 482))
           + '<text x="130" y="6" font-size="10" font-weight="700" text-anchor="middle" fill="#8b95a1" letter-spacing="2">FRONT</text>')
    h = int(width * 530 / 320)
    return (f'<svg viewBox="-30 -24 320 530" width="{width}" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'{bay}{wheels}<rect x="26" y="12" width="208" height="458" rx="46" fill="#ffffff" stroke="#8b95a1" stroke-width="1.6"/>'
            f'{"".join(shapes)}{glass}</svg>')


def plate(text: str, small: bool = False, large: bool = False) -> str:
    """번호판 모양 배지 (매물ID 표시용)."""
    return f"<span class='plate{' sm' if small else ' lg' if large else ''}'><i></i>{html.escape(text)}</span>"


SIGNS = {
    "search": f'<circle cx="12" cy="12" r="11" fill="{BLUE}" stroke="#fff" stroke-width="1.4"/>'
              '<circle cx="10.5" cy="10.5" r="4.2" fill="none" stroke="#fff" stroke-width="2"/>'
              '<line x1="13.6" y1="13.6" x2="17.5" y2="17.5" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>',
    "graph": f'<rect x="1" y="1" width="22" height="22" rx="4" fill="{GREEN}" stroke="#fff" stroke-width="1.4"/>'
             '<path d="M12 19 V12 L7 7 M12 12 L17 7" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
             '<path d="M5 9.5 V5 H9.5 M14.5 5 H19 V9.5" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    "tool": f'<rect x="1" y="1" width="22" height="22" rx="3" fill="{BLUE}" stroke="#fff" stroke-width="1.4"/>'
            '<text x="12" y="17" font-size="14" font-weight="900" text-anchor="middle" fill="#fff">₩</text>',
    "policy": f'<polygon points="7,1 17,1 23,7 23,17 17,23 7,23 1,17 1,7" fill="{RED}" stroke="#fff" stroke-width="1.4"/>'
              '<rect x="6" y="10.5" width="12" height="3" rx="1" fill="#fff"/>',
    "cache": '<circle cx="12" cy="12" r="11" fill="#6a4fb3" stroke="#fff" stroke-width="1.4"/>'
             '<path d="M17 12 A5 5 0 1 1 12 7 H15" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>'
             '<path d="M13.5 4.5 L16 7 L13.5 9.5" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    "warn": f'<polygon points="12,1.5 23,21.5 1,21.5" fill="{YELLOW}" stroke="{INK}" stroke-width="1.8" stroke-linejoin="round"/>'
            f'<rect x="10.8" y="8" width="2.4" height="7.5" rx="1" fill="{INK}"/><circle cx="12" cy="18.2" r="1.4" fill="{INK}"/>',
    "ban": f'<circle cx="12" cy="12" r="10" fill="#fff" stroke="{RED}" stroke-width="3"/>'
           f'<line x1="5" y1="5" x2="19" y2="19" stroke="{RED}" stroke-width="3"/>',
    "noentry": f'<circle cx="12" cy="12" r="11" fill="{RED}" stroke="#fff" stroke-width="1"/>'
               '<rect x="5" y="10" width="14" height="4" rx="1" fill="#fff"/>',
    "ok": '<circle cx="12" cy="12" r="11" fill="#14a05d" stroke="#fff" stroke-width="1.4"/>'
          '<path d="M7 12.5 L10.5 16 L17 8.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
    "arrow": f'<rect x="1" y="1" width="22" height="22" rx="4" fill="{GREEN}" stroke="#fff" stroke-width="1.4"/>'
             '<path d="M6 12 H17 M13 7.5 L17.5 12 L13 16.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
}


def sign(kind: str, size: int = 22) -> str:
    """도로표지 아이콘. 답변 경로·거절 유형을 표지판 모양으로 구분한다.

    search 파란 원(지시표지) · graph 녹색 갈림길(안내표지) · tool 파란 사각(₩ 계산) · policy 빨간 팔각(정지)
    cache 보라 원(회전) · warn 노란 삼각(주의) · ban 원형 금지 · noentry 진입금지 · ok 녹색 원(통과)
    """
    return f'<svg class="sg" viewBox="0 0 24 24" width="{size}" height="{size}" xmlns="http://www.w3.org/2000/svg">{SIGNS[kind]}</svg>'


def limit_sign(value: str, size: int = 46) -> str:
    """최고속도 제한 표지 (흰 바탕·빨간 테두리) — 품질 게이트 기준값 표시."""
    return (f'<svg class="sg" viewBox="0 0 48 48" width="{size}" height="{size}" xmlns="http://www.w3.org/2000/svg">'
            f'<circle cx="24" cy="24" r="21.5" fill="#fff" stroke="{RED}" stroke-width="5"/>'
            f'<text x="24" y="30.5" font-size="17" font-weight="900" text-anchor="middle" fill="{INK}">{html.escape(value)}</text></svg>')


def speedo(label: str, v: float, target: float = 0.85) -> str:
    """계기판 게이지 — 0~1 반원, 채움 = 현재 값, 빨간 눈금 = 품질 게이트 기준."""
    cx, cy, r = 80, 78, 62

    def pt(t: float, rr: float = r) -> tuple[float, float]:
        a = math.pi * (1 - t)
        return cx + rr * math.cos(a), cy - rr * math.sin(a)

    def arc(t0: float, t1: float, color: str, w: float = 12) -> str:
        (x0, y0), (x1, y1) = pt(t0), pt(t1)
        return (f"<path d='M{x0:.1f} {y0:.1f} A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}' fill='none' stroke='{color}' "
                f"stroke-width='{w}' stroke-linecap='round'/>")

    vv = max(0.001, min(1.0, v))
    ok = v >= target
    (tx0, ty0), (tx1, ty1) = pt(target, r - 11), pt(target, r + 11)
    badge = ("<span class='badge green'><span class='dot'></span>기준 통과</span>" if ok
             else "<span class='badge red'><span class='dot'></span>기준 미달</span>")
    return (f"<div class='gauge'><svg viewBox='0 0 160 92' width='100%'>{arc(0, 1, '#eef0f3')}"
            f"{arc(0, vv, '#0e9f6e' if ok else '#f04452')}"
            f"<line x1='{tx0:.1f}' y1='{ty0:.1f}' x2='{tx1:.1f}' y2='{ty1:.1f}' stroke='#191f28' stroke-width='2.4' stroke-linecap='round'/>"
            f"</svg><div class='v'>{v:.3f}</div><div class='l'>{html.escape(label)}</div><div class='st'>{badge}</div></div>")


def hero_road() -> str:
    """랜딩 일러스트 — 소실점으로 뻗는 도로, 황색 중앙선, 주의표지."""
    dashes = []
    y, h = 392, 34
    while y > 150 and h > 2.5:
        k = (y - 140) / 260
        w = 3 + 7 * k
        dashes.append(f'<rect x="{280 - w / 2:.1f}" y="{y - h:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{w / 3:.1f}" fill="{YELLOW}"/>')
        y -= h * 1.9
        h *= 0.72
    sign_mark = mark(64).replace('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">', "").replace("</svg>", "")
    return ('<svg class="road" viewBox="0 0 560 474" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">'
            '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e8f1fb"/><stop offset="1" stop-color="#f7fafc"/></linearGradient>'
            '<linearGradient id="asp" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4b5563"/><stop offset="1" stop-color="#262c35"/></linearGradient></defs>'
            '<rect width="560" height="474" fill="url(#sky)"/>'
            '<path d="M0 150 Q140 118 280 140 T560 132 V474 H0 Z" fill="#e3ebe4"/>'
            '<path d="M0 166 Q160 138 300 156 T560 150 V474 H0 Z" fill="#d6e3d8"/>'
            '<polygon points="262,140 298,140 560,474 0,474" fill="url(#asp)"/>'
            '<polygon points="264,140 268,140 40,474 22,474" fill="#f8fafc" opacity=".9"/>'
            '<polygon points="292,140 296,140 538,474 520,474" fill="#f8fafc" opacity=".9"/>'
            + "".join(dashes) +
            '<rect x="452" y="150" width="5" height="120" rx="2" fill="#8b95a1"/>'
            f'<g transform="translate(424 96) scale(.95)">{sign_mark}</g>'
            '<rect x="96" y="170" width="4" height="70" rx="2" fill="#8b95a1"/>'
            '<rect x="70" y="150" width="56" height="30" rx="5" fill="#0b6b46"/><rect x="72.5" y="152.5" width="51" height="25" rx="3.5" fill="none" stroke="#fff" stroke-width="1.4"/>'
            '<path d="M84 165 H108 M102 159.5 L108 165 L102 170.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>')


def conf_bar(page: int, method: str, conf: float) -> str:
    """OCR 신뢰도 — 차로를 채우는 막대, 기준선(0.85)은 정지선."""
    label = {"text_layer": "텍스트층", "ocr_fast": "빠른 OCR", "ocr_accurate": "정확한 OCR",
             "needs_review": "사람 검토 대기"}[method]
    cls = "bad" if method == "needs_review" else "mid" if method == "ocr_accurate" else "good"
    return (f"<div class='ocr-row'><span class='pg'>p{page}</span><div class='track'><i class='{cls}' "
            f"style='width:{conf * 100:.0f}%'></i><em style='left:85%'></em></div>"
            f"<span class='m {cls}'>{label} {conf:.2f}</span></div>")


def avatar_uri(name: str) -> str:
    """페르소나 아바타 data URI (base64 내장 — 정적 파일 서빙 없이 어디서나 표시)."""
    import base64
    return "data:image/png;base64," + base64.b64encode((ASSETS / f"avatar_{name}.png").read_bytes()).decode()


def avatar_img(name: str, size: int = 44, circle: bool = True) -> str:
    """페르소나 아바타 <img>."""
    r = "50%" if circle else "8px"
    return (f"<img src='{avatar_uri(name)}' width='{size}' height='{size}' "
            f"style='border-radius:{r};display:block;flex:0 0 {size}px' alt=''>")
