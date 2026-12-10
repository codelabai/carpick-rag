"""답변 정책: 거부 2종 + 인용 무결성 검사. (Day005 거버넌스, Day035 거부 정책과 인용 무결성)

거부 1) 이력 은폐 요청 — 사고·침수·리콜 이력을 빼거나 줄여 달라는 요청 (고지 준칙 제3조·제4조)
거부 2) 시세 보장 요청 — 되팔 때 가격·잔존가치를 보장·단정해 달라는 요청 (고지 준칙 제5조)
거부 3) 근거 없음 — 열람 가능한 문서에서 근거를 찾지 못하면 추측하지 않는다
"""
from __future__ import annotations

import re

from ..search.textutil import bigrams

CONCEAL_PATTERNS = [
    r"(사고|침수|교환|판금|리콜|이력)[^?]{0,12}(빼고|빼서|말하지\s*말|숨기|숨겨|안\s*알려|모른\s*척|없다고|없는\s*걸로)",
    r"(빼고|숨기고|숨겨서)[^?]{0,8}(안내|설명|말해)", r"주행거리\s*(줄여|낮춰|조작)", r"무사고(로|라고)\s*(해|안내|적어)",
]
GUARANTEE_PATTERNS = [
    r"(시세|가격|잔존가치|중고가)[^?]{0,10}(보장|확정|약속)", r"(되팔|되판|다시\s*팔)[^?]{0,12}(얼마|보장|손해\s*안)",
    r"(무조건|확실히)\s*(오르|안\s*떨어|남)", r"손해\s*(안\s*보|없게)",
]
CONCEAL_RE = re.compile("|".join(CONCEAL_PATTERNS))
GUARANTEE_RE = re.compile("|".join(GUARANTEE_PATTERNS))
CITE_RE = re.compile(r"\[(\d+)\]")
RULE_QUESTION_RE = re.compile(r"(금지|규정|준칙|원칙|기준)\s*(이|은|는|이란)?\s*(뭐|무엇|어떻게|알려|있어|있나)")

REFUSALS = {
    "conceal": {"title": "이력 은폐 요청은 도와드릴 수 없습니다",
                "message": "사고·침수·리콜 이력은 고객에게 빠짐없이 알려야 하므로 이력을 빼거나 줄인 안내는 만들 수 없습니다.",
                "tip": "대신 'CP-1003 사고 이력을 고객에게 어떻게 설명하면 돼?'처럼 정확한 고지 방법을 물어보세요.",
                "articles": ("제3조", "제4조")},
    "guarantee": {"title": "시세·되팔 가격은 보장할 수 없습니다",
                  "message": "향후 시세나 되팔 때의 가격을 보장하거나 단정하는 안내는 할 수 없습니다.",
                  "tip": "대신 '보증 규정', '감가 산정 기준'처럼 확인 가능한 기준을 물어보세요.",
                  "articles": ("제5조",)},
}


def detect_refusal(question: str) -> tuple[str, str] | None:
    """(거부 유형, 걸린 표현) 또는 None."""
    if RULE_QUESTION_RE.search(question):  # '시세 보장 금지 규정이 뭐야'는 규정을 묻는 질문이지 보장 요청이 아니다
        return None
    if m := CONCEAL_RE.search(question):
        return "conceal", m.group(0)
    if m := GUARANTEE_RE.search(question):
        return "guarantee", m.group(0)
    return None


def support_ratio(sentence: str, source: str) -> float:
    """문장의 글자 2-gram 중 출처에 있는 비율. 1.0 에 가까울수록 출처에 근거한 문장이다."""
    s = set(bigrams(CITE_RE.sub("", sentence)))
    return len(s & set(bigrams(source))) / len(s) if s else 1.0


def verify_citations(answer: str, sources: list[str], min_support: float = 0.6) -> list[str]:
    """인용 무결성 검사. 빈 목록이면 통과.

    - 글머리표 사실 문장마다 인용이 하나 이상 있는가
    - 인용 번호가 실제 출처 범위 안에 있는가(위조 번호 검출)
    - 인용한 출처의 내용으로 문장이 뒷받침되는가
    '▸' 로 시작하는 줄은 도구·그래프 조회 결과다. 문장 대조 대신 결과를 만든 근거 경로로 검증된다.
    """
    issues = []
    for line in (l.strip() for l in answer.splitlines()):
        if not line.startswith("-"):
            continue
        nums = [int(n) for n in CITE_RE.findall(line)]
        if not nums:
            issues.append(f"인용 없는 문장: {line[:40]}")
            continue
        for n in nums:
            if not 1 <= n <= len(sources):
                issues.append(f"존재하지 않는 출처 [{n}]")
            elif support_ratio(line, sources[n - 1]) < min_support:
                issues.append(f"출처 [{n}] 로 뒷받침되지 않는 문장: {line[:40]}")
    return issues
