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
SCRIPTS = ("linelib.py", "line_check.py", "flow.py", "find_knowledge.py", "selfcheck.py")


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
    print(f" 準備の確認（{ROOT.name}）")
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
    has = (ROOT / "assets" / "evergreen_flow.json").is_file()
    print(f"  {'○' if has else '×'} assets/evergreen_flow.json（おさる式の導線の型と並び）")
    if not has:
        must.append("assets/evergreen_flow.json がありません。スキルのフォルダをもう一度コピーしてください")

    tests = ["find_knowledge.py", "flow.py", "line_check.py"]
    for f in sorted((ROOT / "scripts").glob("*.py")):  # このスキルだけが持つスクリプトも、確かめの仕組みがあれば動かす
        if f.name not in tests and f.name not in ("setup_check.py",) and "--selftest" in f.read_text(encoding="utf-8", errors="replace"):
            tests.append(f.name)
    for name in tests:
        code, _ = run([str(ROOT / "scripts" / name), "--selftest"], ROOT)
        print(f"  {'○' if code == 0 else '×'} {name} の確かめの仕組み（--selftest）")
        if code != 0:
            must.append(f"python3 scripts/{name} --selftest が通りません。表示を見て直してください")

    if (ROOT / "scripts" / "make_image.py").is_file():
        try:
            import PIL  # noqa: F401
            print("  ○ Pillow（画像に文字を載せる部品）")
        except ImportError:
            print("  △ Pillow（画像に文字を載せる部品）が入っていません")
            nice.append("画像に文字を載せる時だけ要ります。入れる時は、使う人に聞いてから「python3 -m pip install pillow」")
    if (ROOT / "scripts" / "utage_send.py").is_file():
        env = start / ".env"
        has = False
        if env.is_file():
            for ln in env.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.strip().startswith("UTAGE_API_KEY="):
                    has = len(ln.split("=", 1)[1].strip()) > 0
        print(f"  {'○' if has else '△'} 作業フォルダの .env の UTAGE_API_KEY（値は表示しません）")
        if not has:
            nice.append("配信の仕組み（UTAGE）にAPIで入れる時だけ要ります。MCP でつなぐ時・入れる前の中身を作るだけの時は要りません")

    code, out = run([str(ROOT / "scripts" / "find_knowledge.py"), "--start", str(start)], ROOT)
    if code == 0:
        where = next((ln.strip() for ln in out.splitlines() if "見つけた場所" in ln), "")
        print(f"  ○ データベース（ナレッジ/）　{where}")
    else:
        print("  △ データベース（ナレッジ/）が見つかりません")
        nice.append("頭脳クローン化 Skill（brain-clone）で、手元の投稿や資料からデータベースを作れます。"
                    "無くても使えますが、その時は配信に要る事実を聞いてから書きます")

    basics = start / "出力" / "LINE導線" / "_導線の基本.md"
    if basics.is_file():
        print("  ○ 出力/LINE導線/_導線の基本.md（前に決めた事実の表）")
    else:
        print("  △ 出力/LINE導線/_導線の基本.md はまだありません（最初の頼みの時に作ります）")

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
