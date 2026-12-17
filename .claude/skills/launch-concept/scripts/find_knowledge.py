#!/usr/bin/env python3
"""find_knowledge.py — 使う人のデータベース（ナレッジ/）を探して、読む所と使えない所を出す。

    python3 scripts/find_knowledge.py
    python3 scripts/find_knowledge.py --start <作業フォルダ>
    python3 scripts/find_knowledge.py --json
    python3 scripts/find_knowledge.py --selftest     # 探す仕組みそのものを試す

「データベースの約束」（references/00_データベースの読み方.md）の 1〜5 を機械にした物。
  1. 置き場所：作業フォルダの ナレッジ/ → 無ければ1つ上 → 2つ上（名前は NFC にそろえて比べる）
  2. フォルダとファイル：決まった名前のファイルがあるか
  3. 読む順番：_目次.md の「この仕事の行」（コンセプト設計・プロダクトローンチ）の 読むファイル／読まないもの を出す。
     件数が0のファイルは「使わない」と出す
  4. 行が無い時：最小の組を出す
  5. 無い時：データベースを作らず、案内の文を出して終わる（推定で進めない）
このスクリプトは場所と有無を報告するだけ。中身を読むのはAI。ファイルは1つも書き換えない。

終了コード  0 = 見つかった ／ 1 = 見つからない ／ 2 = 使い方の誤り
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

# ---- この仕事で使う所 ----
JOB_NAME = "ローンチ企画"                       # 表示用
JOB_ROWS = ["コンセプト設計", "プロダクトローンチ"]  # _目次.md の「6つの仕事ごとに読む所」で使う行
TYPE_PREFIX = "セミナー_"                       # パーソナルナレッジ/構成の型/ の中で、読む型のファイル名の頭
# ----------------------------

DB_DIR = "ナレッジ"
EXPECTED = {
    "パーソナルナレッジ": ["01_自己紹介と実績.md", "02_考え方と原体験.md", "03_口調と書き方.md"],
    "プロダクトナレッジ": ["01_商品一覧.md", "02_お客さんの成果.md", "03_教えていること.md", "04_導線.md"],
    "コンテンツナレッジ/共通ナレッジ": ["01_共通言語.md", "02_考えていること.md", "03_得たい未来.md", "04_悩み.md",
                                   "05a_使う言葉.md", "05b_わからない言葉.md", "05c_使わない言葉.md", "06_よく検索する言葉.md"],
}
# このスキルで特に効くファイル（0件なら、作らずに聞く・空ける所）
KEY_FILES = {
    "コンテンツナレッジ/共通ナレッジ/04_悩み.md": "お客さんの悩みが0件 → コンセプトは作らずに聞く",
    "プロダクトナレッジ/02_お客さんの成果.md": "お客さんの成果が0件 → 実績者の声は「まだ無い」として扱い、オファーの声は空ける",
    "プロダクトナレッジ/01_商品一覧.md": "商品の一覧が0件 → 売る商品と値段を聞く",
}
MINIMUM = ["コンテンツナレッジ/共通ナレッジ/04_悩み.md", "コンテンツナレッジ/共通ナレッジ/05a_使う言葉.md",
           "コンテンツナレッジ/共通ナレッジ/05c_使わない言葉.md", "パーソナルナレッジ/03_口調と書き方.md"]
NOT_FOUND_MESSAGE = ("あなたのデータベース（ナレッジ/）が見つかりません。頭脳クローン化 Skill（brain-clone）に"
                     "『私の投稿や資料から、AIが私のことを覚えておけるようにまとめて』と頼むと、手元の素材から作れます")


def nfc(s: str) -> str:
    """macOS はファイル名の「パ」を「ハ＋゜」で返すことがある。比べる前に必ずそろえる。"""
    return unicodedata.normalize("NFC", s)


def child(d: Path, name: str) -> Path | None:
    """d の直下で、NFC にそろえた名前が name と同じ物を返す（無ければ None）。"""
    try:
        for c in d.iterdir():
            if nfc(c.name) == nfc(name):
                return c
    except OSError:
        return None
    return None


def resolve(root: Path, rel: str) -> Path | None:
    cur = root
    for part in rel.split("/"):
        nxt = child(cur, part)
        if nxt is None:
            return None
        cur = nxt
    return cur


def find_db(start: Path) -> tuple[Path | None, str]:
    for label, base in (("作業フォルダ", start), ("1つ上", start.parent), ("2つ上", start.parent.parent)):
        hit = child(base, DB_DIR)
        if hit is not None and hit.is_dir():
            return hit, label
    return None, ""


def head_count(p: Path) -> str | None:
    """ファイルの頭（--- の中）の「件数:」を返す。無ければ None。"""
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---", text, flags=re.S)
    if not m:
        return None
    mm = re.search(r"^件数\s*[:：]\s*(.+)$", m.group(1), flags=re.M)
    return mm.group(1).strip() if mm else None


def is_zero(count: str | None) -> bool:
    """事実として使える件数（確定＋本人の答え）が0なら True。要確認だけのファイルも使わない（約束6）。"""
    if not count:
        return False
    sure = re.findall(r"確定\s*(\d+)\s*件", count) + re.findall(r"本人[^0-9/／]*?(\d+)\s*件", count)
    if sure:
        return sum(int(x) for x in sure) == 0
    nums = [int(x) for x in re.findall(r"(\d+)\s*件", count)]
    return bool(nums) and sum(nums) == 0


def job_rows(toc: Path) -> dict:
    """_目次.md の表から、JOB_ROWS の行の 読むファイル／読まないもの を取り出す。"""
    text = nfc(toc.read_text(encoding="utf-8", errors="replace"))
    header = None
    found: dict = {}
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            header = None if not line.strip() else header
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if "読むファイル" in cells:
            header = cells
            continue
        if header and cells:
            for job in JOB_ROWS:
                if nfc(cells[0]) == nfc(job):
                    row = dict(zip(header, cells))
                    found[job] = {"読むファイル": row.get("読むファイル", ""), "読まないもの": row.get("読まないもの", ""),
                                  "理由": row.get("理由", "")}
    return found


def scan(start: Path) -> dict:
    db, where = find_db(start)
    res: dict = {"job": JOB_NAME, "start": str(start), "found": bool(db), "where": where,
                 "db": str(db) if db else None, "toc": False, "rows": {}, "files": {},
                 "zero": [], "missing": [], "key_notes": [], "types": [], "products": [], "minimum": MINIMUM}
    if not db:
        res["message"] = NOT_FOUND_MESSAGE
        return res
    toc = child(db, "_目次.md")
    res["toc"] = bool(toc)
    if toc:
        res["rows"] = job_rows(toc)
    for folder, names in EXPECTED.items():
        for n in names:
            p = resolve(db, f"{folder}/{n}")
            key = f"{folder}/{n}"
            if p is None:
                res["missing"].append(key)
                if key in KEY_FILES:
                    res["key_notes"].append(f"{key} が無い → {KEY_FILES[key].split('→', 1)[1].strip()}")
                continue
            c = head_count(p)
            res["files"][key] = c or "（頭に件数なし）"
            if is_zero(c):
                res["zero"].append(key)
                if key in KEY_FILES:
                    res["key_notes"].append(KEY_FILES[key])
    pdir = resolve(db, "プロダクトナレッジ")
    if pdir and pdir.is_dir():
        res["products"] = sorted(nfc(p.name) for p in pdir.iterdir() if p.is_file() and nfc(p.name).startswith("商品_"))
    tdir = resolve(db, "パーソナルナレッジ/構成の型")
    if tdir and tdir.is_dir():
        res["types"] = sorted(nfc(p.name) for p in tdir.iterdir()
                              if p.is_file() and nfc(p.name).startswith(TYPE_PREFIX))
    return res


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" データベース（ナレッジ/）を探しました — {res['job']}")
    print(line)
    if not res["found"]:
        print("\n  見つかりませんでした（作業フォルダ・1つ上・2つ上を見ました）。\n")
        print("  使う人に伝える文（約束5）:")
        print(f"  「{res['message']}」")
        print("\n  → データベースは作らない。今すぐ進めたいと言われたら、①の質問に、この仕事に要る事実")
        print("    （誰に売るか・その人の悩み・あなたの実績）を3つまで足して、1つのメッセージで聞く。")
        print(line)
        return
    print(f"\n  見つけた場所：{res['db']}（{res['where']}）")
    print(f"  _目次.md：{'あり' if res['toc'] else 'なし'}")
    for job in JOB_ROWS:
        row = res["rows"].get(job)
        if row:
            print(f"\n  ▼ _目次.md の「{job}」の行（このとおりに読む）")
            print(f"    読むファイル：{row['読むファイル']}")
            print(f"    読まないもの：{row['読まないもの']}")
        else:
            print(f"\n  ▼ _目次.md に「{job}」の行がありません → references/00_データベースの読み方.md の初期値の表で読む")
    if not res["rows"]:
        print("\n  （どちらの行も無い時の最小の組＝約束4）")
        for m in res["minimum"]:
            print(f"    ・{m}")
    if res["products"]:
        print("\n  ▼ 商品のファイル")
        for p in res["products"]:
            print(f"    ・プロダクトナレッジ/{p}")
    if res["types"]:
        print("\n  ▼ セミナーの構成の型（使う人自身の並び。売れたセミナーがあるかの判断の材料）")
        for t in res["types"]:
            print(f"    ・パーソナルナレッジ/構成の型/{t}")
    if res["zero"]:
        print("\n  ▼ 件数が0のファイル（中身として使わない）")
        for z in res["zero"]:
            print(f"    ・{z}")
    if res["missing"]:
        print("\n  ▼ 見つからないファイル（足りない物として名指しする）")
        for m in res["missing"]:
            print(f"    ・{m}")
    if res["key_notes"]:
        print("\n  ▼ この仕事で気をつけること")
        for k in res["key_notes"]:
            print(f"    ・{k}")
    print("\n" + line)
    print(" 読んだら、分かったことを4行で使う人に見せて確かめる（誰に売るか／何を売っているか／今の流れ／見せられる実績）")
    print(" 数字・実績を書く直前だけ、行の出どころの番号から ナレッジ元本/ の原文を開いて確かめる")
    print(line)


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        # 1) 作業フォルダの直下にある（2つの行・件数0のファイル・型・商品のファイルつき）
        w1 = t / "a" / "work"
        db = w1 / DB_DIR
        (db / "パーソナルナレッジ" / "構成の型").mkdir(parents=True)
        (db / "コンテンツナレッジ" / "共通ナレッジ").mkdir(parents=True)
        (db / "プロダクトナレッジ").mkdir(parents=True)
        (db / "_目次.md").write_text(
            "| 仕事 | 頼みごとの例 | 読むファイル | 読まないもの | 理由 | 合計の字数 |\n|---|---|---|---|---|---|\n"
            f"| {JOB_ROWS[0]} | 企画 | 共通 04 | 構成の型 | 理由 | 100 |\n"
            f"| SNSマーケ | 投稿 | 共通 01 | 商品 | 理由 | 100 |\n"
            f"| {JOB_ROWS[1]} | 日程 | 共通 全部 | SNSの型 | 理由 | 100 |\n", encoding="utf-8")
        (db / "コンテンツナレッジ" / "共通ナレッジ" / "04_悩み.md").write_text(
            "---\n中身: 悩み\n件数: 確定5件 / 本人の答え0件 / 要確認1件\n---\n", encoding="utf-8")
        (db / "プロダクトナレッジ" / "02_お客さんの成果.md").write_text(
            "---\n中身: 成果\n件数: 0件（お客さんの声がまだ無いため）\n---\n", encoding="utf-8")
        (db / "プロダクトナレッジ" / "商品_試し講座.md").write_text("# 商品", encoding="utf-8")
        (db / "パーソナルナレッジ" / "構成の型" / f"{TYPE_PREFIX}無料講座.md").write_text("# 型", encoding="utf-8")
        r = scan(w1)
        c1 = (r["found"] and r["where"] == "作業フォルダ" and set(r["rows"]) == set(JOB_ROWS)
              and "プロダクトナレッジ/02_お客さんの成果.md" in r["zero"]
              and "コンテンツナレッジ/共通ナレッジ/04_悩み.md" not in r["zero"]
              and r["types"] == [f"{TYPE_PREFIX}無料講座.md"] and r["products"] == ["商品_試し講座.md"]
              and any("お客さんの成果が0件" in k for k in r["key_notes"]))
        print(f"  {'○' if c1 else '×'} 作業フォルダの直下：2つの行・件数0・型・商品・気をつけることを読めた")
        ok &= bool(c1)
        # 2) 2つ上にある（フォルダ名が NFD でも見つける）・行が無い
        w2 = t / "b" / "x" / "y"
        w2.mkdir(parents=True)
        (t / "b" / unicodedata.normalize("NFD", DB_DIR)).mkdir()
        r = scan(w2)
        c2 = r["found"] and r["where"] == "2つ上" and r["rows"] == {}
        print(f"  {'○' if c2 else '×'} 2つ上・名前が分かれた形：見つけて、行が無い時は初期値と最小の組")
        ok &= bool(c2)
        # 3) どこにも無い
        w3 = t / "c" / "p" / "q" / "r"
        w3.mkdir(parents=True)
        r = scan(w3)
        c3 = (not r["found"]) and r["message"] == NOT_FOUND_MESSAGE
        print(f"  {'○' if c3 else '×'} どこにも無い：作らずに案内の文を出す")
        ok &= bool(c3)
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    start = Path(a.start).expanduser().resolve()
    if not start.is_dir():
        print(f"フォルダがありません: {start}", file=sys.stderr)
        return 2
    res = scan(start)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        show(res)
    return 0 if res["found"] else 1


if __name__ == "__main__":
    sys.exit(main())
