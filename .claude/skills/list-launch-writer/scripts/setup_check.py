#!/usr/bin/env python3
"""setup_check.py — 使い始める前に、準備ができているかを調べる。

    python3 scripts/setup_check.py
    python3 scripts/setup_check.py --start <作業フォルダ>

○ = できている ／ △ = 無くても動く（あると便利）／ × = 直さないと動かない
足りない物には「次に何をすればいいか」を必ず添える。外のサービスには一切つながない。
終了コード  0 = 使い始められる ／ 1 = × がある
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = "delivery_check.py"        # このスキルの確かめの名前（2本で違うのはここと下の WHAT だけ）
WHAT = "配信"


def run(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, "-B", *args], cwd=str(cwd), capture_output=True, text=True, timeout=120)
        return p.returncode, (p.stdout + p.stderr)
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default=".")
    a = ap.parse_args()
    start = Path(a.start).expanduser().resolve()
    must, nice = [], []
    line = "=" * 62
    print(line)
    print(" 準備の確認")
    print(line + "\n")

    ok = sys.version_info >= (3, 9)
    print(f"  {'○' if ok else '×'} Python 3.9以上（{sys.version.split()[0]}）")
    if not ok:
        must.append("Python 3.9以上を入れてください → https://www.python.org/downloads/")

    for name in ("find_knowledge.py", "launch_calendar.py", "checklib.py", CHECK, "selfcheck.py"):
        has = (ROOT / "scripts" / name).is_file()
        print(f"  {'○' if has else '×'} scripts/{name}")
        if not has:
            must.append(f"scripts/{name} がありません。スキルのフォルダをもう一度コピーしてください")
    has = (ROOT / "assets" / "golden_schedule.json").is_file()
    print(f"  {'○' if has else '×'} assets/golden_schedule.json（黄金スケジュールと同じ中身）")
    if not has:
        must.append("assets/golden_schedule.json がありません。スキルのフォルダをもう一度コピーしてください")

    for name in ("find_knowledge.py", "launch_calendar.py", CHECK):
        code, _ = run([str(ROOT / "scripts" / name), "--selftest"], ROOT)
        print(f"  {'○' if code == 0 else '×'} {name} の確かめの仕組み（--selftest）")
        if code != 0:
            must.append(f"python3 scripts/{name} --selftest が通りません。表示を見て直してください")

    code, out = run([str(ROOT / "scripts" / "find_knowledge.py"), "--start", str(start)], ROOT)
    if code == 0:
        where = next((ln.strip() for ln in out.splitlines() if "見つけた場所" in ln), "")
        print(f"  ○ データベース（ナレッジ/）　{where}")
    else:
        print("  △ データベース（ナレッジ/）が見つかりません")
        nice.append(f"頭脳クローン化 Skill（brain-clone）で、手元の投稿や資料からデータベースを作れます。"
                    f"無くても使えますが、その時は{WHAT}に要る事実を聞いてから書きます")

    code, out = run([str(ROOT / "scripts" / "launch_calendar.py"), "milestones", "--start", str(start)], ROOT)
    if code == 0 and "シートの書き出し" in out:
        src = next((ln.strip() for ln in out.splitlines() if ln.startswith("読んだ物")), "")
        print(f"  ○ 黄金スケジュールのシート　{src}")
    else:
        print("  △ 黄金スケジュールのシート（CSV・XLSX）は、作業フォルダにまだありません")
        nice.append("シートを使う時は「ファイル → ダウンロード → カンマ区切り形式（.csv）」で1枚目を落とし、作業フォルダに置いてください。"
                    "無くても、1回目のLIVEの日（Day1）から同じ予定表を計算できます")

    print("\n" + line)
    if must:
        print(" 直さないと動かない物")
        for i, m in enumerate(must, 1):
            print(f"   {i}. {m}")
    else:
        print(" 準備ができています。そのまま使い始められます。")
    if nice:
        print("\n あると便利な物（無くても動きます）")
        for i, m in enumerate(nice, 1):
            print(f"   {i}. {m}")
    print(line)
    return 1 if must else 0


if __name__ == "__main__":
    sys.exit(main())
