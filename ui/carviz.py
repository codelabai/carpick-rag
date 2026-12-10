"""화면용 그림: 차체 평면도(외판 교환·판금 부위), 번호판 배지, 계기판 경고등, 신뢰도 막대.

성능·상태점검기록부의 '교환(X)·판금(W)' 표기를 차체 평면도 위에 색으로 칠한다.
위쪽이 차 앞, 그림의 왼쪽이 차의 왼쪽(운전석)이다.
"""
from __future__ import annotations

import html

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
COLORS = {"replaced": "#e4572e", "repaired": "#f4a259", "ok": "#d9dee5"}


def car_svg(replaced: list[str], repaired: list[str], width: int = 230) -> str:
    def norm(p: str) -> str:
        return p.replace(" ", "")

    rep, fix = {norm(p) for p in replaced}, {norm(p) for p in repaired}
    shapes = []
    for name, (x, y, w, h, rx) in PANELS.items():
        state = "replaced" if norm(name) in rep else "repaired" if norm(name) in fix else "ok"
        tag = {"replaced": " · 교환(X)", "repaired": " · 판금(W)", "ok": ""}[state]
        stroke = "#1d2733" if state != "ok" else "#aab3bf"
        shapes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{COLORS[state]}" '
                      f'stroke="{stroke}" stroke-width="1.6"><title>{html.escape(name + tag)}</title></rect>')
        if state != "ok":
            shapes.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4}" font-size="11" font-weight="800" '
                          f'text-anchor="middle" fill="#1d2733">{"X" if state == "replaced" else "W"}</text>')
    wheels = "".join(f'<rect x="{x}" y="{y}" width="16" height="44" rx="6" fill="#1d2733"/>'
                     for x, y in ((16, 70), (228, 70), (16, 360), (228, 360)))
    glass = ('<path d="M74 146 L186 146 L178 174 L82 174 Z" fill="#9fb7c9" opacity=".75"/>'
             '<path d="M82 328 L178 328 L186 340 L74 340 Z" fill="#9fb7c9" opacity=".75"/>')
    h = int(width * 482 / 260)
    return (f'<svg viewBox="0 0 260 482" width="{width}" height="{h}" xmlns="http://www.w3.org/2000/svg">'
            f'{wheels}<rect x="26" y="12" width="208" height="458" rx="46" fill="#f7f8fa" stroke="#1d2733" stroke-width="2"/>'
            f'{"".join(shapes)}{glass}'
            '<text x="130" y="8" font-size="9" text-anchor="middle" fill="#5b6b7c">FRONT</text></svg>')


def plate(text: str, small: bool = False) -> str:
    """번호판 모양 배지 (매물ID 표시용)."""
    return f"<span class='plate{' sm' if small else ''}'><i></i>{html.escape(text)}</span>"


def lamp(label: str, state: str, sub: str = "") -> str:
    """계기판 경고등: ok(초록) · warn(주황) · alert(빨강) · off(회색)."""
    return (f"<div class='lamp {state}'><span class='dot'></span><div><b>{html.escape(label)}</b>"
            f"<small>{html.escape(sub)}</small></div></div>")


def conf_bar(page: int, method: str, conf: float) -> str:
    label = {"text_layer": "텍스트층", "ocr_fast": "빠른 OCR", "ocr_accurate": "정확한 OCR",
             "needs_review": "사람 검토 대기"}[method]
    cls = "bad" if method == "needs_review" else "mid" if method == "ocr_accurate" else "good"
    return (f"<div class='ocr-row'><span class='pg'>p{page}</span><div class='track'><i class='{cls}' "
            f"style='width:{conf * 100:.0f}%'></i><em style='left:85%'></em></div>"
            f"<span class='m {cls}'>{label} {conf:.2f}</span></div>")
