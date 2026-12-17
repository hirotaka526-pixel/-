#!/usr/bin/env python3
"""診断の問い（段の確かめ3問＋70問）を、決まった文のまま出す。問いの文を打ち直さないための道具。

  python3 questions.py --all                                  （73問を順に）
  python3 questions.py --domain 商品設計                       （領域ごとに10問）
  python3 questions.py --next 1 --answers <途中の答えのファイル>  （まだ答えていない次の問い・何問目か）
  python3 questions.py --sheet --root <作業フォルダ>            （記入用のファイル ゼロ億診断/診断の答え_記入用.md を作る）
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import diagnose as DG  # noqa: E402

ALL = [(s["id"], "段の確かめ", s["q"]) for s in C.ITEMS["stage_checks"]] + [(it["id"], it["domain"], it["q"]) for it in C.ITEMS["items"]]


def fmt(n, i, dm, q):
    return f"{n}/73 【{dm}】 {i}：{q}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--domain")
    ap.add_argument("--next", type=int)
    ap.add_argument("--answers")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--root")
    a = ap.parse_args()
    if a.all:
        for n, (i, dm, q) in enumerate(ALL, 1):
            print(fmt(n, i, dm, q))
        return 0
    if a.domain:
        dm = C.nfc(a.domain)
        rows = [(n, x) for n, x in enumerate(ALL, 1) if x[1] == dm]
        if not rows:
            print("× 領域の名前：段の確かめ／" + "／".join(C.DOMAINS))
            return 2
        for n, (i, d, q) in rows:
            print(fmt(n, i, d, q))
        return 0
    if a.next:
        got = {}
        if a.answers and Path(a.answers).exists():
            got, dup, _ = DG.parse_answers(Path(a.answers).read_text(encoding="utf-8"))
        rest = [(n, x) for n, x in enumerate(ALL, 1) if x[0] not in got]
        print(f"答えた数：{73 - len(rest)}/73")
        if not rest:
            print("73問そろいました。diagnose.py に渡せます")
            return 0
        for n, (i, d, q) in rest[:a.next]:
            print(fmt(n, i, d, q))
        return 0
    if a.sheet:
        root = C.find_root(a.root)
        p = C.rec_root(root) / "診断の答え_記入用.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            print(f"既にあります（上書きしません）：{C.REC_DIR}/診断の答え_記入用.md")
            return 0
        L = ["# 達成度診断の答え（記入用）", "", "「=」の後ろに、はい か いいえ を書いてください。全部書けたら「診断の答えを書きました」と伝えてください。", ""]
        cur = None
        for n, (i, dm, q) in enumerate(ALL, 1):
            if dm != cur:
                cur = dm
                L += ["", f"## {dm}", ""]
            L.append(f"- {i}=　　（{n}/73）{q}")
        p.write_text("\n".join(L) + "\n", encoding="utf-8")
        print(f"作りました：{C.REC_DIR}/診断の答え_記入用.md")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
