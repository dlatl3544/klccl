"""도서별 공유 그림(카카오톡·SNS 링크 미리보기용 1200×630 JPG)을 만든다.

build.py 가 빌드할 때마다 부른다. 그림은 content/<저자>/<저작>/share.jpg 에 두고 저장소에 함께 올린다.
- 그림에 들어가는 글(저자, 생몰년, 제목, 소개)이나 그림 양식(판)이 바뀐 저작만 다시 그린다.
- Pillow 나 한글 글꼴이 없는 PC에서는 새로 그리지 않고 저장소에 있는 그림을 그대로 쓴다.
  (그림이 아예 없는 저작은 사이트 공용 그림 assets/og-image.png 를 쓴다)
"""
import hashlib
import json
from pathlib import Path

판 = "2"   # 그림 양식을 바꾸면 이 값을 올린다(모든 그림을 다시 그림)
W, H = 1200, 630

# 색: 사이트 다크 모드와 공용 그림(og-image.png)에 맞춘다
바탕 = (29, 27, 24)
카드 = (36, 33, 29)
선 = (58, 53, 46)
글 = (236, 228, 214)
흐림 = (166, 156, 141)
금 = (210, 168, 101)
금바탕글 = (29, 27, 24)

# 글꼴 후보: (파일, 굵기). .ttc 는 안에 든 글꼴 가운데 한국어(KR)판을 골라 쓴다
명조후보 = [
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc",
    "C:/Windows/Fonts/NotoSerifKR-Bold.ttf",
    "C:/Windows/Fonts/NotoSerifKR-VF.ttf",
    "C:/Windows/Fonts/batang.ttc",
    "/System/Library/Fonts/Supplemental/AppleMyungjo.ttf",
]
고딕후보 = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/NotoSansKR-Regular.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]
고딕굵게후보 = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "C:/Windows/Fonts/NotoSansKR-Bold.ttf",
    "C:/Windows/Fonts/malgunbd.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]


def _글꼴(후보, 크기):
    """후보 가운데 처음 열리는 글꼴. .ttc 면 이름에 'KR'이 든 판을 고른다. 없으면 None"""
    from PIL import ImageFont
    for f in 후보:
        if not Path(f).exists():
            continue
        if f.lower().endswith(".ttc"):
            for i in range(12):
                try:
                    ft = ImageFont.truetype(f, 크기, index=i)
                except OSError:
                    break
                if "KR" in " ".join(ft.getname()):
                    return ft
            try:
                return ImageFont.truetype(f, 크기, index=0)
            except OSError:
                continue
        try:
            return ImageFont.truetype(f, 크기)
        except OSError:
            continue
    return None


def _줄나눔(d, 글자, 글꼴, 폭, 최대줄):
    """글을 폭에 맞게 줄로 나눈다. 띄어쓰기 단위로 자르고, 넘치면 마지막 줄 끝을 '…'로 줄인다"""
    낱말 = 글자.split()
    줄들, 지금 = [], ""
    for 말 in 낱말:
        시험 = (지금 + " " + 말).strip()
        if d.textlength(시험, font=글꼴) <= 폭:
            지금 = 시험
            continue
        if 지금:
            줄들.append(지금)
        지금 = 말
        # 한 낱말이 폭보다 길면 글자 단위로 자른다
        while d.textlength(지금, font=글꼴) > 폭:
            k = len(지금)
            while k > 1 and d.textlength(지금[:k], font=글꼴) > 폭:
                k -= 1
            줄들.append(지금[:k])
            지금 = 지금[k:]
    if 지금:
        줄들.append(지금)
    if len(줄들) > 최대줄:
        줄들 = 줄들[:최대줄]
        끝 = 줄들[-1]
        while 끝 and d.textlength(끝 + "…", font=글꼴) > 폭:
            끝 = 끝[:-1]
        줄들[-1] = 끝.rstrip(" ,.·") + "…"
    return 줄들


def _잉크왼쪽(글자: str, 글꼴) -> int:
    """글자를 그렸을 때 실제 잉크가 시작하는 x(글자 폭 안의 왼쪽 여백)"""
    from PIL import Image, ImageDraw
    판 = Image.new("L", (글꼴.size * 2, 글꼴.size * 2))
    ImageDraw.Draw(판).text((0, 0), 글자, font=글꼴, fill=255)
    상자 = 판.getbbox()
    return 상자[0] if 상자 else 0


def _첫문장(글자: str) -> str:
    """소개글의 첫 한두 문장(그림 아래 설명용)"""
    글자 = " ".join(글자.split())
    문장 = [s.strip() for s in 글자.replace("다. ", "다.\n").split("\n") if s.strip()]
    return " ".join(문장[:2]) if 문장 else ""


def _그리기(저자: str, 생몰: str, 제목: str, 소개: str, 표지: Path | None, 로고: Path | None, 저장: Path) -> bool:
    from PIL import Image, ImageDraw, ImageFilter
    명조 = lambda n: _글꼴(명조후보, n)
    고딕 = lambda n: _글꼴(고딕후보, n)
    if 명조(40) is None or 고딕(26) is None:
        return False
    판그림 = Image.new("RGB", (W, H), 바탕)
    d = ImageDraw.Draw(판그림)
    d.rounded_rectangle((40, 40, W - 40, H - 40), radius=28, fill=카드, outline=선, width=2)

    # 오른쪽: 권 표지(있으면) 또는 KLCCL 표지
    왼쪽끝 = W - 100
    if 표지 and 표지.exists():
        그림 = Image.open(표지).convert("RGB")
        높이 = 430
        폭 = round(그림.width * 높이 / 그림.height)
        if 폭 > 330:
            폭 = 330
            높이 = round(그림.height * 폭 / 그림.width)
        그림 = 그림.resize((폭, 높이), Image.LANCZOS)
        x, y = W - 90 - 폭, (H - 높이) // 2
        그림자 = Image.new("RGBA", (폭 + 40, 높이 + 40), (0, 0, 0, 0))
        ImageDraw.Draw(그림자).rectangle((20, 24, 폭 + 20, 높이 + 24), fill=(0, 0, 0, 150))
        그림자 = 그림자.filter(ImageFilter.GaussianBlur(10))
        판그림.paste(그림자, (x - 20, y - 20), 그림자)
        판그림.paste(그림, (x, y))
        d.rectangle((x, y, x + 폭 - 1, y + 높이 - 1), outline=선, width=1)
        왼쪽끝 = x - 50
    elif 로고 and 로고.exists():
        표 = Image.open(로고).convert("RGBA").resize((150, 150), Image.LANCZOS)
        판그림.paste(표, (W - 100 - 150, (H - 150) // 2 - 20), 표)   # 투명한 모서리는 그대로 두고 붙인다
        왼쪽끝 = W - 100 - 150 - 50
    글폭 = 왼쪽끝 - 100

    # 저자(생몰년)
    y = 98
    윗글 = f"{저자} ({생몰})" if 생몰 else 저자
    d.text((100, y), 윗글, font=명조(30), fill=금)
    y += 62

    # 제목: 두 줄 안에 들어가도록 글자 크기를 줄여 가며 맞춘다
    제목글 = f"「{제목}」"
    for 크기 in (64, 58, 52, 46, 42):
        f = 명조(크기)
        줄 = _줄나눔(d, 제목글, f, 글폭, 2)
        if not 줄[-1].endswith("…") or 크기 == 42:
            break
    for t in 줄:
        # 「 는 글자 폭 안의 왼쪽 여백이 커서, 그 여백만큼 왼쪽으로 당겨 다른 줄과 머리를 맞춘다
        당김 = _잉크왼쪽(t[0], f) if t[:1] in "「『" else 0
        d.text((100 - 당김, y), t, font=f, fill=글)
        y += round(크기 * 1.3)
    y += 14

    # 소개: 두 줄
    설명 = _첫문장(소개)
    if 설명:
        f2 = 고딕(25)
        for t in _줄나눔(d, 설명, f2, 글폭, 2):
            d.text((100, y), t, font=f2, fill=흐림)
            y += 38

    # 바닥: 구분선과 표찰
    바닥 = H - 130
    d.line((100, 바닥 - 26, 왼쪽끝, 바닥 - 26), fill=선, width=2)
    f3 = _글꼴(고딕굵게후보, 24) or 고딕(24)
    x = 100
    for i, t in enumerate(("klccl.org", "원문 대역", "한국어 번역 무료 공개")):
        w = d.textlength(t, font=f3) + 44
        if x + w > 왼쪽끝:
            break
        if i == 0:
            d.rounded_rectangle((x, 바닥, x + w, 바닥 + 50), radius=10, fill=금)
            d.text((x + 22, 바닥 + 10), t, font=f3, fill=금바탕글)
        else:
            d.rounded_rectangle((x, 바닥, x + w, 바닥 + 50), radius=10, outline=선, width=2)
            d.text((x + 22, 바닥 + 10), t, font=f3, fill=글)
        x += w + 16

    저장.parent.mkdir(parents=True, exist_ok=True)
    판그림.save(저장, "JPEG", quality=86, optimize=True, progressive=True)
    return True


def 만들기(뿌리: Path, 저작들: list, 저자이름: dict, 표지찾기) -> dict:
    """저작마다 share.jpg 를 준비하고 {저작 id 경로: 그림 파일} 을 돌려준다.
    표지찾기(w)는 첫 권 표지 JPG 경로(없으면 None)를 돌려주는 함수"""
    try:
        import PIL  # noqa: F401
        그릴수있음 = True
    except ImportError:
        그릴수있음 = False
    기록파일 = 뿌리 / "tools" / "share_cards.json"
    try:
        기록 = json.loads(기록파일.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        기록 = {}
    로고 = 뿌리 / "assets" / "icons" / "icon-512.png"
    결과, 새로, 못그림 = {}, 0, 0
    for w in 저작들:
        키 = f'{w["author_dir"]}/{w["id"]}'
        그림 = 뿌리 / "content" / w["author_dir"] / w["id"] / "share.jpg"
        a = 저자이름.get(w["author"], {})
        표지 = 표지찾기(w)
        재료 = json.dumps([판, a.get("name", ""), a.get("life", ""), w.get("title", ""), w.get("summary", ""),
                         표지.name if 표지 else ""], ensure_ascii=False)
        지문 = hashlib.md5(재료.encode("utf-8")).hexdigest()[:12]
        if 그릴수있음 and (not 그림.exists() or 기록.get(키) != 지문):
            if _그리기(a.get("name", ""), a.get("life", ""), w.get("title", ""), w.get("summary", ""), 표지, 로고, 그림):
                기록[키] = 지문
                새로 += 1
            else:
                못그림 += 1
        if 그림.exists():
            결과[키] = 그림
    if 새로:
        기록파일.write_text(json.dumps(기록, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if 새로 or 못그림:
        print(f"공유 그림: 새로 그림 {새로}개" + (f", 한글 글꼴이 없어 못 그림 {못그림}개" if 못그림 else ""))
    return 결과
