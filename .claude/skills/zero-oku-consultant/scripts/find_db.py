#!/usr/bin/env python3
"""使う人のデータベース（ナレッジ/）を探し、この仕事で読む行（コンセプト設計・商品作成）のファイルを出す。読むだけ。

  python3 find_db.py --root <作業フォルダ>

- 置き場所：作業フォルダの ナレッジ/。無ければ1つ上・2つ上（名前は NFC にそろえて比べる）
- ナレッジ/_目次.md の「6つの仕事ごとに読む所」の表から「コンセプト設計」「商品作成」の行の「読むファイル」を出す
- ファイルごとに、あるか・頭の「件数」（確定0件・本人0件のファイルは中身として使わない）を出す
- 見つからない時は「見つかりません」と出す（データベースを作らない。案内の文は references/00_データベースの読み方.md の5）
"""
import argparse
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ROWS = ["コンセプト設計", "商品作成"]
NOTICE = "あなたのデータベース（ナレッジ/）が見つかりません。頭脳クローン化 Skill（brain-clone）に『私の投稿や資料から、AIが私のことを覚えておけるようにまとめて』と頼むと、手元の素材から作れます"


def find(root):
    root = Path(root).resolve()
    for base in (root, root.parent, root.parent.parent):
        if not base.exists():
            continue
        for p in base.iterdir():
            if p.is_dir() and C.nfc(p.name) == "ナレッジ":
                for q in p.iterdir():
                    if C.nfc(q.name) == "_目次.md":
                        return p, q
                return p, None
    return None, None


def resolve(db, rel):
    """NFC で比べて実際のファイルを探す（* は商品_*.md のような複数）"""
    parts = rel.split("/")
    cur = [db]
    for part in parts:
        nxt = []
        pat = re.compile("^" + re.escape(C.nfc(part)).replace(r"\*", ".*").replace(r"\{その媒体\}", ".*") + "$")
        for c in cur:
            if c.is_dir():
                for e in c.iterdir():
                    if pat.match(C.nfc(e.name)):
                        nxt.append(e)
        cur = nxt
    return sorted(cur, key=lambda p: C.nfc(p.name))


def count_line(p):
    try:
        head = p.read_text(encoding="utf-8")[:600]
    except Exception:
        return "読めない"
    m = re.search(r"件数[:：]\s*(.+)", head)
    return m.group(1).strip() if m else "件数の行なし"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    a = ap.parse_args()
    db, toc = find(C.find_root(a.root))
    if not db or not toc:
        print("データベース（ナレッジ/ と ナレッジ/_目次.md）が見つかりません。作らずに、診断はこのまま続けます")
        print("使う人への案内（最初のメッセージに1回だけ、この文のまま入れる）：")
        print(NOTICE)
        return 1
    print(f"データベース：{C.nfc(str(db))}")
    t = C.nfc(toc.read_text(encoding="utf-8"))
    for row in ROWS:
        m = re.search(r"^\| " + row + r" \|(.*)$", t, re.M)
        if not m:
            print(f"\n「{row}」の行がありません（最小の組を読む：references/00_データベースの読み方.md の4）")
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        files = re.findall(r"`([^`]+\.md)`", cells[1] if len(cells) > 1 else "")
        print(f"\n【{row}】読むファイル：")
        for rel in files:
            hit = resolve(db, rel)
            if not hit:
                print(f"  - {rel}：無い")
            for h in hit:
                print(f"  - {C.nfc(str(h.relative_to(db)))}：件数 {count_line(h)}")
        if len(cells) > 2:
            print(f"  読まないもの：{cells[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
