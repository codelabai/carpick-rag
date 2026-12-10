"""Day024~029: 문서 6종 파싱(공통 Element), OCR 폴백, 마스킹, 청킹 4종, 문단 권한"""
from pathlib import Path

from app.config import settings
from app.ingest import chunking
from app.ingest.masking import mask_pii
from app.ingest.ocr import Page, process_page
from app.ingest.parsers import parse_file
from app.search.embedding import HashEmbedder

RAW = settings.data_dir / "raw"


def test_six_formats_to_common_elements():
    kinds = {f.suffix: {e.kind for e in parse_file(f)} for f in RAW.rglob("*.*")}
    assert kinds[".xlsx"] == {"table_row"} and kinds[".pptx"] == {"slide"} and kinds[".scan"] == {"ocr_page"}
    assert kinds[".md"] == kinds[".html"] == {"section"} and kinds[".hwpx"] == {"section", "table_row"}


def test_xlsx_keeps_cell_reference():
    rows = parse_file(RAW / "listings" / "listing_2027Q1.xlsx")
    first = rows[0]
    assert first.meta == {"sheet": "매물대장", "row": 2} and "매물ID: CP-1001" in first.text


def test_hwpx_articles_and_tables():
    els = parse_file(RAW / "rules" / "depreciation_rule.hwpx")
    heads = [e.heading for e in els]
    assert "제3조(주행거리 감가)" in heads and "잔존율 표 — 6년 이상" in heads
    assert any("감가율: 12%" in e.text for e in els if e.kind == "table_row")


def test_pptx_marks_images_for_review():
    slides = parse_file(RAW / "training" / "parts_training.pptx")
    assert len(slides) == 5 and slides[4].meta["images"] == 1 and "설명 필요" in slides[4].text


def test_ocr_fallback_chain_three_outcomes():
    methods = {e.meta["ocr"] for f in (RAW / "inspections").glob("*.scan") for e in parse_file(f)}
    assert methods == {"ocr_fast", "ocr_accurate", "needs_review"}
    review = [e for e in parse_file(RAW / "inspections" / "CP-1012.scan") if not e.indexable]
    assert len(review) == 1 and review[0].meta["confidence"] < 0.85


def test_ocr_text_layer_wins():
    r = process_page(Page(1, text_layer="디지털 PDF 에서 바로 읽은 텍스트 레이어 문장입니다."))
    assert r.method == "text_layer" and r.cost == 0


def test_masking_includes_plate_numbers():
    text, counts = mask_pii("010-2345-6789, a@b.com, 880512-2345678, 110-23-456789, 보유 차량 12가3456, 매물 CP-1003")
    assert set(counts) == {"휴대전화", "이메일", "주민등록번호", "계좌번호", "차량번호"}
    assert "12가3456" not in text and "CP-1003" in text  # 사내 매물ID 는 개인정보가 아니라 그대로 둔다


def test_masking_with_korean_particles():
    """회귀 테스트: 숫자 바로 뒤에 조사가 붙어도 가려야 한다('…678은', '…789다')."""
    text, counts = mask_pii("주민등록번호 880512-2345678은 확인했다. 환불 계좌는 110-23-456789다. 연락처 010-1234-5678로")
    assert counts == {"주민등록번호": 1, "계좌번호": 1, "휴대전화": 1}
    assert "2345678" not in text and "456789" not in text


def test_review_page_and_pii_not_indexed(index):
    assert all("에어백 경고등" not in c.text for c in index.chunks)
    assert index.docs["INS-CP1012"].ocr["review"] == [3]
    assert index.docs["CS-LOG"].masked == {"주민등록번호": 1, "계좌번호": 1, "휴대전화": 2, "이메일": 1, "차량번호": 1}
    assert all("880512" not in c.text and "456789" not in c.text for c in index.chunks)


def test_chunk_level_acl(index):
    secret = [c for c in index.chunks if c.restricted]
    assert {c.heading for c in secret} == {"미스터리 쇼퍼 점검 계획 (내부)", "협력 정비소 공임 단가 (내부)"}
    shopper = next(c for c in secret if "미스터리" in c.heading)
    assert not shopper.visible_to("counselor") and shopper.visible_to("auditor")


def test_chunking_four_strategies():
    text = "제1조 목적. 이 기준은 감가를 정한다. 제2조 기준가. 신차가에 잔존율을 곱한다. 제3조 주행거리. 1만km마다 2%를 감가한다."
    fixed = chunking.fixed(text, 30, 5)
    assert all(len(c) <= 30 for c in fixed) and len(fixed) > 2
    assert all(c.endswith(".") for c in chunking.recursive(text, 40))  # 문장 중간에서 끊지 않는다
    assert len(chunking.semantic(text, HashEmbedder("bigram").embed, threshold=0.2)) >= 2
    pairs = chunking.parent_child(text, 80, 30)
    assert all(child in parent for parent, kids in pairs for child in kids)
