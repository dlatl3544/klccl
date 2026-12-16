# -*- coding: utf-8 -*-
"""
한국어 제네바 시편가 전곡을 KLCCL 책 꼴(A4, 210×297mm)의 PDF 한 권으로 엮는다.

  1면  겉표지          (tools/pdf_covers.py 의 겉표지 꼴)
  2면  공백
  3면  내표지          (같은 꼴)
  4면  CC0 안내
  5면~ 칼빈 서문「독자에게 드리는 글」(content/klccl/genevan-psalter/front/calvin_preface.md,
       쪽수가 홀수면 빈 쪽을 하나 더해 짝수로 맞춘다. 본문의 왼쪽·오른쪽 쪽 배치가 바뀌지 않게)
  다음 일러두기
  다음 차례           (곡명을 누르면 그 곡으로 간다)
  본문 곡마다 한 쪽 또는 펼침 두 쪽 (PSALTER_PLAN의 배치 계획, 두 쪽 곡은 PSALTER_TWO_DIR)
       쪽 번호는 아래 바깥쪽, 장 번호는 위 바깥쪽(왼쪽 쪽=왼쪽, 오른쪽 쪽=오른쪽)
       인쇄 여백(2026-12-09): 모든 요소를 가장자리에서 10mm 이상 안쪽에 두고, 악보 쪽은 제본되는
       안쪽(왼쪽 쪽은 오른쪽, 오른쪽 쪽은 왼쪽)에 5mm를 더 띄운다(안쪽 15mm, 바깥쪽 10mm).
       장 번호 윗끝과 쪽 번호는 가장자리에서 10.5mm보다 가깝게 두지 않는다.
  끝   공백 · 판권 · 공백 · 뒷표지

  python tools/psalter_book.py [출력폴더]   (기본: content/klccl/genevan-psalter/pdf, 도서 「제네바 시편가」)

필요한 것: playwright(chromium), pymupdf, 글꼴 Noto Serif/Sans CJK KR(시스템)
파일 이름 앞머리는 한국 시각 yymmddhhmm_ 이다.
"""
import html
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import os
import pymupdf
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_covers as 표지틀  # 겉표지·내표지·판권·뒷표지 꼴을 그대로 쓴다

뿌리 = Path(__file__).resolve().parent.parent
시편가 = 뿌리 / "content" / "psalter" / "genevan"
# 낱장 악보 PDF는 저장소에 두지 않는다. PC의 G001_20_원고\pdf 를 환경변수 PSALTER_PDF_DIR 로 넘긴다
낱장폴더 = Path(os.environ.get("PSALTER_PDF_DIR", 시편가 / "pdf"))
KST = timezone(timedelta(hours=9))
e = lambda s: html.escape(str(s), quote=True)
W5, H5 = 419.53, 595.28   # 앞뒤 면(표지·차례 등)을 만드는 A5 크기(pt)
W, H = 595.28, 841.89     # 책 크기 A4(pt). 앞뒤 면은 A5로 만들어 A4에 그대로 키워 얹는다
MM = 72 / 25.4
바깥여백, 안쪽여백, 위아래여백 = 10 * MM, 15 * MM, 10 * MM   # 인쇄 여백: 바깥 10mm, 안쪽(제본) 10+5mm
서문파일 = 뿌리 / "content" / "klccl" / "genevan-psalter" / "front" / "calvin_preface.md"

# 표지 자료: pdf_covers.json 과 같은 항목. 바탕색은 시편가 전용 색을 더한다
표지틀.저자색["psalter"] = {"name": "KLCCL 편역 (곡조 제네바 시편가 1539–1562 · 화성 클로드 구디멜 1564)",
                         "bg": "#163a4a", "line": "#557684"}
표시 = "CC0"   # 시편찬송은 'AI 번역판', '신학 감수 전', 'AI 편역'을 쓰지 않고 CC0만 적는다(2026-12-03)
C = {
    "series": "KLCCL 시편찬송",
    "badge": "Genevan Psalter 1562",
    "badge_b": "GENEVAN PSALTER · 1562",
    "title": "제네바 시편가",
    "title_b": ["제네바", "시편가"],
    "sub": ["시편 150편 · 186장"],
    "latin": "Les Pseaumes mis en rime françoise, Genève 1562",
    "author": "KLCCL 편역",
    "author_id": "psalter",
    "translator": "가사 편역 KLCCL",
    "source": "선율은 제네바 시편가(1539–1562), 화성은 클로드 구디멜(Claude Goudimel, 1564). "
              "genevanpsalter.com에 공개된 악보를 옮겼고, 가사는 개역한글판 시편을 곡의 운율에 맞게 편역했습니다.",
    "blurb": "칼빈의 제네바 교회가 1562년에 완성한 제네바 시편가 125곡조에 구디멜의 4성부 화성을 얹고, "
             "개역한글판 시편 150편을 곡의 음절과 숨에 맞게 한국어로 편역해 붙였습니다. "
             "긴 시편은 뜻의 단락에 따라 나누어 모두 186장입니다. 회중이 함께 시편을 노래하도록 만든 악보집입니다.",
}

안내 = """<div class="pg serif" style="padding:0 46px;display:flex;flex-direction:column;justify-content:flex-end;padding-bottom:90px;text-align:center;color:#2b2620">
<div style="font-size:13px;font-weight:700">CC0 1.0</div>
<div style="margin-top:14px;font-size:11px;line-height:1.9;color:#4a4036">이 책의 가사와 편집 악보는 CC0 1.0 퍼블릭 도메인으로 공개합니다.<br>누구나 허락 없이 복제, 배포, 수정, 출판할 수 있습니다.</div></div>"""

일러두기항목 = [
    "선율은 제네바 시편가(1539–1562)의 곡조이고, 화성은 클로드 구디멜이 1564년에 펴낸 4성부 화성입니다. 악보는 genevanpsalter.com에 공개된 악보를 옮겼습니다.",
    "가사는 개역한글판 시편을 곡의 음절 수에 맞게 운율로 편역했습니다. 하나님의 이름 ‘여호와’와 ‘하나님’은 음절에 맞추어 대개 ‘주’로 옮겼고, ‘은총’은 ‘은혜’로 썼습니다.",
    "곡조 한 줄이 끝나는 곳에서 뜻도 한 번 매듭지어지도록 가사를 나누었고, 줄 가운데서 숨 쉬는 자리도 낱말 사이에 오도록 맞추었습니다.",
    "긴 시편은 뜻의 단락에 따라 A, B, C …로 나누었습니다. 그래서 시편 150편이 모두 186장입니다.",
    "제네바 시편가 본래의 모양을 따라 마디줄과 빠르기, 반복 기호를 쓰지 않았습니다. 절은 악보 아래에 차례로 붙어 있으며, 절마다 처음부터 다시 부릅니다.",
    "2026년 12월 판에서는 검수 의견에 따라 뜻이 원문과 달라진 곳, 빠진 절, 오늘날 잘 쓰지 않는 옛말을 고쳤습니다.",
    "인쇄해 펼쳐 볼 때를 생각해, 두 쪽에 걸치는 곡은 언제나 왼쪽 쪽에서 시작해 펼친 두 쪽에 함께 보이도록 놓았습니다. 그래서 그 앞에 빈 쪽이 있는 곳이 있습니다. 4절 이상인 곡은 악보 줄마다 절의 절반 아래에 연한 회색 줄을 그어 부르는 절을 쉽게 찾도록 했습니다.",
    "곡마다 낱장 악보 PDF, 반주용 악보(MusicXML), 개역한글판 시편 본문을 klccl.org 시편찬송 쪽에서 볼 수 있습니다.",
]


def 겉표지() -> str:
    """겉표지(2026-12-03 확정, B안): 쪽빛 바탕·금색 테두리, 제목 '제네바 / 시편가' 두 줄로 크게"""
    bg, fg, sub, lat, acc, lab = '#163a4a', '#f3ead8', '#e2d8c4', '#cfc6b4', '#c9a96a', '#d8c08e'
    band, bsub = '#0e2a36', '#c9bfae'
    return f'''<div class="pg serif" style="background:{bg};display:flex;flex-direction:column">
<div style="flex:1;padding:44px 40px 0;display:flex;flex-direction:column;border:1px solid #c9a96a;margin:14px 14px 0;border-bottom:0">
<div class="sans" style="display:flex;justify-content:space-between;font-size:11px;letter-spacing:.2em;color:{lab}"><span>KLCCL 시편찬송</span><span class="lat" style="letter-spacing:.22em">GENEVAN PSALTER · 1562</span></div>
<div style="flex:1"></div>
<div style="width:56px;height:1px;background:{acc};margin-bottom:22px"></div>
<div style="font-size:86px;font-weight:700;color:{fg};letter-spacing:-.03em;line-height:1.12">제네바<br>시편가</div>
<div style="margin-top:20px;font-size:18px;color:{sub}">시편 150편 · 186장</div>
<div class="lat" style="margin-top:14px;font-style:italic;font-size:14.5px;color:{lat}">Les Pseaumes mis en rime françoise, Genève 1562</div>
<div style="flex:1.3"></div>
<div style="font-size:15px;color:{fg}">KLCCL 편역</div>
<div class="sans" style="margin:6px 0 26px;font-size:11.5px;letter-spacing:.04em;color:{lab}">CC0</div>
</div>
<div style="background:{band};padding:22px 40px 22px;margin:0 14px 14px;border:1px solid #c9a96a;border-top:0">
<div class="sans" style="font-size:11.5px;color:{bsub};letter-spacing:.04em">제네바 곡조 · 구디멜 4성부 화성 · 개역한글판 시편 편역</div>
<div style="height:1px;background:#c9a96a;opacity:.6;margin:14px 0 12px"></div>
<div style="display:flex;justify-content:space-between;align-items:baseline"><span style="font-size:22px;font-weight:700;letter-spacing:.34em;color:#e5cd97">KLCCL</span>
<span class="sans" style="font-size:11px;color:{bsub};letter-spacing:.06em">한국어 기독교 고전 도서관 · klccl.org</span></div></div></div>'''


def 이름(pid: str) -> str:
    n, L = int(pid[:3]), pid[3:].upper()
    return f"시편 {n}편" + (f" {L}" if L else "")


def 곡목록():
    """psalter.json 의 순서대로 곡(장) 목록과 곡조명"""
    ps = json.loads((시편가 / "psalter.json").read_text(encoding="utf-8"))["psalms"]
    목록 = []
    for p in ps:
        if p.get("parts"):
            목록 += [(q["id"], p.get("tune", "")) for q in p["parts"]]
        else:
            목록.append((f'{int(p["n"]):03d}', p.get("tune", "")))
    return 목록


def 차례html(목록, 첫쪽: dict, 줄수: int = 34) -> list:
    """두 단 차례. 쪽마다 줄수×2 곡. 첫쪽: 곡마다 시작 쪽 번호"""
    쪽들, 한쪽 = [], 줄수 * 2
    for k in range(0, len(목록), 한쪽):
        단 = []
        for c in range(2):
            묶음 = 목록[k + c * 줄수: k + (c + 1) * 줄수]
            줄 = "".join(f'<div style="display:flex;justify-content:space-between;line-height:1.62"><span>{e(이름(pid))}</span>'
                        f'<span class="lat" style="color:#6b5f52">{첫쪽[pid]}</span></div>' for pid, t in 묶음)
            단.append(f'<div style="width:46%">{줄}</div>')
        머리 = '<div style="font-size:20px;font-weight:700;text-align:center;margin-bottom:6px">차례</div>' if k == 0 else ""
        쪽들.append(f'<div class="pg serif" style="padding:46px 44px 30px;color:#2b2620;font-size:10.5px">{머리}'
                    f'<div style="border-top:1px solid #a67c3d;margin-bottom:10px"></div>'
                    f'<div style="display:flex;justify-content:space-between">{"".join(단)}</div></div>')
    return 쪽들


def 라벨(pid: str) -> str:
    return f"{int(pid[:3])}{pid[3:].upper()}"


def 배치(목록, 본문첫쪽: int):
    """곡마다 쪽을 배치한다. 두 쪽 곡은 반드시 짝수(왼쪽) 쪽에서 시작한다.
    오른쪽에서 시작하게 되면 그 앞에 빈 쪽을 넣는다.
    돌려주는 값: 쪽 목록 [(pid 또는 None, 원본 PDF 경로, 원본 쪽 번호)], 곡마다 시작 쪽 dict, 넓힌 곡, 빈 쪽 수"""
    계획 = json.loads(Path(os.environ["PSALTER_PLAN"]).read_text()) if os.environ.get("PSALTER_PLAN") else {}
    두쪽폴더 = Path(os.environ.get("PSALTER_TWO_DIR", 낱장폴더))
    쪽, 시작, 넓힘, 빈쪽 = [], {}, [], 0
    for pid, _ in 목록:
        두쪽 = 계획.get(pid, {}).get("pages", 1) == 2
        지금 = 본문첫쪽 + len(쪽)
        if 두쪽 and 지금 % 2 == 1:
            # 두 쪽 곡이 오른쪽에서 시작하게 되면 빈 쪽을 하나 넣는다(앞 곡을 넓히지 않는다, 2026-12-08 결정)
            쪽.append((None, None, 0))
            빈쪽 += 1
        시작[pid] = 본문첫쪽 + len(쪽)
        if 두쪽:
            쪽 += [(pid, 두쪽폴더 / f"ps{pid}.pdf", 0), (pid, 두쪽폴더 / f"ps{pid}.pdf", 1)]
        else:
            쪽.append((pid, 낱장폴더 / f"ps{pid}.pdf", 0))
    return 쪽, 시작, 넓힘, 빈쪽


def 서문html() -> str:
    """calvin_preface.md 를 흐르는 글로 바꾼다.
    '# '는 제목, '> '는 제목 아래 안내, '※ '는 단락 표시, '= '는 맺음(오른쪽 정렬), '[^n]: '은 미주, 나머지는 문단"""
    import re
    제목, 안내줄, 몸, 주 = "", [], [], []
    for 줄 in 서문파일.read_text(encoding="utf-8").split("\n\n"):
        for 한줄 in 줄.strip().split("\n"):
            t = 한줄.strip()
            if not t:
                continue
            글 = re.sub(r"\[\^(\d+)\]", r'<sup>\1</sup>', e(t))
            if t.startswith("# "):
                제목 = e(t[2:])
            elif t.startswith("> "):
                안내줄.append(e(t[2:]))
            elif t.startswith("※ "):
                몸.append(f'<p class="mark">{글[2:]}</p>')
            elif t.startswith("= "):
                몸.append(f'<p class="sign">{글[2:]}</p>')
            elif re.match(r"\[\^\d+\]:", t):
                n, 내용 = re.match(r"\[\^(\d+)\]:\s*(.*)", t).groups()
                주.append(f'<li value="{n}">{e(내용)}</li>')
            else:
                몸.append(f"<p>{글}</p>")
    css = (표지틀.공통css.replace("@page{size:148mm 210mm;margin:0}", "@page{size:148mm 210mm;margin:17mm 15mm 19mm 15mm}")
           + "body{color:#2b2620;font-size:10.2px;line-height:1.78;text-align:justify}"
           "h1{font-size:19px;font-weight:700;text-align:center;margin:6px 0 4px}"
           ".meta{text-align:center;font-size:8.6px;color:#6b5f52;line-height:1.6}"
           ".rule{border-top:1px solid #a67c3d;margin:10px 0 14px}"
           "p{margin:0;text-indent:1em}p+p{margin-top:4px}"
           "p.mark{text-indent:0;text-align:center;font-size:8.8px;color:#6b5f52;margin:10px 0 8px}"
           "p.sign{text-indent:0;text-align:right;margin-top:8px}"
           "sup{font-size:6.5px;line-height:0;color:#8a6d3b}"
           ".notes{margin-top:16px;border-top:1px solid #cdbb98;padding-top:6px;font-size:8.4px;line-height:1.6;color:#4a4036}"
           ".notes ol{margin:0;padding-left:16px}")
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>{css}</style></head><body class="serif">'
            f'<h1>{제목}</h1><div class="meta">{"<br>".join(안내줄)}</div><div class="rule"></div>'
            + "".join(몸) + f'<div class="notes"><ol>{"".join(주)}</ol></div></body></html>')


def 서문pdf(브라우저, 출력: Path) -> int:
    """칼빈 서문을 A5 쪽에 흘려 짠다. 쪽수가 홀수면 빈 쪽을 붙여 짝수로 만든다. 돌려주는 값: 쪽수"""
    h = 출력.with_suffix(".html")
    h.write_text(서문html(), encoding="utf-8")
    p = 브라우저.new_page()
    p.goto(h.as_uri())
    p.wait_for_timeout(400)
    p.pdf(path=str(출력), width="148mm", height="210mm", print_background=True)
    p.close()
    h.unlink()
    d = pymupdf.open(출력)
    if d.page_count % 2:
        d.new_page(width=W5, height=H5)
        d.save(출력.with_name("서문_짝.pdf"))
        출력.with_name("서문_짝.pdf").replace(출력)
    return pymupdf.open(출력).page_count


def html로(브라우저, 쪽들, 출력: Path):
    글 = (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>{표지틀.공통css}</style></head><body>'
          + "".join(쪽들) + "</body></html>")
    h = 출력.with_suffix(".html")
    h.write_text(글, encoding="utf-8")
    p = 브라우저.new_page()
    p.goto(h.as_uri())
    p.wait_for_timeout(400)
    p.pdf(path=str(출력), width="148mm", height="210mm", print_background=True)
    p.close()
    h.unlink()


def main():
    판 = datetime.now(KST).strftime("%y%m%d%H%M")
    출력폴더 = Path(sys.argv[1]) if len(sys.argv) > 1 else 뿌리 / "content" / "klccl" / "genevan-psalter" / "pdf"
    작업 = Path("/tmp/klccl_psalter")
    작업.mkdir(exist_ok=True)
    목록 = 곡목록()
    펴낸날 = datetime.now(KST).strftime("%Y년 %-m월 %-d일")
    일러 = "".join(f'<li style="margin-bottom:7px">{e(x)}</li>' for x in 일러두기항목)
    일러두기 = (f'<div class="pg serif" style="padding:46px 44px;color:#2b2620"><div style="font-size:20px;font-weight:700;text-align:center">일러두기</div>'
               f'<div style="border-top:1px solid #a67c3d;margin:8px 0 14px"></div>'
               f'<ul style="font-size:10.5px;line-height:1.75;padding-left:14px;margin:0">{일러}</ul></div>')
    차례수 = -(-len(목록) // 68)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        서문쪽수 = 서문pdf(b, 작업 / "서문.pdf")
        일러쪽 = 5 + 서문쪽수          # 일러두기 쪽(1부터 센 번호)
        본문첫쪽 = 일러쪽 + 1 + 차례수
        본문쪽, 시작, 넓힘, 빈쪽 = 배치(목록, 본문첫쪽)
        print('서문', 서문쪽수, '쪽 · 넓힌 곡', 넓힘, '빈 쪽', 빈쪽)
        html로(b, [겉표지(), '<div class="pg"></div>', 표지틀.내표지(C).replace("AI 번역판 · 신학 감수 전", 표시), 안내], 작업 / "앞1.pdf")
        html로(b, [일러두기] + 차례html(목록, 시작), 작업 / "앞2.pdf")
        html로(b, ['<div class="pg"></div>', 표지틀.판권(C, 펴낸날).replace("AI 번역판 · 신학 감수 전", 표시), '<div class="pg"></div>',
                   표지틀.뒷표지(C).replace("AI 번역판 · 신학 감수 전", 표시).replace("번역문 CC0 1.0 · 누구나 조건 없이 쓸 수 있습니다", "가사·악보 CC0 1.0 · 누구나 조건 없이 쓸 수 있습니다")], 작업 / "뒤.pdf")
        b.close()

    책 = pymupdf.open()
    def 키워넣기(경로):
        원 = pymupdf.open(경로)
        for i in range(원.page_count):
            새 = 책.new_page(width=W, height=H)
            새.show_pdf_page(새.rect, 원, i)

    키워넣기(작업 / "앞1.pdf")
    키워넣기(작업 / "서문.pdf")
    키워넣기(작업 / "앞2.pdf")
    assert 책.page_count == 본문첫쪽 - 1, 책.page_count
    # 악보의 실제 잉크 범위(186곡 실측, 2026-12-09): 가로 12.7–196.8mm, 세로 13.5–277.3mm.
    # 크기는 그대로(모든 곡 같은 크기) 두고 가로로만 옮겨, 안쪽 15mm·바깥쪽 10mm 안에 들게 한다.
    잉크x0, 잉크x1 = 12.7 * MM, 196.8 * MM
    갈색 = (0.42, 0.37, 0.32)
    for i, (pid, 경로, 원쪽) in enumerate(본문쪽):
        쪽번호 = 본문첫쪽 + i
        pg = 책.new_page(width=W, height=H)
        if pid is None:
            continue   # 빈 쪽: 번호도 넣지 않는다
        원 = pymupdf.open(경로)
        if 원쪽 == 0:
            # 악보 오른쪽 위의 장 번호를 지우고, 책에서는 바깥쪽 위에 크게 다시 넣는다
            a = 원[0]
            for b in a.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    for sp in l["spans"]:
                        if sp["text"].strip() == 라벨(pid) and sp["bbox"][1] < a.rect.height * 0.12 and sp["bbox"][0] > a.rect.width * 0.6:
                            a.add_redact_annot(pymupdf.Rect(sp["bbox"]))
            a.apply_redactions(images=0)
        왼쪽 = 쪽번호 % 2 == 0   # 짝수 쪽 = 왼쪽 쪽
        안쪽왼 = 바깥여백 if 왼쪽 else 안쪽여백          # 왼쪽 가장자리 여백
        안쪽오 = 안쪽여백 if 왼쪽 else 바깥여백          # 오른쪽 가장자리 여백
        # 남는 폭을 양쪽 여백 비율이 아니라 가운데에 고르게 나눠 옮긴다
        dx = 안쪽왼 + ((W - 안쪽왼 - 안쪽오) - (잉크x1 - 잉크x0)) / 2 - 잉크x0
        assert 잉크x0 + dx >= 안쪽왼 - 0.01 and 잉크x1 + dx <= W - 안쪽오 + 0.01, (pid, dx)
        pg.show_pdf_page(pymupdf.Rect(dx, 0, W + dx, H), 원, 원쪽)
        # 위 바깥쪽: 장 번호(크게)
        글 = 라벨(pid)
        w = pymupdf.get_text_length(글, "tibo", 28)
        pg.insert_text((바깥여백 + 2 * MM if 왼쪽 else W - 바깥여백 - 2 * MM - w, 52), 글, fontname="tibo", fontsize=28, color=(0.16, 0.14, 0.12))
        # 아래 바깥쪽: 쪽 번호
        n = str(쪽번호)
        w = pymupdf.get_text_length(n, "tiro", 11)
        pg.insert_text((바깥여백 + 2 * MM if 왼쪽 else W - 바깥여백 - 2 * MM - w, H - 11 * MM), n, fontname="tiro", fontsize=11, color=갈색)
    키워넣기(작업 / "뒤.pdf")

    # 차례 쪽 곡명에 링크
    for t in range(차례수):
        pg = 책[일러쪽 + t]
        for i, (pid, _) in enumerate(목록[t * 68:(t + 1) * 68]):
            k = t * 68 + i
            for r in pg.search_for(이름(pid)):
                # "시편 1편"이 "시편 1편 A" 안에서도 찾히므로, 같은 줄 끝 쪽 번호와 짝지어 한 곳만 건다
                줄 = pymupdf.Rect(r.x0, r.y0, r.x0 + 0.46 * (W5 - 88) * W / W5, r.y1)
                if str(시작[pid]) in pg.get_textbox(줄) and pg.get_textbox(pymupdf.Rect(r.x1, r.y0, r.x1 + 9 * W / W5, r.y1)).strip() in ("", str(시작[pid])):
                    pg.insert_link({"kind": pymupdf.LINK_GOTO, "page": 시작[pid] - 1, "from": 줄})
                    break
    책.set_toc([[1, "표지", 1], [1, "칼빈 서문: 독자에게 드리는 글", 5], [1, "일러두기", 일러쪽], [1, "차례", 일러쪽 + 1]]
               + [[1, 이름(pid), 시작[pid]] for pid, _ in 목록]
               + [[1, "판권", 책.page_count - 2]])
    책.set_metadata({"title": "제네바 시편가", "author": "KLCCL", "subject": "시편 150편 · 186장"})
    출력폴더.mkdir(parents=True, exist_ok=True)
    파일 = 출력폴더 / f"{판}_제네바시편가_전곡.pdf"
    책.save(파일, garbage=4, deflate=True)
    print(파일, 책.page_count, "쪽")


if __name__ == "__main__":
    main()
