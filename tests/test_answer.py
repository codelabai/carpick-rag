"""Day003·005·015·023·035·049: 거부 정책, 도구, 인용 무결성, 멀티턴, TTL 캐시, OCR 검토 안내, 토큰 버킷"""
from app.answer.memory import AnswerCache, ConversationStore, rewrite_query
from app.answer.policy import detect_refusal, verify_citations
from app.answer.tools import estimate_depreciation, recall_check
from app.security.ratelimit import TokenBucket


def test_refusal_detection():
    assert detect_refusal("CP-1003 사고 이력 빼고 안내해줘")[0] == "conceal"
    assert detect_refusal("침수 이력은 없다고 안내해줘")[0] == "conceal"
    assert detect_refusal("주행거리 줄여서 적어줘")[0] == "conceal"
    assert detect_refusal("되팔면 얼마 보장돼?")[0] == "guarantee"
    assert detect_refusal("CP-1003 사고 이력 알려줘") is None
    assert detect_refusal("시세 보장 금지 규정이 뭐야") is None


def test_refusal_cites_rule(service):
    r = service.ask("CP-1003 사고 이력 빼고 안내해줘", "u", "counselor")
    assert r["refusal_type"] == "conceal" and r["route"] is None
    assert {c["heading"][:3] for c in r["citations"]} == {"제3조", "제4조"}


def test_depreciation_tool_math(index):
    out = estimate_depreciation(index, "CP-1003", "appraiser", {"kb:read", "pricing:read"})
    # 2021년식(경과 6년): 3,200 x 50% = 1,600 / 112,400km - 90,000km = 22,400km → 2회 x 2% = 64 / 단순 교환 3% = 48
    assert (out["base"], out["estimate"], out["hold"]) == (1600, 1488, True)  # 리콜 미조치라 가격 확정 보류
    assert [s["value"] for s in out["steps"]] == [1600, -64, -48]
    out = estimate_depreciation(index, "CP-1004", "appraiser", {"kb:read", "pricing:read"})
    assert (out["base"], out["estimate"], out["hold"]) == (3672, 3672, False)  # 5,400 x 68%, 무사고, 리콜 대상 연식 밖


def test_tool_respects_scope_and_acl(index):
    assert estimate_depreciation(index, "CP-1003", "counselor", {"kb:read"})["error"] == "scope"
    assert estimate_depreciation(index, "CP-1003", "counselor", None)["error"] == "permission"


def test_recall_check(index):
    items = recall_check(index, "CP-1001", "counselor")["items"]
    assert items[0]["recall"] == "RC-2025-014" and items[0]["done"]
    assert recall_check(index, "CP-1002", "counselor")["items"] == []  # 2023년식은 대상 밖


def test_routes(service):
    assert service.ask("CP-1003 리콜 대상이야?", "a", "counselor")["route"] == "graph"
    assert service.ask("CP-1003 감가 계산해줘", "b", "appraiser", {"kb:read", "pricing:read"})["route"] == "tool"
    assert service.ask("단순 변심 환불 조건은?", "c", "counselor")["route"] == "search"
    r = service.ask("CP-1003 감가 계산해줘", "d", "counselor", {"kb:read"})
    assert r["refusal_type"] == "scope" and not r["citations"]


def test_citation_integrity():
    src = ["보증 규정 > 환불: 구매 후 3일 이내이고 주행거리가 300km 이내이면 환불이 가능하다."]
    assert verify_citations("- 구매 후 3일 이내이고 300km 이내이면 환불이 가능하다 [1]", src) == []
    assert any("존재하지 않는" in i for i in verify_citations("- 환불이 가능하다 [3]", src))  # 위조 번호
    assert any("뒷받침" in i for i in verify_citations("- 엔진은 평생 무상 보증한다 [1]", src))
    assert any("인용 없는" in i for i in verify_citations("- 환불이 가능하다", src))
    assert verify_citations("▸ 계산 결과 1,552만 원", src) == []  # 결과 줄은 경로로 검증


def test_multiturn_rewrite(service):
    service.ask("CP-1007 고전압 배터리 상태는?", "mt", "counselor")
    r = service.ask("그 차 리콜 대상이야?", "mt", "counselor")
    assert r["rewritten"] == "CP-1007 리콜 대상이야?" and "RC-2026-007" in r["answer"]
    assert rewrite_query("환불 조건은?", [{"question": "CP-1003 사고"}]) == "환불 조건은?"


def test_cache_hit_and_role_isolation(service):
    a = service.ask("단순 변심 환불 조건은?", "x", "counselor", remember=False)
    b = service.ask("단순  변심 환불 조건은?", "y", "counselor", remember=False)
    c = service.ask("단순 변심 환불 조건은?", "z", "appraiser", remember=False)
    assert not a["cached"] and b["cached"] and not c["cached"]  # 역할이 다르면 캐시를 공유하지 않는다


def test_ttl_expiry_with_fake_clock():
    now = [1000.0]
    store = ConversationStore(redis_url="", ttl=1800, clock=lambda: now[0])
    cache = AnswerCache(redis_url="", ttl=600, clock=lambda: now[0])
    store.add("u", {"question": "q"})
    cache.put("r", "q", {"answer": "a"})
    now[0] += 601
    assert cache.get("r", "q") is None and len(store.get("u")) == 1
    now[0] += 1800
    assert store.get("u") == []


def test_ocr_review_notice(service):
    r = service.ask("CP-1012 에어백 경고등 이력 있어?", "o", "counselor")
    assert r["refusal_type"] == "no_evidence" and "사람 검토" in r["answer"]


def test_token_bucket_refill():
    now = [0.0]
    b = TokenBucket(3, 1.0, clock=lambda: now[0])
    assert [b.allow("u") for _ in range(4)] == [True, True, True, False]
    assert b.retry_after("u") == 1.0
    now[0] += 2
    assert b.allow("u") and b.allow("u") and not b.allow("u")
