"""임베딩. (Day030 임베딩 모델 비교)

기본값은 API 키 없이 동작하는 '해시 임베딩'이다. 토큰을 해시로 768차원에 흩뿌려 정규화한다.
의미를 이해하지는 못하지만 결과가 항상 같아 실습·테스트·평가가 흔들리지 않는다.
실제 서비스에서는 embed() 를 가진 클래스만 바꿔 끼우면 된다(인터페이스 동일).

비교용으로 세 가지 변형을 둔다(eval/compare.py 의 recall@k 비교표):
- word   : 어절만 쓴다 — 조사가 붙으면 다른 단어가 된다('아리아의' ≠ '아리아')
- bigram : 어절 + 한글 2-gram — 조사 문제를 보완한다
- synonym: bigram + 업계 동의어 사전 — '시동 꺼짐'과 '엔진 정지'처럼 다른 표현을 가깝게 만든다(운영 기본값)
"""
from __future__ import annotations

import hashlib
import math

from .textutil import tokens, words

SYNONYMS = {
    "리콜": "recall", "무상수리": "recall", "결함": "recall",
    "사고": "accident", "교환": "accident", "판금": "accident", "골격": "accident",
    "주행거리": "mileage", "km": "mileage", "킬로": "mileage",
    "시세": "price", "가격": "price", "판매가": "price", "얼마": "price",
    "감가": "depreciation", "잔존": "depreciation", "매입가": "purchase", "원가": "purchase",
    "배터리": "battery", "soh": "battery", "충전": "battery",
    "시동": "engine", "꺼짐": "engine", "엔진": "engine",
    "환불": "refund", "변심": "refund", "보증": "warranty",
    "침수": "flood", "물에": "flood", "잠긴": "flood", "잠겼": "flood",
    "깎": "depreciation", "킬로수": "mileage", "꺼지": "engine", "꺼질": "engine",
    "반품": "refund", "돌려받": "refund", "건강도": "battery", "차값": "price", "무상": "recall",
}


class HashEmbedder:
    def __init__(self, mode: str = "synonym", dim: int = 768):
        self.mode, self.dim = mode, dim
        self.name = f"hash-{mode}-{dim} (mock)"

    def _idx(self, tok: str) -> tuple[int, float]:
        h = hashlib.md5(tok.encode("utf-8")).digest()
        return int.from_bytes(h[:4], "little") % self.dim, (1.0 if h[4] % 2 else -1.0)

    def embed(self, text: str) -> list[float]:
        toks = words(text) if self.mode == "word" else tokens(text)
        if self.mode == "synonym":
            low = text.lower()
            toks += [f"@{v}" for k, v in SYNONYMS.items() if k in low]
        vec = [0.0] * self.dim
        for t in toks:
            i, sign = self._idx(t)
            vec[i] += sign * (0.5 if t.startswith("#") else 1.0)
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))
