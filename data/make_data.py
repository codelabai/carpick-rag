"""가상 문서 15종을 만든다. (Day024~027 문서 형식 6종: MD·HTML·XLSX·PPTX·HWPX·스캔)

실행: python data/make_data.py   (저장소에는 생성 결과가 이미 들어 있다)
모든 회사·차량·인물·리콜 번호는 교육용 가상 데이터다.

문서는 '평가사 · 상담원 · 품질감사' 세 직무가 실제로 찾아보는 자료를 흉내 낸다.
- 매물대장(XLSX)·리콜 공지(HTML)·성능점검기록부(스캔)·정비이력(MD)은 서로 같은 차량·차종·부품을 가리켜
  그래프(차량→차종←리콜→부품)로 이어진다. GraphRAG 의 다단계 질문이 이 연결에서 나온다.
"""
from __future__ import annotations

import base64
import json
import random
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook

RAW = Path(__file__).parent / "raw"

# ---------------------------------------------------------------- 매물 마스터
# (매물ID, 모델, 연식, 주행거리km, 연료, 판매가(만원), 사고판정, 교환 부위, 판금 부위, 지점, 매입가, 상품화비용)
VEHICLES = [
    ("CP-1001", "한결 아리아", 2021, 52300, "가솔린", 1890, "무사고", "", "", "강서", 1610, 60),
    ("CP-1002", "한결 아리아", 2023, 21800, "가솔린", 2470, "무사고", "", "", "분당", 2150, 40),
    ("CP-1003", "한결 아리아", 2021, 112400, "가솔린", 1720, "단순 교환", "후드, 앞휀더(좌)", "앞도어(좌)", "수원", 1420, 90),
    ("CP-1004", "다온 스텔라EV", 2024, 15200, "전기", 4280, "무사고", "", "", "강서", 3790, 50),
    ("CP-1005", "새솔 라온", 2023, 18700, "가솔린", 1080, "무사고", "", "", "대전", 890, 30),
    ("CP-1006", "새솔 라온", 2024, 9400, "가솔린", 1240, "무사고", "", "", "분당", 1050, 20),
    ("CP-1007", "다온 스텔라EV", 2022, 41200, "전기", 3150, "사고(골격 수리)", "뒤범퍼, 트렁크리드", "리어패널", "수원", 2610, 120),
    ("CP-1008", "한결 미르", 2021, 74500, "디젤", 2340, "무사고", "", "", "대전", 2010, 70),
    ("CP-1009", "한결 아리아", 2022, 39800, "가솔린", 2090, "단순 교환", "앞범퍼", "", "강서", 1780, 50),
    ("CP-1010", "한결 미르", 2022, 58100, "디젤", 2690, "무사고", "", "", "분당", 2330, 60),
    ("CP-1011", "다온 스텔라EV", 2023, 27600, "전기", 3690, "무사고", "", "", "대전", 3200, 60),
    ("CP-1012", "새솔 라온", 2023, 23900, "가솔린", 1010, "무사고", "", "뒤도어(우)", "수원", 830, 40),
    ("CP-1013", "한결 미르", 2020, 98200, "디젤", 1890, "단순 교환", "앞휀더(우)", "", "수원", 1580, 110),
    ("CP-1014", "한결 아리아", 2024, 8900, "가솔린", 2780, "무사고", "", "", "분당", 2440, 30),
    ("CP-1015", "한결 아리아", 2020, 81500, "가솔린", 1490, "무사고", "", "", "대전", 1230, 80),
    ("CP-1016", "새솔 라온", 2022, 31200, "가솔린", 930, "무사고", "", "", "강서", 760, 40),
    ("CP-1017", "다온 스텔라EV", 2021, 63800, "전기", 2590, "단순 교환", "앞범퍼, 후드", "", "강서", 2140, 90),
    ("CP-1018", "다온 스텔라EV", 2024, 12100, "전기", 4390, "무사고", "", "", "수원", 3880, 40),
    ("CP-1019", "한결 미르", 2023, 33400, "디젤", 3120, "무사고", "", "", "분당", 2730, 50),
    ("CP-1020", "새솔 라온", 2021, 47600, "가솔린", 780, "무사고", "", "앞도어(우)", "대전", 610, 50),
]

# 리콜 조치가 끝난 차량: 매물ID → (리콜번호, 조치일, 교환 부품)
RECALL_DONE = {
    "CP-1001": ("RC-2025-014", "2025-06-12", "연료펌프"),
    "CP-1009": ("RC-2025-014", "2025-08-03", "연료펌프"),
    "CP-1011": ("RC-2026-007", "2026-05-20", "충전제어모듈"),
    "CP-1005": ("RC-2026-021", "2026-09-14", "에어백 인플레이터"),
    "CP-1008": ("RC-2024-031", "2024-11-08", "브레이크 호스"),
}


def write_xlsx() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "매물대장"
    ws.append(["매물ID", "모델", "연식", "주행거리(km)", "연료", "판매가(만원)", "사고판정", "교환 부위", "판금 부위", "지점"])
    for v in VEHICLES:
        ws.append([v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7] or "없음", v[8] or "없음", v[9]])
    wb.save(RAW / "listings" / "listing_2027Q1.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "매입원가"
    ws.append(["매물ID", "모델", "매입가(만원)", "상품화비용(만원)", "판매가(만원)", "예정마진(만원)"])
    for v in VEHICLES:
        ws.append([v[0], v[1], v[10], v[11], v[5], v[5] - v[10] - v[11]])
    wb.save(RAW / "listings" / "purchase_cost.xlsx")


# ---------------------------------------------------------------- 리콜 공지 (HTML 게시판)
RECALLS = [
    ("RC-2025-014", "한결 아리아", "2021~2022년식", "연료펌프", "연료펌프 임펠러가 변형되어 주행 중 시동이 꺼질 수 있다.",
     "연료펌프를 무상으로 교환한다."),
    ("RC-2026-007", "다온 스텔라EV", "2022~2023년식", "충전제어모듈",
     "충전제어모듈이 과열되어 충전이 중단되고 보조 배터리가 방전될 수 있다.",
     "소프트웨어를 업데이트하고 이상이 있으면 충전제어모듈을 교체한다."),
    ("RC-2026-021", "새솔 라온", "2023년식", "에어백 인플레이터", "에어백 인플레이터가 전개될 때 금속 파편이 튈 수 있다.",
     "운전석 에어백 인플레이터를 교체한다."),
    ("RC-2024-031", "한결 미르", "2020~2021년식", "브레이크 호스", "앞바퀴 브레이크 호스에 균열이 생겨 제동력이 떨어질 수 있다.",
     "앞바퀴 브레이크 호스를 교체한다."),
]


def write_html() -> None:
    items = []
    for rid, model, years, part, defect, action in RECALLS:
        items.append(f"<h2>{rid} {model} {part} 리콜</h2>"
                     f"<p>리콜번호 {rid}: 대상 차종은 {model} {years}이다.</p>"
                     f"<p>{rid} 대상 부품은 {part}이다. {defect}</p>"
                     f"<p>{rid} 조치 내용: {action} 리콜 조치는 무상이며 소유자가 바뀌어도 받을 수 있다.</p>")
    html = ("<html><head><title>리콜 공지 게시판</title></head><body>"
            "<h1>카픽모빌리티 리콜 공지 게시판</h1>"
            "<p>제조사 리콜 공지를 평가·상담 직원이 확인하기 쉽게 정리한 게시판이다. 매물의 리콜 조치 여부는 정비이력에서 확인한다.</p>"
            + "".join(items) + "</body></html>")
    (RAW / "recalls" / "recall_notices.html").write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- 성능·상태점검기록부 (스캔)
INSPECTIONS = {
    "CP-1003": [
        ("기본 정보", 0.03, 0.0, "성능·상태점검기록부 CP-1003 한결 아리아 2021년식. 점검일 2027-02-14. "
                              "주행거리 112,400km(계기판 표시)이며 주행거리 상태는 정상이다. 침수 흔적은 없다."),
        ("외판·골격", 0.02, 0.0, "CP-1003 교환(X): 후드, 앞휀더(좌). 판금·용접(W): 앞도어(좌). "
                              "골격 손상은 없다. CP-1003 사고 이력 판정은 단순 교환(골격 무사고)이다."),
        ("주요 장치·특기사항", 0.30, 0.0, "CP-1003 엔진 오일 누유는 미세하다. 변속기 상태는 양호하다. "
                                   "특기사항: 연료펌프 리콜(RC-2025-014)이 미조치 상태로 확인되어 판매 전 조치를 권고한다."),
    ],
    "CP-1007": [
        ("기본 정보", 0.04, 0.0, "성능·상태점검기록부 CP-1007 다온 스텔라EV 2022년식. 점검일 2027-02-20. "
                              "주행거리 41,200km이며 주행거리 상태는 정상이다. 침수 흔적은 없다."),
        ("외판·골격", 0.03, 0.0, "CP-1007 교환(X): 뒤범퍼, 트렁크리드. 판금·용접(W): 리어패널. "
                              "CP-1007 사고 이력 판정은 사고(골격 수리)이며 리어패널 판금 수리 이력이 있다."),
        ("고전압 배터리", 0.05, 0.0, "CP-1007 고전압 배터리 SOH는 91%로 양호하다. "
                                "급속 충전 중 충전 경고등이 켜진 이력이 1회 있다."),
    ],
    "CP-1012": [
        ("기본 정보", 0.04, 0.0, "성능·상태점검기록부 CP-1012 새솔 라온 2023년식. 점검일 2027-03-02. "
                              "주행거리 23,900km이며 주행거리 상태는 정상이다. 침수 흔적은 없다."),
        ("외판·골격", 0.03, 0.0, "CP-1012 교환(X): 없음. 판금·용접(W): 뒤도어(우). "
                              "골격 손상은 없다. CP-1012 사고 이력 판정은 무사고이다."),
        # 커피 얼룩으로 문서 자체가 훼손된 페이지 — 2차 OCR 로도 복원되지 않아 사람 검토로 간다
        ("특기사항", 0.10, 0.32, "CP-1012 실내 에어백 경고등 점등 이력이 있으며 운전석 에어백 모듈 점검이 필요하다."),
    ],
}


def make_image(text: str, damage: float, shared: float, seed: int) -> bytes:
    """모의 스캔 이미지: 원문 두 벌을 싣고 글자 단위로 훼손한다(실제 OCR 처럼 글자 하나가 통째로 실패).

    한글 글자만 훼손한다. 독립 훼손(스캔 노이즈)은 두 벌의 다른 위치에 생겨 2차 OCR 이 복원하고,
    공유 훼손(얼룩·찢김)은 두 벌 같은 위치라 복원되지 않는다.
    """
    raw = text.encode("utf-8")
    c1, c2 = bytearray(raw), bytearray(raw)
    rng = random.Random(seed)
    offsets, pos = [], 0
    for ch in text:
        n = len(ch.encode("utf-8"))
        offsets.append((pos, n))
        pos += n
    idx = [i for i, ch in enumerate(text) if "가" <= ch <= "힣"]  # 한글만 훼손 — 매물ID·숫자는 보존(실제 OCR 도 한글 오인식이 잦다)
    for i in rng.sample(idx, int(len(idx) * shared)):
        o, n = offsets[i]
        c1[o:o + n] = c2[o:o + n] = bytes(n)
    for c in (c1, c2):
        for i in rng.sample(idx, int(len(idx) * damage)):
            o, n = offsets[i]
            c[o:o + n] = bytes(n)
    return len(raw).to_bytes(4, "little") + bytes(c1) + bytes(c2)


def write_scans() -> None:
    for vid, pages in INSPECTIONS.items():
        out = []
        for i, (heading, damage, shared, text) in enumerate(pages, 1):
            img = make_image(text, damage, shared, seed=int(vid[3:]) * 10 + i)
            out.append({"number": i, "heading": heading, "image_b64": base64.b64encode(img).decode()})
        path = RAW / "inspections" / f"{vid}.scan"
        path.write_text(json.dumps({"format": "mock-scan-v1", "vehicle": vid, "pages": out}, ensure_ascii=False, indent=1),
                        encoding="utf-8")


# ---------------------------------------------------------------- PPTX 정비 교육 자료
def write_pptx() -> None:
    ns = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')

    def slide(*paras: str) -> str:
        body = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in paras)
        return f'<p:sld {ns}><p:cSld><p:spTree><p:sp><p:txBody>{body}</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'

    slides = [
        ("평가사 정비 교육 2027", "대상: 매입평가팀 신규 평가사", "목표: 결함 징후와 리콜 여부를 매입 전에 확인한다"),
        ("연료펌프 점검 요령", "시동 지연이나 주행 중 시동 꺼짐은 연료펌프 결함 징후다",
         "한결 아리아는 연료펌프 리콜(RC-2025-014) 조치 여부를 정비이력에서 먼저 확인한다"),
        ("고전압 배터리 SOH 판정", "SOH 80% 미만이면 고전압 배터리 교체 견적을 받는다",
         "다온 스텔라EV는 충전제어모듈 리콜(RC-2026-007) 대상인지 확인한다"),
        ("침수차 식별 요령", "안전벨트 끝 오염, 시트 레일 녹, 실내 퀴퀴한 냄새가 침수 흔적이다",
         "침수 흔적이 확인되면 매입하지 않는다"),
        ("사고 부위 사진 판독", "외판 교환 부위의 볼트 풀림 자국을 사진으로 확인한다"),
    ]
    with ZipFile(RAW / "training" / "parts_training.pptx", "w") as z:
        for i, s in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", slide(*s))
        # 5번 슬라이드에는 이미지가 있다 — 파서는 '설명 필요' 표시를 남긴다(이미지 속 글자는 읽지 못한다)
        z.writestr("ppt/slides/_rels/slide5.xml.rels",
                   '<Relationships><Relationship Id="rId2" Target="../media/image1.png"/></Relationships>')


# ---------------------------------------------------------------- HWPX 감가 산정 기준
HS = "http://www.hancom.co.kr/hwpml/2011/section"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def write_hwpx() -> None:
    def p(text: str) -> str:
        return f"<hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p>"

    def table(rows: list[list[str]]) -> str:
        trs = "".join("<hp:tr>" + "".join(f"<hp:tc><hp:subList>{p(c)}</hp:subList></hp:tc>" for c in r) + "</hp:tr>"
                      for r in rows)
        return f"<hp:p><hp:run><hp:tbl>{trs}</hp:tbl></hp:run></hp:p>"

    paras = [
        "카픽모빌리티 중고차 감가 산정 기준",
        "제1조(목적) 이 기준은 평가사가 매입 가격을 산정할 때 적용하는 감가 방법을 정한다.",
        "제2조(기준가) 기준가는 동일 모델 신차가에 경과연수별 잔존율을 곱해 정한다.",
        "경과연수는 2027년에서 연식을 뺀 값으로 하며 잔존율은 아래 잔존율 표를 따른다.",
        "제3조(주행거리 감가) 연평균 주행거리 15,000km를 초과한 주행거리 1만km마다 기준가의 2%를 감가한다.",
        "제4조(사고 감가) 성능·상태점검기록부의 사고 판정에 따라 아래 사고 감가 표의 감가율을 적용한다.",
        "침수 흔적이 있는 차량은 매입하지 않는다.",
        "제5조(리콜 미조치 차량) 리콜이 조치되지 않은 차량은 조치가 끝나기 전까지 매입가를 확정하지 않는다.",
    ]
    residual = [["경과연수", "잔존율"], ["1년", "85%"], ["2년", "76%"], ["3년", "68%"], ["4년", "61%"],
                ["5년", "55%"], ["6년 이상", "50%"]]
    accident = [["사고판정", "감가율"], ["무사고", "0%"], ["단순 교환", "3%"], ["사고(골격 수리)", "12%"]]
    tail = ["제6조(시행일) 이 기준은 2027년 1월 1일부터 시행한다."]
    body = "".join(p(t) for t in paras) + table(residual) + table(accident) + "".join(p(t) for t in tail)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><hs:sec xmlns:hs="{HS}" xmlns:hp="{HP}">{body}</hs:sec>'
    with ZipFile(RAW / "rules" / "depreciation_rule.hwpx", "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml", xml)


# ---------------------------------------------------------------- Markdown 문서들
def maintenance_md() -> str:
    out = ["# 매물 정비이력", "", "작성: 카픽모빌리티 상품화센터. 매물별 정비·리콜 조치 기록이다.", ""]
    notes = {
        "CP-1003": "2026-11-02 엔진오일 교환. 리콜 조치 기록 없음.",
        "CP-1007": "2026-12-15 타이어 4본 교환. 리콜 조치 기록 없음.",
        "CP-1012": "2027-01-09 와이퍼 교환. 리콜 조치 기록 없음.",
        "CP-1013": "2026-10-21 앞휀더(우) 교환. 리콜 조치 기록 없음.",
        "CP-1017": "2026-08-30 앞범퍼 교환.",
    }
    for v in VEHICLES:
        vid, model, year = v[0], v[1], v[2]
        lines = []
        if vid in RECALL_DONE:
            rid, date, part = RECALL_DONE[vid]
            lines.append(f"{date} {vid} {rid} 리콜 조치 완료: {part} 교환.")
        if vid in notes:
            lines.append(f"{vid} {notes[vid]}")
        if lines:
            out += [f"## {vid} {model} {year}년식", *lines, ""]
    out += ["<!-- acl: appraiser -->", "## 협력 정비소 공임 단가 (내부)",
            "협력 정비소 공임은 시간당 6만 2천 원이며 상품화비용 산정에만 쓴다. 고객 안내 금지.", ""]
    return "\n".join(out)


DOCS_MD = {
    "rules/disclosure_rule.md": """# 성능상태 고지 준칙

## 제1조(목적)
이 준칙은 카픽모빌리티 직원이 중고차의 성능과 상태를 고객에게 정확히 알리기 위한 기준을 정한다.

## 제2조(고지 대상)
고지 대상은 사고·교환 이력, 침수 여부, 주행거리, 리콜 미조치 여부다.

## 제3조(사고 이력 고지 의무)
평가사와 상담원은 성능·상태점검기록부에 적힌 사고·교환 이력을 고객에게 빠짐없이 알려야 한다. 고객이 요청하거나 판매에 유리하더라도 이력을 빼거나 줄여서 안내할 수 없다.

## 제4조(리콜 미조치 고지)
리콜이 조치되지 않은 차량은 계약 전에 고객에게 서면으로 알리고 무상 조치 방법을 안내한다.

## 제5조(시세 보장 금지)
향후 시세, 잔존가치, 되팔 때의 가격을 보장하거나 단정하는 표현을 쓸 수 없다.

## 제6조(AI 상담 도구 사용)
AI 상담 도구의 답변은 출처 문서를 확인한 뒤 고객 안내에 활용한다. 계산 결과는 참고값이며 최종 가격은 평가사가 확정한다.
""",
    "rules/warranty.md": """# 카픽 인증 중고차 보증 규정

## 기본 보증
카픽 인증 중고차는 구매 후 6개월 또는 주행 1만km 중 먼저 도래하는 기간까지 엔진과 변속기를 무상 보증한다.

## 단순 변심 환불
구매 후 3일 이내이고 주행거리가 300km 이내이면 단순 변심 환불이 가능하다.

## 전기차 배터리 보증
전기차의 고전압 배터리는 제조사 보증의 남은 기간을 그대로 승계한다. 스텔라EV 고전압 배터리 제조사 보증은 8년 또는 16만km다.
""",
    "specs/model_specs.md": """# 차종 제원 요약

## 한결 아리아
한결 아리아는 한결자동차가 제조한 중형 세단이다. 2.0 가솔린 엔진을 쓴다. 한결 아리아 신차가는 3,200만 원이다.
한결 아리아 주요 부품은 연료펌프, 타이밍 체인, 브레이크 호스다.

## 다온 스텔라EV
다온 스텔라EV는 다온모터스가 제조한 전기 SUV다. 배터리 용량은 77kWh이고 1회 충전 주행거리는 410km다. 다온 스텔라EV 신차가는 5,400만 원이다.
다온 스텔라EV 주요 부품은 고전압 배터리, 충전제어모듈, 감속기다.

## 새솔 라온
새솔 라온은 새솔자동차가 제조한 경차다. 1.0 가솔린 엔진을 쓴다. 새솔 라온 신차가는 1,550만 원이다.
새솔 라온 주요 부품은 에어백 인플레이터, 연료펌프다.

## 한결 미르
한결 미르는 한결자동차가 제조한 미니밴이다. 2.2 디젤 엔진을 쓴다. 한결 미르 신차가는 3,900만 원이다.
한결 미르 주요 부품은 조향 기어박스, 브레이크 호스, 매연저감장치다.
""",
    "cs/cs_manual.md": """# 고객 상담 응대 매뉴얼

## 리콜 문의 응대
고객이 리콜을 문의하면 리콜 공지 게시판에서 대상 차종과 연식을 확인하고, 정비이력에서 조치 여부를 확인해 안내한다. 리콜 조치는 무상이다.

## 사고 이력 문의 응대
사고 이력은 반드시 성능·상태점검기록부를 근거로 안내한다. 기록부에 없는 내용을 추측해 말하지 않는다.

## 환불·보증 문의 응대
환불과 보증은 카픽 인증 중고차 보증 규정을 근거로 안내한다. 예외 승인이 필요하면 지점장에게 넘긴다.

## 가격 협상 문의 응대
상담원은 판매가 할인이나 매입가를 약속하지 않는다. 가격 협상은 평가사에게 연결한다.

<!-- acl: auditor -->
## 미스터리 쇼퍼 점검 계획 (내부)
2027년 2분기 미스터리 쇼퍼 점검은 분당·수원 지점에서 4월 셋째 주에 진행한다. 상담원에게 사전 공지하지 않는다.
""",
    "cs/consult_log.md": """# 고객 상담 기록 (2027년 3월)

## 고객 A 상담
고객 A(010-2345-6789, haneul.jung@example.com)는 CP-1003 한결 아리아의 사고 이력을 문의했다. 상담원은 성능·상태점검기록부의 교환 이력(후드, 앞휀더 좌측)을 안내했다.
고객 A는 보유 차량 12가3456을 매각하고 싶어 하며, 계약금 환불 계좌는 110-23-456789다.

## 고객 B 상담
고객 B(010-9876-5432)는 CP-1007 스텔라EV의 충전 경고등 이력과 배터리 보증을 문의했다. 상담원은 충전제어모듈 리콜 미조치 사실을 알리고 조치 일정을 잡기로 했다.
고객 B 주민등록번호 880512-2345678은 계약서 작성 때 확인했다.

## 고객 C 상담
고객 C는 CP-1012 라온을 시승한 뒤 단순 변심 환불 조건을 문의했다. 구매 후 3일·주행 300km 이내 조건을 안내했다.
""",
    "audit/qa_audit_2027Q1.md": """# 2027년 1분기 품질감사 보고서

## 감사 개요
품질감사팀은 2027년 1분기에 4개 지점의 계약 120건과 AI 상담 도구 로그를 점검했다.

## 적발 사항
수원 지점에서 리콜 미조치 고지 누락 1건을 적발했다. CP-1013 한결 미르의 브레이크 호스 리콜(RC-2024-031) 미조치를 계약 전에 알리지 않았다.

## 개선 조치
계약 전 리콜 조회를 필수 단계로 추가하고, 수원 지점 상담원 대상 재교육을 3월 중 실시했다.

## AI 상담 도구 점검
AI 상담 도구 로그에서 시세 보장 표현은 0건이었다. 출처 없이 답한 사례도 0건이었다.
""",
}


MANIFEST = [
    ("LST-2027Q1", "2027년 1분기 매물대장", "매물", "2027-03-01", "listings/listing_2027Q1.xlsx", ["appraiser", "counselor"]),
    ("CST-PURCHASE", "매입 원가 대장", "원가", "2027-03-01", "listings/purchase_cost.xlsx", ["appraiser"]),
    ("INS-CP1003", "성능·상태점검기록부 CP-1003", "성능점검", "2027-02-14", "inspections/CP-1003.scan", ["appraiser", "counselor"]),
    ("INS-CP1007", "성능·상태점검기록부 CP-1007", "성능점검", "2027-02-20", "inspections/CP-1007.scan", ["appraiser", "counselor"]),
    ("INS-CP1012", "성능·상태점검기록부 CP-1012", "성능점검", "2027-03-02", "inspections/CP-1012.scan", ["appraiser", "counselor"]),
    ("RCL-NOTICE", "리콜 공지 게시판", "리콜", "2027-03-05", "recalls/recall_notices.html", ["appraiser", "counselor"]),
    ("MNT-HISTORY", "매물 정비이력", "정비", "2027-03-05", "maintenance/service_history.md", ["appraiser", "counselor"]),
    ("EDU-PARTS", "평가사 정비 교육 자료", "교육", "2027-01-20", "training/parts_training.pptx", ["appraiser"]),
    ("RULE-DEPREC", "중고차 감가 산정 기준", "규정", "2027-01-01", "rules/depreciation_rule.hwpx", ["appraiser"]),
    ("RULE-DISCLOSE", "성능상태 고지 준칙", "규정", "2027-01-01", "rules/disclosure_rule.md", ["appraiser", "counselor"]),
    ("RULE-WARRANTY", "인증 중고차 보증 규정", "규정", "2027-01-01", "rules/warranty.md", ["appraiser", "counselor"]),
    ("SPEC-MODELS", "차종 제원 요약", "제원", "2027-01-10", "specs/model_specs.md", ["appraiser", "counselor"]),
    ("CS-MANUAL", "고객 상담 응대 매뉴얼", "상담", "2027-02-01", "cs/cs_manual.md", ["counselor"]),
    ("CS-LOG", "고객 상담 기록 2027-03", "상담", "2027-03-28", "cs/consult_log.md", ["counselor"]),
    ("QA-AUDIT", "2027년 1분기 품질감사 보고서", "감사", "2027-03-31", "audit/qa_audit_2027Q1.md", []),
]


def main() -> None:
    for d in ("listings", "inspections", "recalls", "maintenance", "training", "rules", "specs", "cs", "audit"):
        (RAW / d).mkdir(parents=True, exist_ok=True)
    write_xlsx()
    write_html()
    write_scans()
    write_pptx()
    write_hwpx()
    (RAW / "maintenance" / "service_history.md").write_text(maintenance_md(), encoding="utf-8")
    for rel, text in DOCS_MD.items():
        (RAW / rel).write_text(text, encoding="utf-8")
    manifest = {"documents": [{"doc_id": d, "title": t, "category": c, "date": dt, "path": p, "roles": r}
                              for d, t, c, dt, p, r in MANIFEST],
                "note": "roles 에 없는 역할은 문서를 볼 수 없다. 품질감사(auditor)는 감사 목적으로 전체를 열람한다."}
    (Path(__file__).parent / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("문서", len(MANIFEST), "종 생성 완료")


if __name__ == "__main__":
    main()
