#!/usr/bin/env python3
"""このスキルが使える状態かを確かめる（セットアップの最後に1回動かす）。読むだけ・外にはつながない。

  python3 setup_check.py

確かめること：Python の版／データ（診断項目70・段の確かめ3・タスク106・特典100）／references のファイル／
diagnose.py と check_report.py の selftest（わざと崩した答えと出力で、止まるべき所で止まるか）
"""
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SK = HERE.parent
NEED_REF = ["00_データベースの読み方.md", "01_聞くこと.md", "02_段とステージと7つの領域.md", "03_ボトルネックの決め方.md",
            "04_0億達成プランの組み方.md", "05_レポートの形.md", "06_24時間サポート.md", "07_作り話をしない決まり.md",
            "08_おさるの言葉.md", "診断項目.md", "コンプリートシートのタスク.md", "特典の一覧.md"]


def main():
    bad = 0
    v = sys.version_info
    if v < (3, 8):
        print(f"× Python {v.major}.{v.minor}：3.8 以上が要ります（https://www.python.org/downloads/ から入れる）")
        return 1
    print(f"○ Python {v.major}.{v.minor}.{v.micro}")
    sys.path.insert(0, str(HERE))
    try:
        import common as C
        n = (len(C.ITEMS["items"]), len(C.ITEMS["stage_checks"]), len(C.TASKS), len(C.BONUS))
        ok = n == (70, 3, 106, 100)
        print(("○" if ok else "×") + f" データ：診断項目 {n[0]}・段の確かめ {n[1]}・タスク {n[2]}・特典 {n[3]}")
        bad += 0 if ok else 1
    except Exception as e:  # データが壊れている
        print(f"× データが読めません：{e}（ZIP を開き直して、もう一度セットアップする）")
        return 1
    miss = [x for x in NEED_REF if not any(C.nfc(p.name) == x for p in (SK / "references").iterdir())]
    print(("○" if not miss else "×") + " references：" + ("そろっています" if not miss else "足りない：" + "、".join(miss)))
    bad += len(miss)
    for sc in ("diagnose.py", "check_report.py"):
        r = subprocess.run([sys.executable, "-B", str(HERE / sc), "--selftest"], capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or ["（出力なし）"])[-1]
        print(("○" if r.returncode == 0 else "×") + f" {sc} の selftest：{last}")
        if r.returncode != 0:
            print(r.stdout[-1500:] + r.stderr[-800:])
        bad += r.returncode != 0
    print("準備：" + ("問題なし" if not bad else f"{bad}件の問題（上の × を見る）"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
