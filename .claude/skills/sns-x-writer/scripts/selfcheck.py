#!/usr/bin/env python3
"""selfcheck.py — セルフチェックシートを読み出し、指摘を項目として足す。

    python3 scripts/selfcheck.py
    python3 scripts/selfcheck.py --add "冒頭に結論を置く。前置きから入らない" --source "使う人の直し"
    python3 scripts/selfcheck.py --json

このシートは使うほど育つ。使う人の指摘をその場で足しておくと、次から自動で見るようになる。
会話の中だけで直すと、次回また同じことを言わせることになる。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

SHEET = Path(__file__).resolve().parent.parent / "references" / "selfcheck.md"
FB_HEADING = "## 【使う人の直しから足した物】"
PLACEHOLDER = "（まだありません。最初の直しが入るとここに増えます）"
ITEM = re.compile(r"^\s*-\s*\[[ xX]\]\s*(.+?)\s*$")


def read_sections(text: str) -> dict:
    sections, current = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current:
            m = ITEM.match(line)
            if m and not m.group(1).startswith("（"):
                sections[current].append(m.group(1))
    return sections


def add_item(sheet: Path, item: str, source: str) -> None:
    text = sheet.read_text(encoding="utf-8")
    today = dt.date.today().isoformat()
    line = f"- [ ] {item}  ← {today} {source}".rstrip()

    if line in text:
        print("すでに同じ項目があります。追加しませんでした。")
        return

    if FB_HEADING not in text:
        text = text.rstrip() + f"\n\n{FB_HEADING}\n\n{line}\n"
    else:
        head, tail = text.split(FB_HEADING, 1)
        tail = tail.replace(PLACEHOLDER, "", 1)
        # 見出しの直後の説明文（>で始まる行）より後ろに入れる
        lines = tail.splitlines()
        # 次の見出し（## ）か区切り線（---）の手前までが、このブロックの範囲
        insert_at = len(lines)
        for i, l in enumerate(lines):
            if i > 0 and (l.startswith("## ") or l.strip() in {"---", "***", "___"}):
                insert_at = i
                break
        while insert_at > 0 and not lines[insert_at - 1].strip():
            insert_at -= 1        # 直前の空行より上に入れる
        prev = lines[insert_at - 1] if insert_at > 0 else ""
        if prev.strip() and not prev.lstrip().startswith("- ["):
            lines.insert(insert_at, "")     # 説明文と項目の間は1行あける
            insert_at += 1
        lines.insert(insert_at, line)
        tail = "\n".join(lines)
        text = head + FB_HEADING + tail
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    sheet.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    print(f"[品質管理部・ナギ] チェック項目に追加しました: {item}")
    print("  次回から自動で見ます。")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet", type=Path, default=SHEET)
    ap.add_argument("--add", metavar="項目", help="チェック項目を追加する")
    ap.add_argument("--source", default="使う人の直し", help="どこから来た直しか")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    sheet = args.sheet
    if not sheet.is_file():
        print(f"チェックシートがありません: {sheet}", file=sys.stderr)
        return 2

    if args.add:
        add_item(sheet, args.add.strip(), args.source.strip())
        return 0

    sections = read_sections(sheet.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps(sections, ensure_ascii=False, indent=2))
        return 0

    total = sum(len(v) for v in sections.values())
    print("=" * 62)
    print(" セルフチェックシート")
    print("=" * 62)
    for name, items in sections.items():
        if not items:
            continue
        # 見出しはシートの書き方のまま出す（「【共通】どの媒体でも見る」の後ろに】を足さない）
        print(f"\n{name}" if name.startswith("【") else f"\n【{name}】")
        for i, it in enumerate(items, 1):
            print(f"  {i:2d}. {it}")
    print("\n" + "=" * 62)
    print(f" 全 {total} 項目。1つずつ ○× と根拠を書いてください。")
    print(" 根拠を書けない○は付けない。×が1つでもあれば直してから次へ。")
    print("=" * 62)

    empty = [n for n, v in sections.items() if "この媒体だけ" in n and not v]
    if empty:
        print("\n ※【この媒体だけ】が空です。このままだと確かめが形だけになります。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
