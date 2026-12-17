#!/usr/bin/env python3
"""コンプリートシートのタスク・特典・診断項目・段とステージを、決まった文のまま引く（打ち直さないため）。

  python3 lookup.py task 17          （タスク1件：段・ステップ・名前・解説・AIで片付ける・記入欄）
  python3 lookup.py task 17-22       （範囲は名前だけ）
  python3 lookup.py bonus 10         （特典の番号と名前）
  python3 lookup.py item SH01        （診断項目：問い・なぜ大事か・進む先・使う特典）
  python3 lookup.py stage 2          （ステージの傾向・主な課題・次に読む所）
  python3 lookup.py dan 0→1億        （段の帯の文とステップ）
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 0
    kind, key = argv[0], C.nfc(argv[1])
    if kind == "task":
        if "-" in key:
            a, b = (int(x) for x in key.split("-"))
            for n in range(a, b + 1):
                print(C.task_label(n))
            return 0
        n = int(key)
        if n not in C.TASKS:
            print("× タスクは No.1〜106")
            return 2
        t = C.TASKS[n]
        print(C.task_label(n))
        print(f"段：{t['stage']}／ステップ：{t['step']}／領域：{t['area']}／仕事の種類：{t['pillar']}\n")
        print("解説：\n" + t["body"] + "\n")
        print("AIで片付ける：\n" + t["ai"] + "\n")
        print("記入欄：\n" + t["memo"])
        return 0
    if kind == "bonus":
        n = int(key)
        if n not in C.BONUS:
            print("× 特典は No.1〜100")
            return 2
        print(C.bonus_label(n))
        return 0
    if kind == "item":
        it = C.ITEM_BY_ID.get(key.upper())
        if not it:
            print("× 診断項目の ID（SH01〜MI10）")
            return 2
        print(f"{it['id']}（{it['domain']}・{it['pillar']}・{it['stage']}）\n問い：{it['q']}\nなぜ大事か：{it['why']}")
        print("進む先：" + "、".join(C.task_label(t) for t in it["tasks"]))
        print("使う特典：" + ("、".join(C.bonus_label(b) for b in it["bonus"]) if it["bonus"] else "なし"))
        return 0
    if kind == "stage":
        s = C.ROADMAP["stages"][int(key) - 1]
        print(f"{s['name']}（YES {s['yes'][0]}〜{s['yes'][1]}）")
        print("傾向：" + "".join(s["trend"]))
        print("主な課題：" + "".join(s["issue"]))
        print("次に読む所：" + "、".join(f"タスク No.{a}〜{b}" for a, b in s["next_tasks"]))
        print("使う特典：" + "、".join(C.bonus_label(b) for b in s["next_bonus"]))
        return 0
    if kind == "dan":
        for d in C.ROADMAP["dan"]:
            if d["name"] == key:
                print(f"{d['name']}（{d['when']}）：{d['band']}")
                for (a, b), lab in zip(d["steps"], d["step_labels"]):
                    print(f"  {lab}（タスク No.{a}" + (f"〜{b}" if b != a else "") + "）")
                print(f"  終わりの確かめ：{C.task_label(d['check_task'])}")
                return 0
        print("× 段の名前：" + "／".join(C.DAN_NAMES))
        return 2
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
