"""도메인 마스터: 차종·부품·식별자 규칙. (stockpick-rag 의 종목 마스터에 해당)

실무에서는 차종 마스터 DB 에서 오는 값이다. 질문·문서에서 엔티티를 찾을 때 이 표를 기준으로 한다.
"""
from __future__ import annotations

import re

# 정규 이름 → (제조사, 별칭)
MODELS = {
    "한결 아리아": ("한결자동차", ["아리아", "한결아리아"]),
    "다온 스텔라EV": ("다온모터스", ["스텔라EV", "스텔라 EV", "스텔라", "다온스텔라EV"]),
    "새솔 라온": ("새솔자동차", ["라온", "새솔라온"]),
    "한결 미르": ("한결자동차", ["미르", "한결미르"]),
}
PARTS = ["연료펌프", "타이밍 체인", "브레이크 호스", "고전압 배터리", "충전제어모듈", "감속기",
         "에어백 인플레이터", "조향 기어박스", "매연저감장치"]
VEHICLE_RE = re.compile(r"CP-\d{4}")
RECALL_RE = re.compile(r"RC-\d{4}-\d{3}")


def find_models(text: str) -> list[str]:
    """글에 나온 차종을 정규 이름으로 돌려준다(긴 별칭부터 맞춰 '스텔라EV'가 '스텔라'보다 먼저 잡히게)."""
    found = []
    pairs = sorted(((a, name) for name, (_, al) in MODELS.items() for a in [name, *al]), key=lambda x: -len(x[0]))
    for alias, name in pairs:
        if alias in text and name not in found:
            found.append(name)
    return found


def find_parts(text: str) -> list[str]:
    squeezed = text.replace(" ", "")
    return [p for p in PARTS if p.replace(" ", "") in squeezed]


def find_vehicles(text: str) -> list[str]:
    return list(dict.fromkeys(VEHICLE_RE.findall(text.upper())))


def find_recalls(text: str) -> list[str]:
    return list(dict.fromkeys(RECALL_RE.findall(text.upper())))


def entities_in(text: str) -> list[str]:
    """청크 메타데이터용 엔티티 태그: 차량·차종·리콜·부품 (Day029 메타데이터 설계)."""
    return find_vehicles(text) + find_models(text) + find_recalls(text) + find_parts(text)
