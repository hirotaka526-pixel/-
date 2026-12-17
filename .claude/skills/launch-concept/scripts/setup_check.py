#!/usr/bin/env python3
"""setup_check.py — 使い始める前に、準備ができているかを調べる。

    python3 scripts/setup_check.py
    python3 scripts/setup_check.py --start <作業フォルダ>

○ = できている ／ △ = 無くても動く（あると出力が変わる）／ × = 直さないと動かない
足りない物には「次に何をすればいいか」を必ず添える。外のサービスには一切つながない。鍵（APIキー）は要らない。
終了コード  0 = 使い始められる ／ 1 = × がある
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ("find_knowledge.py", "schedule.py", "plan_check.py", "selfcheck.py")
SELFTESTS = ("find_knowledge.py", "schedule.py", "plan_check.py")
REFS = ("00_データベースの読み方.md", "01_ローンチ12種.md", "02_選び方.md", "03_企画コンセプト.md", "04_企画タイトル.md",
        "05_オファー.md", "06_日程.md", "07_売り方ごとの準備.md", "08_企画書の形.md", "selfcheck.md")


def run(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, "-B", *args], cwd=str(cwd), capture_output=True, text=True, timeout=60)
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
    print(" 準備の確認（ローンチ企画）")
    print(line + "\n")

    ok = sys.version_info >= (3, 9)
    print(f"  {'○' if ok else '×'} Python 3.9以上（{sys.version.split()[0]}）")
    if not ok:
        must.append("Python 3.9以上を入れてください → https://www.python.org/downloads/")

    for name in SCRIPTS:
        has = (ROOT / "scripts" / name).is_file()
        print(f"  {'○' if has else '×'} scripts/{name}")
        if not has:
            must.append(f"scripts/{name} がありません。スキルのフォルダをもう一度コピーしてください")

    lack = [r for r in REFS if not (ROOT / "references" / r).is_file()]
    print(f"  {'○' if not lack else '×'} references（{len(REFS) - len(lack)}/{len(REFS)}）")
    if lack:
        must.append("references に無いファイル：" + "・".join(lack) + "。スキルのフォルダをもう一度コピーしてください")

    for name in SELFTESTS:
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
        nice.append("頭脳クローン化 Skill（brain-clone）で、手元の投稿や資料からデータベースを作れます。"
                    "無くても使えますが、その時は企画に要る事実（誰に売るか・その人の悩み・あなたの実績）も一緒に聞いてから作ります")

    print("\n" + line)
    if must:
        print(" 直さないと動かない物")
        for i, m in enumerate(must, 1):
            print(f"   {i}. {m}")
    else:
        print(" 準備ができています。そのまま使い始められます。")
    if nice:
        print("\n あると出力が変わる物（無くても動きます）")
        for i, m in enumerate(nice, 1):
            print(f"   {i}. {m}")
    print(line)
    return 1 if must else 0


if __name__ == "__main__":
    sys.exit(main())
