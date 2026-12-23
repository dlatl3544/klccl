# -*- coding: utf-8 -*-
"""
도서 탭 카드용 표지 그림(content/<저자>/<저작>/cover/shelf.jpg, 가로 360px)을 만든다.

- 카드는 책 하나에 한 장이다. 한 저작이 여러 권(상·하 포함)이면 한 장으로 묶고,
  같은 저자의 "청교도 역사 1·2·3"처럼 권마다 따로 된 저작들도 한 장으로 묶는다(묶음 규칙은 build.py 의 책묶음).
- 그림은 PDF 겉표지와 같은 함수(pdf_covers.겉표지)로 그리되, 권 번호와 권별 부제를 빼고
  "전 n권" 같은 묶음 표시만 넣는다. 한 권짜리 책은 PDF 겉표지와 같다.
- 연구서(저자 klccl)는 권마다 카드를 두므로 이 도구가 다루지 않는다.

  python3 tools/shelf_covers.py          # 모든 묶음
"""
import io
import json
import re
import sys
from pathlib import Path

뿌리 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(뿌리 / "tools"))
import pdf_covers as pc  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

sys.path.insert(0, str(뿌리))


def 범위(값들: list) -> str:
    """서로 다른 표시들을 "CO 33–35", "1947–1951년"처럼 하나로 줄인다. 못 줄이면 첫 값"""
    값들 = [x for x in 값들 if x]
    if not 값들:
        return ""
    if len(set(값들)) == 1:
        return 값들[0]
    # "CR 61 · CO 33" 꼴은 CO 숫자만 범위로
    co = [re.search(r"CO (\d+)", x) for x in 값들]
    if all(co):
        n = sorted({int(m.group(1)) for m in co})
        return f"CO {n[0]}–{n[-1]}" if len(n) > 1 else f"CO {n[0]}"
    wa = [re.search(r"WA (\d+)", x) for x in 값들]
    if all(wa):
        n = sorted({int(m.group(1)) for m in wa})
        return f"WA {n[0]}–{n[-1]}"
    m = [re.fullmatch(r"(\D*?)(\d+)(.*)", x) for x in 값들]
    if all(m) and len({(y.group(1), y.group(3)) for y in m}) == 1:
        n = sorted(int(y.group(2)) for y in m)
        return f"{m[0].group(1)}{n[0]}–{n[-1]}{m[0].group(3)}"
    return 값들[0]


def 끝번호뗌(t: str) -> str:
    """제목 끝의 권 번호("1", "제1권", "1권")를 뗀다"""
    return re.sub(r"\s*(?:제\s?)?\d{1,2}\s?권?$", "", t).strip()


def 묶음표지(항목들: list, 권수: int, 책수: int) -> dict:
    """묶음의 첫 권 표지 설정을 바탕으로 권 표시를 뺀 표지 설정을 만든다"""
    c = dict(항목들[0])
    c["vol"] = None
    c["part"] = None
    여러 = 권수 > 1 or 책수 > 1
    if 여러:
        c["_무권"] = True   # 묶음 표지에는 "제n권" 줄을 넣지 않는다
        # 권마다 제목 끝 숫자가 다를 때만 그 숫자가 권 번호다(칼빈의 논고 4처럼 모두 같으면 제목의 일부)
        끝 = {re.search(r"(\d{1,2})\s?권?$", x["title"]).group(1) if re.search(r"(\d{1,2})\s?권?$", x["title"]) else "" for x in 항목들}
        if len(끝) > 1:
            c["title"] = 끝번호뗌(c["title"])
            c["title_b"] = [끝번호뗌(x) for x in c["title_b"]]
        c["title_b"] = [x for x in (re.sub(r"\s*제\s?\d+\s?권$", "", y).strip() for y in c["title_b"]) if x]
        c["series"] = re.sub(r"\s+\d+$", "", c["series"]) if len({x["series"] for x in 항목들}) > 1 else c["series"]
        c["badge_b"] = 범위([x.get("badge_b", "") for x in 항목들])
        라 = {x.get("latin", "") for x in 항목들}
        if len(라) > 1:
            # " · "로 나뉜 조각 가운데 모든 권에 같은 조각만 남기고, 끝의 "vol. n"을 뗀다
            조각 = [x.split(" · ") for x in 라]
            공통 = [s for s in 조각[0] if all(s in y for y in 조각)]
            c["latin"] = re.sub(r",?\s*(?:vol\.|Pars)\s*\S+$", "", " · ".join(공통) or c["latin"]).strip()
        if 권수 > 1:
            c["sub"] = [f"전 {권수}권" + (f" · {책수}책" if 책수 != 권수 else "")]
        else:
            c["sub"] = [f"상·하 {책수}책" if 책수 == 2 else f"상·중·하 {책수}책"]
    return c


def 그리기(c: dict, 출력: Path, 브라우저):
    """겉표지 한 쪽을 그림으로 찍어 가로 360px JPG로 저장한다"""
    원래 = pc.권번호
    if c.get("_무권"):
        pc.권번호 = lambda _c: ""
    글 = (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>{pc.공통css}</style></head>'
          f'<body>{pc.겉표지(c)}</body></html>')
    pc.권번호 = 원래
    h = 출력.with_suffix(".html")
    h.write_text(글, encoding="utf-8")
    p = 브라우저.new_page(viewport={"width": 560, "height": 794}, device_scale_factor=1.3)
    p.goto(h.as_uri())
    p.wait_for_timeout(250)
    png = p.locator(".pg").first.screenshot()
    p.close()
    h.unlink()
    그림 = Image.open(io.BytesIO(png)).convert("RGB")
    높이 = round(그림.height * 360 / 그림.width)
    그림.resize((360, 높이), Image.LANCZOS).save(출력, "JPEG", quality=84)


def main():
    import build  # 묶음 규칙을 사이트와 똑같이 쓰려고 build.py 를 불러온다
    묶음들 = build.책묶음()
    with sync_playwright() as pw:
        브라우저 = pw.chromium.launch()
        for 묶음 in 묶음들:
            if 묶음["연구서"]:
                continue
            항목들 = []
            for w in 묶음["works"]:
                d = f"content/{w['author']}/{w['id']}/"
                항목들 += [x for x in pc.자료 if x["pdf"].startswith(d)]
            if not 항목들:
                continue
            c = 묶음표지(항목들, 묶음["권수"], 묶음["책수"])
            # 『기독교 강요』는 판이 다른 두 저작이라 "1권·2권" 대신 판을 적는다
            판 = {"co01-institutio": "1536년판과 1539–1554년판", "co02-institutio": "1559년판"}.get(묶음["works"][0]["id"])
            if 판:
                c["title_b"] = ["칼빈의", "기독교 강요"]
                c["sub"] = [f"{판} · 상·중·하 3책"]
            첫 = 묶음["works"][0]
            출력 = 뿌리 / "content" / 첫["author"] / 첫["id"] / "cover" / "shelf.jpg"
            출력.parent.mkdir(parents=True, exist_ok=True)
            그리기(c, 출력, 브라우저)
            print(출력.relative_to(뿌리), "·", " / ".join(c["title_b"]), "·", c["sub"])
        브라우저.close()


if __name__ == "__main__":
    main()
