# -*- coding: utf-8 -*-
"""
시편찬송 자료(content/psalter/genevan/psalter.json)로 도서 「제네바 시편가」의 읽기 원고를 만든다.

  content/klccl/genevan-psalter/ko/NNN.txt    시편마다 한국어 가사(절별, 나눈 곡은 A·B·C 머리)
  content/klccl/genevan-psalter/orig/NNN.txt  같은 시편의 개역한글판 본문(대역용)

  python tools/psalter_work.py

work.json 과 PDF(tools/psalter_book.py 로 만든 책)는 따로 둔다. 가사를 고친 뒤 다시 돌리면 된다.
"""
import json
from pathlib import Path

뿌리 = Path(__file__).resolve().parent.parent
자료 = json.loads((뿌리 / "content" / "psalter" / "genevan" / "psalter.json").read_text(encoding="utf-8"))["psalms"]
KRV = json.loads((뿌리 / "catalog" / "krv" / "시.json").read_text(encoding="utf-8"))["verses"]
저작 = 뿌리 / "content" / "klccl" / "genevan-psalter"


def main():
    (저작 / "ko").mkdir(parents=True, exist_ok=True)
    (저작 / "orig").mkdir(parents=True, exist_ok=True)
    for p in 자료:
        n = int(p["n"])
        절들 = p["verses"]
        부분 = p.get("parts") or [{"label": "", "start": 0, "count": len(절들)}]
        몸 = [f"{{CO {n}}}곡조: {p['tune']} · {p['meter']}"]
        for q in 부분:
            if q["label"]:
                몸.append(f"> 시편 {n}편 {q['label']} (제{q['start'] + 1}–{q['start'] + q['count']}절)")
            for k in range(q["start"], q["start"] + q["count"]):
                몸.append(f"{k + 1}. " + " / ".join(절들[k]))
        글 = (f"#번호: {n}\n#제목: 시편 {n}편\n#구절: 시 {n}\n#CO: {n}\n#본문:\n---\n" + "\n\n".join(몸) + "\n")
        (저작 / "ko" / f"{n:03d}.txt").write_text(글, encoding="utf-8")
        본문 = [f"{k.split(':')[1]} {v}" for k, v in KRV.items() if k.split(":")[0] == str(n)]
        (저작 / "orig" / f"{n:03d}.txt").write_text(f"⟦{n}⟧\n" + "\n".join(본문) + "\n", encoding="utf-8")
    print(len(자료), "편")


if __name__ == "__main__":
    main()
