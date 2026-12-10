"""문서 파서 6종 → 공통 Element 스키마. (Day024 공통 Element, Day025 HWPX, Day026 XLSX·PPTX·HTML, Day027 스캔 OCR)

어떤 형식이든 파서는 같은 모양의 Element 목록을 돌려준다. 그래서 뒤 단계(마스킹·청킹·색인)는
파일 형식을 몰라도 된다. 실무에서 Unstructured·LlamaParse·Upstage 같은 도구를 바꿔 끼울 때도
이 스키마로 맞춰 주는 어댑터만 바꾸면 된다.

  Element.kind : section(본문 구역) · table_row(표의 한 행) · slide(슬라이드) · ocr_page(스캔 페이지)
  Element.roles: 문단 단위 권한. None 이면 문서 권한을 따른다 (Day034)
  Element.meta : 원본 위치(시트·행, 슬라이드 번호, OCR 방법·신뢰도) — 인용 카드에 그대로 보여 준다
"""
from __future__ import annotations

import base64
import json
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

from openpyxl import load_workbook

from .ocr import Page, normalize_old_text, process_page


@dataclass
class Element:
    kind: str
    heading: str
    text: str
    roles: list[str] | None = None
    meta: dict = field(default_factory=dict)
    indexable: bool = True  # False 면 색인하지 않는다(OCR 사람 검토 대기 페이지)


ACL_RE = re.compile(r"<!--\s*acl:\s*([\w,\s]+?)\s*-->")


# ---------------------------------------------------------------- Markdown
def parse_markdown(path: Path) -> list[Element]:
    """'## 제목' 단위 구역. `<!-- acl: appraiser -->` 주석은 바로 다음 구역 하나에만 붙는 문단 권한이다."""
    out: list[Element] = []
    heading, buf, pending, cur_acl = "개요", [], None, None

    def flush():
        body = "\n".join(l for l in buf if l.strip()).strip()
        if body:
            out.append(Element("section", heading, body, cur_acl))

    for line in path.read_text(encoding="utf-8").splitlines():
        if m := ACL_RE.search(line):
            pending = [r.strip() for r in m.group(1).split(",") if r.strip()]
            continue
        if line.startswith("#"):
            flush()
            heading, buf, cur_acl, pending = line.lstrip("#").strip(), [], pending, None
            continue
        buf.append(line)
    flush()
    return out


# ---------------------------------------------------------------- HTML 게시판
class _Board(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out: list[Element] = []
        self.tag, self.heading, self.buf = None, "개요", []

    def handle_starttag(self, tag, attrs):
        self.tag = tag

    def handle_endtag(self, tag):
        self.tag = None

    def handle_data(self, data):
        data = data.strip()
        if not data or self.tag in (None, "title", "style", "script", "h1"):
            return
        if self.tag in ("h2", "h3"):
            self.flush()
            self.heading = data
        elif self.tag in ("p", "li", "td"):
            self.buf.append(data)

    def flush(self):
        if self.buf:
            self.out.append(Element("section", self.heading, "\n".join(self.buf)))
            self.buf = []


def parse_html(path: Path) -> list[Element]:
    p = _Board()
    p.feed(path.read_text(encoding="utf-8"))
    p.flush()
    return p.out


# ---------------------------------------------------------------- XLSX
def parse_xlsx(path: Path) -> list[Element]:
    """표의 한 행 → '열이름: 값' 문장 하나. 셀 위치(시트·행)를 메타데이터로 남겨 원본을 바로 찾게 한다."""
    wb = load_workbook(path, read_only=True)
    out = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header = [str(h) for h in rows[0]]
        for r_i, row in enumerate(rows[1:], start=2):
            cells = dict(zip(header, ["" if v is None else str(v) for v in row]))
            key = " ".join(cells.get(h, "") for h in header[:2])
            text = " / ".join(f"{k}: {v}" for k, v in cells.items())
            out.append(Element("table_row", f"{ws.title} {key}", text, meta={"sheet": ws.title, "row": r_i}))
    return out


# ---------------------------------------------------------------- PPTX (ZIP + DrawingML)
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def parse_pptx(path: Path) -> list[Element]:
    """python-pptx 없이 ppt/slides/slideN.xml 의 a:t 를 읽는다. 첫 줄이 제목, 나머지가 본문이다.

    이미지는 글자를 읽을 수 없으므로 '[이미지 n개: 설명 필요]' 표시를 남겨 사람이 보완하게 한다.
    """
    out = []
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                       key=lambda n: int(re.findall(r"\d+", n)[0]))
        for n in names:
            num = int(re.findall(r"\d+", n)[0])
            root = ET.fromstring(z.read(n))
            lines = [t for p in root.iter(f"{A_NS}p") if (t := "".join(x.text or "" for x in p.iter(f"{A_NS}t")).strip())]
            rels = f"ppt/slides/_rels/slide{num}.xml.rels"
            images = z.read(rels).decode().count("/image") if rels in z.namelist() else 0
            body = ". ".join(lines[1:]) + ("." if lines[1:] else "")
            if images:
                body += f" [이미지 {images}개: 설명 필요]"
            out.append(Element("slide", f"슬라이드 {num} {lines[0] if lines else ''}".strip(), body.strip(),
                               meta={"slide": num, "images": images}))
    return out


# ---------------------------------------------------------------- HWPX (ZIP + OWPML)
HP_NS = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
ARTICLE_RE = re.compile(r"^(제\s*\d+\s*조(?:의\s*\d+)?)\s*(\(.*?\))?")


def _hp_text(p: ET.Element) -> str:
    return "".join(t.text or "" for run in p.findall(f"{HP_NS}run") for t in run.findall(f"{HP_NS}t")).strip()


def parse_hwpx(path: Path) -> list[Element]:
    """본문은 '제n조' 단위로, 표는 행마다 '열이름: 값' 문장으로 바꾼다."""
    paragraphs, tables = [], []
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n))
        for name in names:
            root = ET.fromstring(z.read(name))
            in_table = {id(pp) for tbl in root.iter(f"{HP_NS}tbl") for pp in tbl.iter(f"{HP_NS}p")}
            for tbl in root.iter(f"{HP_NS}tbl"):
                tables.append([[" ".join(filter(None, (_hp_text(p) for p in tc.iter(f"{HP_NS}p"))))
                                for tc in tr.iter(f"{HP_NS}tc")] for tr in tbl.iter(f"{HP_NS}tr")])
            paragraphs += [t for pp in root.iter(f"{HP_NS}p") if id(pp) not in in_table and (t := _hp_text(pp))]

    out: list[Element] = []
    heading, buf = "전문", []

    def flush():
        if body := "\n".join(buf).strip():
            out.append(Element("section", heading, body))

    for para in paragraphs:
        if m := ARTICLE_RE.match(para):
            flush()
            heading, buf = re.sub(r"\s+", "", m.group(1)) + (m.group(2) or ""), []
        buf.append(para)
    flush()
    for rows in tables:
        header, *body = rows
        title = "잔존율 표" if "잔존율" in header else f"{header[0]} 표"
        for row in body:
            text = f"{title}: " + " / ".join(f"{k}: {v}" for k, v in zip(header, row) if v)
            out.append(Element("table_row", f"{title} — {row[0]}", text))
    return out


# ---------------------------------------------------------------- 스캔 (OCR 신뢰도 폴백)
def parse_scan(path: Path) -> list[Element]:
    """페이지마다 OCR 폴백 체인을 돌린다. 사람 검토가 필요한 페이지는 indexable=False 로 표시해 색인에서 뺀다."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for pg in payload["pages"]:
        r = process_page(Page(pg["number"], image=base64.b64decode(pg["image_b64"])))
        text, notes = normalize_old_text(r.text)
        meta = {"page": r.number, "ocr": r.method, "confidence": r.confidence, "cost": r.cost, "notes": notes + r.notes}
        out.append(Element("ocr_page", f"{pg['heading']} (p{r.number}·{r.method}·신뢰도 {r.confidence})", text,
                           meta=meta, indexable=r.method != "needs_review"))
    return out


PARSERS = {".md": parse_markdown, ".html": parse_html, ".xlsx": parse_xlsx, ".pptx": parse_pptx,
           ".hwpx": parse_hwpx, ".scan": parse_scan}


def parse_file(path: Path) -> list[Element]:
    try:
        parser = PARSERS[path.suffix.lower()]
    except KeyError:
        raise ValueError(f"지원하지 않는 형식: {path.suffix}") from None
    return parser(path)
