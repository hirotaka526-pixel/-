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
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = "ig_check.py"           # 媒体ごとの確かめの名前（7本で違うのは CHECK と ASSET だけ）
ASSET = True                  # 画像を作る仕組み（make_asset.py）を持つ媒体だけ True


def load_env(start: Path) -> dict:
    env = dict(os.environ)
    for base in (start, ROOT):
        f = base / ".env"
        if f.is_file():
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    v = v.strip().strip('"').strip("'")
                    if v:
                        env.setdefault(k.strip(), v)
    return env


def run(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, *args], cwd=str(cwd), capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout + p.stderr)
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default=".")
    a = ap.parse_args()
    start = Path(a.start).expanduser().resolve()
    env = load_env(start)
    must, nice = [], []
    line = "=" * 62
    print(line)
    print(" 準備の確認")
    print(line + "\n")

    ok = sys.version_info >= (3, 9)
    print(f"  {'○' if ok else '×'} Python 3.9以上（{sys.version.split()[0]}）")
    if not ok:
        must.append("Python 3.9以上を入れてください → https://www.python.org/downloads/")

    for name in ("find_knowledge.py", CHECK, "selfcheck.py", "notify.py") + (("make_asset.py",) if ASSET else ()):
        has = (ROOT / "scripts" / name).is_file()
        print(f"  {'○' if has else '×'} scripts/{name}")
        if not has:
            must.append(f"scripts/{name} がありません。スキルのフォルダをもう一度コピーしてください")

    for name in ("find_knowledge.py", CHECK):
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
                    "無くても使えますが、その時は要る事実を3つまで聞いてから書きます")

    if ASSET:
        img = bool(env.get("OPENAI_API_KEY", "").strip() or env.get("OPENAI_IMAGE_API_KEY", "").strip())
        print(f"  {'○' if img else '△'} 画像を作る鍵（OPENAI_API_KEY）")
        if not img:
            nice.append("カルーセルやストーリーズの背景・図をAIで作る時だけ要ります → セットアップ.md の「画像を作る設定」"
                        "（画面の写しや手元の画像を使うなら要りません）")

    routes = {"Discord": bool(env.get("DISCORD_WEBHOOK_URL", "").strip()),
              "Slack": bool(env.get("SLACK_WEBHOOK_URL", "").strip()),
              "Chatwork": bool(env.get("CHATWORK_API_TOKEN", "").strip() and env.get("CHATWORK_ROOM_ID", "").strip())}
    have = [k for k, v in routes.items() if v]
    print(f"  {'○' if have else '△'} チャットアプリの宛先（{' / '.join(have) if have else 'まだありません'}）")
    if not have:
        nice.append("完成物は会話にそのまま届きます。いつも見ているチャットアプリにも届けたい時だけ → セットアップ.md の「チャットアプリの設定」")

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
