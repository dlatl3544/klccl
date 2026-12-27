# -*- coding: utf-8 -*-
"""
KLCCL 정적 사이트 생성 스크립트

  python build.py            # docs/ 폴더에 사이트 전체를 만든다(GitHub Pages가 이 폴더를 게시)
  python build.py --one      # 미리보기용: 모든 쪽을 하나로 합친 docs_preview.html 도 만든다

새 번역을 올리는 법
  1. content/<저자>/<저작>/ko/NNN.txt 에 한국어 원고를 둔다(머리 #번호/#제목/#구절/#CO/#본문, --- , 본문 {CO n})
  2. 원문이 있으면 content/<저자>/<저작>/orig/NNN.txt 에 둔다(⟦n⟧ 쪽 표시)
  3. python build.py 를 실행하고, 바뀐 docs/ 를 GitHub에 올린다
  칼럼(게시판) 글은 content/columns/NNN.md 에 둔다(머리 #번호/#제목/#분류/#날짜/#글쓴이/#요약, --- , 본문).
  서가, 저자, 총서, 성경, 원전 지도, 진행 현황, 찾기 색인, 홈 숫자는 파일을 보고 자동으로 다시 계산된다.

새 저작을 더하는 법
  content/<저자>/<저작>/work.json 을 만든다(content/calvin/job-sermons/work.json 참고).
"""
import html
import json
import re
import hashlib
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

뿌리 = Path(__file__).resolve().parent
출력 = 뿌리 / "docs"
KST = timezone(timedelta(hours=9))
기준일 = datetime.now(KST).strftime("%Y-%m-%d")

SITE = json.loads((뿌리 / "site.json").read_text(encoding="utf-8"))
LIB = json.loads((뿌리 / "catalog" / "library.json").read_text(encoding="utf-8"))
# 저자 쪽의 자세한 소개·생애 연표·생몰년(한국어판에서 쓴다)
저자자세 = json.loads((뿌리 / "catalog" / "authors_detail.json").read_text(encoding="utf-8"))
CO = json.loads((뿌리 / "catalog" / "co.json").read_text(encoding="utf-8"))
BIBLE = json.loads((뿌리 / "catalog" / "bible.json").read_text(encoding="utf-8"))
# 개역한글판 본문: catalog/krv/<약칭>.json (구절 "장:절" -> 본문)
KRV = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in (뿌리 / "catalog" / "krv").glob("*.json")}
# 다른 번역본 목록 (catalog/versions.json). VPL 파일은 책 순서가 66권 차례와 같으므로 순서로 맞춘다
VERSIONS = json.loads((뿌리 / "catalog" / "versions.json").read_text(encoding="utf-8"))["versions"]
# 영문판(/en/) 화면용 영어 자료. 한국어 자료에 덧씌우고, 없는 값은 한국어 그대로 둔다
EN = json.loads((뿌리 / "catalog" / "en.json").read_text(encoding="utf-8"))
LANG = "ko"   # 지금 만드는 쪽의 화면 언어: "ko"(사이트 뿌리) 또는 "en"(docs/en/)


def T(ko: str, en: str) -> str:
    """화면 글: 한국어판이면 앞의 것, 영문판이면 뒤의 것"""
    return en if LANG == "en" else ko


def 영(s):
    """자료 값(언어 이름, 성경 갈래, CO 권 제목 등)을 영문판에서 영어로. 대조표에 없으면 그대로"""
    return EN["terms"].get(s, s) if LANG == "en" and isinstance(s, str) else s


def VPL읽기(경로: Path) -> dict:
    """'GEN 1:1 본문' 형식을 {책코드: {장: [[절, 본문], …]}} 로. ¶ 표시는 지운다"""
    순서, 책들 = [], {}
    for 줄 in 경로.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\S+) (\d+):(\d+) ?(.*)$", 줄)
        if not m:
            continue
        b, c, v, t = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4).replace("¶", "").strip()
        if b not in 책들:
            순서.append(b)
            책들[b] = {}
        책들[b].setdefault(c, []).append([v, t])
    코드들 = [x["code"] for x in BIBLE["books"]]
    return {코드들[i]: 책들[b] for i, b in enumerate(순서[:66])}


def 구절목록(ref: str, 책: dict) -> list:
    """'15:35; 16:1–9' 또는 '16:22–17:5' 같은 표기를 ['15:35', '16:1', …] 로 푼다. 자료에 없는 절이 있으면 None"""
    결과 = []
    for 조각 in [x.strip() for x in ref.replace("—", "–").replace("-", "–").split(";") if x.strip()]:
        m = re.match(r"^(\d+):(\d+)(?:–(?:(\d+):)?(\d+))?$", 조각)
        if not m:
            return None
        c1, v1 = int(m.group(1)), int(m.group(2))
        c2 = int(m.group(3)) if m.group(3) else c1
        v2 = int(m.group(4)) if m.group(4) else v1
        for c in range(c1, c2 + 1):
            시작 = v1 if c == c1 else 1
            if c == c2:
                끝 = v2
            else:   # 장 끝까지: 자료에 있는 마지막 절
                끝 = max(int(k.split(":")[1]) for k in 책 if int(k.split(":")[0]) == c)
            for v in range(시작, 끝 + 1):
                결과.append(f"{c}:{v}")
    return 결과 if all(k in 책 for k in 결과) else None

상태이름 = {3: "원문 대역 연결", 2: "웹 게시(한국어)", 1: "번역 원고 완료", "0x": "원고 확보 필요", 0: "예정"}


def e(s) -> str:
    """HTML 이스케이프"""
    return html.escape(str(s), quote=True)


def 둥근따옴표(s: str) -> str:
    # 여는 따옴표: 글 첫머리나 빈칸·여는 괄호 뒤에 오고 바로 글자가 붙는 것, 또는 말줄임(…) 앞.
    # 나머지는 닫는 따옴표로 본다("아멘"이라는, "…하였다"(창 1:1) 처럼 뒤에 글자가 붙어도 닫는 따옴표).
    s = re.sub(r'(?:(?<=^)|(?<=[\s(\[{}“‘—·]))"(?=\S)|"(?=…)', "“", s, flags=re.M)
    return s.replace('"', "”")


def 범위풀기(글: str) -> set:
    """'1-61,72-118' 같은 표기를 번호 집합으로"""
    결과 = set()
    for 조각 in filter(None, [x.strip() for x in (글 or "").split(",")]):
        if "-" in 조각:
            a, b = 조각.split("-")
            결과 |= set(range(int(a), int(b) + 1))
        else:
            결과.add(int(조각))
    return 결과


# ------------------------------------------------------------------
# 1. 원고 읽기
# ------------------------------------------------------------------
로마 = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def 쪽값(s: str) -> int:
    """쪽 표시를 정렬용 정수로. 로마 숫자 쪽(머리말 V, VI 등)은 본문 쪽보다 앞에 오도록 -1000+값"""
    if s.isdigit():
        return int(s)
    if s[:1] == "R" and s[1:].isdigit():
        return 100000 + int(s[1:])
    n = 0
    for i, c in enumerate(s):
        v = 로마[c]
        n += -v if i + 1 < len(s) and 로마[s[i + 1]] > v else v
    return -1000 + n


def 쪽글(p: int) -> str:
    """정렬용 정수를 다시 쪽 표시 글로(로마 숫자 쪽 복원)"""
    if p >= 100000:
        return "R" + str(p - 100000)
    if p >= 0:
        return str(p)
    n, 글 = p + 1000, ""
    for v, c in ((100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            글, n = 글 + c, n - v
    return 글


def 원고읽기(경로: Path) -> dict:
    글 = 경로.read_text(encoding="utf-8")
    머리, 몸 = 글.split("\n---\n", 1)
    정보 = {}
    for 줄 in 머리.splitlines():
        if 줄.startswith("#") and ":" in 줄:
            k, v = 줄[1:].split(":", 1)
            정보[k.strip()] = v.strip()
    각주 = []

    def 각주바꿈(m):
        각주.append(m.group(1))
        return f"⁣FN{len(각주)}⁣"

    # 역자 주([^역자 주: …])는 조판한 PDF에만 싣고 웹에는 싣지 않는다(사용자 결정 2026-12-23)
    몸 = re.sub(r"\[\^역자 주:(?:[^\[\]]|\[[^\]]*\])*\]", "", 몸)
    몸 = re.sub(r"\[\^((?:[^\[\]]|\[[^\]]*\])*)\]", 각주바꿈, 몸)
    쪽별, 현재 = {}, None
    for 문단 in [p.strip() for p in re.split(r"\n\s*\n", 몸) if p.strip()]:
        안내 = 문단.startswith("!")
        상자 = 문단.startswith(">")
        문단 = 문단.lstrip("!>").strip()
        부분 = re.split(r"\{CO (\d+|[IVXLC]+|R\d+)\}", 문단)
        if 부분[0].strip():
            쪽별.setdefault(현재 or "intro", []).append({"t": 부분[0].strip(), "note": 안내, "box": 상자, "cont": True})
        for i in range(1, len(부분), 2):
            현재 = 쪽값(부분[i])
            if 부분[i + 1].strip():
                쪽별.setdefault(현재, []).append({"t": 부분[i + 1].strip(), "note": False, "box": False, "cont": False})
    if "intro" in 쪽별:
        첫 = min(k for k in 쪽별 if k != "intro")
        쪽별[첫] = 쪽별.pop("intro") + 쪽별[첫]
    _c = 정보.get("CO", "0:0")
    vol = int(_c.split(":")[0]) if ":" in _c else 0
    return {"no": int(정보["번호"]), "title": 정보.get("제목", ""), "ref": 정보.get("구절", ""),
            "co": 정보.get("CO", ""), "vol": vol, "box": 정보.get("본문", ""), "pages": 쪽별, "notes": 각주}


def 원문읽기(경로: Path) -> dict:
    if not 경로.exists():
        return {}
    글 = 경로.read_text(encoding="utf-8")
    # 쪽 표시 ⟦n⟧ 뒤에 줄바꿈 없이 본문이 바로 붙거나, 문장 중간에 쪽이 바뀌는 원문도 있다.
    # 표시가 어디에 있든 그 자리에서 쪽을 나눈다.
    return {쪽값(m.group(1)): [p.strip() for p in m.group(2).strip().split("\n") if p.strip()]
            for m in re.finditer(r"⟦(\d+|[IVXLC]+|R\d+)⟧[ \t]*\n?(.*?)(?=⟦(?:\d+|[IVXLC]+|R\d+)⟧|\Z)", 글, re.S)}


def 저작읽기() -> list:
    저작들 = []
    for wj in sorted((뿌리 / "content").glob("*/*/work.json")):
        w = json.loads(wj.read_text(encoding="utf-8"))
        폴더 = wj.parent
        w["units"] = {}
        for 파일 in sorted((폴더 / "ko").glob("*.txt")) if (폴더 / "ko").exists() else []:
            u = 원고읽기(파일)
            u["orig"] = 원문읽기(폴더 / "orig" / 파일.name)
            # 원문 첫 쪽 첫 문단이 성경 본문(절 번호로 시작)이면 본문 상자로 옮긴다
            u["origbox"] = ""
            if u["orig"]:
                첫 = min(u["orig"])
                if u["orig"][첫] and re.match(r"^\d+\.\s", u["orig"][첫][0]):
                    u["origbox"] = u["orig"][첫].pop(0)
            w["units"][u["no"]] = u
        오프 = 범위풀기(w.get("translated_offline", ""))
        빠짐 = 범위풀기(w.get("missing", ""))
        for v in w["volumes"]:
            라벨 = v.get("labels")
            v["items"] = []
            for i, n in enumerate(range(v["from"], v["to"] + 1)):
                if n in w["units"]:
                    s = 3 if w["units"][n]["orig"] else 2
                elif n in 빠짐:
                    s = "0x"
                elif n in 오프:
                    s = 1
                else:
                    s = 0
                v["items"].append({"no": n, "s": s, "short": 라벨[i] if 라벨 else str(n),
                                   "title": w["units"][n]["title"] if n in w["units"] else ""})
                if w.get("pdf_only"):   # 웹 본문 없이 PDF로만 공개하는 집필서(시리즈 총서 등)
                    v["items"][-1]["pdf"] = True
                    v["items"][-1]["unit"] = w.get("unit", "장")   # 요약에 쓸 단위(장, 권 등)
        w["author_dir"] = 폴더.parent.name
        저작들.append(w)
    return 저작들


WORKS = sorted(저작읽기(), key=lambda w: (w["series"], w["branch"], min(v["no"] for v in w["volumes"])))


def 집계(items) -> dict:
    c = {3: 0, 2: 0, 1: 0, "0x": 0, 0: 0}
    for x in items:
        c[x["s"]] += 1
    return c


def 모든항목():
    return [x for w in WORKS for v in w["volumes"] for x in v["items"]]




# ------------------------------------------------------------------
# 2. 공통 틀
#    위쪽 탭은 저자나 원전 하나에 묶이지 않게 도서관 전체 기준으로 나눈다.
#    홈 · 성경 · 신조 · 도서(전체 도서, 주석·설교, 총서) · 시편찬송 · 저자 · 칼럼 · 찾기 · 소개
# ------------------------------------------------------------------
메뉴 = [("", "홈", "home"), ("bible/", "성경", "bible"), ("creeds/", "신조", "creeds"), ("books/", "도서", "books"),
       ("psalter/", "시편찬송", "psalter"), ("authors/", "저자", "authors"), ("columns/", "칼럼", "columns"),
       ("search/", "찾기", "search"), ("about/", "소개", "about")]
도서하위 = [("books/", "전체 도서", "books"), ("expositions/", "주석·설교", "expositions"), ("series/", "총서", "series")]
소개하위 = [("about/", "도서관 소개", "about"), ("about/principles/", "원칙", "principles"), ("about/progress/", "진행 현황", "progress"),
        ("about/news/", "소식", "news"), ("about/contribute/", "참여·제보·번역 신청", "contribute"),
        ("about/accessibility/", "접근성", "accessibility")]
저자이름 = {a["id"]: a for a in LIB["authors"]}
갈래이름 = {g["id"]: g["name"] for g in LIB["genres"]}
시대이름 = {x["id"]: x for x in LIB["eras"]}
책코드 = {b["abbr"]: b for b in BIBLE["books"]}
원자료 = {"SITE": SITE, "LIB": LIB, "CO": CO, "BIBLE": BIBLE, "WORKS": WORKS, "VERSIONS": VERSIONS}


def 저작영(w) -> dict:
    """저작 하나를 영문판 화면용으로 복사한다. 편 원고(제목, 본문)는 한국어 그대로 둔다"""
    x = EN["works"].get(f'{w["author_dir"]}/{w["id"]}', {})
    w2 = dict(w)
    for k in ("title", "cite_title", "summary", "orig_label", "unit", "source_short", "page_prefix"):
        if k in x:
            w2[k] = x[k]
    w2["units_word"] = x.get("units", "parts")
    w2["lang"] = 영(w.get("lang", ""))
    w2["volumes"] = [dict(v, title=x.get("volumes", {}).get(str(v["no"]), v["title"])) for v in w["volumes"]]
    return w2


def 언어설정(lang: str):
    """화면 언어를 바꾸고, 그 언어로 자료(사이트·저자·총서·성경·CO·저작)와 메뉴를 다시 짠다"""
    global LANG, SITE, LIB, CO, BIBLE, WORKS, VERSIONS, 저자이름, 갈래이름, 시대이름, 책코드, 메뉴, 도서하위, 소개하위, 상태이름
    LANG = lang
    o = 원자료
    if lang == "ko":
        SITE, LIB, CO, BIBLE, WORKS, VERSIONS = o["SITE"], o["LIB"], o["CO"], o["BIBLE"], o["WORKS"], o["VERSIONS"]
        메뉴 = [("", "홈", "home"), ("bible/", "성경", "bible"), ("creeds/", "신조", "creeds"), ("books/", "도서", "books"),
              ("psalter/", "시편찬송", "psalter"), ("authors/", "저자", "authors"), ("columns/", "칼럼", "columns"),
              ("search/", "찾기", "search"), ("about/", "소개", "about")]
        도서하위 = [("books/", "전체 도서", "books"), ("expositions/", "주석·설교", "expositions"), ("series/", "총서", "series")]
        소개하위 = [("about/", "도서관 소개", "about"), ("about/principles/", "원칙", "principles"), ("about/progress/", "진행 현황", "progress"),
                ("about/news/", "소식", "news"), ("about/contribute/", "참여·제보·번역 신청", "contribute"),
        ("about/accessibility/", "접근성", "accessibility")]
        상태이름 = {3: "원문 대역 연결", 2: "웹 게시(한국어)", 1: "번역 원고 완료", "0x": "원고 확보 필요", 0: "예정"}
    else:
        s = EN["site"]
        SITE = dict(o["SITE"], full=s["full"], tagline=s["tagline"])
        L = o["LIB"]
        def 덧(d, k, 표):   # 사전 d 를 복사하고 표[d[k]] 의 값을 덧씌운다
            return dict(d, **표.get(d[k], {}))
        LIB = {
            "authors": [dict(덧(a, "id", EN["authors"]), lang=영(a.get("lang", ""))) for a in L["authors"]],
            "eras": [덧(x, "id", EN["eras"]) for x in L["eras"]],
            "genres": [dict(g, name=EN["genres"].get(g["id"], g["name"])) for g in L["genres"]],
            "series": [dict(sr, name=EN["series"].get(sr["id"], {}).get("name", sr["name"]),
                            desc=EN["series"].get(sr["id"], {}).get("desc", sr["desc"]),
                            branches=[덧(b, "id", EN["series"].get(sr["id"], {}).get("branches", {})) for b in sr["branches"]])
                       for sr in L["series"]],
            "news": [[d, EN["news"].get(t, t)] for d, t in L["news"]],
            "sources": [덧(x, "id", EN["sources"]) for x in L["sources"]],
        }
        CO = dict(o["CO"], volumes=[dict(v, group=영(v["group"]), title=영(v["title"]), lang=영(v["lang"]), note=영(v["note"]))
                                    for v in o["CO"]["volumes"]])
        BIBLE = dict(o["BIBLE"], note=영(o["BIBLE"]["note"]),
                     books=[dict(b, name=EN["bible_books"].get(b["code"], b["name"]), kind_ko=b["kind"], kind=영(b["kind"]),
                                 note=영(b["note"])) for b in o["BIBLE"]["books"]])
        WORKS = [저작영(w) for w in o["WORKS"]]
        VERSIONS = [dict(v, **EN["versions"].get(v["id"], {})) for v in o["VERSIONS"]]
        메뉴 = [("", "Home", "home"), ("bible/", "Bible", "bible"), ("creeds/", "Creeds", "creeds"),
              ("books/", "Books", "books"), ("psalter/", "Psalter", "psalter"), ("authors/", "Authors", "authors"),
              ("columns/", "Columns", "columns"), ("search/", "Search", "search"), ("about/", "About", "about")]
        도서하위 = [("books/", "All books", "books"), ("expositions/", "Commentaries & Sermons", "expositions"), ("series/", "Series", "series")]
        소개하위 = [("about/", "About the library", "about"), ("about/principles/", "Principles", "principles"),
                ("about/progress/", "Progress", "progress"), ("about/news/", "News", "news"),
                ("about/contribute/", "Contribute, report & request", "contribute"),
                ("about/accessibility/", "Accessibility", "accessibility")]
        상태이름 = {3: "Parallel original linked", 2: "On the web (Korean)", 1: "Translation done", "0x": "Source text needed", 0: "Planned"}
    저자이름 = {a["id"]: a for a in LIB["authors"]}
    갈래이름 = {g["id"]: g["name"] for g in LIB["genres"]}
    시대이름 = {x["id"]: x for x in LIB["eras"]}
    책코드 = {b["abbr"]: b for b in BIBLE["books"]}


def 제(n, w) -> str:
    """편 이름: '제62편' / 'Sermon 62'. work.json 의 names(예: 0 → 머리말)가 있으면 그 이름, 단위가 '§'이면 '§ 12'"""
    이름 = w.get("names", {}).get(str(n))
    if 이름:
        return T(이름[0], 이름[1]) if isinstance(이름, list) else 이름
    if w["unit"] == "§":
        return f"§ {n}"
    return T(f'제{n}{w["unit"]}', f'{w["unit"]} {n}')


def 편수(k, w) -> str:
    """편 수: '61편' / '61 sermons'"""
    if w["unit"] == "§":
        return T(f"{k}개 절", f'{k} section{"" if k == 1 else "s"}')
    return T(f'{k}{w["unit"]}', f'{k} {w["unit"].lower() if k == 1 else w.get("units_word", "parts")}')


def 장이름(이름, c) -> str:
    """'욥기 3장' / 'Job 3'"""
    return T(f"{이름} {c}장", f"{이름} {c}")


def 틀(경로: str, 제목: str, 본문: str, 현재: str = "", 빵: list = None, 서가: str = "", 설명: str = "", 하위: str = "", 하위목록: list = None, 넓게: bool = False, 그림: str = "", 구조: dict = None) -> str:
    """경로는 언어별 사이트 뿌리 기준 상대 경로(예: 'sources/co/index.html'). 링크는 모두 상대 경로로 만든다.
    {R}: 같은 언어 사이트의 뿌리(영문판은 docs/en/), {A}: 공용 자료(assets, data, PDF, 악보)가 있는 docs/ 뿌리"""
    깊이 = 경로.count("/")
    R = "../" * 깊이
    A = R + ("../" if LANG == "en" else "")
    nav = "".join(f'<a href="{(R + h) or "./"}"{" class=on" if k == 현재 else ""}>{t}</a>' for h, t, k in 메뉴)
    빵글 = ""
    if 빵:
        빵글 = f'<nav class="crumb" aria-label="{T("현재 위치", "Breadcrumb")}">' + " › ".join(
            (f'<a href="{R}{h}">{e(t)}</a>' if h is not None else f"<b aria-current=\"page\">{e(t)}</b>") for h, t in 빵) + "</nav>"
    if 하위:
        본문 = (f'<nav class="subnav" aria-label="{T("하위 메뉴", "Section menu")}">' + "".join(
            f'<a href="{R}{h}"{" class=on" if k == 하위 else ""}>{t}</a>' for h, t, k in (하위목록 or 소개하위)) + "</nav>") + 본문
    본문 = 본문.replace("{R}", R).replace("{A}", A)
    서가 = 서가.replace("{R}", R).replace("{A}", A)
    배치 = (f'<div class="layout"><aside id="shelf" aria-label="{T("서가", "Shelf")}">{서가}</aside><main id="main" tabindex="-1">{빵글}{본문}{바닥(R, 경로)}</main></div>' if 서가
          else f'<div class="layout single"><main id="main" tabindex="-1">{빵글}<div class="page{' wide' if 넓게 else ''}">{본문}</div>{바닥(R, 경로)}</main></div>')
    쪽제목 = f"{제목} · {SITE['name']} {SITE['full']}" if 제목 else f"{SITE['name']} {SITE['full']}"
    # 언어 전환: 한국어판 쪽과 영문판(en/) 쪽은 경로가 1:1로 맞는다
    p = 경로[:-len("index.html")] if 경로.endswith("index.html") else 경로
    if 경로 == "404.html":   # 404 쪽은 어느 주소에서나 열리므로 절대 주소로
        b0 = SITE.get("base_url", "").rstrip("/")
        한주소, 영주소 = b0 + "/", b0 + "/en/"
    elif LANG == "en":
        한주소, 영주소 = A + p, (R + p) or "./"
    else:
        한주소, 영주소 = (R + p) or "./", R + "en/" + p
    본문쪽 = 경로 in 본문경로
    if 본문쪽:
        # 본문 쪽은 한 파일을 두 언어가 같이 쓴다: 영어 화면은 같은 쪽에 ?lang=en 을 붙여 연다
        파일 = 경로.rsplit("/", 1)[-1]
        한주소, 영주소 = 파일, 파일 + "?lang=en"
    # 언어 전환: 넓은 화면은 두 칸 단추 그대로, 좁은 화면(700px 이하)은 지금 언어만 보이고 누르면 아래로 펼쳐진다
    언어단추 = (f'<div class="pick pick-lang"><button type="button" class="btn pick-cur" aria-haspopup="true" aria-expanded="false" '
             f'aria-label="Language / 언어">{"ENGLISH" if LANG == "en" else "KOREAN"}</button>'
             f'<div class="seg lang" role="group" aria-label="Language / 언어">'
             f'<a class="btn{" on" if LANG == "ko" else ""}" href="{한주소}" hreflang="ko" lang="ko">KOREAN</a>'
             f'<a class="btn{" on" if LANG == "en" else ""}" href="{영주소}" hreflang="en" lang="en">ENGLISH</a></div></div>')
    b = SITE.get("base_url", "").rstrip("/")
    대체 = (f'<link rel="alternate" hreflang="ko" href="{b}/{p}"><link rel="alternate" hreflang="en" href="{b}/en/{p}">'
          if b and 경로 != "404.html" and not 본문쪽 and not 성경장쪽(경로) else "")
    # 대표 주소(canonical): ?lang=en 이 붙은 주소와, 본문이 같은 영문판 성경 장은 한국어판 주소를 대표로 삼는다
    if b and 경로 not in ("404.html", "offline.html"):
        대체 = f'<link rel="canonical" href="{b}/{"en/" if LANG == "en" and not 성경장쪽(경로) else ""}{p}">' + 대체
    영어머리 = ("<script>if(/[?&]lang=en(&|$)/.test(location.search))document.documentElement.lang='en'</script>" if 본문쪽 else "")
    영어불러오기 = (f"<script>if(document.documentElement.lang==='en')document.write('<script src=\"{A}assets/ui-en/{영어사전이름(경로)}.js?v=__UIEN__\"><\\/script>')</script>\n"
                if 본문쪽 else "")
    설명 = 설명 or 기본설명(경로, 제목)
    쪽주소 = (f"{b}/{'en/' if LANG == 'en' else ''}{p}" if 경로 != "404.html" else f"{b}/") if b else ""
    # 구조화 데이터(JSON-LD): 검색엔진이 '책·저자·장·위치'를 알아보게 한다
    자료 = []
    if b and 경로 not in ("404.html", "offline.html"):
        if 경로 == "index.html":
            자료.append({"@context": "https://schema.org", "@type": "WebSite", "name": f"{SITE['name']} {SITE['full']}",
                       "alternateName": [SITE["name"], SITE["en"]], "url": f"{b}/", "inLanguage": T("ko", "en"),
                       "description": SITE["tagline"],
                       "publisher": {"@type": "Organization", "name": SITE["name"], "url": f"{b}/",
                                     "logo": {"@type": "ImageObject", "url": f"{b}/assets/icons/icon-512.png"},
                                     **({"sameAs": [SITE["contact"]["youtube"]]} if SITE["contact"].get("youtube") else {})}})
        if 빵 and len(빵) > 1:
            뿌리주소 = f"{b}/{'en/' if LANG == 'en' else ''}"
            자료.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": t, "item": (뿌리주소 + h) if h is not None else 쪽주소}
                for i, (h, t) in enumerate(빵)]})
        if 구조:
            자료.append({"@context": "https://schema.org", **구조})
    구조글 = "".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace("</", "<\\/") + "</script>" for x in 자료)
    # SNS·카카오톡 링크 미리보기(Open Graph·트위터 카드): 이미지와 주소는 절대 주소여야 한다
    # 그림: 도서 쪽과 그 본문 쪽은 도서별 공유 그림(share.jpg), 그 밖은 사이트 공용 그림
    공유 = ""
    if b:
        그림주소 = 그림 or f"{b}/assets/og-image.png"
        공유 = (f'<meta property="og:type" content="website"><meta property="og:site_name" content="{e(SITE["name"] + " " + SITE["full"])}">'
              f'<meta property="og:title" content="{e(쪽제목)}"><meta property="og:description" content="{e(설명 or SITE["tagline"])}">'
              f'<meta property="og:url" content="{e(쪽주소)}"><meta property="og:locale" content="{T("ko_KR", "en_US")}">'
              f'<meta property="og:image" content="{e(그림주소)}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
              f'<meta property="og:image:alt" content="{e(쪽제목 if 그림 else SITE["name"] + " " + SITE["full"])}">'
              f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{e(그림주소)}">')
    return f"""<!DOCTYPE html>
<html lang="{T('ko', 'en')}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(쪽제목)}</title><meta name="description" content="{e(설명)}">{대체}{공유}{구조글}{영어머리}
<link rel="alternate" type="application/rss+xml" title="{e(SITE['name'])} 새 번역 소식" href="{A}feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@400;600;700&family=EB+Garamond:ital,wght@0,400;0,600;1,400&family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<script>try{{var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t;if(sessionStorage.getItem('fs')==='1')document.documentElement.classList.add('fs')}}catch(e){{}}</script>
<link rel="icon" href="{A}assets/icons/favicon.ico?v={판표("icons/favicon.ico")}" sizes="48x48"><link rel="icon" type="image/png" sizes="32x32" href="{A}assets/icons/favicon-32x32.png?v={판표("icons/favicon-32x32.png")}"><link rel="icon" type="image/png" sizes="16x16" href="{A}assets/icons/favicon-16x16.png?v={판표("icons/favicon-16x16.png")}">
<link rel="apple-touch-icon" href="{A}assets/icons/apple-touch-icon.png?v={판표("icons/apple-touch-icon.png")}"><link rel="manifest" href="{A}assets/icons/site.webmanifest?v={판표("icons/icon-512.png")}"><meta name="theme-color" content="#1d1b18">
<meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="{e(SITE['name'])}"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="stylesheet" href="{A}assets/kccl.css?v={판표("kccl.css")}"></head>
<body data-root="{R}" data-assets="{A}" data-url="{e(쪽주소)}" data-report="{e(SITE["contact"].get("report_url", ""))}" data-email="{e(SITE["contact"].get("email", ""))}"{f' data-kakao="{e(SITE["kakao_js_key"])}"' if SITE.get("kakao_js_key") else ""}>
<a class="skip" href="#main">{T("본문으로 건너뛰기", "Skip to main content")}</a>
<header class="top">
  {f'<button class="btn menu-btn" id="menuBtn" aria-label="{T("서가 열기", "Open shelf")}">{T("목차", "Contents")}</button>' if 서가 else ''}
  <a class="brand" href="{R or './'}"><img class="brand-mark mk-tile" src="{A}assets/icons/mark-tile.png?v={판표("icons/mark-tile.png")}" alt="" width="32" height="32"><img class="brand-mark mk-gold" src="{A}assets/icons/mark-gold.png?v={판표("icons/mark-gold.png")}" alt="" width="34" height="32"><span class="brand-t">{e(SITE['name'])}<small><span class="bf">{e(SITE['full'])} · </span>{T('AI 번역판', 'AI translation')}</small></span></a>
  <nav class="gnav" aria-label="{T("주 메뉴", "Main menu")}">{nav}</nav>
  <a class="btn on shop-btn" href="{R}shop/" aria-label="SHOP"><svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 8h14l-1.2 12.2a1 1 0 0 1-1 .8H7.2a1 1 0 0 1-1-.8z"/><path d="M9 10V7a3 3 0 0 1 6 0v3"/></svg><span>SHOP</span></a>
  <div class="pick pick-theme"><button type="button" class="btn pick-cur" aria-haspopup="true" aria-expanded="false" aria-label="{T('색 모드', 'Color mode')}">{T('라이트', 'Light')}</button><div class="seg theme" role="group" aria-label="{T('색 모드', 'Color mode')}"><button class="btn" data-theme-set="light">{T('라이트', 'Light')}</button><button class="btn" data-theme-set="dark">{T('다크', 'Dark')}</button><button class="btn" data-theme-set="reading">{T('리딩', 'Reading')}</button></div></div>
  {언어단추}
</header>
{배치}
<div class="pop" id="pop"></div><div class="toast" id="toast"></div>
{영어불러오기}<script src="{A}assets/kccl.js?v={판표("kccl.js")}"></script>
<script data-goatcounter="https://klccl.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</body></html>
"""


def 기본설명(경로: str, 제목: str) -> str:
    """쪽마다 다른 검색·미리보기 설명. 따로 정한 설명이 없는 쪽(목록·저자·성경 책 쪽 등)에 쓴다"""
    고정 = {
        "index.html": (SITE["tagline"], SITE["tagline"]),
        "books/index.html": ("주석, 설교, 교리서, 서신, 경건 서적을 갈래·시대·원어로 골라 원문과 한국어 번역으로 나란히 읽는 도서 목록입니다.",
                             "Commentaries, sermons, doctrinal works, letters, and devotional books, browsable by genre, era, and language."),
        "authors/index.html": ("교부부터 종교개혁자, 청교도, 개혁파 신학자까지 저자별로 고전을 찾아 원문과 한국어 번역으로 읽습니다.",
                               "Find the classics by author, from the Church Fathers to the Reformers, Puritans, and Reformed theologians."),
        "expositions/index.html": ("창세기부터 요한계시록까지 성경 책별로 칼빈 등 고전 주석과 설교의 한국어 번역을 찾습니다.",
                                   "Find classic commentaries and sermons by book of the Bible, from Genesis to Revelation."),
        "creeds/index.html": ("사도신경, 니케아 신경, 하이델베르크 요리문답, 웨스트민스터 신앙고백 등 신경·신앙고백·요리문답을 원문과 나란히 읽습니다.",
                              "Read creeds, confessions, and catechisms such as the Apostles' Creed, Heidelberg Catechism, and Westminster Confession beside the original."),
        "psalter/index.html": ("한국어 제네바 시편가 186장(시편 150편)의 악보와 가사, 개역한글판 시편 본문을 함께 봅니다.",
                               "Scores and lyrics of the 186 tunes of the Korean Genevan Psalter, with the psalms of the Korean Revised Version."),
        "columns/index.html": ("개혁파 신앙으로 삶과 가정, 예배와 교회 생활의 물음을 다루는 칼럼 모음입니다.",
                               "Essays on life, family, worship, and church from the Reformed faith."),
        "search/index.html": ("저자, 저작, 제목, 성경 구절로 KLCCL의 기독교 고전 번역을 찾습니다.",
                              "Search the KLCCL translations by author, work, title, or Bible reference."),
        "series/index.html": ("칼빈 제네바 총서 등 저자와 갈래별로 묶어 펴내는 번역 총서와 권별 진행 현황입니다.",
                              "Translation series grouped by author and branch, with the progress of each volume."),
        "bible/index.html": ("개역한글판 성경 66권을 책처럼 펼쳐 읽고, 영어 등 다른 번역본과 나란히 봅니다.",
                             "Read the 66 books of the Korean Revised Version like an open book, side by side with other translations."),
        "bible/read/index.html": ("개역한글판 성경 66권을 책처럼 펼쳐 읽고, 영어 등 다른 번역본과 나란히 봅니다.",
                                  "Read the 66 books of the Korean Revised Version like an open book, side by side with other translations."),
        "about/index.html": ("KLCCL이 왜, 어떻게 기독교 고전을 한국어로 옮겨 무료로 공개하는지 소개합니다.",
                             "Why and how KLCCL translates Christian classics into Korean and publishes them for free."),
        "about/principles/index.html": ("KLCCL의 번역·공개 원칙: 저본, AI 번역과 감수, CC0 공개, 인용 방법.",
                                        "KLCCL's principles: source texts, AI translation and review, CC0 release, and citation."),
        "about/progress/index.html": ("칼빈 전집 59권을 비롯한 번역 진행 현황을 권별로 봅니다.",
                                      "Translation progress by volume, including the 59 volumes of Calvin's works."),
        "about/news/index.html": ("KLCCL에 새로 공개한 번역과 바뀐 점을 날짜순으로 알립니다.", "New translations and changes at KLCCL, by date."),
        "about/contribute/index.html": ("오탈자와 오역 제보, 번역 신청, 참여 방법을 안내합니다.", "How to report errors, request translations, and contribute."),
        "about/accessibility/index.html": ("화면낭독기, 글자 크기, 색 모드 등 KLCCL의 접근성 안내입니다.", "Accessibility at KLCCL: screen readers, text size, and color modes."),
        "mylib/index.html": ("이 기기에 저장한 책갈피와 최근 읽은 글을 모아 봅니다.", "Your bookmarks and recently read texts on this device."),
    }
    if 경로 in 고정:
        return T(*고정[경로])
    m = re.fullmatch(r"([a-z0-9-]+)/index\.html", 경로)
    if m and m.group(1) in 저자이름:   # 저자 쪽
        a = 저자이름[m.group(1)]
        수 = sum(1 for w in WORKS if w["author"] == a["id"])
        글 = T(f'{a["name"]}({a["life"]})의 저작 {수}종을 원문과 한국어 번역으로 나란히 읽습니다. {a.get("desc", "")}',
              f'{a["name"]} ({a["life"]}): {수} works, read side by side in the original and Korean translation. {a.get("desc", "")}')
        return 글 if len(글) <= 160 else 글[:157].rstrip() + "…"
    if re.fullmatch(r"bible/[0-9a-z]+/index\.html", 경로):   # 성경 책별 주석·설교 쪽
        return T(f"{제목} 주석과 설교: 개역한글판 {제목} 본문과, 이 책을 다룬 칼빈 등 고전 주석·설교의 한국어 번역 목록입니다.",
                 f"Commentaries and sermons on {제목}: the Korean Revised Version text and classic commentaries in Korean translation.")
    return SITE["tagline"]


def 판표(이름: str) -> str:
    """스타일·스크립트 파일 내용의 짧은 해시. 파일이 바뀌면 주소가 바뀌어 브라우저가 옛 파일을 쓰지 않는다"""
    if 이름 not in 판표.기억:
        판표.기억[이름] = hashlib.md5((뿌리 / "assets" / 이름).read_bytes()).hexdigest()[:8]
    return 판표.기억[이름]
판표.기억 = {}


def 소개팝업() -> str:
    """한국어 홈에만 붙는 소개 팝업의 틀. kccl.js가 '오늘 하루 보지 않기'를 고르지 않은 방문자에게 띄운다"""
    return f"""
<template id="introTpl"><div class="intro-shade"><div class="intro" role="dialog" aria-modal="true" aria-labelledby="introTitle">
<button class="intro-x" type="button" data-intro="close" aria-label="닫기">×</button>
<h2 class="intro-h" id="introTitle">{e(SITE['name'])} {e(SITE['full'])}에 오신 것을 환영합니다</h2>
<a class="intro-img" href="{{R}}about/"><img src="{{A}}assets/intro-popup.jpg?v={판표("intro-popup.jpg")}" width="864" height="1152"
 alt="종교개혁자와 교부들이 원문과 번역을 펼쳐 놓고 둘러앉은 그림. 뒤로 바르트부르크성과 하이델베르크성이 보인다"></a>
<p class="intro-cap">뒷벽: 아우구스티누스 · 위클리프 · 후스<br>앞줄 왼쪽부터: 부겐하겐 · 멜란히톤 · 루터 · 츠빙글리 · 불링거 · 부처 · 칼빈 · 파렐 · 베자 · 낙스</p>
<div class="intro-btns"><a class="btn" href="{{R}}about/">도서관 소개</a>
<button class="btn" type="button" data-intro="today">오늘 하루 보지 않기</button>
<button class="btn intro-close" type="button" data-intro="close">닫기</button></div>
</div></div></template>"""


def 유튜브고리(이름: str) -> str:
    """바닥글의 유튜브 채널 글자 고리(site.json contact.youtube가 있을 때만)"""
    u = SITE["contact"].get("youtube", "")
    return f' · <a href="{e(u)}" target="_blank" rel="noopener">{이름}</a>' if u else ""


def 바닥(R: str, 경로: str = "") -> str:
    시편쪽 = 경로.startswith(("psalter/", "klccl/genevan-psalter/"))   # 시편찬송은 CC0만 적는다
    # 바닥글은 세 덩어리로 묶는다. 창이 좁아지면 덩어리 중간이 아니라 덩어리 사이에서 줄이 바뀐다
    return T(f'<footer class="foot"><span class="fg">{e(SITE["name"])} {e(SITE["full"])} · 번역문 CC0 1.0 ·</span> '
             f'<span class="fg">{"" if 시편쪽 else "AI 번역판 · 신학 감수 전 · "}<a href="{R}about/principles/">원칙</a> · <a href="{R}about/contribute/">오류 제보·번역 신청</a> · <a href="{R}about/accessibility/">접근성</a> · <a href="{R}mylib/">내 서재</a> · <a href="{R}feed.xml">RSS</a>{유튜브고리("유튜브")} ·</span> '
             f'<span class="fg">기준일 {기준일}<span class="visits" hidden> · <a href="https://klccl.goatcounter.com/" target="_blank" rel="noopener">방문자</a> 오늘 <b data-v="today">-</b> · 전체 <b data-v="total">-</b></span></span>'
             f'<div class="app-install" hidden><button type="button" class="btn on install-btn" data-install><svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M12 7v7M9 11l3 3 3-3M10 18h4"/></svg>바탕화면에 앱설치</button></div></footer>',
             f'<footer class="foot"><span class="fg">{e(SITE["name"])} {e(SITE["full"])} · Translations CC0 1.0 ·</span> '
             f'<span class="fg">{"" if 시편쪽 else "AI translation · not yet theologically reviewed · "}<a href="{R}about/principles/">Principles</a> · <a href="{R}about/contribute/">Report errors &amp; requests</a> · <a href="{R}about/accessibility/">Accessibility</a> · <a href="{R}mylib/">My library</a> · <a href="{R}../feed.xml">RSS</a>{유튜브고리("YouTube")} ·</span> '
             f'<span class="fg">As of {기준일}<span class="visits" hidden> · <a href="https://klccl.goatcounter.com/" target="_blank" rel="noopener">Visitors</a> today <b data-v="today">-</b> · total <b data-v="total">-</b></span></span>'
             f'<div class="app-install" hidden><button type="button" class="btn on install-btn" data-install><svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M12 7v7M9 11l3 3 3-3M10 18h4"/></svg>Install as an app</button></div></footer>')


def 막대(items) -> str:
    if items and all(x.get("pdf") for x in items):
        return ""
    c, n = 집계(items), max(len(items), 1)
    return (f'<div class="bar"><i class="s3" style="width:{c[3]/n*100:.2f}%"></i>'
            f'<i class="s2" style="width:{c[2]/n*100:.2f}%"></i><i class="s1" style="width:{c[1]/n*100:.2f}%"></i></div>')


def 요약(items) -> str:
    if not items:
        return T("준비 중", "In preparation")
    if all(x.get("pdf") for x in items):
        u = items[0].get("unit", "장")
        return T(f"{len(items)}{u} · PDF로 공개", f"{len(items)} {'books' if u == '권' else 'chapters'} · published as PDF")
    # 0번은 서문이다. 본문 편수(예: 시편 150편)에 섞어 세지 않고 따로 표시한다.
    서문 = [x for x in items if x.get("no") == 0]
    본문 = [x for x in items if x.get("no") != 0] or items
    c = 집계(본문)
    덧 = (T(" · 서문 별도", " · plus preface") if 서문 and 본문 is not items else "")
    return T(f"{c[1]+c[2]+c[3]}/{len(본문)} 번역 · 웹 {c[2]+c[3]} · 대역 {c[3]}{덧}",
             f"{c[1]+c[2]+c[3]}/{len(본문)} translated · web {c[2]+c[3]} · parallel {c[3]}{덧}")


def 저작주소(w) -> str:
    return f"{w['author_dir']}/{w['id']}/"


공유그림 = {}   # {'저자폴더/저작id': content/.../share.jpg}. 빌드 첫머리에 tools/share_cards.py 로 채운다


def 첫표지(w):
    """공유 그림에 넣을 첫 권 표지 JPG 경로(없으면 None)"""
    for v in w.get("volumes", []):
        이름 = 표지그림(w, v)
        if 이름:
            return 뿌리 / "content" / w["author_dir"] / w["id"] / "cover" / 이름
    return None


def 공유그림주소(w) -> str:
    """도서별 공유 그림의 절대 주소. 그림이 바뀌면 주소 끝 ?v= 가 바뀌어 카카오톡 등이 옛 미리보기를 쓰지 않는다"""
    f = 공유그림.get(f'{w["author_dir"]}/{w["id"]}')
    b = SITE.get("base_url", "").rstrip("/")
    if not f or not b:
        return ""
    return f"{b}/{저작주소(w)}share.jpg?v={hashlib.md5(f.read_bytes()).hexdigest()[:8]}"


def 공유단추(꼴: str = "btn") -> str:
    """공유 창을 여는 단추. 창은 assets/kccl.js 가 이 쪽의 og 정보(제목·설명·주소)로 그린다"""
    return (f'<button class="{꼴} share-btn" type="button" data-share aria-haspopup="dialog">'
            f'<svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg>'
            f'{T("공유", "Share")}</button>')


def 권표(v) -> str:
    """권 표시: CO 권수에 28을 더한 CR(Corpus Reformatorum) 권수. CO 값이 없으면 저작 안의 권 번호"""
    co = v.get("co")
    if v.get("part"):   # 한 권을 출판 두께(500–600쪽)에 맞추어 상·중·하로 나눈 경우
        return T(f'{v["no"]}권 {v["part"]}', f'Vol. {v["no"]}, Part {"상중하".index(v["part"]) + 1 if v["part"] in "상중하" else v["part"]}')
    return f"CR {int(co) + 28}" if isinstance(co, int) or str(co).isdigit() else T(f'{v["no"]}권', f'Vol. {v["no"]}')


_종이책 = None


def 종이책쪽(w, v) -> str:
    """이 권이 SHOP에서 판매 중이면 상세 쪽 slug 를 돌려준다(catalog/shop.json, "open": true 일 때만)"""
    global _종이책
    if _종이책 is None:
        자료 = json.loads((뿌리 / "catalog" / "shop.json").read_text(encoding="utf-8"))
        _종이책 = {(x.get("work"), x.get("vol")): x["slug"] for x in 자료.get("items", [])
                  if 자료.get("open") and x.get("slug") and x.get("work") and x.get("status", "sale" if x.get("url") else "soon") == "sale"}
    return _종이책.get((f'{w["author_dir"]}/{w["id"]}', v.get("no")), "")


def PDF링크(w, v, 꼴="btn") -> str:
    """권별 AI 번역판 PDF 내려받기 링크. work.json 의 volumes[].pdf 에 파일 이름을 적는다"""
    f = v.get("pdf")
    if not isinstance(f, str):
        return ""
    원본 = 뿌리 / "content" / w["author"] / w["id"] / "pdf" / f
    크기 = (f"{원본.stat().st_size / 1048576:.1f}MB" if 원본.exists()
          else f'{v["pdf_size"] / 1048576:.1f}MB' if v.get("pdf_size") else "")
    쪽 = T(f'{v["pdf_pages"]}쪽, ', f'{v["pdf_pages"]:,} pages, ') if v.get("pdf_pages") else ""
    # 바깥(Dropbox 공유 링크)에 둔 PDF는 work.json 의 volumes[].pdf_url 을 쓴다
    # 공유 링크를 아직 만들지 못했고 저장소에도 파일이 없으면 깨진 단추 대신 "준비 중"을 적는다
    if not v.get("pdf_url") and not 원본.exists():
        return "" if 꼴 in ("tag", "mini") else f'<p><span class="mini">{권표(v)} {T("PDF 공유 링크 준비 중", "PDF link coming soon")}</span></p>'
    주소 = v.get("pdf_url") or f'{{A}}{저작주소(w)}pdf/{f}'
    if 꼴 == "tag":
        return f' <a class="tag" href="{주소}" download>PDF</a>'
    if 꼴 == "mini":
        return f'<a class="dl mini" href="{주소}" download>{권표(v)} {T("PDF 내려받기", "PDF download")}</a>'
    종이 = 종이책쪽(w, v)
    종이단추 = (f'<a class="btn on" href="{{R}}shop/{e(종이)}/">{T("종이책 주문", "Order print copy")}</a> ' if 종이 else "")
    return (f'<p><a class="btn dl" href="{주소}" download>{권표(v)} {T("PDF 내려받기", "PDF download (Korean)")}</a> {종이단추}'
            f'<span class="mini">{"" if w.get("genre") == "psalter" else T("AI 집필판 · 신학 감수 전 · ", "AI-written · not yet theologically reviewed · ") if w.get("pdf_only") else T("AI 번역판 · 신학 감수 전 · ", "AI translation · not yet theologically reviewed · ")}{쪽}{크기} · CC0</span></p>')


def 원전권(w, v) -> str:
    """권·저작의 원전 표시. CO 저작은 'CO n', 그 밖은 work.json 의 source_short(예: '1932년판')"""
    if w.get("source", "co") == "co":
        return f'CO {v["co"]}' if isinstance(v, dict) else "CO " + ", ".join(str(x) for x in w["co"])
    return w.get("source_short", T("원서", "Original"))


def 쪽앞뒤(w, u) -> tuple:
    """인용 표기 앞뒤: CO 저작은 ('CO 34:', ''), 그 밖은 ('원서 ', '쪽')"""
    if w.get("source", "co") == "co":
        return f'CO {u["vol"]}:', ""
    따로 = w.get("unit_page_labels", {}).get(str(u["no"]))
    if 따로:   # 예: 서론만 인쇄 쪽으로 맞댄 단위
        return T(따로[0], 따로[2]), T(따로[1], "")
    if "page_suffix" in w:   # 신조처럼 쪽이 아니라 조항 단위로 맞대는 저작: '제3항' / '§3'
        return T(w.get("page_prefix", ""), w.get("page_prefix_en", "§")), T(w["page_suffix"], "")
    return w.get("page_prefix", T("원서 ", "p. ")), T("쪽", "")


def 쪽범위(w, u) -> str:
    """머리에 보일 원전 범위: 'CO 8:543–566' 또는 '원서 77–154쪽'"""
    if w.get("source", "co") == "co":
        return f'CO {u["co"]}'
    if "range_prefix" in w:   # 예: 'Schaff 2:57–58'
        return f'{w["range_prefix"]}{u["co"]}'
    if "page_suffix" in w or w.get("unit_page_labels", {}).get(str(u["no"])):
        앞, 뒤 = 쪽앞뒤(w, u)
        return f'{앞}{u["co"]}{뒤}'
    return T(f'{w.get("page_prefix", "원서 ")}{u["co"]}쪽', f'pp. {u["co"]}')


def 고지(w) -> str:
    if w.get("genre") == "psalter":   # 시편찬송은 'AI 번역판', '신학 감수 전'을 쓰지 않고 CC0만 적는다
        return T("가사는 개역한글판 시편을 곡의 운율에 맞게 편역한 것입니다. CC0 1.0으로 공개합니다.",
                 "The lyrics are adapted from the psalms of the Korean Revised Version to fit the tunes. Released under CC0 1.0.")
    if "notice" in w:   # 바탕 자료를 밝혀야 하는 저작은 work.json 의 notice 로 고지문을 바꾼다
        return T(w["notice"], w.get("notice_en", w["notice"]))
    co = w.get("source", "co") == "co"
    return T("AI로 옮긴 번역입니다. 신학 감수를 거치지 않았으니, 인용할 때는 원문("
             + ("CO 권:쪽" if co else w.get("check_label", "원서 쪽")) + ")을 확인해 주십시오.",
             "This is a translation made with AI and has not been theologically reviewed. When quoting, please check the original ("
             + ("CO volume:page" if co else ("the original text and the page of the source edition" if "check_label" in w else "page of the original edition")) + ").")


def 단위주소(w, n) -> str:
    return f"{w['author_dir']}/{w['id']}/{n:03d}.html"


def 저작항목(w):
    return [x for v in w["volumes"] for x in v["items"]]


def 단위장들(w, u) -> list:
    """설교가 다루는 성경 장 목록 (책약칭, 장)"""
    책 = KRV.get(w.get("krv_book", ""), {}).get("verses", {})
    절 = 구절목록(u["ref"], 책) if 책 else None
    return sorted({(w["krv_book"], int(k.split(":")[0])) for k in 절}) if 절 else []


# ------------------------------------------------------------------
# 3. 쪽 만들기
# ------------------------------------------------------------------
쪽들 = {}   # 경로 -> HTML
본문경로 = set()   # 읽기(본문) 쪽 경로. 영문판은 이 쪽들을 따로 만들지 않고 한국어판 쪽을 같이 쓴다(?lang=en)


def 공개신조문서수() -> int:
    """신조 탭 문서 목록에서 공개된 편(링크가 걸리는 문서)의 수. 신조쪽()의 '있음' 판정과 같은 기준"""
    저작별 = {f'{w["author_dir"]}/{w["id"]}': w for w in WORKS}
    목록 = json.loads((뿌리 / "catalog" / "creeds.json").read_text(encoding="utf-8"))["groups"]
    return sum(1 for g in 목록 for x in g["items"]
               if (w := 저작별.get(x.get("work", ""))) is not None and x.get("no") in w["units"])


def 대문사진() -> str:
    """첫 화면 대문 사진(옥스퍼드 보들리 도서관 듀크 험프리 열람실, David Iliff, CC BY-SA 3.0).
    넓은 화면에서는 낮고 넓게 잘라 보이고, 좁은 화면(휴대폰)에서는 사진 전체가 보인다(CSS)."""
    출처 = "https://commons.wikimedia.org/wiki/File:Duke_Humfrey%27s_Library_Interior_6,_Bodleian_Library,_Oxford,_UK_-_Diliff.jpg"
    설명 = T("옥스퍼드 대학교 보들리 도서관의 듀크 험프리 열람실. 양옆으로 옛 책이 꽂힌 나무 서가가 늘어서 있고, 채색된 천장 아래 통로 끝에 큰 창이 있다",
            "Duke Humfrey's Library, Bodleian Library, Oxford: wooden bookcases of old books on both sides under a painted ceiling, with a large window at the end of the aisle")
    return (f'<figure class="hero-photo"><img src="{{A}}assets/hero-1200.jpg?v={판표("hero-1200.jpg")}" '
            f'srcset="{{A}}assets/hero-1200.jpg?v={판표("hero-1200.jpg")} 1200w, {{A}}assets/hero-2000.jpg?v={판표("hero-2000.jpg")} 2000w" '
            f'sizes="(max-width: 1000px) 100vw, 980px" width="2000" height="1488" alt="{e(설명)}" fetchpriority="high" decoding="async">'
            f'<figcaption>{T("사진", "Photo")}: <a href="{출처}" target="_blank" rel="noopener">David Iliff</a> · '
            f'<a href="https://creativecommons.org/licenses/by-sa/3.0/deed.ko" target="_blank" rel="noopener">CC BY-SA 3.0</a></figcaption></figure>')


def 홈():
    it = 모든항목()
    c = 집계(it)
    # 공개된 도서 권수: 공유 PDF(Dropbox 공개 링크, work.json의 pdf_url)가 있는 권의 수.
    # 신조(catechisms)는 따로 세므로 넣지 않는다. 제네바 시편가 PDF는 도서 탭에 있으므로 센다. 웹 본문 없이 PDF로만 공개한 집필서도 센다.
    공개권 = sum(1 for w in WORKS if w.get("genre") != "catechisms" for v in w["volumes"] if v.get("pdf_url"))   # 도서 탭 위의 PDF 수와 같은 셈(사용자 결정 2026-12-23: PDF 파일 총수)
    # 웹에 공개된 시편찬송 곡수: 나눠 부르는 시편은 부분마다 한 곡(장)으로 센다(시편 150편 → 186장)
    공개시편 = sum(len(x["parts"]) if x.get("parts") else 1 for x in PSALTER if x.get("verses"))
    # 웹에 공개된 신조 편수 (신조는 도서 권수에 넣지 않고 따로 센다)
    # 본문 파일(장·조항) 수가 아니라 신조 탭 「실을 문서」 목록(catalog/creeds.json)의 문서 단위로 센다.
    # 고대 교회 신경처럼 한 저작에 여러 문서가 묶이면 문서마다 하나로 세고,
    # 제2 스위스 신앙고백처럼 한 문서가 여러 파일로 나뉘어도 하나로 센다.
    공개신조 = 공개신조문서수()
    둘러보기 = [("bible/", T("성경", "Bible"), T("개역한글판 66권을 책처럼 펼쳐 읽습니다. 영어 번역본과 나란히 볼 수 있습니다.",
                                             "Read all 66 books of the Korean Revised Version laid open like a book, side by side with English translations.")),
            ("creeds/", T("신조", "Creeds"), T("신경과 신앙고백, 요리문답을 원문과 나란히 읽습니다.",
                                             "Read the creeds, confessions, and catechisms side by side with the original.")),
            ("books/", T("도서", "Books"), T("주석과 설교, 교리서, 서신, 경건 서적과 총서를 갈래·시대·원어로 골라 보고, 주석·설교는 성경 책별로 찾습니다.",
                                           "Browse commentaries, sermons, doctrinal works, letters, devotional books, and series by genre, era, and original language, and find commentaries and sermons by book of the Bible.")),
            ("psalter/", T("시편찬송", "Psalter"), T("한국어 제네바 시편가 186장(시편 150편)의 악보와 가사, 개역한글판 시편 150편입니다.",
                                                 "Scores and lyrics of the 186 tunes (150 psalms) of the Korean Genevan Psalter, and the 150 psalms of the Korean Revised Version.")),
            ("authors/", T("저자", "Authors"), T("교부부터 종교개혁자, 청교도까지 저자별로 봅니다.",
                                               "Browse by author, from the Church Fathers to the Reformers and the Puritans.")),
            ("columns/", T("칼럼", "Columns"), T("개혁파 신앙으로 삶과 가정, 예배와 교회 생활의 물음을 다루는 글입니다.",
                                               "Essays on questions of life, family, worship, and church from the Reformed faith."))]
    카드 = "".join(f'<a class="card" href="{{R}}{h}"><h3>{t}</h3><p>{d}</p></a>' for h, t, d in 둘러보기)
    소식 = "".join(f"<tr><td>{e(d)}</td><td>{e(t)}</td></tr>" for d, t in LIB["news"][:4])
    if LANG == "en":
        본문 = f"""<div class="hero">{대문사진()}<div class="en">{e(SITE['name'])}</div>
<div class="hero-title"><h1>{e(SITE['full'])}</h1><a class="btn" href="{{R}}about/principles/">Principles of this library</a><span class="app-install hero-install" hidden><button type="button" class="btn on hero-install-btn" data-install><svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M12 7v7M9 11l3 3 3-3M10 18h4"/></svg>Install as an app</button></span></div>
<p class="lead">{e(SITE['tagline'])}</p>
<div class="stats">
<div class="stat"><b>{len([a for a in LIB['authors'] if a['ready']])}</b><span>authors in the library</span></div>
<div class="stat"><b>{공개권}</b><span>volumes published as PDF</span></div>
<div class="stat"><b>{공개신조}</b><span>creeds published on the web</span></div>
<div class="stat"><b>{len(COLUMNS)}</b><span>columns published on the web</span></div>
<div class="stat"><b>{공개시편}</b><span>psalter tunes published on the web</span></div></div></div>
<div class="box">The English pages are for finding your way around the library. The translations themselves, the PDFs, and the psalter lyrics are in Korean, shown next to the original Latin, French, or Dutch text.</div>
<h2>Explore</h2><div class="cards">{카드}</div>
<h2>The current goal: the 59 volumes of Calvin's works</h2>
<p>The first goal is to translate all 59 volumes of Calvin's collected works (CO, 1863–1900), published in the nineteenth century, from the original languages into Korean. Since this will take a long time, each part is added as soon as it is finished. After that, the shelves will grow with public-domain works of other Reformers, the Church Fathers, and the Puritans.</p>
<p><a class="btn" href="{{R}}about/progress/">Progress</a></p>
<h2>Three commitments of this library</h2><div class="cards">
<div class="card"><h3>Side by side with the original</h3><p>Every translation is aligned with the original and its page in the source edition (e.g. CO 34:1), so anyone can check the original text.</p></div>
<div class="card"><h3>Open without conditions</h3><p>Only public-domain sources are used, and the translations are released under CC0 1.0. Copying, distributing, modifying, and publishing are all free.</p></div>
<div class="card"><h3>An objective AI translation</h3><p>The translation was made with AI and has not yet been theologically reviewed. Error reports are received and corrected, and the corrections are recorded.</p></div></div>
<h2>News</h2><table class="t"><tr><th style="width:120px">Date</th><th>Item</th></tr>{소식}</table>
<p><a href="{{R}}about/news/">All news</a></p>"""
        쪽들["index.html"] = 틀("index.html", "", 본문, "home")
        return
    본문 = f"""<div class="hero">{대문사진()}<div class="en">{e(SITE['en'])}</div>
<div class="hero-title"><h1>{e(SITE['name'])} {e(SITE['full'])}</h1><a class="btn" href="{{R}}about/principles/">이 도서관의 원칙</a><span class="app-install hero-install" hidden><button type="button" class="btn on hero-install-btn" data-install><svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M12 7v7M9 11l3 3 3-3M10 18h4"/></svg>바탕화면에 앱설치</button></span></div>
<p class="lead">{e(SITE['tagline'])}</p>
<div class="stats">
<div class="stat"><b>{len([a for a in LIB['authors'] if a['ready']])}</b><span>도서관에 오른 저자</span></div>
<div class="stat"><b>{공개권}</b><span>PDF로 공개된 도서 파일 수</span></div>
<div class="stat"><b>{공개신조}</b><span>웹에 공개된 신조 편수</span></div>
<div class="stat"><b>{len(COLUMNS)}</b><span>웹에 공개된 칼럼 수</span></div>
<div class="stat"><b>{공개시편}</b><span>웹에 공개된 시편찬송 곡수</span></div></div></div>
<h2>둘러보기</h2><div class="cards">{카드}</div>
<h2>지금의 목표: 칼빈 전집 59권</h2>
<p>첫 목표는 19세기에 간행된 칼빈 전집(CO, 1863–1900) 59권 전체를 원문에서 한국어로 옮기는 것입니다. 번역에는 오랜 시간이 걸리므로, 마치는 대로 한 편씩 더합니다. 그다음에는 다른 종교개혁자와 교부, 청교도의 공유 저작물로 서가를 넓힙니다.</p>
<p><a class="btn" href="{{R}}about/progress/">진행 현황</a></p>
<h2>이 도서관이 지키는 세 가지</h2><div class="cards">
<div class="card"><h3>원문과 나란히</h3><p>모든 번역은 원문과 원전 쪽수(예: CO 34:1)로 맞대어 놓아, 누구나 원문을 확인할 수 있습니다.</p></div>
<div class="card"><h3>조건 없는 공개</h3><p>원전은 공유 저작물만, 번역문은 CC0 1.0으로 공개합니다. 복제, 배포, 수정, 출판 모두 자유입니다.</p></div>
<div class="card"><h3>객관적인 AI 번역</h3><p>AI로 번역했고 신학 감수 전입니다. 오류 제보를 받아 고치고, 고친 이력을 남깁니다.</p></div></div>
<h2>소식</h2><table class="t"><tr><th style="width:120px">날짜</th><th>내용</th></tr>{소식}</table>
<p><a href="{{R}}about/news/">소식 전체 보기</a></p>""" + 소개팝업()
    쪽들["index.html"] = 틀("index.html", "", 본문, "home")


def 표지그림(w, v) -> str:
    """권 PDF의 1면(겉표지)을 작은 JPG로 만든다: content/<저자>/<저작>/cover/<PDF이름>.jpg.
    pdftoppm 이 있으면 없거나 낡은 그림을 새로 만들고, 없으면 저장소에 있는 그림을 그대로 쓴다. 그림 이름(없으면 빈 값)을 돌려준다"""
    f = v.get("pdf")
    if not isinstance(f, str):
        return ""
    원본 = 뿌리 / "content" / w["author"] / w["id"] / "pdf" / f
    그림 = 뿌리 / "content" / w["author"] / w["id"] / "cover" / (Path(f).stem + ".jpg")
    if 원본.exists() and (not 그림.exists() or 그림.stat().st_mtime < 원본.stat().st_mtime) and shutil.which("pdftoppm"):
        그림.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-jpeg", "-jpegopt", "quality=82",
                        "-scale-to-x", "360", "-scale-to-y", "-1", str(원본), str(그림.with_suffix(""))], check=False)
    return 그림.name if 그림.exists() else ""


def 권이름(v) -> tuple:
    """권 제목을 (제목, 덧말)로 나눈다. '시편 주해 1 (시편 1–50편)' → ('시편 주해 1', '시편 1–50편'). '(CO n)' 덧말은 권 표시와 겹치므로 버린다"""
    t = v.get("title", "")
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", t)
    if not m:
        return t, ""
    덧 = "" if re.fullmatch(r"CO \d+", m.group(2)) else m.group(2)
    return m.group(1), 덧


def 권꼬리표(w, v) -> str:
    """카드의 권 표시: CO 권은 'CR 59 (CO 31)', 그 밖은 '1권 · 1547년 바젤판'처럼"""
    if isinstance(v.get("co"), int):   # CO 권(저본 줄이 긴 설명으로 적힌 저작도 포함)
        return f'{권표(v)} (CO {v["co"]})'
    앞 = (권표(v) + " · ") if len(w["volumes"]) > 1 else ""
    return 앞 + w.get("source_short", "")


def 책묶음() -> list:
    """도서 탭 카드 묶음. 번역서는 책 하나에 카드 한 장이다: 한 저작의 여러 권(상·하 포함)을 한 장으로,
    같은 저자의 '청교도 역사 1·2·3'처럼 권마다 따로 된 저작들도 제목 끝 권 번호를 떼어 한 장으로 묶는다.
    연구서(저자 klccl: 시편찬송의 역사, 시편 원문에서 읽다)는 권마다 따로 둔다(사용자 결정 2026-12-23)"""
    def 줄기(t):
        t = re.sub(r"\s*\(CO \d+\)", "", t).strip()
        return re.sub(r"\s*(?:제\s?)?\d{1,2}\s?권?$", "", t).strip(), t
    묶음, 차례 = {}, []
    for w in WORKS:
        if w.get("genre") == "catechisms":
            continue
        if w["author"] == "klccl":
            for v in w["volumes"]:
                k = ("연구", w["id"], v["no"]); 차례.append(k)
                묶음[k] = {"works": [w], "vols": [v], "연구서": True, "title": 권이름(v)[0]}
            continue
        기, 원 = 줄기(w["title"])
        k = (w["author"], 기) if 기 != 원 else (w["author"], "id:" + w["id"])
        if k not in 묶음:
            차례.append(k); 묶음[k] = {"works": [], "vols": [], "연구서": False, "title": 기}
        묶음[k]["works"].append(w)
    out = []
    for k in 차례:
        b = 묶음[k]
        if not b["연구서"]:
            b["works"].sort(key=lambda w: min((v["co"] if isinstance(v.get("co"), int) else v["no"]) for v in w["volumes"]))
            b["vols"] = [v for w in b["works"] for v in w["volumes"]]
        b["권수"] = sum(len({v["no"] for v in w["volumes"]}) for w in b["works"]) if not b["연구서"] else 1
        b["책수"] = len(b["vols"])
        out.append(b)
    return out


def 묶음꼬리표(b) -> str:
    """묶음 카드의 권 표시: 'CO 33–35 · 3권 5책', 'WA 3–4 · 2권', 'CO 8 · 상·하'"""
    w, vs = b["works"][0], b["vols"]
    if b["책수"] == 1:
        return 권꼬리표(w, vs[0])
    co = sorted({v["co"] for v in vs if isinstance(v.get("co"), int)})
    앞 = (f"CO {co[0]}–{co[-1]}" if len(co) > 1 else f"CO {co[0]}") if co else ""
    if not 앞:
        wa = sorted({int(m.group(1)) for x in b["works"] for m in [re.search(r"WA (\d+)", x.get("source_short", ""))] if m})
        앞 = (f"WA {wa[0]}–{wa[-1]}" if len(wa) > 1 else f"WA {wa[0]}") if wa else ""
    if b["권수"] == 1:
        뒤 = T("·".join(v.get("part") or "" for v in vs), f'{b["책수"]} parts')
    else:
        뒤 = T(f'{b["권수"]}권' + (f' {b["책수"]}책' if b["책수"] != b["권수"] else ""), f'{b["권수"]} vols')
    return " · ".join(x for x in (앞, 뒤) if x)


def 성경코드(w) -> str:
    """주석·설교만 다룬 성경 권의 코드를 빈칸으로 이어 돌려준다(예: 'psa'). 다른 갈래는 빈 값"""
    if w.get("genre") not in ("commentaries", "sermons"):
        return ""
    약어 = {b["abbr"]: b["code"] for b in BIBLE["books"]}
    return " ".join(약어[x] for x in w.get("bible", []) if x in 약어)


def 서가쪽():
    """신조를 뺀 모든 저작을 권(PDF)마다 표지 카드로 늘어놓는다. 갈래·시대·원어·저자로 거른다(신조는 신조 탭에만 둔다)"""
    칸 = ""
    도서들 = [w for w in WORKS if w.get("genre") != "catechisms"]
    있는저자 = {w["author"] for w in 도서들}
    # 저자 차례: 종교개혁자(루터, 칼빈)를 앞에, 나머지는 저자 목록의 차례(시대 순)
    저자순 = sorted([x for x in LIB["authors"] if x["id"] in 있는저자],
                 key=lambda x: (0 if x["id"] == "luther" else 1 if x["id"] == "calvin" else 2))
    차례 = {x["id"]: i for i, x in enumerate(저자순)}
    # 책 하나에 카드 한 장(책묶음). 연구서만 권마다 한 장
    def 첫co(b):
        cs = [v["co"] for v in b["vols"] if isinstance(v.get("co"), int)]
        return min(cs) if cs else 9999
    묶음들 = sorted(책묶음(), key=lambda b: (차례[b["works"][0]["author"]], 첫co(b), 도서들.index(b["works"][0]), b["vols"][0]["no"]))
    for b in 묶음들:
        w = b["works"][0]; v = b["vols"][0]
        a = 저자이름[w["author"]]
        성경 = " ".join(sorted({c for x in b["works"] for c in 성경코드(x).split()}))
        # data-v: 원문 기준 권수(상·하로 나눈 것은 한 권), data-n: 이 카드에 든 공개 PDF 파일 수(도서 탭 위의 수는 카드 수가 아니라 PDF 수를 더해 보인다. 홈의 공개권과 같은 셈)
        n = sum(1 for x in b["vols"] if x.get("pdf_url"))
        속성 = (f'href="{{R}}{저작주소(w)}" data-genre="{w.get("genre", "")}" data-era="{a["era"]}" '
              f'data-lang="{e(w.get("lang", ""))}" data-author="{w["author"]}" data-bible="{e(성경)}" data-n="{n}" data-v="{b["권수"]}"')
        머리 = f'<div class="g">{e(a["name"])} · {e(갈래이름.get(w.get("genre"), ""))} · {e(w.get("lang", ""))}</div>'
        if b["연구서"]:
            그림 = 표지그림(w, v); 제목, 덧 = 권이름(v)
        else:   # 묶음 표지(tools/shelf_covers.py 가 PDF 겉표지 꼴로 권 표시 없이 그린 그림)
            그림 = "shelf.jpg" if (뿌리 / "content" / w["author"] / w["id"] / "cover" / "shelf.jpg").exists() else 표지그림(w, v)
            제목 = b["title"]
            덧 = 권이름(v)[1] if b["책수"] == 1 else ""
        if 그림:
            표지 = f'<img src="{{A}}{저작주소(w)}cover/{e(그림)}" alt="" loading="lazy" width="360" height="510">'
        else:   # 표지 그림이 없으면 PDF 겉표지 꼴(저자 색, 금색 이중 테두리)을 CSS로 그린다
            표지 = (f'<div class="fake c-{w["author"]}"><span>{e(a["name"])}</span><b>{e(제목)}</b><i>KLCCL</i></div>')
        칸 += (f'<a class="bk wk" {속성} title="{e(w["summary"])}">{머리}<div class="cv">{표지}</div>'
              f'<div class="vb">{e(묶음꼬리표(b) if not b["연구서"] else 권꼬리표(w, v))}</div>'
              f'<h3>{T(f"「{e(제목)}」", f"<i>{e(제목)}</i>")}</h3>'
              + (f'<div class="sub">{e(덧)}</div>' if 덧 else "") + '</a>')
    def 칩(종류, 목록):
        return (f'<div class="chips" data-filter="{종류}"><button class="btn on" data-v="">{T("전체", "All")}</button>'
                + "".join(f'<button class="btn" data-v="{e(v)}">{e(t)}</button>' for v, t in 목록) + "</div>")
    있는갈래 = {w.get("genre") for w in 도서들}
    있는시대 = {저자이름[w["author"]]["era"] for w in 도서들}
    원어들 = sorted({w.get("lang", "") for w in 도서들 if w.get("lang")})
    def 성경칩(도서들):
        """'성경권별' 단추를 누르면 구약 39권, 신약 27권 칩이 펼쳐진다. 주석·설교가 있는 권은 진하게"""
        있는권 = {c for w in 도서들 for c in 성경코드(w).split()}
        def 줄(약, 이름):
            칩들 = "".join(f'<button class="btn{"" if b["code"] in 있는권 else " none"}" data-v="{b["code"]}">{e(b["name"])}</button>'
                         for b in BIBLE["books"] if b.get("testament_ko", b["testament"]) == 약)
            return f'<span class="bb" hidden>{이름}</span><div class="chips bb" data-filter="bible" hidden>{칩들}</div>'
        return (f'<span></span><div class="chips"><button class="btn on" id="bibleToggle" aria-expanded="false">{T("성경권별 펼쳐보기", "Books of the Bible")}</button></div>'
                + 줄("구약", T("구약", "OT")) + 줄("신약", T("신약", "NT")))
    본문 = (T('<h1>도서</h1><p class="lead">이 도서관에 오른 책입니다(신조는 신조 탭에 따로 둡니다). 표지를 누르면 그 책을 원문과 나란히 읽고 PDF를 내려받을 수 있습니다. 주석과 설교를 성경 책별로 찾으려면 위의 「주석·설교」를 누르십시오.</p>',
              '<h1>Books</h1><p class="lead">The books in this library (the creeds are kept separately under Creeds). Click a cover to read the book alongside the original and download the PDF. The translations are in Korean. To find commentaries and sermons by book of the Bible, choose "Commentaries &amp; Sermons" above.</p>')
          + f'<div class="filters">{성경칩(도서들)}<span>{T("갈래", "Genre")}</span>{칩("genre", [(g["id"], g["name"]) for g in LIB["genres"] if g["id"] in 있는갈래])}'
          f'<span>{T("시대", "Era")}</span>{칩("era", [(x["id"], x["name"]) for x in LIB["eras"] if x["id"] in 있는시대])}'
          f'<span>{T("원어", "Language")}</span>{칩("lang", [(x, x) for x in 원어들])}'
          f'<span>{T("저자", "Author")}</span>{칩("author", [(x["id"], x["name"]) for x in 저자순])}</div>'
          f'<p class="mini" id="count" aria-live="polite"></p><h2 class="sr-only">{T("책 목록", "List of books")}</h2><div class="shelfgrid" id="works">{칸}</div>'
          f'<p class="mini" id="empty" hidden>{T("조건에 맞는 책이 아직 없습니다.", "No books match these filters yet.")}</p>')
    쪽들["books/index.html"] = 틀("books/index.html", T("도서", "Books"), 본문, "books", [("", SITE["name"]), (None, T("도서", "Books"))], 하위="books", 하위목록=도서하위, 넓게=True)


def 성경장쪽(경로: str) -> bool:
    """개역한글판 본문이 실린 장별 쪽(bible/책/장.html)인가"""
    return bool(re.fullmatch(r"bible/[^/]+/\d+\.html", 경로))


def 사이트맵(b: str):
    """sitemap.xml: 검색에 올릴 대표 주소만 싣는다. 넘김 쪽, 내 서재, 영문판 성경 장은 뺀다.
    수정일(lastmod)은 본문이 실제로 바뀐 날만 적는다. 쪽별 본문 해시와 날짜를 catalog/sitemap_state.json 에 남겨 견준다
    (처음 기록할 때는 바뀐 날을 모르므로 비워 둔다)"""
    파일 = 뿌리 / "catalog" / "sitemap_state.json"
    옛 = json.loads(파일.read_text(encoding="utf-8")) if 파일.exists() else {}
    처음 = not 옛
    오늘 = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    새, 글 = {}, ""
    for p, 내용 in 쪽들.items():
        if (p == "404.html" or "mylib/" in p or 'http-equiv="refresh"' in 내용[:600]
                or (p.startswith("en/") and (p[3:] in 본문경로 or 성경장쪽(p[3:])))):
            continue
        알맹이 = 내용[내용.find("<main"):].split('<footer class="foot">')[0]
        글자리 = 알맹이.find('<article class="reader"')
        if 글자리 >= 0:   # 읽기 쪽은 도구 단추가 아니라 글이 바뀌었는지만 본다
            알맹이 = 알맹이[글자리:]
        표 = hashlib.md5(re.sub(r"\?v=\w+", "", 알맹이).encode("utf-8")).hexdigest()[:8]
        날 = 옛[p][1] if p in 옛 and 옛[p][0] == 표 else "" if 처음 else 오늘
        새[p] = [표, 날]
        글 += f"<url><loc>{b}/{p.replace('index.html', '')}</loc>" + (f"<lastmod>{날}</lastmod>" if 날 else "") + "</url>"
    파일.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v)}" for k, v in sorted(새.items())) + "\n}\n", encoding="utf-8")
    (출력 / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{글}</urlset>', encoding="utf-8")


def 연대표(강조: str = "", 시대들: list = None, 모두: bool = False) -> str:
    """시대마다 따로 눈금을 둔 생몰년 막대 도표(HTML만, 스크립트 없음). 강조한 저자는 금색으로.
    모두=True 이면 아직 번역이 없는 저자도 점선 막대로 싣고, split 이 있는 시대는 태어난 해로 나눠 눈금을 따로 둔다"""
    h = '<div class="tl">'
    for 시대 in LIB["eras"]:
        if 시대들 and 시대["id"] not in 시대들:
            continue
        사람 = sorted([a for a in LIB["authors"] if a["era"] == 시대["id"] and (모두 or a["ready"]) and "born" in 저자자세.get(a["id"], {})],
                    key=lambda a: 저자자세[a["id"]]["born"])
        if not 사람:
            continue
        h += f'<div class="tl-era"><div class="tl-head"><b>{e(시대["name"])}</b> <span class="mini">{e(시대["range"])}</span></div>'
        경계 = [-9999] + (시대.get("split", []) if 모두 else []) + [9999]
        묶음들 = [[a for a in 사람 if x <= 저자자세[a["id"]]["born"] < y] for x, y in zip(경계, 경계[1:])]
        for 사람 in [m for m in 묶음들 if m]:
            처음 = min(저자자세[a["id"]]["born"] for a in 사람)
            끝 = max(저자자세[a["id"]]["died"] for a in 사람)
            간격 = 10 if 끝 - 처음 <= 120 else 25 if 끝 - 처음 <= 260 else 50
            시작, 마침 = (처음 // 간격) * 간격, -(-끝 // 간격) * 간격
            if 마침 - 시작 < 간격 * 2:
                마침 = 시작 + 간격 * 2
            자리 = lambda y: (y - 시작) / (마침 - 시작) * 100
            눈금 = "".join(f'<span style="left:{자리(y):.2f}%">{y}</span>' for y in range(시작, 마침 + 1, 간격))
            h += (f'<div class="tl-row tl-axisrow"><span class="tl-name"></span><div class="tl-track tl-axis">{눈금}</div></div>')
            for a in 사람:
                d = 저자자세[a["id"]]
                왼, 폭 = 자리(d["born"]), max(자리(d["died"]) - 자리(d["born"]), 1.5)
                이름칸 = (f'<a class="tl-name" href="{{R}}{a["id"]}/">{e(a["name"])}</a>' if a["ready"]
                       else f'<span class="tl-name" title="{e(a["name"])}">{e(a["name"])}</span>')
                h += (f'<div class="tl-row{" on" if a["id"] == 강조 else ""}{"" if a["ready"] else " tl-soon"}">{이름칸}'
                      f'<div class="tl-track"><span class="tl-bar" style="left:{왼:.2f}%;width:{폭:.2f}%" title="{e(a["name"])} {e(a["life"])}">'
                      f'<span class="tl-life">{e(a["life"])}</span></span></div></div>')
        h += "</div>"
    return h + "</div>"


def 영문명(a) -> str:
    """한국어판 저자 쪽에 함께 적는 영문 이름(검색용). 한국어 이름과 같으면 빈 글"""
    n = EN["authors"].get(a["id"], {}).get("name", "")
    return "" if n == a["name"] else n


def 저자머리(a) -> str:
    """저자 쪽 머리: 초상화(있으면), 자세한 소개, 생애 연표, 같은 시대 저자 도표"""
    d = 저자자세.get(a["id"], {})
    초상 = 뿌리 / "assets" / "authors" / f'{a["id"]}.jpg'
    h = ""
    if 초상.exists():
        h += (f'<figure class="portrait"><img src="{{A}}assets/authors/{a["id"]}.jpg?v={hashlib.md5(초상.read_bytes()).hexdigest()[:8]}" '
              f'alt="{e(a["name"])} 초상" loading="lazy">'
              + (f'<figcaption>{T("이미지", "Image")}: {e(d[T("portrait_note", "portrait_note_en")])}</figcaption>' if d.get(T("portrait_note", "portrait_note_en")) else "") + '</figure>')
    # 초상화는 이름·한 줄 소개의 왼쪽에 나란히 둔다(초상화가 없으면 글만)
    h = (f'<div class="author-head">{h}<div class="author-title">'
         f'<h1>{e(a["name"])} <span class="mini">{e(a["life"])}</span></h1>'
         + (f'<p class="en-name" lang="en">{e(영문명(a))}</p>' if LANG == "ko" and 영문명(a) else "")
         + f'<p class="lead">{e(a["desc"])}</p></div></div>')
    if LANG == "ko" and d.get("bio"):
        h += '<h2>생애</h2>' + "".join(f"<p>{e(문단)}</p>" for 문단 in d["bio"])
    if LANG == "ko" and d.get("events"):
        사람 = "born" in d
        h += (f'<h2>{"생애 연표" if 사람 else "주요 문서 연표"}</h2><table class="t chrono"><tr><th style="width:80px">연도</th>'
              + ('<th style="width:64px">나이</th>' if 사람 else "") + '<th>일</th></tr>')
        for 해, 일 in d["events"]:
            나이 = (f'<td class="mini">{해 - d["born"]}세</td>' if 해 > d["born"] else '<td class="mini"></td>') if 사람 else ""
            h += f'<tr><td><b>{해}</b></td>{나이}<td>{e(일)}</td></tr>'
        h += "</table>"
    if "born" in d:
        h += f'<h2>{T("같은 시대의 저자", "Contemporaries")}</h2>' + 연대표(a["id"], [a["era"]])
    return h


def 저자쪽():
    본문 = T('<h1>저자</h1><p class="lead">교회사의 주요 저자를 시대 순으로 소개합니다. 번역은 저작권 보호 기간이 만료된 저작만 싣습니다. 아직 번역이 없는 저자는 예정으로, 보호 기간이 남아 있을 수 있는 저자는 소개만 싣는다고 표시합니다.</p>',
            '<h1>Authors</h1><p class="lead">Major authors of church history, in chronological order. Only works whose copyright term has expired are translated. Authors with no translations yet are marked as planned; those whose works may still be protected are listed for reference only.</p>')
    본문 += f'<h2>{T("연대표", "Timeline")}</h2><p class="mini">{T("시대마다 눈금을 따로 두었습니다. 이름을 누르면 저자 쪽으로 갑니다. 점선 막대는 아직 번역이 없는 저자입니다.", "Each era has its own scale. Select a name to open the author page. Dashed bars mark authors with no translations yet.")}</p>' + 연대표(모두=True)
    for 시대 in LIB["eras"]:
        # 교회·문서 묶음을 앞에 두고 사람은 태어난 해 차례로 싣는다
        여기 = sorted([a for a in LIB["authors"] if a["era"] == 시대["id"]],
                    key=lambda a: 저자자세.get(a["id"], {}).get("born", 0))
        if not 여기:
            continue
        본문 += f'<h2>{e(시대["name"])} <span class="mini">{e(시대["range"])}</span></h2><div class="cards">'
        for a in 여기:
            저작수 = len([w for w in WORKS if w["author"] == a["id"]])
            머리 = f'<h3>{e(a["name"])} <span class="mini">{e(a["life"])}</span></h3><p>{e(a["desc"])}</p>'
            if a["ready"]:
                본문 += f'<a class="card" href="{{R}}{a["id"]}/">{머리}<span class="mini">{T(f"저작 {저작수}종", f"{저작수} work" + ("" if 저작수 == 1 else "s"))}</span></a>'
            else:
                본문 += f'<div class="card soon">{머리}<span class="mini">{T("저작권 확인 필요 · 소개만", "Copyright to be checked · listing only") if a.get("rights") else T("번역 예정", "Planned")}</span></div>'
        본문 += "</div>"
    쪽들["authors/index.html"] = 틀("authors/index.html", T("저자", "Authors"), 본문, "authors", [("", SITE["name"]), (None, T("저자", "Authors"))])
    # 저자별 쪽
    for a in [x for x in LIB["authors"] if x["ready"]]:
        경로 = f'{a["id"]}/index.html'
        저작 = [w for w in WORKS if w["author"] == a["id"]]
        b = 저자머리(a) + f'<h2>{T("저작", "Works")}</h2>'
        for g in LIB["genres"]:
            여기 = [w for w in 저작 if w.get("genre") == g["id"]]
            if not 여기:
                continue
            b += (f'<h3>{e(g["name"])}</h3><table class="t"><tr><th>{T("저작", "Work")}</th><th style="width:90px">{T("원전", "Source")}</th>'
                  f'<th style="width:230px">{T("진행", "Progress")}</th></tr>')
            for w in 여기:
                it = 저작항목(w)
                제목 = T("「" + e(w["title"]) + "」", e(w["title"]))
                b += (f'<tr><td><a href="{{R}}{저작주소(w)}"><b>{제목}</b></a><br><span class="mini">{e(w["summary"])}</span></td>'
                      f'<td class="mini">{e(원전권(w, None))}</td><td>{막대(it)}<span class="mini">{요약(it)}</span></td></tr>')
            b += "</table>"
        쪽들[경로] = 틀(경로, f'{a["name"]} ({영문명(a).replace(" (", ", ").rstrip(")")})' if LANG == "ko" and 영문명(a) else a["name"], b, "authors", [("", SITE["name"]), ("authors/", T("저자", "Authors")), (None, a["name"])],
                      구조={"@type": "Person", "name": a["name"], "description": a.get("desc", ""),
                            **({"alternateName": 영문명(a)} if LANG == "ko" and 영문명(a) else {}),
                            "url": f'{SITE.get("base_url", "").rstrip("/")}/{"en/" if LANG == "en" else ""}{a["id"]}/'})


def CO진행(vol: int) -> int:
    """해당 CO 권에서 번역이 끝난 단위 수"""
    n = 0
    for w in WORKS:
        for v in w["volumes"]:
            if v["co"] == vol:
                c = 집계(v["items"])
                n += c[1] + c[2] + c[3]
    return n


def 원전쪽():
    b = ('<h1>원전</h1><p class="lead">번역의 저본이 되는 원전 전집입니다. 모든 번역은 이 전집의 권과 쪽수로 원문과 맞대어 있어, 인용과 대조가 쉽습니다.</p>'
         '<div class="box">인용 표기 읽는 법: <b>CO 34:3</b>은 칼빈 전집 제34권 3쪽입니다.</div><div class="cards">')
    for s in LIB["sources"]:
        권 = f", {s['vols']}권" if s.get("vols") else ""
        해 = ", " + e(s["years"]) if s["years"] else ""
        머리 = f'<h3>{e(s["name"])}</h3><p>{e(s["full"])}{해}{권}</p>'
        if s["ready"]:
            시작 = sum(1 for v in CO["volumes"] if CO진행(v["vol"]) > 0) if s["id"] == "co" else 0
            b += f'<a class="card" href="{{R}}sources/{s["id"]}/">{머리}<span class="mini">작업을 시작한 권 {시작}/{s["vols"]}</span></a>'
        else:
            b += f'<div class="card soon">{머리}<span class="mini">예정</span></div>'
    b += "</div>"
    쪽들["sources/index.html"] = 틀("sources/index.html", "원전", b, "sources", [("", SITE["name"]), (None, "원전")])
    CO지도()


def CO지도():
    갈래 = {b["id"]: b["name"] for s in LIB["series"] for b in s["branches"]}
    갈래["reference"] = "참고 자료"
    칸 = ""
    앞설명 = None
    for v in CO["volumes"]:
        설명 = v["note"] if v["note"] != 앞설명 else ""
        앞설명 = v["note"]
        관련 = [(w, vv) for w in WORKS for vv in w["volumes"] if vv["co"] == v["vol"]]
        진행 = ""
        if 관련:
            모두 = [x for _, vv in 관련 for x in vv["items"]]
            진행 = 막대(모두) + f'<span class="mini">{요약(모두)}</span>'
            진행 += "".join(f'<br><a href="{{R}}{저작주소(w)}">{e(vv["title"])}</a>' for w, vv in 관련)
        cls = "cv" + (" on" if 관련 else "") + (" ref" if v["branch"] == "reference" else "")
        칸 += (f'<div class="{cls}"><div class="g">{e(v["group"])} · {e(갈래.get(v["branch"], ""))}</div>'
              f'<div class="n">CO {v["vol"]}</div><div>{e(v["title"])}</div>'
              f'<div class="mini">{e(v["lang"])}{" · " + e(설명) if 설명 else ""}</div>{진행}</div>')
    본문 = f"""<h1>칼빈 전집(CO) 59권 지도</h1>
<p class="lead">CO는 <i>Ioannis Calvini Opera quae supersunt omnia</i>(현존하는 칼빈 저작 전집, 1863–1900)입니다. 칼빈 연구에서 표준으로 인용하는 판본이며 저작권이 없습니다. 이 도서관은 59권 전체를 옮기는 것을 첫 목표로 삼습니다.</p>
<p class="mini">금색 테두리는 작업을 시작한 권입니다. 23–57권의 권별 내용은 조사하면서 채웁니다.</p>
<div class="covol">{칸}</div>"""
    쪽들["sources/co/index.html"] = 틀("sources/co/index.html", "칼빈 전집(CO) 지도", 본문, "sources",
                                    [("", SITE["name"]), ("sources/", "원전"), (None, "칼빈 전집(CO)")])


def 성경쪽():
    """성경 66권: 개역한글판 본문 읽기 + 각 책·장을 다룬 저작 모음"""
    # 장별로 그 장을 다룬 설교·주석을 모은다
    장색인 = {}
    for w in WORKS:
        for n, u in w["units"].items():
            for 책, 장 in 단위장들(w, u):
                장색인.setdefault((책, 장), []).append((w, u))
    # (예전 66권 목록 쪽은 쓰지 않는다. 성경 탭은 펼쳐 읽기 화면만 보인다)

    for b in BIBLE["books"]:
        책 = KRV.get(b["abbr"], {}).get("verses", {})
        장수 = max((int(k.split(":")[0]) for k in 책), default=0)
        글들 = [w for w in WORKS if b["abbr"] in w.get("bible", [])]
        남은것 = e(b["kind"]) + (" (" + e(b["note"]) + ")" if b["note"] else "")
        h = (f'<h1>{e(b["name"])}</h1><p class="lead">'
             + T(f'개역한글판 {장수}장. 칼빈 전집에 남은 것: {남은것}',
                 f'{장수} chapters in the Korean Revised Version. In Calvin\'s collected works: {남은것}') + '</p>')
        if 글들:
            h += f'<h2>{T("이 책을 다룬 저작", "Works on this book")}</h2><ul>' + "".join(
                f'<li><a href="{{R}}{저작주소(w)}">{e(저자이름[w["author"]]["name"])}, {T("「" + e(w["title"]) + "」", "<i>" + e(w["title"]) + "</i>")}</a> '
                f'<span class="mini">{요약(저작항목(w))}</span></li>' for w in 글들) + "</ul>"
        h += f'<h2>{T("장", "Chapters")}</h2><div class="grid">' + "".join(
            f'<a class="cell{" s2" if (b["abbr"], c) in 장색인 else ""}" href="{{R}}bible/{b["code"]}/{c}.html" title="{e(장이름(b["name"], c))}">{c}</a>'
            for c in range(1, 장수 + 1)) + "</div>"
        if 장색인 and any(k[0] == b["abbr"] for k in 장색인):
            h += f'<p class="mini">{T("색이 칠해진 장은 이 도서관에 그 장을 다룬 글이 있습니다.", "Shaded chapters are treated in works in this library.")}</p>'
        경로 = f'bible/{b["code"]}/index.html'
        쪽들[경로] = 틀(경로, b["name"], h, "books", [("", SITE["name"]), ("books/", T("도서", "Books")), ("expositions/", T("주석·설교", "Commentaries & Sermons")), (None, b["name"])])
        for c in range(1, 장수 + 1):
            절들 = sorted((int(k.split(":")[1]), t) for k, t in 책.items() if int(k.split(":")[0]) == c)
            본 = "".join(f'<p class="v" id="v{v}"><sup class="vn">{v}</sup>{e(t)}</p>' for v, t in 절들)
            관련 = 장색인.get((b["abbr"], c), [])
            옆 = ""
            if 관련:
                옆 = f'<h2>{T("이 장을 다룬 글", "Works on this chapter")}</h2><ul>' + "".join(
                    f'<li><a href="{{R}}{단위주소(w, u["no"])}">{e(저자이름[w["author"]]["name"])}, '
                    f'{T("「" + e(w["title"]) + "」", "<i>" + e(w["title"]) + "</i>,")} {e(제(u["no"], w))}</a> '
                    f'<span class="mini">({e(u["ref"])})</span></li>' for w, u in 관련) + "</ul>"
            앞뒤 = '<div class="pager">' + (
                f'<a href="{{R}}bible/{b["code"]}/{c-1}.html"><small>{T("이전 장", "Previous chapter")}</small>{e(장이름(b["name"], c - 1))}</a>' if c > 1 else '<span style="flex:1"></span>') + (
                f'<a class="next" href="{{R}}bible/{b["code"]}/{c+1}.html"><small>{T("다음 장", "Next chapter")}</small>{e(장이름(b["name"], c + 1))}</a>' if c < 장수 else '<span style="flex:1"></span>') + "</div>"
            h = (f'<h1>{e(장이름(b["name"], c))}</h1><p class="mini">{T("성경전서 개역한글판(1961)", "Korean Revised Version (1961), in Korean")} · '
                 f'<a href="{{R}}bible/read/#{b["code"]}/{c}">{T("책으로 펼쳐 읽기", "Open in the book reader")}</a></p>'
                 f'<div class="krvtext" lang="ko">{본}</div>{옆}{앞뒤}')
            경로 = f'bible/{b["code"]}/{c}.html'
            쪽들[경로] = 틀(경로, 장이름(b["name"], c), h, "books",
                          [("", SITE["name"]), ("books/", T("도서", "Books")), ("expositions/", T("주석·설교", "Commentaries & Sermons")), (f'bible/{b["code"]}/', b["name"]), (None, T(f"{c}장", f"Chapter {c}"))],
                          설명=T(f'{b["name"]} {c}장 개역한글판 본문', f'{b["name"]} {c}, Korean Revised Version text'))


def 성경책쪽():
    """책 모양으로 성경 읽기: 본문은 data/krv/<코드>.json 을 불러와 펼친 두 쪽에 흘려 넣는다"""
    목록 = []
    for b in BIBLE["books"]:
        절 = KRV.get(b["abbr"], {}).get("verses", {})
        목록.append({"code": b["code"], "abbr": T(b["abbr"], b["code"].title()), "name": b["name"], "t": b["testament"],
                   "ch": max((int(k.split(":")[0]) for k in 절), default=1)})
    판목록 = "".join(f'<option value="{v["id"]}">{e(v["name"])}</option>' for v in VERSIONS)
    본문 = (f'<div class="reader-bar"><select id="verSel" aria-label="{T("번역본", "Version")}">{판목록}</select>'
          f'<select id="parSel" aria-label="{T("나란히 볼 번역본", "Parallel version")}"><option value="">{T("나란히 보기: 없음", "Parallel: none")}</option>{판목록}</select>'
          f'<select id="bkSel" aria-label="{T("책", "Book")}"></select><select id="chSel" aria-label="{T("장", "Chapter")}"></select>'
          f'<div class="seg"><button class="btn" id="fsMinus">{T("가−", "A−")}</button><button class="btn" id="fsPlus">{T("가+", "A+")}</button></div>'
          f'<select id="coverSel" aria-label="{T("표지 색", "Cover color")}"></select><button class="btn" id="markBtn">{T("책갈피로 가기", "Go to bookmark")}</button>'
          f'<span class="mini">{T("절을 누르면 책갈피, 키보드 ←→나 화면 밀기로 쪽을 넘깁니다.", "Click a verse to bookmark it; turn pages with the ← → keys or by swiping.")}</span>'
          f'<button class="btn fs-btn" id="bkFsBtn" aria-pressed="false" data-on="{T("전체화면", "Full screen")}" data-off="{T("전체화면 끝", "Exit full screen")}">{T("전체화면", "Full screen")}</button></div>'
          f'<div class="bookwrap"><div class="tabs ot" id="tabsOT"></div><div class="tabs nt" id="tabsNT"></div>'
          f'<button class="turn prev" id="prevBtn" aria-label="{T("앞 쪽", "Previous page")}">‹</button><button class="turn next" id="nextBtn" aria-label="{T("다음 쪽", "Next page")}">›</button>'
          f'<div class="pages"><div class="runhead" id="runhead"></div><div id="viewport"><div id="flow"></div></div><div class="pageno" id="pageno"></div>'
          f'<button class="fs-exit" id="bkFsExit" type="button" aria-label="{T("전체화면 끝", "Exit full screen")}">{T("전체화면 끝", "Exit")}</button></div></div>'
          f'<script>window.KLCCL_BOOKLIST={json.dumps(목록, ensure_ascii=False)};window.KLCCL_VERSIONS={json.dumps(VERSIONS, ensure_ascii=False)};'
          + ("window.KLCCL_DEFAULT_PAR='kjv';" if LANG == "en" else "") +
          f'</script><script src="{{A}}assets/reader.js?v={판표("reader.js")}" defer></script>')
    for 경로 in ("bible/index.html", "bible/read/index.html"):   # 예전 주소(bible/read/)도 그대로 열리게
        h = 틀(경로, T("성경", "Bible"), f'<h1 class="sr-only">{T("성경 읽기", "Read the Bible")}</h1>' + 본문, "bible")
        # 책 화면은 넓게 쓰도록 본문 여백 틀을 걷어 낸다
        h = h.replace('<div class="layout single"><main ', '<div class="layout single wide"><main ').replace('<div class="page">', '<div>', 1)
        쪽들[경로] = h


def 강해쪽():
    """주석·설교: 번역된 저작 카드 + 성경 책별 찾기(번역이 있는 책만 진하게)"""
    강해 = [w for w in WORKS if w.get("genre") in ("sermons", "commentaries")]
    카드 = "".join(
        f'<a class="card" href="{{R}}{저작주소(w)}"><h3>{T("「" + e(w["title"]) + "」", "<i>" + e(w["title"]) + "</i>")}</h3>'
        f'<p>{e(저자이름[w["author"]]["name"])} · {e(갈래이름.get(w["genre"], ""))}</p>'
        f'{막대(저작항목(w))}<span class="mini">{요약(저작항목(w))}</span></a>' for w in 강해)
    본문 = (T('<h1>주석·설교</h1><p class="lead">번역된 주석과 설교입니다. 성경 책으로 찾으려면 아래에서 책을 고르십시오.</p>',
              '<h1>Commentaries &amp; Sermons</h1><p class="lead">The translated commentaries and sermons (in Korean, with the original). To find them by book of the Bible, choose a book below.</p>')
          + f'<h2 class="sr-only">{T("번역된 주석과 설교", "Translated commentaries and sermons")}</h2><div class="cards">{카드}</div><h2>{T("성경 책별로 찾기", "Find by book of the Bible")}</h2>')
    for 약 in ("구약", "신약"):
        칸 = ""
        for b in [x for x in BIBLE["books"] if x["testament"] == 약]:
            있음 = any(b["abbr"] in w.get("bible", []) for w in 강해)
            칸 += (f'<a class="bkmini on" href="{{R}}bible/{b["code"]}/">{e(b["name"])}</a>' if 있음
                  else f'<span class="bkmini">{e(b["name"])}</span>')
        본문 += f'<h3 class="testament">{T(약, "Old Testament" if 약 == "구약" else "New Testament")}</h3><div class="bkminis">{칸}</div>'
    본문 += f'<p class="mini">{T("진한 책에 번역된 주석·설교가 있습니다. 번역이 늘면 차례로 진해집니다.", "Highlighted books have translated commentaries or sermons. More will be highlighted as translations are added.")}</p>'
    쪽들["expositions/index.html"] = 틀("expositions/index.html", T("주석·설교", "Commentaries & Sermons"), 본문, "books",
                                     [("", SITE["name"]), ("books/", T("도서", "Books")), (None, T("주석·설교", "Commentaries & Sermons"))],
                                     하위="expositions", 하위목록=도서하위)


def 신조쪽():
    """신조: 공개된 신조 저작 카드 + catalog/creeds.json 의 실을 문서 목록(공개된 편은 링크, 나머지는 예정)"""
    글들 = [w for w in WORKS if w.get("genre") == "catechisms"]
    # 신조마다 표지 그림(content/<저자>/<저작>/cover/creed.jpg) 카드. PDF 단추는 아직 링크 없이 둔다(준비 중)
    def 신조카드(w):
        a = 저자이름[w["author"]]
        그림 = 뿌리 / "content" / w["author"] / w["id"] / "cover" / "creed.jpg"
        표지 = (f'<img src="{{A}}{저작주소(w)}cover/creed.jpg" alt="" loading="lazy" width="360" height="510">' if 그림.exists()
              else f'<div class="fake c-{w["author"]}"><span>{e(a["name"])}</span><b>{e(w["title"])}</b><i>KLCCL</i></div>')
        return (f'<div class="bk cr"><a href="{{R}}{저작주소(w)}" title="{e(w["summary"])}">'
                f'<div class="g">{e(a["name"])} · {e(w.get("lang", ""))}</div><div class="cv">{표지}</div>'
                f'<div class="vb">{e(w.get("source_short", ""))}</div>'
                f'<h3>{T("「" + e(w["title"]) + "」", "<i>" + e(w["title"]) + "</i>")}</h3></a>'
                f'<span class="btn pdfx" aria-disabled="true" title="{T("PDF 준비 중", "PDF coming soon")}">PDF</span></div>')
    카드 = "".join(신조카드(w) for w in 글들)
    본문 = T('<h1>신조</h1><p class="lead">교회가 고백해 온 신경과 신앙고백, 요리문답입니다. 공유 저작물 판본의 원문과 AI 번역을 조항 단위로 나란히 놓아, 누구나 원문을 확인할 수 있게 합니다. 번역문은 CC0입니다.</p>',
             '<h1>Creeds</h1><p class="lead">The creeds, confessions, and catechisms the church has confessed. The AI translation is set article by article beside the original text from public-domain editions, so that anyone can check the original. The translations are released under CC0.</p>')
    for 책 in [w for w in WORKS if w.get("collection")]:
        pdf = next((v for v in 책["volumes"] if isinstance(v.get("pdf"), str)), None)
        본문 += (f'<div class="box"><b>{T("한 권으로 읽기", "Read as one volume")}: <a href="{{R}}{저작주소(책)}">{T("「" + e(책["title"]) + "」", "<i>" + e(책["title"]) + "</i>")}</a></b>'
                 f'<br><span class="mini">{e(책["summary"])}</span>'
                 + (f'<br>{PDF링크(책, pdf)}' if pdf else "") + '</div>')
    if 카드:
        본문 += f'<h2 class="sr-only">{T("신조 목록", "List of creeds")}</h2><div class="shelfgrid">{카드}</div>'
    저작별 = {f'{w["author_dir"]}/{w["id"]}': w for w in WORKS}
    목록 = json.loads((뿌리 / "catalog" / "creeds.json").read_text(encoding="utf-8"))["groups"]
    본문 += f'<h2>{T("실을 문서", "Documents in this collection")}</h2>'
    for g in 목록:
        줄 = ""
        for x in g["items"]:
            w = 저작별.get(x.get("work", ""))
            있음 = w is not None and x.get("no") in w["units"]
            이름 = T(x["title"], x.get("en", x["title"]))
            제목칸 = f'<a href="{{R}}{단위주소(w, x["no"])}">{e(이름)}</a>' if 있음 else e(이름)
            상태 = (f'<span class="tag">{T("대역", "Parallel")}</span>' if 있음 and w["units"][x["no"]]["orig"]
                  else (f'<span class="tag">{T("한국어", "Korean")}</span>' if 있음 else f'<span class="mini">{T("예정", "Planned")}</span>'))
            줄 += f'<tr><td>{제목칸}</td><td>{e(T(x["year"], x.get("en_year", x["year"])))}</td><td>{e(T(x["lang"], x.get("en_lang", x["lang"])))}</td><td>{e(T(x["source"], x.get("en_source", x["source"])))}</td><td>{상태}</td></tr>'
        본문 += (f'<h3>{e(T(g["name"], g.get("en", g["name"])))}</h3><table class="t"><tr><th>{T("문서", "Document")}</th><th style="width:110px">{T("연도", "Year")}</th>'
                 f'<th style="width:150px">{T("원어", "Language")}</th><th style="width:170px">{T("저본", "Source edition")}</th><th style="width:70px">{T("상태", "Status")}</th></tr>{줄}</table>')
    본문 += T('<p class="mini">저본은 Schaff, <i>The Creeds of Christendom</i>(1877, 1919년 4판), Niemeyer, <i>Collectio confessionum</i>(1840), Müller, <i>Die Bekenntnisschriften der reformierten Kirche</i>(1903), 칼빈 전집(CO), 멜란히톤 전집(CR), 웨스트민스터 문서 초판처럼 저작권 보호 기간이 만료된 판본만 씁니다. 저작권이 있는 기존 한국어 번역은 참고하지 않고 원문에서 새로 옮깁니다.</p>',
              '<p class="mini">Only public-domain editions are used: Schaff, <i>The Creeds of Christendom</i> (1877; 4th ed. 1919), Niemeyer, <i>Collectio confessionum</i> (1840), Müller, <i>Die Bekenntnisschriften der reformierten Kirche</i> (1903), Calvin\'s collected works (CO), Melanchthon\'s collected works (CR), and the first editions of the Westminster documents. Existing Korean translations under copyright are not consulted; everything is translated afresh from the original.</p>')
    쪽들["creeds/index.html"] = 틀("creeds/index.html", T("신조", "Creeds"), 본문, "creeds",
                                [("", SITE["name"]), (None, T("신조", "Creeds"))],
                                설명=T("신경과 신앙고백, 요리문답을 원문과 한국어 번역으로 나란히 읽습니다.", "Creeds, confessions, and catechisms in Korean translation side by side with the original."))


PSALTER_DIR = 뿌리 / "content" / "psalter" / "genevan"
PSALTER = (json.loads((PSALTER_DIR / "psalter.json").read_text(encoding="utf-8"))["psalms"]
           if (PSALTER_DIR / "psalter.json").exists() else [])
# 낱장 악보 PDF는 Dropbox 공유 링크로 낸다: pdf_links.json = {"ps001": "https://…&raw=1", …}
# 원본 PDF와 MusicXML은 PC의 G_시편찬송\G001_제네바시편가_악보\G001_20_원고 에만 둔다
PSALTER_PDF = (json.loads((PSALTER_DIR / "pdf_links.json").read_text(encoding="utf-8"))
               if (PSALTER_DIR / "pdf_links.json").exists() else {})


def 절구성(글: str) -> dict:
    """'1절=1~3절, 2절=4~5절 앞' 같은 메모를 {가사 절: '시편 1~3절'} 로 푼다"""
    결과 = {}
    # '1(성경 1~3), 2(4~6)' 또는 '1절(성경 1~3), 2절(4~6)' 꼴
    괄호 = re.findall(r"(?:^|[,=]\s*)(\d+)절?\s*\((?:성경\s*)?([^)]*)\)", 글)
    if len(괄호) >= 2:
        return {int(k): v.strip() + "절" for k, v in 괄호}
    for 조각 in re.sub(r"\([^)]*\)", "", 글).split(","):
        m = re.match(r"\s*(\d+)절\s*=\s*(.+?)\s*$", 조각)
        if m:
            결과[int(m.group(1))] = m.group(2)
    return 결과


def 시편찬송쪽():
    """시편찬송: 한국어 제네바 시편가 186장(악보 PDF, 가사)과 개역한글 시편"""
    시편 = next(b for b in BIBLE["books"] if b["abbr"] == "시")
    칸 = "".join(f'<a class="cell" href="{{R}}bible/{시편["code"]}/{n}.html" title="{T(f"시편 {n}편 (개역한글판)", f"Psalm {n} (Korean Revised Version)")}">{n}</a>' for n in range(1, 151))
    상태 = T("공개(CC0)", "Published (CC0)") if PSALTER else T("예정", "Planned")
    if LANG == "en":
        본문 = """<h1>Psalter</h1><p class="lead">The churches of the Reformation put the psalms into meter so that the whole congregation could sing them together. The Genevan Psalter (1562), completed in Calvin's church in Geneva, is the foremost example.</p>"""
        싣는것 = f"""<h2>Contents</h2><table class="t"><tr><th style="width:190px">Material</th><th>Description</th><th style="width:150px">Status</th></tr>
<tr><td>Korean Genevan Psalter</td><td>All 150 psalms: the Genevan tunes (1539–1562) with Claude Goudimel's four-part harmonizations (1564), set to Korean lyrics adapted in meter from the psalms of the Korean Revised Version. A score PDF can be downloaded for every tune</td><td>{상태}</td></tr>
<tr><td>Original Genevan Psalter</td><td>The French metrical psalms of Marot and Beza (16th century, public domain)</td><td>Planned</td></tr>
<tr><td>Calvin's preface</td><td>Calvin's preface to the psalter (1542, 1543)</td><td>Planned</td></tr>
<tr><td>Psalm texts</td><td>The 150 psalms of the Korean Revised Version (read from each tune page or from the Bible menu)</td><td>Published</td></tr></table>
<div class="box">Most Korean psalm and hymn lyrics and arrangements used in churches today are still under copyright, so they are not included. This library includes only public-domain material such as the sixteenth-century texts and tunes, and newly translates the Korean lyrics and releases them without conditions. The melodies and harmonies were transcribed from the scores published at genevanpsalter.com; the Korean lyrics and the edited scores are released under CC0.</div>"""
    else:
        본문 = f"""<h1>시편찬송</h1><p class="lead">종교개혁 교회는 시편을 운율로 옮겨 회중이 함께 불렀습니다. 칼빈의 제네바 교회에서 완성된 「제네바 시편가」(1562)가 그 대표입니다.</p>"""
        싣는것 = f"""<h2>싣는 것</h2><table class="t"><tr><th style="width:190px">자료</th><th>내용</th><th style="width:150px">상태</th></tr>
<tr><td>한국어 제네바 시편가</td><td>제네바 곡조(1539–1562)와 클로드 구디멜의 4성부 화성(1564)에 개역한글판 시편을 운율에 맞게 편역한 가사를 붙인 186장(시편 150편). 곡마다 악보 PDF를 내려받을 수 있습니다</td><td>{상태}</td></tr>
<tr><td>제네바 시편가 원문</td><td>마로와 베자의 프랑스어 운율 시편(16세기, 공유 저작물)</td><td>예정</td></tr>
<tr><td>칼빈의 서문</td><td>시편가에 붙인 칼빈의 서문(1542·1543)</td><td>예정</td></tr>
<tr><td>시편 본문</td><td>개역한글판 시편 150편 (곡별 쪽과 성경 메뉴에서 읽기)</td><td>공개</td></tr></table>
<div class="box">오늘날 교회에서 쓰는 한국어 시편찬송가와 찬송가 가사·편곡은 대부분 저작권이 살아 있어 싣지 않습니다. 이 도서관은 16세기 원문과 곡조처럼 공유 저작물인 것만 싣고, 한국어 가사는 새로 옮겨 조건 없이 공개합니다. 선율과 화성은 genevanpsalter.com에 공개된 악보를 옮겼고, 한국어 가사와 편집 악보는 CC0로 공개합니다.</div>"""
    # 곡 목록: 긴 시편은 뜻의 단락에 따라 A, B, C … 여러 곡으로 나눈다(psalter.json 의 parts)
    곡들 = []
    for p in PSALTER:
        if p.get("parts"):
            for q in p["parts"]:
                곡들.append({"p": p, "id": q["id"], "이름": T(f'시편 {p["n"]}편 {q["label"]}', f'Psalm {p["n"]}{q["label"]}'), "표": f'{p["n"]}{q["label"]}',
                           "시작": q["start"], "절": p["verses"][q["start"]:q["start"] + q["count"]], "형제": p["parts"]})
        else:
            곡들.append({"p": p, "id": f'{p["n"]:03d}', "이름": T(f'시편 {p["n"]}편', f'Psalm {p["n"]}'), "표": str(p["n"]),
                       "시작": 0, "절": p["verses"], "형제": None})
    # 전곡 합본 PDF: 도서 「제네바 시편가」(content/klccl/genevan-psalter, tools/psalter_book.py 로 만든 책 꼴)
    합본 = next((w for w in WORKS if w["author"] == "klccl" and w["id"] == "genevan-psalter"), None)
    if 합본 and 합본["volumes"][0].get("pdf"):
        본문 += (f'<p><a class="btn dl" href="{합본["volumes"][0].get("pdf_url") or "{A}" + 저작주소(합본) + "pdf/" + 합본["volumes"][0]["pdf"]}" download>'
                 f'{T("전곡 합본 PDF 내려받기 (186장, 책 꼴)", "Complete psalter PDF (186 tunes, book format)")}</a> '
                 f'<a class="btn" href="{{R}}{저작주소(합본)}">{T("도서로 읽기", "Read as a book")}</a></p>')
    if PSALTER:
        격자 = "".join(f'<a class="cell" href="{{R}}psalter/{g["id"]}.html" title="{g["이름"]} · {e(g["p"]["tune"])}">{g["표"]}</a>' for g in 곡들)
        본문 += T(f"""<h2>한국어 제네바 시편가 186장 (시편 150편)</h2>
<p class="mini">번호를 누르면 악보와 가사가 열립니다. 절이 많은 긴 시편은 뜻의 단락을 따라 A, B, C …로 나누어 한 곡씩 실었습니다. 가사는 개역한글판(1961) 시편을 곡조의 음절 수에 맞게 옮긴 편역입니다(CC0). 악보에는 빠르기와 도돌이표를 표시하지 않았으니 가사 줄 수만큼 절을 되풀이해 부릅니다.</p>
<div class="grid">{격자}</div>""", f"""<h2>Korean Genevan Psalter, 186 tunes (150 psalms)</h2>
<p class="mini">Click a number to open the score and lyrics. Long psalms with many stanzas are divided into tunes A, B, C … following their sense units. The Korean lyrics (CC0) are an adaptation of the psalms of the Korean Revised Version (1961), fitted to the syllable counts of the tunes. The scores show no tempo or repeat signs; repeat the tune for as many stanzas as there are lines of lyrics.</p>
<div class="grid">{격자}</div>""")
    else:
        본문 += f"""<h2>{T("시편 150편 (개역한글판)", "The 150 Psalms (Korean Revised Version)")}</h2><div class="grid">{칸}</div>"""
    본문 += 싣는것
    쪽들["psalter/index.html"] = 틀("psalter/index.html", T("시편찬송", "Psalter"), 본문, "psalter", [("", SITE["name"]), (None, T("시편찬송", "Psalter"))])
    for i, g in enumerate(곡들):
        p, gid, n = g["p"], g["id"], g["p"]["n"]
        구성 = 절구성(p.get("plan", ""))
        절들 = "".join(
            f'<div style="margin:0 0 14px"><b>{T(f"{k}절", f"Stanza {k}")}</b>'
            + (f' <span class="mini">({T("시편 ", "Ps. ")}{e(구성[k + g["시작"]])})</span>' if k + g["시작"] in 구성 else "")
            + '<br>' + "<br>".join(e(x) for x in v) + "</div>"
            for k, v in enumerate(g["절"], 1))
        쪽수 = len(list((PSALTER_DIR / "img").glob(f"ps{gid}-*.png")))
        악보 = "".join(f'<img src="{{A}}psalter/img/ps{gid}-{k}.png" alt="{g["이름"]} {T("악보", "score, page")} {k}{T("쪽", "")}" loading="{"eager" if k == 1 else "lazy"}" '
                      f'style="width:100%;max-width:820px;display:block;margin:0 auto 12px;background:#fff;border:1px solid var(--line);border-radius:6px">'
                      for k in range(1, 쪽수 + 1))
        음원 = PSALTER_DIR / "mp3" / f"ps{gid}.mp3"
        재생, 멈춤 = T("반주 재생", "Play accompaniment"), T("반주 멈춤", "Stop accompaniment")
        반주 = (f'<button class="btn" onclick="var a=document.getElementById(\'acc\');if(a.paused){{a.play();this.textContent=\'{멈춤}\'}}else{{a.pause();this.textContent=\'{재생}\'}}">{재생}</button>'
                f'<audio id="acc" preload="none" src="{{A}}psalter/mp3/ps{gid}.mp3"></audio>') if 음원.exists() else \
               f'<span class="btn" style="opacity:.45;cursor:default" title="{T("반주 음원은 준비 중입니다", "The accompaniment audio is in preparation")}">{T("반주 재생(준비 중)", "Accompaniment (in preparation)")}</span>'
        앞 = f'<a class="btn" href="{곡들[i-1]["id"]}.html">← {곡들[i-1]["이름"]}</a> ' if i > 0 else ""
        뒤 = f'<a class="btn" href="{곡들[i+1]["id"]}.html">{곡들[i+1]["이름"]} →</a>' if i < len(곡들) - 1 else ""
        나눔 = ""
        if g["형제"]:
            단추들 = " ".join((f'<b>{q["label"]}</b>' if q["id"] == gid else f'<a href="{q["id"]}.html">{q["label"]}</a>') for q in g["형제"])
            처음, 끝 = g["시작"] + 1, g["시작"] + len(g["절"])
            나눔 = T(f'<p class="mini">시편 {n}편은 {len(g["형제"])}곡으로 나누어 실었습니다: {단추들} · 이 곡은 시편 {n}편 가사의 {처음}~{끝}번째 절입니다.</p>',
                     f'<p class="mini">Psalm {n} is divided into {len(g["형제"])} tunes: {단추들} · This tune contains stanzas {처음}–{끝} of the Psalm {n} lyrics.</p>')
        if LANG == "en":
            소개 = (f'<p class="lead">{e(p["tune"])} · {e(p["meter"])}</p>'
                  + (f'<p class="mini">English title: {e(re.sub(r"(?<![A-Za-z])L(?![A-Za-z])", "LORD", p["title_en"]))}</p>' if p.get("title_en") else "")
                  + f'<p class="mini">Tune: {e(p["music"])} · Harmony: {e(p["harm"])} · Lyrics: Korean adaptation of Psalm {n} from the Korean Revised Version '
                  f'(CC0) · {len(g["절"])} stanza{"" if len(g["절"]) == 1 else "s"}</p>')
        else:
            소개 = (f'<p class="lead">{e(p["tune"])} · {e(p["meter"])}</p>'
                  f'<p class="mini">곡조: {e(p["music"])} · 화성: {e(p["harm"])} · 가사: 개역한글판 시편 {n}편 편역(CC0) · {len(g["절"])}절</p>')
        본문 = f"""<h1>{g["이름"]}</h1>
{소개}{나눔}
<p><a class="btn dl" href="{PSALTER_PDF.get(f"ps{gid}") or "{A}psalter/pdf/ps" + gid + ".pdf"}">{T("악보 PDF", "Score PDF")}</a>
<a class="btn" href="{{R}}bible/{시편["code"]}/{n}.html">{T(f"개역한글 시편 {n}편 읽기", f"Read Psalm {n} (Korean Revised Version)")}</a></p>
<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin:28px 0 14px;padding-bottom:8px"><h2 style="margin:0;border:0;padding:0">{T("악보", "Score")}</h2>
<span style="display:flex;gap:6px;flex-wrap:wrap">{앞}<a class="btn" href="./">{T("목록", "List")}</a>{반주}{뒤}</span></div>{악보}
<h2>{T("가사", "Lyrics (Korean)")}</h2><div lang="ko" style="font-family:var(--serif);font-size:17px;line-height:1.9">{절들}</div>
"""
        쪽들[f"psalter/{gid}.html"] = 틀(f"psalter/{gid}.html", T(f'{g["이름"]} · 한국어 제네바 시편가', f'{g["이름"]} · Korean Genevan Psalter'), 본문, "psalter",
                                      [("", SITE["name"]), ("psalter/", T("시편찬송", "Psalter")), (None, g["이름"])],
                                      설명=T(f'한국어 제네바 시편가 {g["이름"]}: {p["tune"]} 곡조의 악보 PDF, 가사',
                                            f'Korean Genevan Psalter, {g["이름"]}: score PDF and Korean lyrics for the tune {p["tune"]}'))
    # 나누기 전 주소(예: psalter/119.html)는 첫 곡으로 넘긴다
    for p in PSALTER:
        if p.get("parts"):
            첫, 표, 라 = p["parts"][0]["id"], p["n"], p["parts"][0]["label"]
            제목 = T(f"시편 {표}편", f"Psalm {표}")
            이동 = T(f"시편 {표}편 {라}로 이동", f"Go to Psalm {표}{라}")
            쪽들[f'psalter/{표:03d}.html'] = (f'<!DOCTYPE html><html lang="{T("ko", "en")}"><head><meta charset="utf-8">'
                f'<meta http-equiv="refresh" content="0; url={첫}.html"><link rel="canonical" href="{SITE.get("base_url", "").rstrip("/")}/{T("", "en/")}psalter/{첫}.html"><title>{제목}</title></head>'
                f'<body><a href="{첫}.html">{이동}</a></body></html>')


# ------------------------------------------------------------------
# 칼럼(게시판): content/columns/NNN.md
#   머리 #번호/#제목/#분류/#글쓴이/#요약(/#고지). #날짜는 적어도 화면에 보이지 않는다, --- 아래 본문.
#   본문은 간단한 마크다운: ## 소제목, ### 작은 소제목, > 인용 상자, | 표 |, - 목록, 1. 번호 목록, **굵게**, 빈 줄로 문단 나눔
# ------------------------------------------------------------------
COLUMN_DIR = 뿌리 / "content" / "columns"


def 칼럼파일(f: Path) -> dict:
    머리, 몸 = f.read_text(encoding="utf-8").split("\n---\n", 1)
    정보 = {}
    for 줄 in 머리.splitlines():
        if 줄.startswith("#") and ":" in 줄:
            k, v = 줄[1:].split(":", 1)
            정보[k.strip()] = v.strip()
    return {"no": int(정보.get("번호", f.name.split(".")[0])), "title": 정보["제목"], "cat": 정보.get("분류", ""),
            "date": 정보.get("날짜", ""), "by": 정보.get("글쓴이", SITE["name"]), "summary": 정보.get("요약", ""),
            "notice": 정보.get("고지", ""), "body": 몸.strip()}


def 칼럼읽기() -> list:
    """NNN.md 는 한국어판, 같은 번호의 NNN.en.md 가 있으면 영문판(/en/)에 그 글을 쓴다"""
    글들 = []
    for f in sorted(COLUMN_DIR.glob("*.md")) if COLUMN_DIR.exists() else []:
        if f.name.endswith(".en.md"):
            continue
        c = 칼럼파일(f)
        영문 = f.with_name(f.name[:-3] + ".en.md")
        c["en"] = 칼럼파일(영문) if 영문.exists() else None
        글들.append(c)
    return sorted(글들, key=lambda c: c["no"])


COLUMNS = 칼럼읽기()


def 칼럼목록() -> list:
    """지금 만드는 언어의 칼럼 목록. 영문판에 영어 글이 없으면 한국어 글을 그대로 쓴다"""
    return [(c["en"] or c) if LANG == "en" else c for c in COLUMNS]


def 간단마크다운(글: str) -> str:
    """칼럼 본문을 HTML로: 소제목, 목록, 굵게, 문단. 곧은 따옴표는 둥근 따옴표로 바꾼다"""
    def 줄글(t):
        t = html.escape(둥근따옴표(t), quote=False)
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    결과 = []
    for 덩이 in [x.strip() for x in re.split(r"\n\s*\n", 글) if x.strip()]:
        줄들 = 덩이.splitlines()
        if all(x.strip().startswith("|") for x in 줄들) and len(줄들) >= 2:   # 표: 첫 줄은 머리, 구분선(|---|)은 건너뜀
            칸 = lambda x: [c.strip() for c in x.strip().strip("|").split("|")]
            행들 = [칸(x) for x in 줄들 if not re.match(r"^\|?\s*:?-{3,}", x.strip())]
            머리줄 = "".join(f"<th>{줄글(c)}</th>" for c in 행들[0])
            몸줄 = "".join("<tr>" + "".join(f"<td>{줄글(c)}</td>" for c in r) + "</tr>" for r in 행들[1:])
            결과.append(f'<table class="t"><tr>{머리줄}</tr>{몸줄}</table>')
        elif 덩이.startswith("> "):   # 인용 상자: 줄마다 한 문단
            결과.append('<div class="box">' + "".join(f"<p>{줄글(x[2:].strip())}</p>" for x in 줄들) + "</div>")
        elif 덩이.startswith("### "):
            결과.append(f"<h3>{줄글(덩이[4:])}</h3>")
        elif 덩이.startswith("## "):
            결과.append(f"<h2>{줄글(덩이[3:])}</h2>")
        elif all(x.startswith("- ") for x in 줄들):
            결과.append("<ul>" + "".join(f"<li>{줄글(x[2:])}</li>" for x in 줄들) + "</ul>")
        elif all(re.match(r"^\d+\. ", x) for x in 줄들):
            결과.append("<ol>" + "".join(f"<li>{줄글(re.sub(r'^\d+\. ', '', x))}</li>" for x in 줄들) + "</ol>")
        else:
            결과.append(f"<p>{줄글(' '.join(줄들))}</p>")
    return "\n".join(결과)


def 칼럼쪽():
    """칼럼 게시판: 목록(columns/index.html)과 글마다 한 쪽(columns/NNN.html). 글은 한국어로만 싣는다"""
    빵 = [("", SITE["name"]), ("columns/", T("칼럼", "Columns"))]
    COLUMNS = 칼럼목록()
    # 목록: 분류 버튼(제목 옆), 제목·내용 찾기, 한 쪽에 10개씩 나누어 보기(쪽 번호는 아래). 자바스크립트가 없으면 전체 목록이 그대로 보인다
    분류들 = []
    for c in reversed(COLUMNS):
        if c["cat"] and c["cat"] not in 분류들:
            분류들.append(c["cat"])
    줄 = "".join(f'<tr class="crow" data-no="{c["no"]}" data-cat="{e(c["cat"])}"><td class="mini">{c["no"]}</td><td><a href="{{R}}columns/{c["no"]:03d}.html">{e(c["title"])}</a>'
                + (f'<div class="mini">{e(c["summary"])}</div>' if c["summary"] else "")
                + f'<div class="mini bm">{e(c["cat"])}</div>'
                + f'</td><td class="mini bc">{e(c["cat"])}</td></tr>'
                for c in reversed(COLUMNS))

    def 찾기글(c):
        """제목·요약·본문(끝의 인용 부록은 뺌)을 찾기용 평문으로"""
        몸 = re.split(r"\n## (인용한|The Confessions)", c["body"])[0]
        몸 = re.sub(r"[#>*|`\-]+", " ", 몸)
        return re.sub(r"\s+", " ", f'{c["title"]} {c["summary"]} {몸}').strip().lower()
    찾기자료 = {c["no"]: 찾기글(c) for c in COLUMNS}
    분류단추 = (f'<button type="button" class="btn on" data-cat="">{T("전체", "All")}</button>'
              + "".join(f'<button type="button" class="btn" data-cat="{e(k)}">{e(k)}</button>' for k in 분류들))
    머리 = (f'<div class="colhead"><h1>{T("칼럼", "Columns")}</h1><div class="chips colcats">{분류단추}</div></div>'
          + T('<p class="lead">개혁파 신앙으로 삶과 가정, 교회 생활의 물음을 다루는 글입니다.</p>',
              '<p class="lead">Short essays on questions of life, family, and church from the Reformed faith.</p>')
          + f'<div class="colsearch"><input type="search" id="colq" placeholder="{T("제목이나 내용으로 찾기", "Search titles and text")}" '
            f'aria-label="{T("칼럼 찾기", "Search columns")}"><span class="mini" id="colcount"></span></div>')
    스크립트 = (f'<script>window.KLCCL_COLTEXT={json.dumps(찾기자료, ensure_ascii=False)};</script>'
             '<script>(function(){var rows=[].slice.call(document.querySelectorAll("tr.crow")),T=window.KLCCL_COLTEXT||{},'
             'q=document.getElementById("colq"),cnt=document.getElementById("colcount"),pg=document.getElementById("colpages"),'
             'btns=[].slice.call(document.querySelectorAll(".colcats .btn")),cat="",page=1,N=10;'
             'function hit(r){var t=(T[r.dataset.no]||"");if(cat&&r.dataset.cat!==cat)return false;'
             'var w=(q.value||"").toLowerCase().trim().split(/\\s+/).filter(Boolean);for(var i=0;i<w.length;i++){if(t.indexOf(w[i])<0)return false}return true}'
             'function draw(){var ok=rows.filter(hit),n=Math.max(1,Math.ceil(ok.length/N));if(page>n)page=n;'
             'rows.forEach(function(r){r.style.display="none"});ok.slice((page-1)*N,page*N).forEach(function(r){r.style.display=""});'
             + T('cnt.textContent=ok.length+"편";', 'cnt.textContent=ok.length+(ok.length===1?" essay":" essays");') +
             'var h="";if(n>1){for(var i=1;i<=n;i++)h+=\'<button type="button" class="btn\'+(i===page?" on":"")+\'" data-p="\'+i+\'">\'+i+"</button>"}'
             'pg.innerHTML=h;document.getElementById("colnone").style.display=ok.length?"none":""}'
             'btns.forEach(function(b){b.addEventListener("click",function(){cat=b.dataset.cat;page=1;btns.forEach(function(x){x.classList.toggle("on",x===b)});draw()})});'
             'q.addEventListener("input",function(){page=1;draw()});'
             'pg.addEventListener("click",function(ev){var b=ev.target.closest("button");if(!b)return;page=+b.dataset.p;draw();window.scrollTo(0,0)});draw()})();</script>')
    본문 = (머리
          + (f'<table class="t board"><tr><th style="width:48px">{T("번호", "No.")}</th><th>{T("제목", "Title")}</th>'
             f'<th class="bc" style="width:140px">{T("분류", "Category")}</th></tr>{줄}</table>'
             f'<p class="mini" id="colnone" style="display:none">{T("찾는 글이 없습니다.", "No matching essays.")}</p>'
             f'<div class="chips colpages" id="colpages"></div>{스크립트}'
             if COLUMNS else f'<p>{T("아직 올린 글이 없습니다.", "No columns yet.")}</p>'))
    쪽들["columns/index.html"] = 틀("columns/index.html", T("칼럼", "Columns"), 본문, "columns", [("", SITE["name"]), (None, T("칼럼", "Columns"))],
                                  설명=T("개혁파 신앙으로 삶과 가정, 교회 생활의 물음을 다루는 칼럼", "Columns on life, family, and church from the Reformed faith"))
    for i, c in enumerate(COLUMNS):
        앞 = COLUMNS[i - 1] if i > 0 else None
        뒤 = COLUMNS[i + 1] if i + 1 < len(COLUMNS) else None
        고지글 = c["notice"]   # 기본 고지는 달지 않는다. 글 머리에 #고지: 가 있을 때만 보인다
        이동 = ('<p class="mini" style="margin-top:28px;border-top:1px solid var(--line);padding-top:12px">'
              + (f'{T("이전 글", "Previous")}: <a href="{{R}}columns/{앞["no"]:03d}.html">{e(앞["title"])}</a><br>' if 앞 else "")
              + (f'{T("다음 글", "Next")}: <a href="{{R}}columns/{뒤["no"]:03d}.html">{e(뒤["title"])}</a><br>' if 뒤 else "")
              + f'<a href="{{R}}columns/">{T("목록으로", "Back to the list")}</a></p>')
        # 세부 쪽 제목은 부제 앞에서 한 번 줄을 바꾼다(부제가 어중간하게 끊기지 않도록). 목록·빵·<title>은 그대로
        # 한국어 제목은 첫 ':' 앞에서 바꾸어 ':'가 둘째 줄 머리에 오게 하고, 영문 제목은 첫 '? ' 뒤에서 바꾼다(영문은 "물음? 부제" 꼴)
        나눔 = re.match(r"^(.+?)\s*:\s*(\S.*)$", c["title"])
        물음 = re.match(r"^(.+?\?)\s+(\S.*)$", c["title"])
        if 나눔:
            제목칸 = f'{e(나눔.group(1))}<br>: {e(나눔.group(2))}'
        elif 물음:
            제목칸 = f'{e(물음.group(1))}<br>{e(물음.group(2))}'
        else:
            제목칸 = e(c["title"])
        글 = (f'<h1>{제목칸}</h1>'
             f'<p class="mini">{e(c["cat"])} · {e(c["by"])}</p>'
             + (f'<p class="notice" style="text-align:left;margin:4px 0 22px">{e(고지글)}</p>' if 고지글 else '<div style="height:14px"></div>')
             + f'<div class="column-body">{간단마크다운(c["body"])}</div>{이동}')
        경로 = f'columns/{c["no"]:03d}.html'
        쪽들[경로] = 틀(경로, c["title"], 글, "columns", 빵 + [(None, c["title"])], 설명=c["summary"])


def 찾기쪽():
    """정적 사이트용 찾기: 저작·설교 제목·구절 색인(search.json)을 브라우저에서 거른다"""
    색인 = []
    for a in LIB["authors"]:
        if a["ready"]:
            색인.append({"t": a["name"] + (f' · {영문명(a)}' if LANG == "ko" and 영문명(a) else ""), "s": T("저자", "Author"), "u": f'{a["id"]}/'})
    for w in WORKS:
        a = 저자이름[w["author"]]["name"]
        색인.append({"t": T(f'{a}, 「{w["title"]}」', f'{a}, {w["title"]}'), "s": T("저작", "Work"), "u": 저작주소(w), "x": w["summary"]})
        for n, u in sorted(w["units"].items()):
            색인.append({"t": T(f'「{w["title"]}」 {제(n, w)} {u["title"]}', f'{w["title"]}, {제(n, w)}: {u["title"]}'),
                       "s": f'{a} · {u["ref"]} · {쪽범위(w, u)}', "u": ("../" + 단위주소(w, n) + "?lang=en") if LANG == "en" else 단위주소(w, n)})
    for c in 칼럼목록():
        색인.append({"t": c["title"], "s": T(f'칼럼 · {c["cat"]}', f'Column · {c["cat"]}'),
                   "u": f'columns/{c["no"]:03d}.html', "x": c["summary"]})
    for b in BIBLE["books"]:
        색인.append({"t": b["name"], "s": T("성경", "Bible"), "u": f'bible/{b["code"]}/', "x": b["abbr"] + " " + 원자료["BIBLE"]["books"][BIBLE["books"].index(b)]["name"]})
    # 구절 바로 가기용 책 이름표: 한국어 약칭·이름은 늘 받고, 영문판은 영어 이름과 코드(예: job, 1sa)도 받는다
    책목록 = {b["abbr"]: b["code"] for b in 원자료["BIBLE"]["books"]} | {b["name"]: b["code"] for b in 원자료["BIBLE"]["books"]}
    if LANG == "en":
        for b in BIBLE["books"]:
            책목록[b["name"].lower()] = b["code"]
            책목록[b["code"]] = b["code"]
            책목록[b["name"].lower().replace(" ", "")] = b["code"]
            책목록[b["name"][:3].lower()] = 책목록.get(b["name"][:3].lower(), b["code"])
    본문 = (T('<h1>찾기</h1><p class="lead">번역 본문 전체와 저자, 저작, 설교 제목, 성경 구절로 찾습니다. 성경 구절은 "욥 16:2"나 "욥기 16"처럼 적으면 그 장으로 갑니다.</p>',
              '<h1>Search</h1><p class="lead">Search the full Korean text of the translations, or by author, work, title, or Bible reference. Type a reference such as "Job 16:2" or "Psalms 23" to go to that chapter. The translations are in Korean, so full-text search works with Korean words.</p>')
          + f'<div class="sq-wrap"><input class="search big" id="sq" type="search" placeholder="{T("예: 섭리, 의롭다 하심, 욥 16:2, 칼빈", "e.g. 섭리, Job 16:2, Calvin")}" autofocus>'
          f'<select id="sfa" class="sq-filter" aria-label="{T("저자로 거르기", "Filter by author")}" hidden><option value="">{T("모든 저자", "All authors")}</option></select></div>'
          f'<div id="sr" class="results"></div>'
          f'<section id="fr" class="ft-results" aria-live="polite" hidden><h2 class="ft-h">{T("본문에서 찾은 글", "Found in the text")} <span id="frn" class="mini"></span></h2>'
          f'<div id="frl"></div><p><button type="button" class="btn" id="frm" hidden>{T("더 보기", "Show more")}</button></p></section>'
          f'<p class="mini">{T("본문 찾기는 한국어 번역문을 대상으로 합니다. 낱말의 앞부분만 적어도 찾습니다(예: ‘섭리’로 ‘섭리를’·‘섭리가’도 찾음).", "Full-text search covers the Korean translations. Word beginnings also match.")}</p>'
          f'<script>window.KLCCL_SEARCH={json.dumps(색인, ensure_ascii=False)};window.KLCCL_BOOKS={json.dumps(책목록, ensure_ascii=False)};</script>')
    쪽들["search/index.html"] = 틀("search/index.html", T("찾기", "Search"), 본문, "search", [("", SITE["name"]), (None, T("찾기", "Search"))])


쇼핑백 = ('<svg aria-hidden="true" viewBox="0 0 24 24" width="{n}" height="{n}" fill="none" stroke="currentColor" stroke-width="2.2" '
         'stroke-linecap="round" stroke-linejoin="round"><path d="M5 8h14l-1.2 12.2a1 1 0 0 1-1 .8H7.2a1 1 0 0 1-1-.8z"/><path d="M9 10V7a3 3 0 0 1 6 0v3"/></svg>')
서점갈래 = [("translation", "번역서", "Translations"), ("study", "연구서", "Studies"), ("copy", "필사 노트", "Copybooks"),
          ("church", "교회용", "For churches"), ("devotion", "묵상·가정예배", "Devotional")]


def 서점항목(x) -> dict:
    """catalog/shop.json 의 한 줄을 화면용으로 푼다. work(저자폴더/저작id)와 vol 을 적으면 제목·표지·무료 PDF·책 소개 주소를 도서 자료에서 가져온다"""
    d = {"title": "", "sub": "", "cover": "", "pdf": "", "page": "", "review": "AI 번역판 · 신학 감수 전"}
    if x.get("work"):
        w = next((w for w in WORKS if f'{w["author_dir"]}/{w["id"]}' == x["work"]), None)
        if w:
            v = next((v for v in w.get("volumes", []) if v.get("no") == x.get("vol")), None) if x.get("vol") else None
            제목, 덧말 = 권이름(v) if v else (w["title"], "")
            d.update(title=제목, sub=덧말 or 저자이름[w["author"]]["name"], page=저작주소(w))
            if v:
                그림 = 표지그림(w, v)
                if 그림:
                    d["cover"] = f'{저작주소(w)}cover/{그림}'
                d["pdf"] = v.get("pdf_url", "")
    for k in ("title", "sub", "note", "cover", "pdf", "review"):
        글 = x.get(f"{k}_en") if LANG == "en" and x.get(f"{k}_en") else x.get(k)
        if 글:
            d[k] = 글
    d.update({k: x.get(k, "") for k in ("kind", "status", "url", "size", "pages", "isbn", "date", "slug", "work", "vol")})
    # 언어마다 다를 수 있는 칸: *_en 이 있으면 영문판에 쓴다
    for k in ("price", "binding", "color", "seller", "ship", "refund", "series_note"):
        d[k] = (x.get(f"{k}_en") if LANG == "en" and x.get(f"{k}_en") else x.get(k, "")) or ""
    for k in ("desc", "toc"):
        d[k] = (x.get(f"{k}_en") if LANG == "en" and x.get(f"{k}_en") else x.get(k)) or []
    if not d.get("status"):
        d["status"] = "sale" if d["url"] else "soon"
    return d


def 서점쪽():
    """SHOP: 주문형 인쇄(POD) 종이책 목록. 목록은 catalog/shop.json, 주문·결제·배송은 부크크 등 바깥 서점에서 한다"""
    자료 = json.loads((뿌리 / "catalog" / "shop.json").read_text(encoding="utf-8"))
    if not 자료.get("open"):
        # 아직 열지 않음: "페이지 준비 중" 안내만 낸다(catalog/shop.json 의 "open": true 로 열림)
        본문 = (f'<section class="shop-ready"><p class="shop-eyebrow">{쇼핑백.format(n=16)}KLCCL SHOP</p>'
              + T('<h1>페이지 준비 중</h1><p class="lead">KLCCL 번역서를 종이책으로 주문할 수 있는 곳을 준비하고 있습니다. '
                  '그동안 모든 번역은 도서관에서 PDF로 무료로 읽고 받을 수 있습니다.</p>',
                  '<h1>Coming soon</h1><p class="lead">A place to order KLCCL translations as printed books is being prepared. '
                  'Meanwhile, every translation is free to read and download as a PDF in the library.</p>')
              + f'<p><a class="btn on" href="{{R}}books/">{T("도서 둘러보기", "Browse the books")}</a></p></section>')
        쪽들["shop/index.html"] = 틀("shop/index.html", "SHOP", 본문, "shop", [("", SITE["name"]), (None, "SHOP")],
                                  설명=T("KLCCL 종이책 판매 쪽을 준비하고 있습니다. 모든 번역은 PDF로 무료입니다.",
                                       "The KLCCL print shop is coming soon. Every translation remains free as a PDF."))
        return
    목록 = [서점항목(x) for x in 자료.get("items", [])]
    목록.sort(key=lambda d: d["status"] != "sale")   # 판매 중인 책을 앞에
    칸 = ""
    for d in 목록:
        판매 = d["status"] == "sale"
        표지 = (f'<img src="{{A}}{e(d["cover"])}" alt="" loading="lazy">' if d["cover"]
                else f'<span class="cvt"><b>{e(d["title"])}</b><small>KLCCL</small></span>')
        사양 = [d["size"], f'{d["pages"]}{T("쪽", " pp.")}' if d["pages"] else "", d["binding"], d["color"]]
        사양 = " · ".join(e(v) for v in 사양 if v)
        갈래 = next((T(k, en) for i, k, en in 서점갈래 if i == d["kind"]), "")
        단추 = (f'<a class="btn on buy" href="{e(d["url"])}" target="_blank" rel="noopener">{쇼핑백.format(n=15)}{T("종이책 주문", "Order print copy")}</a>' if 판매
               else f'<span class="btn buy off" aria-disabled="true">{T("출간 준비 중", "Coming soon")}</span>')
        if d["pdf"]:
            단추 += f'<a class="btn" href="{e(d["pdf"])}">{T("PDF 무료", "Free PDF")}</a>'
        if d["page"] and not d.get("slug"):
            단추 += f'<a class="btn ghost" href="{{R}}{e(d["page"])}">{T("책 소개", "About")}</a>'
        상세 = f'{{R}}shop/{e(d["slug"])}/' if d.get("slug") else ""
        if 상세:
            표지 = f'<a href="{상세}" aria-label="{e(d["title"])}">{표지}</a>'
            단추 += f'<a class="btn ghost" href="{상세}">{T("자세히", "Details")}</a>'
        칸 += (f'<article class="prod{"" if 판매 else " is-soon"}" data-kind="{e(d["kind"])}"><div class="prod-cv">{표지}</div>'
              f'<div class="prod-body"><p class="prod-top"><span class="prod-kind">{갈래}</span>'
              f'<span class="prod-st {"sale" if 판매 else "soon"}">{T("판매 중", "On sale") if 판매 else T("준비 중", "Soon")}</span></p>'
              + (f'<h3><a href="{상세}">{e(d["title"])}</a></h3>' if 상세 else f'<h3>{e(d["title"])}</h3>') + (f'<p class="prod-sub">{e(d["sub"])}</p>' if d["sub"] else "")
              + (f'<p class="prod-spec">{사양}</p>' if 사양 else "")
              + (f'<p class="prod-note">{e(d["note"])}</p>' if d.get("note") else "")
              + (f'<p class="prod-review">{e(d["review"])}</p>' if d["review"] else "")
              + f'<p class="prod-price">{e(d["price"]) if d["price"] else T("가격 미정", "Price TBA")}</p>'
              f'<div class="prod-btns">{단추}</div></div></article>')
    있는갈래 = [(i, T(k, en)) for i, k, en in 서점갈래 if any(d["kind"] == i for d in 목록)]
    거르기 = ""
    if len(있는갈래) > 1:
        거르기 = (f'<div class="shop-filter" role="group" aria-label="{T("갈래", "Category")}">'
                f'<button type="button" class="chip on" data-kind="">{T("전체", "All")}</button>'
                + "".join(f'<button type="button" class="chip" data-kind="{i}">{t}</button>' for i, t in 있는갈래) + '</div>')
    if not 칸:
        칸 = f'<p class="shop-empty">{T("첫 종이책을 준비하고 있습니다. 나오면 이곳과 소식란에 알립니다.", "The first print editions are being prepared. They will be announced here and in the news.")}</p>'
    머리 = T(f'''<section class="shop-hero"><div class="shop-hero-t"><p class="shop-eyebrow">{쇼핑백.format(n=16)}KLCCL SHOP</p>
<h1>종이책으로 받아 보기</h1>
<p class="lead">KLCCL의 모든 번역문은 도서관에서 PDF 파일로 무료 제공됩니다. 종이책을 곁에 두고 밑줄 그으며 읽고 싶은 분을 위해, 같은 판을 주문형 인쇄(POD) 종이책으로 준비했습니다. '1주문 1생산' 방식인 부크크의 특성상 도서 가격이 대량으로 출판하는 일반 서적보다 높게 책정되고, 출고에 2~3일이 걸립니다. 이 점을 감안하여 주문해 주시기 바랍니다.</p></div>
<ul class="shop-points"><li><b>PDF는 언제나 무료</b><span>종이책을 사지 않아도 모든 내용을 읽고 받을 수 있습니다.</span></li>
<li><b>한 권부터 주문 제작</b><span>주문하면 인쇄해 보내는 방식이라 품절이 없습니다.</span></li>
<li><b>수익은 감수와 운영에</b><span>번역의 신학 감수와 도서관 운영에 씁니다.</span></li></ul></section>''',
             f'''<section class="shop-hero"><div class="shop-hero-t"><p class="shop-eyebrow">{쇼핑백.format(n=16)}KLCCL SHOP</p>
<h1>Print editions</h1>
<p class="lead">Every KLCCL translation is available free as a PDF file in the library. For readers who want a printed copy to keep and mark up, the same edition is available as a print-on-demand (POD) paperback. Because BOOKK prints each copy only when it is ordered, prices are higher than for mass-printed books and dispatch takes 2–3 days. Please keep this in mind when ordering.</p></div>
<ul class="shop-points"><li><b>PDFs stay free</b><span>Everything can be read and downloaded without buying a copy.</span></li>
<li><b>Printed to order</b><span>Each copy is printed when ordered, so books never go out of stock.</span></li>
<li><b>Proceeds support review</b><span>Income goes to theological review and running the library.</span></li></ul></section>''')
    안내 = T(f'''<section class="shop-info"><div><h2>주문과 배송</h2><p>주문, 결제, 배송은 모두 부크크에서 합니다. 여러 권도 부크크에서 주문해 주십시오. 주문을 받은 뒤 인쇄하므로 일반 서점 책보다 받기까지 며칠 더 걸릴 수 있습니다.</p></div>
<div><h2>감수 표시</h2><p>"AI 번역판 · 신학 감수 전" 표시가 있는 책은 신학 감수를 거치지 않은 번역입니다. 감수를 마친 책은 따로 표시합니다.</p></div></section>''',
             f'''<section class="shop-info"><div><h2>Ordering</h2><p>Orders, payment, and shipping, including multiple copies, are all handled by BOOKK. Copies are printed after ordering, so delivery may take a few days longer than usual.</p></div>
<div><h2>Review status</h2><p>Books marked "AI translation · not yet theologically reviewed" have not been reviewed. Reviewed editions are marked separately.</p></div></section>''')
    for d in 목록:
        if d.get("slug"):
            서점상세(d, 안내)
    본문 = 머리 + 거르기 + f'<div class="prod-grid" id="prods">{칸}</div>' + 안내
    쪽들["shop/index.html"] = 틀("shop/index.html", "SHOP", 본문, "shop", [("", SITE["name"]), (None, "SHOP")], 넓게=True,
                              설명=T("KLCCL 번역서의 주문형 인쇄(POD) 종이책. 모든 번역은 PDF로 무료입니다.",
                                   "Print-on-demand paperbacks of KLCCL translations. Every translation remains free as a PDF."))


def 서점상세(d, 안내):
    """SHOP 상세 쪽 shop/<slug>/: 큰 표지, 가격과 주문 단추, 사양, 책 소개, 차례, 같은 총서의 다른 권, 주문 안내"""
    경로 = f'shop/{d["slug"]}/index.html'
    판매 = d["status"] == "sale"
    갈래 = next((T(k, en) for i, k, en in 서점갈래 if i == d["kind"]), "")
    표지 = (f'<img src="{{A}}{e(d["cover"])}" alt="{e(d["title"])} {T("표지", "cover")}">' if d["cover"]
            else f'<span class="cvt"><b>{e(d["title"])}</b><small>KLCCL</small></span>')
    날짜 = d.get("date", "")
    if 날짜 and LANG == "ko":
        y, m, dd = (날짜.split("-") + ["", ""])[:3]
        날짜 = f"{y}년 {int(m)}월 {int(dd)}일" if dd else 날짜
    사양 = [(T("판형", "Format"), d["size"]), (T("쪽수", "Pages"), f'{d["pages"]}{T("쪽", "")}' if d["pages"] else ""),
            (T("인쇄", "Printing"), d["color"]), (T("제본", "Binding"), d["binding"]),
            ("ISBN", d.get("isbn", "")), (T("출간일", "Published"), 날짜),
            (T("판매처", "Sold by"), T(f'{d["seller"]} (주문형 인쇄)', f'{d["seller"]} (print on demand)') if d["seller"] else "")]
    사양글 = "".join(f'<div><dt>{k}</dt><dd>{e(str(v))}</dd></div>' for k, v in 사양 if v)
    단추 = (f'<a class="btn on buy" href="{e(d["url"])}" target="_blank" rel="noopener">{쇼핑백.format(n=17)}'
           f'{T("종이책 주문", "Order print copy")}</a>' if 판매
           else f'<span class="btn buy off" aria-disabled="true">{T("출간 준비 중", "Coming soon")}</span>')
    곁단추 = ""
    if d["pdf"]:
        곁단추 += f'<a class="btn" href="{e(d["pdf"])}">{T("PDF 무료로 받기", "Free PDF")}</a>'
    if d["page"]:
        곁단추 += f'<a class="btn" href="{{R}}{e(d["page"])}">{T("도서관에서 보기", "In the library")}</a>'
    배송 = ""
    if d["ship"] or d["refund"]:
        배송 = ('<ul class="pd-ship">' + (f'<li><b>{T("배송", "Shipping")}</b>{e(d["ship"])}</li>' if d["ship"] else "")
              + (f'<li><b>{T("취소·환불", "Cancellation")}</b>{e(d["refund"])}</li>' if d["refund"] else "") + '</ul>')
    머리 = (f'<section class="pd-hero"><div class="pd-cv">{표지}</div><div class="pd-main">'
           f'<p class="prod-top"><span class="prod-kind">{갈래}</span>'
           f'<span class="prod-st {"sale" if 판매 else "soon"}">{T("판매 중", "On sale") if 판매 else T("준비 중", "Soon")}</span></p>'
           f'<h1>{e(d["title"])}</h1>' + (f'<p class="pd-sub">{e(d["sub"])}</p>' if d["sub"] else "")
           + (f'<p class="pd-review">{e(d["review"])}</p>' if d["review"] else "")
           + f'<p class="pd-price">{e(d["price"]) if d["price"] else T("가격 미정", "Price TBA")}</p>'
           + f'<div class="pd-btns">{단추}<div class="pd-sub-btns">{곁단추}</div></div>' + 배송
           + (f'<dl class="pd-spec">{사양글}</dl>' if 사양글 else "") + '</div></section>')
    소개 = ""
    if d["desc"]:
        소개 = f'<section class="pd-sec"><h2>{T("책 소개", "About this book")}</h2>' + "".join(f"<p>{e(x)}</p>" for x in d["desc"]) + "</section>"
    차례 = ""
    if d["toc"]:
        차례 = f'<section class="pd-sec"><h2>{T("차례", "Contents")}</h2><ol class="pd-toc">' + "".join(f"<li>{e(x)}</li>" for x in d["toc"]) + "</ol></section>"
    # 같은 총서의 다른 권: 도서 자료에서 표지와 무료 PDF를 가져온다
    총서글 = ""
    w = next((w for w in WORKS if f'{w["author_dir"]}/{w["id"]}' == d.get("work")), None)
    if w and len(w.get("volumes", [])) > 1:
        칸 = ""
        for v in w["volumes"]:
            if v.get("no") == d.get("vol"):
                continue
            그림 = 표지그림(w, v)
            제목, 덧말 = 권이름(v)
            그림글 = f'<img src="{{A}}{e(저작주소(w))}cover/{e(그림)}" alt="" loading="lazy">' if 그림 else ""
            칸 += (f'<li>{그림글}<b>{e(제목)}</b>' + (f'<small>{e(덧말)}</small>' if 덧말 else "")
                  + (f'<a href="{e(v["pdf_url"])}">{T("PDF 무료", "Free PDF")}</a>' if v.get("pdf_url") else "") + '</li>')
        총서글 = (f'<section class="pd-sec wide"><h2>{T("같은 총서의 다른 권", "Other volumes in this series")}</h2>'
                + (f'<p class="mini">{e(d["series_note"])}</p>' if d["series_note"] else "") + f'<ul class="pd-series">{칸}</ul></section>')
    본문 = 머리 + 소개 + 차례 + 총서글 + 안내
    구조 = {"@type": "Book", "name": d["title"], "isbn": d.get("isbn") or None, "bookFormat": "https://schema.org/Paperback",
            "numberOfPages": d["pages"] or None, "inLanguage": "ko", "datePublished": d.get("date") or None,
            "author": {"@type": "Organization", "name": SITE["name"]},
            "offers": {"@type": "Offer", "url": d["url"], "priceCurrency": "KRW",
                       "price": re.sub(r"[^0-9]", "", d["price"]) or None,
                       "availability": "https://schema.org/" + ("InStock" if 판매 else "PreOrder")} if d["url"] else None}
    구조 = {k: v for k, v in 구조.items() if v is not None}
    쪽들[경로] = 틀(경로, d["title"], 본문, "shop", [("", SITE["name"]), ("shop/", "SHOP"), (None, d["title"])], 넓게=True,
                  설명=(d["desc"][0] if d["desc"] else d["title"]), 구조=구조)


def 총서():
    본문 = T('<h1>총서</h1><p class="lead">총서는 저자와 갈래별로 묶어 펴내는 번역 시리즈입니다. 권마다 진행 정도를 표시합니다.</p>',
            '<h1>Series</h1><p class="lead">The series are translation collections published by author and branch. Progress is shown for each volume.</p>')
    for s in [x for x in LIB["series"] if x["id"] != "creeds"]:   # 신조는 신조 탭에만
        본문 += f"<h2>{e(s['name'])}</h2><p>{e(s['desc'])}</p>"
        for b in s["branches"]:
            vols = [(w, v) for w in WORKS if w["series"] == s["id"] and w["branch"] == b["id"] for v in w["volumes"]]
            본문 += f'<h3 style="font-family:var(--serif);margin:18px 0 4px">{T("갈래", "Branch")}: {e(b["name"])}</h3><p class="mini">{e(b["note"])}</p>'
            if not vols:
                본문 += f'<p class="mini">{T("대상 선정 중입니다.", "Works are being selected.")}</p>'
                continue
            줄 = "".join(
                f'<tr><td>{권표(v)[3:] if 권표(v).startswith("CR") else 권표(v)}</td><td><b><a href="{{R}}{저작주소(w)}">{e(v["title"])}</a></b><br>'
                f'<span class="mini">{v["from"]}–{v["to"]} ({e(편수(len(v["items"]), w))})</span>'
                f'{PDF링크(w, v, "tag")}</td><td class="mini">{e(원전권(w, v))}</td>'
                f'<td>{막대(v["items"])}<span class="mini">{요약(v["items"])}</span></td></tr>'
                for w, v in sorted(vols, key=lambda x: x[1]["no"]))
            본문 += (f'<table class="t"><tr><th style="width:64px">CR</th><th>{T("제목", "Title")}</th><th style="width:80px">{T("저본", "Source")}</th>'
                     f'<th style="width:230px">{T("진행", "Progress")}</th></tr>{줄}</table>')
    본문 += T('<div class="card soon" style="margin-top:20px"><h3>다른 총서 (예정)</h3><p>교부, 종교개혁자, 청교도의 공유 저작물로 총서를 더합니다.</p></div>',
             '<div class="card soon" style="margin-top:20px"><h3>Other series (planned)</h3><p>Series will be added with public-domain works of the Church Fathers, the Reformers, and the Puritans.</p></div>')
    쪽들["series/index.html"] = 틀("series/index.html", T("총서", "Series"), 본문, "books",
                                [("", SITE["name"]), ("books/", T("도서", "Books")), (None, T("총서", "Series"))], 하위="series", 하위목록=도서하위)


def 칸표(짧, 번호) -> str:
    """진행 현황 칸의 짧은 이름. 영문판에서는 한글 이름을 영어 약칭이나 번호로 바꾼다"""
    if LANG != "en" or not re.search("[가-힣]", 짧):
        return 짧
    고정 = {"전체": "All", "머리말": "Pref.", "서문": "Pref.", "서론": "Intro.", "결론": "Concl.", "색인": "Index",
          "차례": "Contents", "95개조": "95 Theses"}
    if 짧 in 고정:
        return 고정[짧]
    m = re.fullmatch(r"(\d+)(조|문|장)", 짧)
    if m:
        return {"조": "Art. ", "문": "Q. ", "장": "Ch. "}[m.group(2)] + m.group(1)
    m = re.fullmatch(r"부록 ?(\d+)", 짧)
    if m:
        return "App. " + m.group(1)
    return str(번호)


def 진행():
    it = 모든항목()
    c = 집계(it)
    범례 = "".join(f'<span><i class="cell s{k}"></i>{상태이름[k]} {c[k]}</span>' for k in (3, 2, 1, "0x", 0))
    본문 = (T(f'<h1>진행 현황</h1><p class="lead">원고 파일에서 자동으로 만든 표입니다. 기준일 {기준일}.</p>',
              f'<h1>Progress</h1><p class="lead">This table is generated automatically from the manuscript files. As of {기준일}.</p>')
          + f'<div class="legend">{범례}</div>')
    for w in WORKS:
        for v in w["volumes"]:
            본문 += f'<h2>{e(v["title"])} <span class="mini">{e(원전권(w, v))}</span></h2>'
            본문 += f'{막대(v["items"])}<div class="mini">{요약(v["items"])}</div><div class="grid">'
            for x in v["items"]:
                제목 = f'{제(x["no"], w)} {x["title"]} · {상태이름[x["s"]]}'
                x = dict(x, short=칸표(x["short"], x["no"]))
                if x["s"] in (2, 3):
                    본문 += f'<a class="cell s{x["s"]}" href="{{R}}{단위주소(w, x["no"])}" title="{e(제목)}">{e(x["short"])}</a>'
                else:
                    본문 += f'<span class="cell s{x["s"]}" title="{e(제목)}">{e(x["short"])}</span>'
            본문 += "</div>"
    쪽들["about/progress/index.html"] = 틀("about/progress/index.html", T("진행 현황", "Progress"), 본문, "about",
                                       [("", SITE["name"]), ("about/", T("소개", "About")), (None, T("진행 현황", "Progress"))], 하위="progress")


def 본문문단(x) -> str:
    """번역 문단 하나를 HTML로. 원고의 ## 중제목, ### 소제목, > 인용 상자 표시를 살린다"""
    t = x["t"]
    if t.startswith("### "):
        return f'<h4 class="uh">{각주표시(e(둥근따옴표(t[4:].strip())))}</h4>'
    if t.startswith("## "):
        return f'<h3 class="uh">{각주표시(e(둥근따옴표(t[3:].strip())))}</h3>'
    반 = ("note " if x["note"] else "") + ("cont" if x["cont"] else "") + (" bq" if x.get("box") else "")
    return f'<p class="{반.strip()}">{각주표시(e(둥근따옴표(t)))}</p>'


def 책소개(w) -> str:
    """content/<저자>/<저작>/intro.txt(저자·시대 배경·신학을 다룬 책 소개)가 있으면 저작 쪽(도서 상세)에 접는 상자로 싣는다. 본문 편으로는 올리지 않는다.
    원고 머리(--- 위)는 건너뛰고, ## ### 머리글, ! 안내문, - 목록, [^각주]만 다룬다"""
    f = 뿌리 / "content" / w["author"] / w["id"] / "intro.txt"
    if not f.exists():
        return ""
    글 = f.read_text(encoding="utf-8").replace("\r", "")
    if "\n---\n" in 글:
        글 = 글.split("\n---\n", 1)[1]
    주들 = []

    def 줄(t):
        def 주(m):
            주들.append(m.group(1))
            return f'<sup>{len(주들)}</sup>'
        t = e(t)
        return re.sub(r"\[\^(.+?)\]", 주, t)
    h = ""
    목록 = []
    for 덩이 in [x.strip() for x in 글.split("\n\n") if x.strip()]:
        if 덩이.startswith("- "):
            목록 += [x[2:] for x in 덩이.split("\n") if x.startswith("- ")]
            continue
        if 목록:
            h += "<ul>" + "".join(f"<li>{줄(x)}</li>" for x in 목록) + "</ul>"
            목록 = []
        if 덩이.startswith("### "):
            h += f"<h4>{줄(덩이[4:])}</h4>"
        elif 덩이.startswith("## "):
            h += f"<h3>{줄(덩이[3:])}</h3>"
        elif 덩이.startswith("!"):
            h += f'<p class="mini">{줄(덩이[1:])}</p>'
        else:
            h += f"<p>{줄(덩이)}</p>"
    if 목록:
        h += "<ul>" + "".join(f"<li>{줄(x)}</li>" for x in 목록) + "</ul>"
    if 주들:
        h += '<ol class="mini">' + "".join(f"<li>{e(x)}</li>" for x in 주들) + "</ol>"
    return (f'<details class="intro"><summary><b>{T("책 소개", "About this book (in Korean)")}</b> <span class="mini">{T("저자, 시대 배경, 신학 펼치기", "author, background, theology")}</span></summary>'
            f'<div lang="ko">{h}</div></details>')


_묶음캐시 = None


def 같은책권들(w) -> str:
    """도서 탭에서 한 장으로 묶인 책(청교도 역사 1·2·3 등)이 여러 저작으로 되어 있으면, 상세 쪽 위에 권마다 가는 단추를 단다"""
    global _묶음캐시
    if _묶음캐시 is None:
        _묶음캐시 = {(x["author"], x["id"]): b for b in 책묶음() if not b["연구서"] and len(b["works"]) > 1 for x in b["works"]}
    b = _묶음캐시.get((w["author"], w["id"]))
    if not b:
        return ""
    단추 = "".join(
        f'<a class="btn{" on" if x["id"] == w["id"] else ""}" href="{{R}}{저작주소(x)}">{e(x["title"])}</a>' for x in b["works"])
    return (f'<div class="chips" style="margin:10px 0 4px"><span class="mini" style="margin-right:6px">'
            f'{T(f"이 책은 {len(b['works'])}권입니다", f"{len(b['works'])} volumes")}</span>{단추}</div>')


def 저작쪽(w):
    경로 = 저작주소(w) + "index.html"
    a = 저자이름[w["author"]]
    제목 = T("「" + e(w["title"]) + "」", "<i>" + e(w["title"]) + "</i>")
    본문 = (f'<div class="title-row"><h1>{e(a["name"])}, {제목}</h1>{공유단추()}</div>'
            f'<p class="lead">{e(w["summary"])}</p>') + 책소개(w) + 같은책권들(w)
    if w.get("pdf_only"):
        본문 += T(f'<p class="mini">{e(w.get("pdf_note", "이 책은 웹 본문 없이 권별 PDF로 공개합니다. 각주에 원전 판본과 쪽을 적었습니다."))}</p>',
                 f'<p class="mini">{e(w.get("pdf_note_en", "This book is published as PDF volumes only (in Korean), with the original editions and pages given in the notes."))}</p>')
    elif LANG == "en":
        본문 += '<p class="mini">The texts below are Korean translations, shown side by side with the original.</p>'
    if w.get("collection"):   # 여러 신조를 한 권으로 묶은 책(Schaff 3권 등): PDF와, 신조마다 따로 읽는 차례
        본문 += "".join(PDF링크(w, v) for v in w["volumes"])
        본문 += 묶음차례(w)
    for v in ([] if w.get("collection") else w["volumes"]):
        본문 += f'<h2>{권표(v)} {T("『" + e(v["title"]) + "』", "<i>" + e(v["title"]) + "</i>")} <span class="mini">{e(원전권(w, v))}</span></h2>'
        본문 += f'{막대(v["items"])}<div class="mini" style="margin-bottom:8px">{요약(v["items"])}</div>'
        본문 += PDF링크(w, v)
        공개 = [x for x in v["items"] if x["s"] in (2, 3)]
        if 공개:
            본문 += (f'<details class="units"><summary>{T("편 목록 펼치기", "Show list of parts")} <span class="mini">({T("공개", "published:")} {e(편수(len(공개), w))})</span></summary>'
                     f'<table class="t"><tr><th style="width:80px">{T("편", "No.")}</th><th>{T("제목", "Title (Korean)")}</th><th style="width:110px">{T("상태", "Status")}</th></tr>') + "".join(
                f'<tr><td>{e(제(x["no"], w))}</td><td><a href="{{R}}{단위주소(w, x["no"])}" lang="ko">{e(x["title"])}</a> ' +
                (f'<span class="mini">({e(w["units"][x["no"]]["ref"])})</span>' if w["units"][x["no"]]["ref"] else "") + '</td>' +
                f'<td><span class="tag">{T("대역", "Parallel") if x["s"] == 3 else T("한국어", "Korean")}</span></td></tr>' for x in 공개) + "</table></details>"
        남음 = [x for x in v["items"] if x["s"] not in (2, 3)]
        if w.get("pdf_only"):
            남음 = []
        if 남음:
            c = 집계(남음)
            본문 += T(f'<p class="mini">웹 연결 대기 {편수(c[1], w)}, 원고 확보 필요 {편수(c["0x"], w)}, 번역 예정 {편수(c[0], w)}.</p>',
                     f'<p class="mini">Awaiting web publication: {c[1]}; source text needed: {c["0x"]}; translation planned: {c[0]}.</p>')
    신조 = w.get("genre") == "catechisms"
    쪽들[경로] = 틀(경로, T(f'「{w["title"]}」', w["title"]), 본문, "creeds" if 신조 else "books",
                  [("", SITE["name"]), ("creeds/", T("신조", "Creeds")) if 신조 else ("books/", T("도서", "Books")),
                   (f'{a["id"]}/', a["name"]), (None, w["title"])],
                  설명=도서설명(w), 그림=공유그림주소(w), 구조=책구조(w))


원어코드 = {"la": "la", "fr": "fr", "de": "de", "nl": "nl", "en": "en", "he": "he", "grc": "grc", "el": "grc"}


def 책구조(w) -> dict:
    """도서 쪽 JSON-LD: 한국어 번역판(Book)과 그 원작"""
    a = 저자이름[w["author"]]
    b = SITE.get("base_url", "").rstrip("/")
    d = {"@type": "Book", "name": w["title"], "url": f"{b}/{저작주소(w)}", "inLanguage": "ko",
         "author": {"@type": "Person", "name": a["name"], "url": f"{b}/{a['id']}/"},
         "description": " ".join((w.get("summary") or "").split())[:300],
         "isAccessibleForFree": True, "license": "https://creativecommons.org/publicdomain/zero/1.0/",
         "publisher": {"@type": "Organization", "name": SITE["name"], "url": f"{b}/"},
         "translationOfWork": {"@type": "Book", "name": w["title"], "author": {"@type": "Person", "name": a["name"]},
                               **({"inLanguage": 원어코드[w["orig_lang"]]} if w.get("orig_lang") in 원어코드 else {})}}
    그림 = 공유그림주소(w)
    if 그림:
        d["image"] = 그림
    return d


def 도서설명(w) -> str:
    """도서 쪽의 검색·미리보기 설명: 저자와 제목, 소개글 앞부분(약 150자)"""
    a = 저자이름[w["author"]]
    앞 = T(f'{a["name"]} 「{w["title"]}」 원문과 한국어 번역 대역. ', f'{a["name"]}, {w["title"]}: original and Korean translation side by side. ')
    소개 = " ".join((w.get("summary") or "").split())
    if LANG == "en":
        소개 = ""
    글 = 앞 + 소개
    return 글 if len(글) <= 160 else 글[:157].rstrip() + "…"


def 묶음차례(w) -> str:
    """신조집 work.json 의 collection(부마다 저작 경로 목록)을 차례 표로. 공개된 신조는 그 저작 쪽으로 링크한다"""
    저작별 = {f'{x["author_dir"]}/{x["id"]}': x for x in WORKS}
    h = ""
    for 부 in w["collection"]:
        h += f'<h2>{e(T(부["part"], 부.get("en", 부["part"])))}</h2><table class="t"><tr><th>{T("신조", "Creed")}</th><th style="width:120px">{T("Schaff 쪽", "Schaff pp.")}</th><th style="width:90px">{T("상태", "Status")}</th></tr>'
        for 길 in 부["works"]:
            x = 저작별.get(길)
            if x is None:
                h += f'<tr><td>{e(길)}</td><td></td><td><span class="mini">{T("예정", "Planned")}</span></td></tr>'
                continue
            쪽 = [x["units"][n]["co"] for n in sorted(x["units"]) if x["units"][n].get("co")]
            범위 = ""
            if 쪽:
                처음, 끝 = str(쪽[0]).split(":")[-1].split("–")[0], str(쪽[-1]).split(":")[-1].split("–")[-1]
                범위 = 처음 if 처음 == 끝 else f"{처음}–{끝}"
            h += (f'<tr><td><a href="{{R}}{저작주소(x)}">{T("「" + e(x["title"]) + "」", "<i>" + e(x["title"]) + "</i>")}</a>'
                  f'<br><span class="mini">{e(x.get("lang", ""))}</span></td><td class="mini">{e(범위)}</td>'
                  f'<td><span class="tag">{T("대역", "Parallel") if x["units"] else T("예정", "Planned")}</span></td></tr>')
        h += "</table>"
    return h


def 서가(w, 현재번호: int) -> str:
    a = 저자이름[w["author"]]
    h = (f'<div class="shelf"><h3>{T("저자", "Author")}</h3><div class="series"><a href="{{R}}{a["id"]}/" style="text-decoration:none">{e(a["name"])} ({e(a["life"])})</a></div>'
         f'<h3>{T("저작", "Work")}</h3>')
    h += f'<div class="series"><a href="{{R}}{저작주소(w)}" style="text-decoration:none">{T("「" + e(w["title"]) + "」", e(w["title"]))}</a></div>'
    for v in w["volumes"]:
        여기 = v["from"] <= 현재번호 <= v["to"]
        제목 = f'{권표(v)} {T("『" + e(v["title"]) + "』", e(v["title"]))} {v["from"]}–{v["to"]}'
        공개 = [x for x in v.get("items", []) if x["s"] in (2, 3)]
        if not 공개:
            # 공개된 편이 없는 권은 접을 것이 없으므로 제목만 둔다
            h += f'<div class="vol soon">{제목}</div>'
            continue
        # 권마다 접고 펼치는 토글. 지금 읽는 권만 펼쳐 둔다
        h += f'<details class="voltog"{" open" if 여기 else ""}><summary class="vol{" cur" if 여기 else ""}">{제목}</summary>'
        h += PDF링크(w, v, "mini")
        h += f'<nav class="slist" aria-label="{e(re.sub(r"<[^>]+>", "", 제목))}">'
        for x in 공개:
            h += (f'<a href="{{R}}{단위주소(w, x["no"])}"{" class=cur" if x["no"] == 현재번호 else ""}>{e(제(x["no"], w))}'
                  f'{" <span class=tag>" + T("대역", "Parallel") + "</span>" if x["s"] == 3 else ""}<span lang="ko">{e(x["title"])}</span></a>')
        남 = len(v["items"]) - len(공개)
        if 남:
            h += f'<span class="off">{T(f"그 밖 {편수(남, w)}은 준비 중", f"{남} more in preparation")}</span>'
        h += "</nav></details>"
    return h + "</div>"


def 각주표시(s: str) -> str:
    return re.sub(r"⁣FN(\d+)⁣", lambda m: f'<sup class="fn" data-n="{m.group(1)}">{m.group(1)}</sup>', s)


def 읽기쪽(w, u):
    경로 = 단위주소(w, u["no"])
    a = 저자이름[w["author"]]
    원문있음 = bool(u["orig"])
    h = (f'<div class="tools"><button class="btn on toc-btn" id="tocBtn" type="button">{T("목차 보기", "Contents")}</button>'
         f'<div class="seg" role="group" aria-label="{T("보기 방식", "View")}">'
         f'<button class="btn" data-mode="both">{T("대역", "Parallel")}</button><button class="btn" data-mode="ko">{T("한국어", "Korean")}</button>'
         f'<button class="btn" data-mode="fr">{T("원문", "Original")}</button></div>'
         f'<div class="seg" role="group" aria-label="{T("글자 크기", "Text size")}"><button class="btn" data-fs="-1">{T("가−", "A−")}</button><button class="btn" data-fs="1">{T("가+", "A+")}</button></div>'
         f'<input class="search" id="q" type="search" placeholder="{T("이 글에서 찾기 (한국어·원문)", "Find in this text (Korean or original)")}"><span class="hits" id="hits"></span>'
         f'<button class="btn" id="ttsBtn" type="button" aria-pressed="false" title="{T("기기의 음성 기능으로 한국어 번역을 읽어 줍니다", "Reads the Korean translation aloud with your device’s text-to-speech")}">{T("소리로 듣기", "Listen")}</button>'
         + 공유단추() +
         f'<button class="btn fs-btn" id="fsBtn" aria-pressed="false" data-on="{T("전체화면", "Full screen")}" data-off="{T("전체화면 끝", "Exit full screen")}">{T("전체화면", "Full screen")}</button></div>'
         f'<button class="fs-exit" id="fsExit" type="button" aria-label="{T("전체화면 끝", "Exit full screen")}">{T("전체화면 끝", "Exit")}</button>')
    h += (f'<article class="reader" id="reader" data-author="{e(a["name"])}" data-cite-title="{e(w["cite_title"])}" data-no="{u["no"]}" '
          f'data-unit="{e(w["unit"])}" data-label="{e(제(u["no"], w))}" data-vol="{u["vol"]}" data-cite-pre="{e(쪽앞뒤(w, u)[0])}" data-cite-post="{쪽앞뒤(w, u)[1]}" data-site="{e(SITE["name"])}">')
    원어 = w.get("orig_lang") or "fr"   # 원문 칸의 언어 표시(화면낭독기가 그 언어 발음으로 읽게)
    h += (f'<div class="head"><h1 class="no">{e(제(u["no"], w))}</h1><div class="sub" lang="ko">{e(u["title"])}{" (" + e(u["ref"]) + ")" if u["ref"] else ""}</div>'
          f'<div class="co">{e(쪽범위(w, u))}</div></div>')
    책 = KRV.get(w.get("krv_book", ""), {}).get("verses", {})
    구절 = 구절목록(u["ref"], 책) if 책 else None
    칼빈본문 = (f'<div class="ko calvin"><span class="lbl">{T("칼빈이 읽은 본문 · 프랑스어에서 옮김 (" + w.get("box_translator", "Claude 번역") + ")", "The text Calvin read · translated into Korean from the French (" + w.get("box_translator_en", "by Claude") + ")")}</span>'
              f'{각주표시(e(둥근따옴표(u["box"])))}</div>')
    if not 구절 and not u["box"].strip():
        # 본문 상자가 없는 글(신조 등)은 빈 상자를 숨긴다
        h += '<div class="verse">' if u["origbox"] else '<div class="verse" style="display:none">'
    elif 구절:
        개역 = " ".join(f'<sup class="vn">{k}</sup>{e(책[k])}' for k in 구절)
        h += (f'<div class="verse"><div class="vgrid"><div class="ko krv"><span class="lbl">{T("성경 본문 · 개역한글판", "Bible text · Korean Revised Version")}</span>{개역}</div>'
              f'{칼빈본문}</div>')
    else:
        h += f'<div class="verse">{칼빈본문}'
    h += ((f'<div class="fr frbox" lang="{원어}"><span class="lbl">{e(w["orig_label"])}</span>{e(u["origbox"])}</div>' if u["origbox"] else "") + "</div>")
    h += ('<div class="notice">' + 고지(w)
          + ("" if 원문있음 else T(" 이 글은 아직 원문 대역이 연결되지 않았습니다.", " The parallel original text has not yet been linked for this text.")) + "</div>")
    for idx, p in enumerate(sorted(u["pages"])):
        ko = "".join(본문문단(x) for x in u["pages"][p])
        if 원문있음:
            fr = "".join((f'<p lang="he" dir="rtl" style="text-align:right">{e(t)}</p>' if w.get("orig_lang") == "he"
                          else (f'<p lang="{원어}" class="uh"><b>{e(t.lstrip("#").strip())}</b></p>' if t.startswith("## ") or t.startswith("### ")
                                else f'<p lang="{원어}">{e(t)}</p>')) for t in u["orig"].get(p, []))
            오른쪽 = f'<div class="fr">{"<div class=lang>" + e(w["orig_label"]) + "</div>" if idx == 0 else ""}{fr}</div>'
        else:
            오른쪽 = f'<div class="fr-missing">{T("원문 대역은 준비 중입니다.", "The parallel original text is in preparation.")}</div>' if idx == 0 else "<div class=fr></div>"
        h += (f'<section class="row" id="p{쪽글(p)}"><div class="pg">{쪽앞뒤(w, u)[0]}{쪽글(p)}{쪽앞뒤(w, u)[1]}<button data-cite="{쪽글(p)}" title="{T("인용 표기와 이 문단 주소 복사", "Copy citation with a link to this passage")}">{T("인용", "Cite")}</button>'
              f'<button data-pshare="{쪽글(p)}" title="{T("이 문단으로 바로 열리는 주소 공유", "Share a link to this passage")}">{T("공유", "Share")}</button>'
              f'<button data-mark="p{쪽글(p)}" aria-pressed="false" title="{T("이 문단에 책갈피 (내 서재에 모임)", "Bookmark this passage (collected in My library)")}">{T("책갈피", "Bookmark")}</button>'
              f'<button data-report-p="{쪽글(p)}" title="{T("이 문단의 오역·오탈자 제보", "Report an error in this passage")}">{T("제보", "Report")}</button></div>'
              f'<div class="ko" lang="ko">{"<div class=lang>" + T("한국어 번역", "Korean translation") + "</div>" if idx == 0 else ""}{ko}</div>{오른쪽}</section>')
    if u["notes"]:
        h += f'<div class="notes" lang="ko"><h2 class="nh">{T("각주", "Notes")}</h2><ol>' + "".join(
            f'<li id="fn{k}">{re.sub(r"\{CO (\d+|[IVXLC]+|R\d+)\}", lambda m: "(" + 쪽앞뒤(w, u)[0] + m.group(1) + str(쪽앞뒤(w, u)[1]) + ")", e(둥근따옴표(n)))}</li>' for k, n in enumerate(u["notes"], 1)) + "</ol></div>"
    # 바탕 자료를 밝혀야 하는 저작: work.json 의 base_sources([{"from","to","title","url"}])로 글마다 바닥에 출처를 적는다
    for 바탕 in w.get("base_sources", []):
        if 바탕["from"] <= u["no"] <= 바탕["to"]:
            h += (f'<p class="mini" style="margin:18px 0 0">' + T("바탕 자료: HEIMATSUCHE 블로그, ", "Base material: HEIMATSUCHE blog, ")
                  + f'「{e(바탕["title"])}」(<a href="{e(바탕["url"])}" rel="nofollow">{e(바탕["url"])}</a>)</p>')
    장들 = 단위장들(w, u)
    if 장들:
        h += f'<div class="notes"><h2 class="nh">{T("성경 본문 전체 보기", "Full Bible text")}</h2>' + " · ".join(
            f'<a href="{{R}}bible/{책코드[b]["code"]}/{c}.html">{e(장이름(책코드[b]["name"], c))}</a>' for b, c in 장들) + "</div>"
    번호들 = sorted(w["units"])
    i = 번호들.index(u["no"])
    앞 = w["units"][번호들[i - 1]] if i > 0 else None
    뒤 = w["units"][번호들[i + 1]] if i + 1 < len(번호들) else None
    h += '<div class="pager">' + (
        f'<a href="{{R}}{단위주소(w, 앞["no"])}"><small>{T("이전", "Previous")}</small>{e(제(앞["no"], w))} {e(앞["title"])}</a>' if 앞 else '<span style="flex:1"></span>') + (
        f'<a class="next" href="{{R}}{단위주소(w, 뒤["no"])}"><small>{T("다음", "Next")}</small>{e(제(뒤["no"], w))} {e(뒤["title"])}</a>' if 뒤 else '<span style="flex:1"></span>') + "</div>"
    h += "</article>"
    강해 = w.get("genre") in ("sermons", "commentaries")
    빵 = [("", SITE["name"]), ("creeds/", T("신조", "Creeds")) if w.get("genre") == "catechisms" else ("books/", T("도서", "Books"))] + ([("expositions/", T("주석·설교", "Commentaries & Sermons"))] if 강해 else []) + [
         (f'{a["id"]}/', a["name"]), (저작주소(w), w["title"]), (None, 제(u["no"], w))]
    쪽제목 = T(f'{a["name"]} 「{w["title"]}」 {제(u["no"], w)}', f'{a["name"]}, {w["title"]}, {제(u["no"], w)}')
    쪽들[경로] = 틀(경로, 쪽제목, h, "creeds" if w.get("genre") == "catechisms" else "books", 빵, 서가(w, u["no"]),
                  설명=T(f'{쪽제목} {u["title"]}' + (f'({u["ref"]})' if u["ref"] else "") + ' 한국어 번역과 원문 대역',
                        f'{쪽제목}' + (f' ({u["ref"]})' if u["ref"] else "") + ': Korean translation side by side with the original'),
                  그림=공유그림주소(w),
                  구조={"@type": "Chapter", "name": f'{제(u["no"], w)} {u["title"]}'.strip(), "inLanguage": "ko",
                        "url": f'{SITE.get("base_url", "").rstrip("/")}/{경로}', "isAccessibleForFree": True,
                        "license": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "author": {"@type": "Person", "name": a["name"]},
                        "isPartOf": {"@type": "Book", "name": w["title"], "url": f'{SITE.get("base_url", "").rstrip("/")}/{저작주소(w)}'}})


def 소개쪽들():
    if LANG == "en":
        소개쪽들_영()
        return
    빵 = lambda t: [("", SITE["name"]), ("about/", "소개"), (None, t)]
    소개 = f"""<h1>도서관 소개</h1><p class="lead">{e(SITE['name'])}({e(SITE['en'])})는 서양 기독교 고전을 한국어로 옮겨 무료로 공개하는 온라인 도서관입니다.</p>
<h2>왜 만드는가</h2><p>영어권에는 교부와 종교개혁자, 청교도의 저작을 무료로 읽을 수 있는 도서관이 오래전부터 있습니다. 한국어로는 그런 서고가 없어서, 원어를 모르는 목회자와 신학생, 성도가 원전에 닿기 어렵습니다. 이 도서관은 그 빈자리를 채우려 합니다.</p>
<h2>무엇이 다른가</h2><table class="t"><tr><th style="width:160px">특징</th><th>내용</th></tr>
<tr><td>기독교 고전 전문</td><td>교부, 종교개혁, 청교도 저작에 집중합니다.</td></tr>
<tr><td>원어 직접 번역</td><td>중역하지 않고 원문에서 옮깁니다.</td></tr>
<tr><td>학술 쪽수 인용</td><td>원전 전집의 쪽수로 원문과 번역을 맞대어, 논문과 설교에서 그대로 인용할 수 있습니다.</td></tr>
<tr><td>조건 없는 공개</td><td>번역문 CC0. 비영리 조건도 붙이지 않습니다.</td></tr></table>
<h2>도서관의 짜임</h2><table class="t"><tr><th style="width:160px">탭</th><th>내용</th></tr>
<tr><td>성경</td><td>개역한글판 66권과, 책·장마다 이 도서관의 설교와 주석을 함께 봅니다.</td></tr>
<tr><td>신조</td><td>신경과 신앙고백, 요리문답입니다.</td></tr>
<tr><td>도서</td><td>이 도서관의 모든 저작입니다. 주석과 설교, 교리서, 서신, 경건 서적과 총서를 갈래, 시대, 원어로 골라 보고, 주석·설교는 성경 66권 차례로도 찾습니다.</td></tr>
<tr><td>시편찬송</td><td>한국어 제네바 시편가 186장(악보 PDF·가사)과 개역한글판 시편 150편입니다.</td></tr>
<tr><td>저자</td><td>시대 순으로 정리한 저자와 저자별 저작입니다.</td></tr>
<tr><td>칼럼</td><td>개혁파 신앙으로 삶과 가정, 교회 생활의 물음을 다루는 글을 게시판으로 모았습니다.</td></tr>
<tr><td>원전</td><td>번역의 저본인 원전 전집의 권별 지도입니다.</td></tr>
<tr><td>찾기</td><td>저자, 저작, 제목, 성경 구절로 찾습니다.</td></tr></table>
<h2>어떻게 운영하는가</h2><p>회원 가입, 광고, 후원 결제가 없는 정적 사이트입니다. 무료 호스팅에 파일만 올려 운영하므로 운영비가 들지 않습니다. 원고와 사이트 파일은 공개 저장소에 두어, 누구나 내려받아 보관하거나 다른 곳에 다시 올릴 수 있습니다.</p>
<h2>관계 밝힘</h2><p>이 도서관은 어떤 교단, 학교, 해외 도서관과도 소속 관계가 없는 개인의 비영리 작업입니다.</p>"""
    원칙 = """<h1>이 도서관의 원칙</h1><p class="lead">무엇을 싣고, 어떻게 옮기고, 어떤 조건으로 공개하는지 밝혀 둡니다.</p>
<h2>싣는 것</h2><dl class="def">
<dt>공유 저작물만</dt><dd>저자 사망 후 70년이 지났고, 원전 판본도 공유 저작물인 것만 싣습니다. 칼빈 저작은 칼빈 전집(Ioannis Calvini Opera, 1863–1900)과 16세기 초판을 저본으로 합니다.</dd>
<dt>싣지 않는 것</dt><dd>현대 비평판(Supplementa Calviniana, 새 전집 등), 저작권이 살아 있는 현대 번역, 다른 사이트가 덧붙인 소개글·표지·전자책 편집물은 쓰지 않습니다.</dd></dl>
<h2>옮기는 방식</h2><dl class="def">
<dt>원어에서 직접</dt><dd>영어 번역을 거치지 않고 원문(프랑스어, 라틴어 등)에서 바로 옮깁니다.</dd>
<dt>쪽 단위 대역</dt><dd>원문과 번역은 원전 쪽(예: CO 34:n) 단위로 맞대어 놓습니다. 쪽 표시 옆 「인용」을 누르면 인용 표기가 복사됩니다.</dd>
<dt>문체</dt><dd>설교는 합쇼체로 옮깁니다. 성경 본문은 저작재산권 보호 기간이 만료된 『성경전서 개역한글판』(1961)으로 통일합니다.</dd>
<dt>설교 첫머리 본문 상자</dt><dd>개역한글판 본문과, 칼빈이 설교 때 읽은 프랑스어 성경 본문을 옮긴 문장을 나란히 둡니다. 칼빈은 자기가 읽은 본문의 낱말을 짚어 설교하므로 두 본문을 함께 보아야 설교가 잘 이해됩니다. 칼빈 본문의 번역은 Claude가 프랑스어에서 옮긴 것이며, 원문은 그 아래에 그대로 둡니다.</dd>
<dt>함께 싣는 성경 번역본</dt><dd>개역한글판 외에 제네바 성경(1599), 흠정역(KJV), World English Bible, Berean Standard Bible을 함께 싣습니다. 모두 저작권이 없는 퍼블릭 도메인 본문이며, 외국어 번역본은 대조용 참고 자료입니다. 외경(제2경전)은 싣지 않습니다.</dd>
<dt>AI 번역판</dt><dd>번역에 생성형 AI(Claude)를 썼고, 신학 전문가의 감수는 거치지 않았습니다. 그래서 모든 번역은 「AI 번역판 · 신학 감수 전」입니다. 인용할 때는 원문(CO 권:쪽)을 확인해 주십시오.</dd></dl>
<h2>이용 조건</h2><div class="box">번역문은 CC0 1.0 퍼블릭 도메인 기증으로 공개합니다. 누구나 허락 없이 복제, 배포, 수정, 출판할 수 있습니다. 출처를 밝혀 주시면 고맙지만 의무는 아닙니다.</div>
<h2>이름과 로고</h2><div class="box">CC0는 번역문의 저작권에만 적용됩니다. ‘KLCCL’과 ‘한국어 기독교 고전 도서관’이라는 이름, 로고, 표지 디자인은 CC0 공개에 포함되지 않으며 허락 없이 쓸 수 없습니다(CC0 1.0 법률 문서 4항 가: 상표권은 포기하거나 허락하지 않음). 번역문을 다시 펴내실 때는 이 이름과 로고, KLCCL 표지를 쓰지 마시고, KLCCL이 펴냈거나 인정한 판처럼 보이게 하지 말아 주십시오. ‘KLCCL’은 상표등록 출원을 준비 중인 표장이므로, 허락 없이 쓰거나 이와 혼동되는 이름·로고를 쓰지 마십시오. “KLCCL의 번역을 바탕으로 했습니다”처럼 출처를 사실대로 밝히는 것은 허락 없이 하셔도 됩니다. 이름이나 로고를 쓰고 싶으시면 klccl.org@gmail.com으로 문의해 주십시오.</div>
<h2>판과 정본</h2><p>모든 PDF의 판권면에는 판 번호(예: 2612241023판, 한국 시각 연월일시분)를 적습니다. 번역은 오류 제보와 감수에 따라 계속 고쳐지므로 최신 정본은 언제나 klccl.org에 있습니다. 다른 곳에서 받은 파일이나 다시 찍은 책은 옛 판일 수 있으니, 판 번호를 이 도서관의 PDF와 견주어 보십시오.</p>
<h2>고침과 기록</h2><p>오류 제보는 <a href="{R}about/contribute/">참여·제보·번역 신청</a> 쪽의 방법으로 받습니다. 고친 내용은 판 번호와 함께 기록해, 어느 판을 인용했는지 알 수 있게 합니다.</p>"""
    gh, em = SITE["contact"].get("github"), SITE["contact"].get("email")
    제보 = f"""<h1>참여·제보·번역 신청</h1><p class="lead">오역, 빠진 문장, 어색한 표현, 성경 구절 오류를 알려 주십시오. 신학 지식이 없어도 이상하게 읽히는 곳이면 충분합니다. 읽고 싶은 책의 번역을 신청하실 수도 있고, 사이트를 쓰기 불편한 점도 같은 방법으로 알려 주시면 됩니다.</p>
<h2>제보 방법</h2><table class="t"><tr><th style="width:160px">방법</th><th>안내</th></tr>
<tr><td>문단의 「제보」 단추</td><td>읽기 화면의 각 문단 머리(쪽 표시 옆)에 있는 「제보」 단추를 누르면, 저작·편·쪽·문단 주소가 채워진 양식이 열립니다. 문제가 되는 문장을 먼저 골라 두면 그 글도 함께 채워집니다. 가장 빠르고 정확한 방법입니다.</td></tr>
{f'<tr><td>GitHub 이슈</td><td><a href="{e(gh)}/issues" target="_blank" rel="noopener">저장소 이슈 쪽</a>에 새 글을 남겨 주십시오.</td></tr>' if gh else ''}
<tr><td>이메일</td><td>{f'<a href="mailto:{e(em)}">{e(em)}</a> 으로 보내 주십시오.' if em else '운영자 주소를 정하면 이곳에 적습니다.'}</td></tr></table>
<h2>적어 주시면 좋은 것</h2><div class="box">저작: 칼빈 「욥기 설교」 제62편<br>쪽: CO 34:3 (쪽 표시 옆 「인용」 단추로 복사할 수 있습니다)<br>현재 번역: (문제가 되는 문장)<br>제안: (고친 문장, 있으면)<br>까닭: (원문 근거나 어색한 이유, 짧게)</div>
<h2>번역 신청</h2><p>아직 번역되지 않은 저작, 또는 이미 오른 저작의 남은 권과 편을 먼저 번역해 달라고 신청하실 수 있습니다. 위의 제보 방법(GitHub 이슈나 이메일)으로 보내 주시면, 원문을 구할 수 있는지와 저작권을 확인한 뒤 진행 현황에 올리고 차례를 정합니다.</p>
<div class="box">저자와 저작: (예: 칼빈 「이사야 주석」, 투레티누스 「변증신학 강요」 3권)<br>원하는 범위: (책 전체, 특정 권이나 장, 특정 설교 등)<br>원문 소재: (알고 계시면 디지털 원문이나 스캔본의 주소)<br>신청 까닭: (짧게, 적지 않으셔도 됩니다)</div>
<p class="mini">이 도서관은 공유 저작물만 다룹니다. 저자가 세상을 떠난 지 70년이 지났고 저본으로 쓸 판본의 저작권도 끝난 책이어야 하며, 이 조건을 확인할 수 없으면 신청을 받더라도 진행하지 못할 수 있습니다. 신청 순서보다 원문 확보와 작업 상황에 따라 차례가 정해집니다.</p>
<h2>함께하기</h2><p>원문을 읽을 수 있는 분의 감수, 신학 용어 검토, 원전 판본 조사를 환영합니다. 참여하신 분의 이름은 원하시면 고친 이력에 남깁니다.</p>"""
    접근 = f"""<h1>접근성</h1><p class="lead">시각장애, 저시력, 색각 이상, 손 사용의 불편, 읽기의 어려움이 있는 분도 이 도서관의 글을 읽을 수 있도록 힘씁니다.</p>
<h2>기준</h2><p>국제 웹 접근성 지침 WCAG 2.1의 AA 수준과 한국형 웹 콘텐츠 접근성 지침(KWCAG 2.2)을 목표로 삼습니다. 화면을 고칠 때마다 자동 검사 도구로 확인하고, 사람이 직접 살펴야 하는 부분은 차례로 점검합니다.</p>
<h2>갖춘 기능</h2><ul>
<li><b>본문으로 건너뛰기:</b> 키보드로 처음 Tab을 누르면 메뉴를 건너뛰고 본문으로 가는 링크가 나타납니다.</li>
<li><b>화면낭독기:</b> 쪽마다 제목 구조와 메뉴 이름을 달았고, 원문 칸에는 언어(라틴어, 프랑스어, 독일어, 네덜란드어, 영어, 히브리어 등)를 표시해 그 언어의 발음으로 읽히게 했습니다.</li>
<li><b>글자 크기와 화면 색:</b> 읽기 화면의 가−·가+ 단추로 글자를 키우고 줄일 수 있습니다. 라이트, 다크, 리딩 세 가지 화면 색을 고를 수 있고, 글자와 바탕의 명도 대비는 4.5:1 이상으로 맞췄습니다.</li>
<li><b>한국어·원문 따로 보기:</b> 대역, 한국어만, 원문만 가운데 골라 읽을 수 있습니다.</li>
<li><b>소리로 듣기:</b> 읽기 화면의 「소리로 듣기」 단추를 누르면 쓰시는 기기나 브라우저의 음성으로 한국어 번역을 읽어 드립니다. 화면낭독기를 쓰시는 분은 쓰시던 낭독기로 읽으셔도 됩니다.</li>
<li><b>움직임 줄이기:</b> 기기에서 '동작 줄이기'를 켜 두시면 화면 이동 효과를 끕니다.</li></ul>
<h2>알려진 한계</h2><ul>
<li>PDF 파일은 인쇄용 조판이라 화면낭독기로 읽기에 불편할 수 있습니다. 같은 내용을 웹 읽기 화면에서 읽으시기를 권합니다.</li>
<li>원문은 옛 판본을 글자 인식(OCR)한 것이라 잘못 읽힌 글자가 남아 있을 수 있습니다.</li>
<li>성경 읽기 화면의 책 모양 쪽넘김은 화면낭독기에서 다소 불편할 수 있습니다.</li></ul>
<h2>불편 신고</h2><p>쓰기 어려운 곳, 읽히지 않는 곳, 키보드로 닿지 않는 단추가 있으면 알려 주십시오. 쓰신 기기와 브라우저, 보조기기(예: 센스리더, NVDA, VoiceOver, TalkBack)와 쪽 주소를 함께 적어 주시면 빨리 고칠 수 있습니다.</p>
<table class="t"><tr><th style="width:160px">방법</th><th>안내</th></tr>
{f'<tr><td>GitHub 이슈</td><td><a href="{e(gh)}/issues" target="_blank" rel="noopener">저장소 이슈 쪽</a>에 새 글을 남겨 주십시오.</td></tr>' if gh else ''}
<tr><td>이메일</td><td>{f'<a href="mailto:{e(em)}">{e(em)}</a> 으로 보내 주십시오.' if em else '운영자 주소를 정하면 이곳에 적습니다.'}</td></tr></table>
<p class="mini">받은 신고는 확인한 뒤 고치고, 고친 내용은 소식에 적습니다.</p>"""
    소식 = '<h1>소식</h1><p class="mini">새 번역 소식은 <a href="{R}feed.xml">RSS</a>로도 받아 볼 수 있습니다.</p><table class="t"><tr><th style="width:120px">날짜</th><th>내용</th></tr>' + "".join(
        f"<tr><td>{e(d)}</td><td>{e(t)}</td></tr>" for d, t in LIB["news"]) + "</table>"
    쪽들["about/index.html"] = 틀("about/index.html", "소개", 소개, "about", 빵("소개"), 하위="about")
    쪽들["about/principles/index.html"] = 틀("about/principles/index.html", "원칙", 원칙, "about", 빵("원칙"), 하위="principles")
    쪽들["about/contribute/index.html"] = 틀("about/contribute/index.html", "참여·제보·번역 신청", 제보, "about", 빵("참여·제보·번역 신청"), 하위="contribute")
    쪽들["about/accessibility/index.html"] = 틀("about/accessibility/index.html", "접근성", 접근, "about", 빵("접근성"), 하위="accessibility")
    쪽들["about/news/index.html"] = 틀("about/news/index.html", "소식", 소식, "about", 빵("소식"), 하위="news")
    b = SITE.get("base_url", "").rstrip("/")
    쪽들["404.html"] = 틀("404.html", "찾을 수 없음",
                         f'<h1>쪽을 찾을 수 없습니다</h1><p><a href="{b + "/" if b else "{R}"}">홈으로 가기</a> · <a href="{b + "/search/" if b else "{R}search/"}">찾기</a></p>')


def 소개쪽들_영():
    """소개 쪽 영문판"""
    빵 = lambda t: [("", SITE["name"]), ("about/", "About"), (None, t)]
    소개 = f"""<h1>About the library</h1><p class="lead">{e(SITE['name'])} ({e(SITE['full'])}) is an online library that translates Western Christian classics into Korean and makes them freely available.</p>
<h2>Why we are building it</h2><p>English readers have long had libraries where the works of the Church Fathers, the Reformers, and the Puritans can be read for free. There has been no such collection in Korean, so pastors, theological students, and church members who do not read the original languages find it hard to reach the primary sources. This library seeks to fill that gap.</p>
<h2>What makes it different</h2><table class="t"><tr><th style="width:160px">Feature</th><th>Description</th></tr>
<tr><td>Christian classics only</td><td>The library concentrates on patristic, Reformation, and Puritan works.</td></tr>
<tr><td>Direct translation</td><td>Works are translated from the original languages, not through an intermediate translation.</td></tr>
<tr><td>Scholarly page citations</td><td>The original and the translation are aligned by the page numbers of the standard edition, so they can be cited directly in papers and sermons.</td></tr>
<tr><td>Open without conditions</td><td>Translations are CC0. Not even a non-commercial condition is attached.</td></tr></table>
<h2>How the library is organized</h2><table class="t"><tr><th style="width:160px">Tab</th><th>Contents</th></tr>
<tr><td>Bible</td><td>The 66 books of the Korean Revised Version, with this library's sermons and commentaries for each book and chapter.</td></tr>
<tr><td>Creeds</td><td>The creeds, confessions, and catechisms.</td></tr>
<tr><td>Books</td><td>All the works in the library. Commentaries, sermons, doctrinal works, letters, devotional books, and series, filtered by genre, era, and original language; commentaries and sermons can also be found by the 66 books of the Bible.</td></tr>
<tr><td>Psalter</td><td>The 150 psalms of the Korean Genevan Psalter (score PDFs, lyrics) and the 150 psalms of the Korean Revised Version.</td></tr>
<tr><td>Authors</td><td>Authors in chronological order, with their works.</td></tr>
<tr><td>Columns</td><td>Short essays on questions of life, family, and church from the Reformed faith, arranged as a board.</td></tr>
<tr><td>Search</td><td>Search by author, work, title, and Bible reference.</td></tr></table>
<h2>Languages</h2><p>The library is a Korean library: the translations, the PDFs, and the psalter lyrics are in Korean, alongside the original Latin, French, or Dutch. These English pages translate the menus, descriptions, and guides so that readers who do not read Korean can find their way around and locate the original texts.</p>
<h2>How it is run</h2><p>It is a static site with no sign-up, no advertising, and no donation payments. It runs simply by placing files on free hosting, so there are no operating costs. The manuscripts and site files are kept in a public repository, so anyone can download and keep them or republish them elsewhere.</p>
<h2>Affiliation</h2><p>This library is a private, non-profit project with no affiliation to any denomination, school, or foreign library.</p>"""
    원칙 = """<h1>Principles of this library</h1><p class="lead">What we include, how we translate, and on what terms we publish.</p>
<h2>What we include</h2><dl class="def">
<dt>Public domain only</dt><dd>Only works whose authors died more than 70 years ago, in editions that are themselves in the public domain, are included. Calvin's works are translated from Calvin's collected works (Ioannis Calvini Opera, 1863–1900) and sixteenth-century first editions.</dd>
<dt>What we do not use</dt><dd>Modern critical editions (Supplementa Calviniana, new collected editions, etc.), modern translations still under copyright, and introductions, covers, or e-book editions added by other sites are not used.</dd></dl>
<h2>How we translate</h2><dl class="def">
<dt>Directly from the original</dt><dd>Works are translated directly from the original (French, Latin, etc.), not through an English translation.</dd>
<dt>Page-by-page parallel text</dt><dd>The original and the translation are aligned page by page in the source edition (e.g. CO 34:n). Click "Cite" next to a page marker to copy a citation.</dd>
<dt>Style</dt><dd>Sermons are rendered in the formal Korean polite style. Bible quotations follow the Korean Revised Version (1961), whose copyright has expired.</dd>
<dt>The Scripture box at the start of a sermon</dt><dd>The Korean Revised Version text is set beside a translation of the French Bible text Calvin read when preaching. Since Calvin preaches by working through the words of the text he read, the two are best read together. The translation of Calvin's text is by Claude from the French, and the original is kept below it.</dd>
<dt>Bible versions included</dt><dd>Besides the Korean Revised Version, the Geneva Bible (1599), the King James Version, the World English Bible, and the Berean Standard Bible are included. All are public-domain texts, and the foreign-language versions are reference material for comparison. The Apocrypha (deuterocanonical books) are not included.</dd>
<dt>AI translation</dt><dd>Generative AI (Claude) was used for the translation, and it has not been reviewed by theological experts. Every translation is therefore marked "AI translation · not yet theologically reviewed." When quoting, please check the original (CO volume:page).</dd></dl>
<h2>Terms of use</h2><div class="box">The translations are released as a CC0 1.0 public-domain dedication. Anyone may copy, distribute, modify, and publish them without permission. Crediting the source is appreciated but not required.</div>
<h2>Name and logo</h2><div class="box">CC0 applies only to the copyright in the translations. The names “KLCCL” and “Korean-Language Christian Classics Library,” the logo, and the cover designs are not part of the CC0 release and may not be used without permission (CC0 1.0 legal code, section 4(a): trademark rights are not waived or licensed). If you republish the translations, please do not use these names, the logo, or KLCCL covers, and do not present your edition as published or endorsed by KLCCL. “KLCCL” is a mark for which trademark registration is being prepared; please do not use it, or any name or logo that could be confused with it, without permission. Stating the source factually, such as “based on the KLCCL translation,” needs no permission. To ask about using the name or logo, write to klccl.org@gmail.com.</div>
<h2>Editions and the authoritative text</h2><p>Every PDF records its edition number on the copyright page (for example, edition 2612241023: year, month, day, hour, minute in Korea time). The translations keep being corrected through error reports and review, so the latest authoritative text is always at klccl.org. Files obtained elsewhere and reprinted books may be older editions; compare the edition number with the PDF in this library.</p>
<h2>Corrections and records</h2><p>Error reports are received as described on the <a href="{R}about/contribute/">Contribute, report &amp; request</a> page. Corrections are recorded with edition numbers so that it is clear which edition was cited.</p>"""
    gh, em = SITE["contact"].get("github"), SITE["contact"].get("email")
    제보 = f"""<h1>Contribute, report &amp; request</h1><p class="lead">Please let us know about mistranslations, omitted sentences, awkward expressions, or wrong Bible references. You do not need theological training; a place that reads oddly is enough. You can also request a translation of a book you would like to read, and report anything that makes the site hard to use, in the same way.</p>
<h2>How to report</h2><table class="t"><tr><th style="width:160px">Method</th><th>Details</th></tr>
<tr><td>The "Report" button</td><td>In the reading view, each passage header (next to the page marker) has a "Report" button. It opens a form already filled in with the work, part, page, and a link to the passage. Select the problem text first and it is filled in too. This is the quickest and most precise way.</td></tr>
{f'<tr><td>GitHub issues</td><td>Please open a new issue on the <a href="{e(gh)}/issues" target="_blank" rel="noopener">repository issues page</a>.</td></tr>' if gh else ''}
<tr><td>Email</td><td>{f'Please write to <a href="mailto:{e(em)}">{e(em)}</a>.' if em else 'The address will be given here once it is set.'}</td></tr></table>
<h2>Helpful details</h2><div class="box">Work: Calvin, Sermons on Job, Sermon 62<br>Page: CO 34:3 (copy it with the "Cite" button next to the page marker)<br>Current translation: (the sentence in question)<br>Suggestion: (a corrected sentence, if you have one)<br>Reason: (the basis in the original or why it reads oddly, briefly)</div>
<p>Reports may be written in English or Korean.</p>
<h2>Request a translation</h2><p>You can ask for a work that has not yet been translated, or for the remaining volumes or parts of a work already in the library, to be translated next. Send the request by one of the methods above (GitHub issue or email). We check whether the original text can be obtained and whether it is free of copyright, then add it to the progress page and set its place in the queue.</p>
<div class="box">Author and work: (e.g. Calvin, Commentary on Isaiah; Turretin, Institutes of Elenctic Theology, vol. 3)<br>Scope: (the whole work, a particular volume or chapter, particular sermons, etc.)<br>Where the original is: (a link to a digital text or scan, if you know one)<br>Reason: (briefly; optional)</div>
<p class="mini">This library works only with public-domain texts: the author must have died more than 70 years ago and the edition used as the source must also be out of copyright. If this cannot be confirmed, a request may not be taken up. The order depends on obtaining the original and on the work in hand rather than on the order of requests.</p>
<h2>Join in</h2><p>Reviews by readers of the original languages, checks of theological terminology, and research on source editions are all welcome. If you wish, your name will be recorded in the correction history.</p>"""
    접근 = f"""<h1>Accessibility</h1><p class="lead">We aim to make the texts in this library readable for people with blindness, low vision, color-vision differences, limited hand use, or reading difficulties.</p>
<h2>Standard</h2><p>We aim for Level AA of the Web Content Accessibility Guidelines (WCAG) 2.1 and the Korean Web Content Accessibility Guidelines (KWCAG 2.2). Each change to the pages is checked with an automated testing tool, and the parts that need a human check are reviewed in turn.</p>
<h2>Features</h2><ul>
<li><b>Skip to main content:</b> the first Tab press shows a link that skips the menus and goes straight to the text.</li>
<li><b>Screen readers:</b> every page has a heading structure and named menus, and the original-text column is marked with its language (Latin, French, German, Dutch, English, Hebrew, etc.) so that it is read with that language's pronunciation.</li>
<li><b>Text size and colors:</b> the A− / A+ buttons on the reading page change the text size. There are three color modes (Light, Dark, Reading), and text contrast is at least 4.5:1.</li>
<li><b>Separate views:</b> read side by side, Korean only, or original only.</li>
<li><b>Listen:</b> the Listen button on the reading page reads the Korean translation aloud with your device's or browser's voice. Screen-reader users can keep using their own screen reader.</li>
<li><b>Reduced motion:</b> if “reduce motion” is turned on in your device settings, scrolling effects are switched off.</li></ul>
<h2>Known limitations</h2><ul>
<li>The PDF files are typeset for print and may be hard to use with a screen reader. Please read the same text on the web reading pages.</li>
<li>The original texts come from OCR of old editions and may still contain misread characters.</li>
<li>The book-style page turning of the Bible reader may be awkward with a screen reader.</li></ul>
<h2>Report a barrier</h2><p>Please tell us about anything that is hard to use, cannot be read, or cannot be reached with the keyboard. Including your device, browser, assistive technology (e.g. NVDA, JAWS, VoiceOver, TalkBack), and the page address helps us fix it quickly.</p>
<table class="t"><tr><th style="width:160px">Method</th><th>Details</th></tr>
{f'<tr><td>GitHub issues</td><td>Please open a new issue on the <a href="{e(gh)}/issues" target="_blank" rel="noopener">repository issues page</a>.</td></tr>' if gh else ''}
<tr><td>Email</td><td>{f'Please write to <a href="mailto:{e(em)}">{e(em)}</a>.' if em else 'The address will be given here once it is set.'}</td></tr></table>
<p class="mini">Reports are checked and fixed, and the fixes are recorded in the News.</p>"""
    소식 = '<h1>News</h1><table class="t"><tr><th style="width:120px">Date</th><th>Item</th></tr>' + "".join(
        f"<tr><td>{e(d)}</td><td>{e(t)}</td></tr>" for d, t in LIB["news"]) + "</table>"
    쪽들["about/index.html"] = 틀("about/index.html", "About", 소개, "about", 빵("About the library"), 하위="about")
    쪽들["about/principles/index.html"] = 틀("about/principles/index.html", "Principles", 원칙, "about", 빵("Principles"), 하위="principles")
    쪽들["about/contribute/index.html"] = 틀("about/contribute/index.html", "Contribute, report & request", 제보, "about", 빵("Contribute, report & request"), 하위="contribute")
    쪽들["about/accessibility/index.html"] = 틀("about/accessibility/index.html", "Accessibility", 접근, "about", 빵("Accessibility"), 하위="accessibility")
    쪽들["about/news/index.html"] = 틀("about/news/index.html", "News", 소식, "about", 빵("News"), 하위="news")


# ------------------------------------------------------------------
# 4. 쓰기
# ------------------------------------------------------------------
def 새소식받기():
    """새 번역 소식 RSS(docs/feed.xml). catalog/library.json 의 news 를 날짜순으로, 글 속 「제목」과 맞는 도서가 있으면 그 쪽으로 잇는다"""
    from email.utils import format_datetime
    b = SITE.get("base_url", "").rstrip("/")
    if not b:
        return
    KST = timezone(timedelta(hours=9))
    고르기 = lambda t: re.sub(r"\s+|권", "", t)   # 띄어쓰기와 '권' 차이('2' / '2권')는 보지 않는다
    제목들 = sorted(((고르기(w["title"]), w) for w in WORKS), key=lambda x: -len(x[0]))
    소식들 = sorted(enumerate(LIB["news"]), key=lambda x: (x[1][0], -x[0]), reverse=True)[:40]
    항목 = ""
    for i, (날, 글) in 소식들:
        링크 = f"{b}/about/news/"
        m = re.search(r"「([^」]+)」", 글)
        if m:
            찾을 = 고르기(m.group(1))
            맞음 = next((w for t, w in 제목들 if t and (t in 찾을 or 찾을 in t)), None)
            if 맞음:
                링크 = f"{b}/{저작주소(맞음)}"
        제목 = 글.split(":")[0].strip() if ":" in 글[:80] else 글[:60]
        시각 = datetime.strptime(날, "%Y-%m-%d").replace(hour=9, tzinfo=KST)
        항목 += (f"<item><title>{html.escape(제목)}</title><link>{html.escape(링크)}</link>"
                 f"<guid isPermaLink=\"false\">{b}/news/{날}/{len(LIB['news']) - i}</guid>"
                 f"<pubDate>{format_datetime(시각)}</pubDate><description>{html.escape(글)}</description></item>")
    지금 = format_datetime(datetime.now(KST))
    (출력 / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f'<title>{html.escape(SITE["name"] + " " + SITE["full"])} 새 번역 소식</title><link>{b}/</link>'
        f'<atom:link href="{b}/feed.xml" rel="self" type="application/rss+xml"/>'
        f'<description>{html.escape(SITE["tagline"])}</description><language>ko</language><lastBuildDate>{지금}</lastBuildDate>'
        f'<image><url>{b}/assets/icons/icon-192.png</url><title>{html.escape(SITE["name"])}</title><link>{b}/</link></image>'
        f'{항목}</channel></rss>', encoding="utf-8")


def 검색표시(경로: str, 글: str) -> str:
    """본문 전체 찾기(Pagefind) 표시를 단다. 한국어 번역 본문(읽기 쪽)과 칼럼 글만 색인하고,
    원문·성경 본문·쪽 표시·안내·쪽 넘김 단추는 색인에서 뺀다. 결과 제목과 저자·저작 거르기 값도 여기서 정한다"""
    if 경로.startswith("en/"):
        return 글
    if 경로 in 본문경로:
        m = re.search(r'<article class="reader" id="reader"([^>]*)>', 글)
        if not m:
            return 글
        속성 = dict(re.findall(r'data-([a-z\-]+)="([^"]*)"', m.group(1)))
        부제 = re.search(r'<div class="sub"[^>]*>(.*?)</div>', 글)
        부제 = re.sub(r"<[^>]+>", "", 부제.group(1)) if 부제 else ""
        제목 = f'{html.unescape(속성.get("cite-title", ""))} {html.unescape(속성.get("label", ""))}' + (f' · {html.unescape(부제)}' if 부제 else "")
        표 = (f'<span hidden data-pagefind-filter="author">{속성.get("author", "")}</span>'
             f'<span hidden data-pagefind-filter="work">{속성.get("cite-title", "")}</span>')
        글 = 글.replace(m.group(0), m.group(0)[:-1] + f' data-pagefind-body data-pagefind-meta="title:{e(제목)}">' + 표, 1)
        글 = re.sub(r'(<[a-z]+ class="?(?:pg|fr|lang|verse|notice|pager)"?)(?=[ >])', r'\1 data-pagefind-ignore', 글)
        return 글
    if re.fullmatch(r"columns/\d+\.html", 경로):
        h1 = re.search(r"<h1>(.*?)</h1>", 글)
        제목 = re.sub(r"<[^>]+>", " ", h1.group(1)).replace("  ", " ").strip() if h1 else ""
        return 글.replace('<div class="column-body">', f'<div class="column-body" data-pagefind-body data-pagefind-meta="title:{e(html.unescape(제목))}">'
                         '<span hidden data-pagefind-filter="author">KLCCL</span><span hidden data-pagefind-filter="work">칼럼</span>', 1)
    return 글


def 쓰기():
    if 출력.exists():
        shutil.rmtree(출력)
    for 경로, 글 in 쪽들.items():
        f = 출력 / 경로
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(검색표시(경로, 글), encoding="utf-8")
    shutil.copytree(뿌리 / "assets", 출력 / "assets")
    # 파비콘: 브라우저가 기본으로 찾는 /favicon.ico 자리에도 둔다
    shutil.copy2(뿌리 / "assets" / "icons" / "favicon.ico", 출력 / "favicon.ico")
    # 권별 PDF 복사: content/<저자>/<저작>/pdf/<파일> → docs/<저작주소>pdf/<파일>
    for w in WORKS:
        for v in w["volumes"]:
            if isinstance(v.get("pdf"), str) and not v.get("pdf_url"):   # 바깥에 둔 PDF는 사이트에 복사하지 않는다
                원본 = 뿌리 / "content" / w["author"] / w["id"] / "pdf" / v["pdf"]
                if 원본.exists():
                    (출력 / 저작주소(w) / "pdf").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(원본, 출력 / 저작주소(w) / "pdf" / v["pdf"])
        그림 = 공유그림.get(f'{w["author_dir"]}/{w["id"]}')
        if 그림:
            (출력 / 저작주소(w)).mkdir(parents=True, exist_ok=True)
            shutil.copy2(그림, 출력 / 저작주소(w) / "share.jpg")
        표지폴더 = 뿌리 / "content" / w["author"] / w["id"] / "cover"
        if 표지폴더.exists():
            shutil.copytree(표지폴더, 출력 / 저작주소(w) / "cover", dirs_exist_ok=True)
    # 한국어 제네바 시편가: content/psalter/genevan/{pdf,img,mp3} → docs/psalter/ (MusicXML은 공개하지 않음)
    for 하위 in ("pdf", "img", "mp3"):
        if (PSALTER_DIR / 하위).exists():
            shutil.copytree(PSALTER_DIR / 하위, 출력 / "psalter" / 하위)
    # 책 모양 읽기용 성경 본문: data/<번역본>/<책코드>.json = {"name", "chapters": [[[절, 본문], …], …]}
    for ver in VERSIONS:
        폴더 = 출력 / "data" / ver["id"]
        폴더.mkdir(parents=True, exist_ok=True)
        if ver["id"] == "krv":
            책별 = {}
            for b in BIBLE["books"]:
                장들 = {}
                for k, t in KRV.get(b["abbr"], {}).get("verses", {}).items():
                    c, v = map(int, k.split(":"))
                    장들.setdefault(c, []).append([v, t])
                책별[b["code"]] = {c: sorted(l) for c, l in 장들.items()}
        else:
            책별 = VPL읽기(뿌리 / "catalog" / "versions" / f'{ver["id"]}.vpl.txt')
        for b in BIBLE["books"]:
            장들 = 책별.get(b["code"], {})
            배열 = [장들.get(c, []) for c in range(1, max(장들, default=0) + 1)]
            (폴더 / f'{b["code"]}.json').write_text(
                json.dumps({"name": b["name"], "chapters": 배열}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (출력 / ".nojekyll").write_text("", encoding="utf-8")   # GitHub Pages가 파일을 가공하지 않게
    새소식받기()
    # 휴대폰 앱(PWA): 서비스 워커는 사이트 뿌리에 두어야 모든 쪽을 맡는다. 스타일·스크립트가 바뀌면 판이 바뀐다
    틀글 = (뿌리 / "tools" / "sw.js").read_text(encoding="utf-8")
    판 = hashlib.md5((틀글 + 판표("kccl.css") + 판표("kccl.js") + 판표("reader.js") + 판표("icons/icon-192.png")
                     + 판표("icons/icon-512.png") + 판표("icons/favicon-32x32.png")).encode("utf-8")).hexdigest()[:10]
    미리 = ["offline.html", f"assets/kccl.css?v={판표('kccl.css')}", f"assets/kccl.js?v={판표('kccl.js')}",
            f"assets/icons/icon-192.png?v={판표('icons/icon-192.png')}", f"assets/icons/icon-512.png?v={판표('icons/icon-512.png')}",
            f"assets/icons/favicon-32x32.png?v={판표('icons/favicon-32x32.png')}"]
    # 앱 설치 정보(site.webmanifest)의 아이콘 주소에 판표를 붙인다. 아이콘 그림을 바꾸면 주소가 바뀌어
    # 브라우저(특히 Edge·Chrome의 앱 설치)가 예전에 받아 둔 아이콘을 쓰지 않고 새로 받는다
    mf = 출력 / "assets" / "icons" / "site.webmanifest"
    if mf.exists():
        글 = mf.read_text(encoding="utf-8")
        for 이름 in ("icon-192.png", "icon-512.png"):
            글 = 글.replace(f'"/assets/icons/{이름}"', f'"/assets/icons/{이름}?v={판표("icons/" + 이름)}"')
        mf.write_text(글, encoding="utf-8")
    (출력 / "sw.js").write_text(틀글.replace("__VER__", 판).replace("__PRECACHE__", json.dumps(미리)), encoding="utf-8")
    # 오프라인 안내 쪽은 아무 주소에서나 대신 열리므로, 링크와 스타일이 사이트 뿌리를 기준으로 풀리게 <base> 를 단다
    (출력 / "offline.html").write_text(틀("offline.html", "오프라인", (
        '<h1>인터넷에 연결되어 있지 않습니다</h1>'
        '<p class="lead">이 쪽은 아직 이 기기에 저장되지 않았습니다. 전에 열어 본 쪽은 인터넷 없이도 그대로 읽을 수 있습니다.</p>'
        '<h2>최근에 읽은 글</h2><div id="offlineRecent" class="mini">최근에 읽은 글이 없습니다.</div>'
        '<p style="margin-top:22px"><a class="btn" href="{R}">첫 화면으로</a> <button class="btn" type="button" onclick="location.reload()">다시 시도</button></p>'))
        .replace("<head>", '<head><base href="/"><meta name="robots" content="noindex">', 1), encoding="utf-8")
    if SITE.get("domain"):   # 연결한 도메인을 GitHub Pages가 기억하도록
        (출력 / "CNAME").write_text(SITE["domain"] + "\n", encoding="utf-8")
    # Google 서치 콘솔 소유권 확인 파일: 빌드할 때마다 docs/ 를 지우므로 매번 다시 만든다(지우면 확인이 풀린다)
    (출력 / "googleef16952062f74fac.html").write_text(
        "google-site-verification: googleef16952062f74fac.html", encoding="utf-8")
    # 네이버 서치어드바이저 소유확인 파일: 같은 이유로 매번 다시 만든다
    (출력 / "naverb85cfc77f49554ba09fac1f77bf630bc.html").write_text(
        "naver-site-verification: naverb85cfc77f49554ba09fac1f77bf630bc.html", encoding="utf-8")
    b = SITE.get("base_url", "").rstrip("/")
    (출력 / "robots.txt").write_text(f"User-agent: *\nAllow: /\n" + (f"Sitemap: {b}/sitemap.xml\n" if b else ""), encoding="utf-8")
    if b:
        사이트맵(b)


def 미리보기한장():
    """아티팩트 미리보기용: 모든 쪽을 한 파일에 넣고 주소(#경로)로 바꿔 보여 준다"""
    css = (뿌리 / "assets" / "kccl.css").read_text(encoding="utf-8")
    js = (뿌리 / "assets" / "kccl.js").read_text(encoding="utf-8")
    몸들 = {}
    for p, h in 쪽들.items():
        # 성경 장 쪽은 1,189개라 미리보기에는 욥기만 넣는다(실제 사이트에는 모두 들어감)
        if re.match(r"bible/[^/]+/\d+\.html$", p) and not p.startswith("bible/job/"):
            continue
        몸 = h[h.index("<body") :h.index('<script src=')]
        몸 = 몸[몸.index(">") + 1:]
        몸들[p] = 몸
    틀글 = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(SITE['name'])} {e(SITE['full'])}</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@400;600;700&family=EB+Garamond:ital,wght@0,400;0,600;1,400&family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<style>{css}</style></head><body data-root="#"><div id="root"></div>
<script>
const PAGES = {json.dumps(몸들, ensure_ascii=False).replace("</", "<\\/")};
const JS = {json.dumps(js, ensure_ascii=False).replace("</", "<\\/")};
// 상대 경로 링크를 미리보기 안의 주소로 바꾼다
function norm(base, href){{
  if (/^(https?:|mailto:|#)/.test(href)) return null;
  const parts = base.split('/'); parts.pop();
  for (const seg of href.split('/')) {{ if (seg === '..') parts.pop(); else if (seg !== '.') parts.push(seg); }}
  let p = parts.join('/'); if (p === '' || p.endsWith('/')) p += 'index.html';
  return p;
}}
function show(path){{
  if (!PAGES[path]) path = 'index.html';
  const root = document.getElementById('root'); root.innerHTML = PAGES[path];
  root.querySelectorAll('a[href]').forEach(a => {{ const n = norm(path, a.getAttribute('href')); if (n) a.setAttribute('href', '#' + n); }});
  root.querySelectorAll('script').forEach(old => {{ const n = document.createElement('script'); n.textContent = old.textContent; old.replaceWith(n); }});
  document.querySelectorAll('script[data-k]').forEach(s => s.remove());
  const s = document.createElement('script'); s.dataset.k = 1; s.textContent = JS; document.body.appendChild(s);
  window.scrollTo(0, 0);
}}
window.addEventListener('hashchange', () => show(location.hash.slice(1)));
show(location.hash.slice(1) || 'index.html');
</script></body></html>"""
    (뿌리 / "docs_preview.html").write_text(틀글, encoding="utf-8")


# ------------------------------------------------------------------
# 영문판 본문 쪽: 한 파일을 같이 쓰고 화면 글만 바꾼다
# ------------------------------------------------------------------
from html.parser import HTMLParser
import difflib


class 화면조각(HTMLParser):
    """쪽을 (종류, 값) 조각의 줄로 푼다: 글자 마디와 몇몇 속성(설명·풍선말·입력 안내)만"""
    속성들 = ("placeholder", "aria-label", "title", "data-on", "data-off", "alt")

    빈태그 = {"br", "img", "input", "meta", "link", "hr", "wbr", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.줄 = []
        self.건너뜀 = 0
        self.쌓임 = []   # 열린 태그 이름: 같은 글이라도 놓인 자리(부모 태그)에 따라 영어가 다를 수 있다

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.건너뜀 += 1
        for k, v in attrs:
            if k in self.속성들 and v and v.strip():
                self.줄.append(("a", f"{tag}@{k}|{v.strip()}"))
        if tag not in self.빈태그:
            self.쌓임.append(tag)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.건너뜀:
            self.건너뜀 -= 1
        if tag in self.쌓임:
            while self.쌓임 and self.쌓임.pop() != tag:
                pass

    def handle_data(self, d):
        if not self.건너뜀 and d.strip():
            self.줄.append(("t", f"{self.쌓임[-1] if self.쌓임 else ''}|{d.strip()}"))


def 조각들(h: str) -> list:
    p = 화면조각()
    p.feed(h)
    return p.줄


def 영어사전이름(경로: str) -> str:
    """본문 쪽 경로(저자/저작/NNN.html)로 그 저작의 영어 화면 사전 파일 이름을 만든다"""
    return 경로.rsplit("/", 1)[0].replace("/", "-")


def 화면글짝(한쪽: dict, 영쪽: dict) -> dict:
    """같은 본문 쪽의 한국어판과 영문판을 맞대어, 다른 글만 한→영 짝으로 모은다(저작마다 따로)"""
    모두, 엇갈림 = {}, 0
    for k, 영 in 영쪽.items():
        짝 = 모두.setdefault(영어사전이름(k), {})
        a, b = 조각들(한쪽[k]), 조각들(영)
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op != "replace":
                continue
            if i2 - i1 != j2 - j1:
                엇갈림 += 1
                continue
            for x, y in zip(a[i1:i2], b[j1:j2]):
                if x[0] == y[0] and x[1] != y[1] and x[1].split("|", 1)[0] == y[1].split("|", 1)[0]:
                    짝.setdefault(x[1], y[1].split("|", 1)[1])
    print(f"영문판 화면 글 사전 {len(모두)}개(짝 {sum(len(v) for v in 모두.values())}개), 맞대지 못한 묶음 {엇갈림}개")
    return 모두


def 본문링크바꿈(h: str) -> str:
    """영문판 쪽 안의 본문 쪽 링크를 한국어판 본문 쪽(?lang=en)으로 돌린다. 영문판은 docs/en/ 이라 한 단계 위로 간다"""
    def 바꿈(m):
        앞, 길, 꼬리 = m.group(1), m.group(2), m.group(3) or ""
        if 길 in 본문경로:
            return f'href="{앞}../{길}?lang=en{꼬리}"'
        return m.group(0)
    return re.sub(r'href="((?:\.\./)*)([^"#?:]+\.html)(#[^"]*)?"', 바꿈, h)


def 영어화면js(짝: dict) -> str:
    """?lang=en 으로 연 본문 쪽에서 화면 글을 영어로 바꾸고, 링크를 영문판 쪽으로 돌리는 스크립트"""
    return ("// 자동 생성(build.py): 본문 쪽의 영어 화면. 한국어판 쪽 하나를 두 언어가 같이 쓴다\n"
            "(function(){var D=" + json.dumps(짝, ensure_ascii=False, separators=(",", ":")) + ";\n" + r"""
var A=['placeholder','aria-label','title','data-on','data-off','alt'];
function tr(s,c){var k=s.trim(),v=D[c+'|'+k];return v===undefined?null:s.replace(k,v)}
var w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT,null),n,ns=[];
while(n=w.nextNode())ns.push(n);
ns.forEach(function(n){var p=n.parentNode?n.parentNode.nodeName.toLowerCase():'';if(p==='script'||p==='style')return;var t=tr(n.nodeValue,p);if(t!==null)n.nodeValue=t});
document.querySelectorAll('*').forEach(function(el){var g=el.nodeName.toLowerCase();A.forEach(function(a){var v=el.getAttribute(a);if(v){var t=tr(v,g+'@'+a);if(t!==null)el.setAttribute(a,t)}})});
var tt=tr(document.title,'title');if(tt!==null)document.title=tt;
var root=new URL(document.body.dataset.root||'./',location.href).pathname;
document.querySelectorAll('a[href]').forEach(function(a){
 var h=a.getAttribute('href');if(/^(#|mailto:|https?:|javascript:)/.test(h))return;
 var u=new URL(h,location.href);if(u.origin!==location.origin||u.pathname.indexOf(root)!==0)return;
 var r=u.pathname.slice(root.length);
 if(a.closest('.seg.lang')){return}
 if(/^[^\/]+\/[^\/]+\/\d{3}\.html$/.test(r)&&!/^(bible|psalter|columns)\//.test(r)){u.search='?lang=en';a.setAttribute('href',u.pathname+u.search+u.hash);return}
 if(/\.(pdf|jpg|png|json|mp3|xml|txt)$/.test(r)||/^(assets|data)\//.test(r)||/^en\//.test(r))return;
 a.setAttribute('href',root+'en/'+r+u.hash)});
var b=document.querySelectorAll('.seg.lang a');if(b.length===2){b[0].classList.remove('on');b[1].classList.add('on')}
})();
""")


def 서재쪽():
    """내 서재: 이 기기에 저장한 책갈피와 최근 읽은 글. 내용은 kccl.js 가 기기 저장소에서 읽어 채운다"""
    본문 = T('<h1>내 서재</h1><p class="lead">본문 문단 머리의 <b>책갈피</b>를 누르면 여기에 모입니다. 책갈피와 읽은 기록은 이 기기의 브라우저에만 저장되고, 어디로도 보내지 않습니다.</p>'
             '<h2>책갈피</h2><div id="myMarks" class="mylib"><p class="mini">아직 꽂은 책갈피가 없습니다.</p></div>'
             '<h2>최근 읽은 글</h2><div id="myRecent" class="mylib"><p class="mini">아직 읽은 글이 없습니다.</p></div>'
             '<p class="mini" style="margin-top:24px">브라우저의 방문 기록·사이트 데이터를 지우면 함께 지워집니다. 다른 기기와는 이어지지 않습니다.</p>',
             '<h1>My library</h1><p class="lead">Tap <b>Bookmark</b> at the head of a passage to collect it here. Bookmarks and reading history stay in this browser on this device only.</p>'
             '<h2>Bookmarks</h2><div id="myMarks" class="mylib"><p class="mini">No bookmarks yet.</p></div>'
             '<h2>Recently read</h2><div id="myRecent" class="mylib"><p class="mini">Nothing read yet.</p></div>'
             '<p class="mini" style="margin-top:24px">Clearing your browser data removes them. They do not sync across devices.</p>')
    쪽들["mylib/index.html"] = 틀("mylib/index.html", T("내 서재", "My library"), 본문, "", [("", SITE["name"]), (None, T("내 서재", "My library"))])


def 모든쪽():
    서재쪽(); 홈(); 서가쪽(); 저자쪽(); 총서(); 성경쪽(); 강해쪽(); 신조쪽(); 성경책쪽(); 시편찬송쪽(); 칼럼쪽(); 찾기쪽(); 서점쪽(); 진행(); 소개쪽들()
    for w in WORKS:
        저작쪽(w)
        for n in sorted(w["units"]):
            읽기쪽(w, w["units"][n])


if __name__ == "__main__":
    # 1) 한국어판: docs/ 뿌리
    언어설정("ko")
    # 도서별 공유 그림(카카오톡·SNS 미리보기): 바뀐 저작만 새로 그린다
    sys.path.insert(0, str(뿌리 / "tools"))
    try:
        import share_cards
        공유그림.update(share_cards.만들기(뿌리, WORKS, 저자이름, 첫표지))
    except Exception as 오류:   # 그림을 못 만들어도 사이트 빌드는 계속한다
        print("공유 그림을 준비하지 못했습니다:", 오류)
    본문경로.update(단위주소(w, n) for w in WORKS for n in w["units"])
    모든쪽()
    if "--one" in sys.argv:
        미리보기한장()
    한국어쪽 = dict(쪽들)
    # 2) 영문판: docs/en/. 화면 글(메뉴, 안내, 표제)만 영어이고, 번역 원고·PDF·악보·성경 자료는 한국어판과 같은 파일을 함께 쓴다
    쪽들.clear()
    언어설정("en")
    모든쪽()
    # 본문 쪽은 영문판을 따로 쓰지 않는다. 두 판을 맞대어 화면 글(메뉴·단추·표제)의 한→영 짝만 모아 ui-en.js 로 낸다
    영어짝 = 화면글짝(한국어쪽, {k: 쪽들.pop(k) for k in list(쪽들) if k in 본문경로})
    영문쪽 = {"en/" + k: 본문링크바꿈(v) for k, v in 쪽들.items()}
    # 예전 영문판 본문 주소(en/저자/저작/NNN.html)로 들어오는 링크를 위해 아주 작은 이동 쪽만 남긴다
    for k in 본문경로:
        새 = "../" * (k.count("/") + 1) + k + "?lang=en"
        영문쪽["en/" + k] = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                           f'<meta http-equiv="refresh" content="0;url={새}"><link rel="canonical" href="{새}"></head>'
                           f'<body><a href="{새}">{새}</a></body></html>')
    쪽들.clear()
    쪽들.update(한국어쪽)
    쪽들.update(영문쪽)
    언어설정("ko")
    영어글 = {이름: 영어화면js(짝) for 이름, 짝 in 영어짝.items()}
    for k in 본문경로:
        이름 = 영어사전이름(k)
        쪽들[k] = 쪽들[k].replace("__UIEN__", hashlib.md5(영어글.get(이름, "").encode("utf-8")).hexdigest()[:8])
    쓰기()
    (출력 / "assets" / "ui-en").mkdir(parents=True, exist_ok=True)
    for 이름, 글 in 영어글.items():
        (출력 / "assets" / "ui-en" / f"{이름}.js").write_text(글, encoding="utf-8")
    # 본문 전체 찾기 색인(Pagefind). pagefind 가 없거나 --no-search 이면 건너뛴다(찾기 쪽은 제목·구절 찾기만 된다)
    if "--no-search" not in sys.argv:
        try:
            import importlib.util
            if importlib.util.find_spec("pagefind") is None:
                print('본문 찾기 색인 건너뜀: pip install "pagefind[extended]" 로 설치하면 만든다')
            else:
                sys.path.insert(0, str(뿌리 / "tools"))
                import pagefind_build
                print("본문 찾기 색인 만드는 중(1~2분)…")
                pagefind_build.만들기(출력)
        except SystemExit as x:
            print(x)
    공개 = sum(len(w["units"]) for w in WORKS)
    print(f"완료: 쪽 {len(쪽들)}개(한국어 {len(한국어쪽)}, 영어 {len(영문쪽)}), 웹 공개 {공개}편, 출력 {출력}")
