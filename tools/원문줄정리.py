"""스캔본(OCR) 원문의 인쇄 줄바꿈을 문단 단위로 되돌린다.

쓰임: python tools/원문줄정리.py <orig 폴더> [--적용]
  --적용 이 없으면 바뀔 내용의 통계와 예시만 보여 준다.

규칙
- 머리말(#번호 … ---)과 쪽 표시 ⟦n⟧는 그대로 둔다.
- 줄 끝 하이픈으로 끊긴 낱말은 잇는다(horta- / retur → hortaretur).
  프랑스어에서 하이픈이 원래 있는 말(dit-il, c'est-à-dire 등)은 하이픈을 남긴다.
- 아래 경우에만 새 문단으로 본다.
  · 앞 줄이 문장부호로 끝나고, 그 파일의 보통 줄 길이보다 눈에 띄게 짧을 때
  · 줄이 절 번호(예: "1. ", "3 ")로 시작할 때
  · 줄이 제목처럼 대문자로만 되어 있을 때
- 이미 문단 단위로 된 파일(보통 줄 길이가 긴 파일)은 건드리지 않는다.
"""
import re
import statistics
import sys
from pathlib import Path

쪽표시 = re.compile(r"^⟦(?:\d+|[IVXLC]+)⟧")
# 프랑스어에서 하이픈 뒤에 붙는 말: 이것으로 시작하면 하이픈을 남긴다
하이픈유지 = re.compile(r"^(il|ils|elle|elles|on|ce|je|tu|nous|vous|le|la|les|lui|leur|y|en|moy|toy|soy|mesme|même|"
                    r"ci|là|la|dire|t-|à-)\b", re.I)
문장끝 = re.compile(r"[.:;?!»\"'’)\]]\s*$")
절번호 = re.compile(r"^\d{1,3}\.?\s+\S")


def 제목줄(s: str) -> bool:
    글자 = [c for c in s if c.isalpha()]
    return len(글자) >= 3 and all(c.isupper() for c in 글자)


def 하이픈잇기(앞: str, 뒤: str, 프랑스어: bool) -> str:
    머리 = 앞.rstrip()[:-1]
    if 프랑스어 and 하이픈유지.match(뒤):
        return 머리 + "-" + 뒤
    return 머리 + 뒤


def 정리(글: str, 프랑스어: bool) -> str:
    줄들 = 글.split("\n")
    머리말 = []
    if 줄들 and 줄들[0].startswith("#"):
        while 줄들:
            l = 줄들.pop(0)
            머리말.append(l)
            if l.strip() == "---":
                break
    본문줄 = [l.rstrip() for l in 줄들]
    길이들 = [len(l) for l in 본문줄 if l.strip() and not 쪽표시.match(l)]
    if not 길이들:
        return 글
    보통 = statistics.median(길이들)
    if 보통 >= 120:          # 이미 문단 단위
        return 글
    문턱 = 보통 * 0.8

    나온 = []    # 완성된 줄(문단 또는 쪽 표시)
    지금 = ""    # 이어 붙이는 중인 문단
    앞줄 = ""    # 직전에 읽은 원래 줄

    def 끊기():
        nonlocal 지금
        if 지금.strip():
            나온.append(지금.strip())
        지금 = ""

    for l in 본문줄:
        s = l.strip()
        if not s:
            끊기(); 앞줄 = ""
            continue
        if 쪽표시.match(s) and s == 쪽표시.match(s).group(0):
            # 쪽 표시만 있는 줄: 문단은 이어질 수 있으므로 표시를 문단 안에 넣지 않고 따로 둔다
            끊기(); 나온.append(s); 앞줄 = ""
            continue
        if 쪽표시.match(s):
            # 쪽 표시로 시작하는 줄: 새 쪽이므로 여기서 문단을 끊는다(앞 줄 하이픈은 그대로 둔다)
            끊기(); 지금 = s; 앞줄 = s
            continue
        새문단 = (not 지금
                 or 절번호.match(s) or 제목줄(s) or 제목줄(앞줄)
                 or (문장끝.search(앞줄) and len(앞줄) < 문턱))
        if 지금 and 지금.rstrip().endswith("-") and not 새문단:
            지금 = 하이픈잇기(지금, s, 프랑스어)
        elif 새문단:
            끊기(); 지금 = s
        else:
            지금 = 지금 + " " + s
        앞줄 = s
    끊기()
    결과 = "\n".join(나온)
    return ("\n".join(머리말) + "\n" if 머리말 else "") + 결과 + "\n"


def main():
    폴더 = Path(sys.argv[1])
    적용 = "--적용" in sys.argv
    프랑스어 = "--fr" in sys.argv
    바뀐 = 0
    for f in sorted(폴더.glob("*.txt")):
        원 = f.read_text(encoding="utf-8")
        새 = 정리(원, 프랑스어)
        if 새 != 원:
            바뀐 += 1
            if 적용:
                f.write_text(새, encoding="utf-8")
    print(f"{폴더}: {바뀐}개 파일 {'정리함' if 적용 else '정리 대상'}")


if __name__ == "__main__":
    main()
