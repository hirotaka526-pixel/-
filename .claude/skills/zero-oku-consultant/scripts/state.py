#!/usr/bin/env python3
"""作業フォルダの ゼロ億診断/ を読み直して「いまの状態」を出す・進み具合と相談を日付つきで足す（24時間サポートの土台）。

  python3 state.py show --root <作業フォルダ> [--date 2026-11-03]
      → ゼロ億診断/_いまの状態.md を作り直して画面に出す（最新の診断・今のプラン・今日は第何週か・今週のタスク・
        TOP3・済んだタスク・次の診断の日・進み具合の最後の3件）。記録が無ければ「まだ診断がありません」
  python3 state.py log progress --root <作業フォルダ> --text "本人の言葉のまま" [--done 17,20] [--numbers "本人が言った数字"] [--next "次にやること"]
  python3 state.py log consult  --root <作業フォルダ> --text "相談の言葉のまま" --answer "返した次の一歩" [--task 17]

- 進み具合.md・相談の記録.md は、下に足していくだけ（前の行を書き換えない）
- _いまの状態.md だけは毎回作り直す（ほかのファイルから作るので、手で直さない）
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def latest_plan(root):
    c = C.list_records(root, "レポート") + C.list_records(root, "プラン")
    return max(c, key=lambda p: (C.parse_date(p.name), p.stat().st_mtime)) if c else None


def weeks_of(text):
    out = []
    for m in re.finditer(r"^### 第(\d+)週（(20\d\d-\d\d-\d\d)〜(20\d\d-\d\d-\d\d)）\n(.*?)(?=^### |^## |\Z)", text, re.M | re.S):
        body = m.group(4)
        tasks = [int(x) for x in re.findall(r"^- タスク No\.(\d+)", body, re.M)]
        out.append({"n": int(m.group(1)), "from": m.group(2), "to": m.group(3), "tasks": tasks, "body": body.strip()})
    return out


def top_of(text):
    return re.findall(r"^### [123]\. (?:最優先：)?([A-Z]{2}\d{2})", text, re.M)


def progress_entries(root):
    p = C.rec_root(root) / "進み具合.md"
    if not p.exists():
        return []
    t = p.read_text(encoding="utf-8")
    return [x.strip() for x in re.split(r"(?m)^## ", t)[1:]]


def done_all(root, rec):
    done = set(rec["done_tasks"]) if rec else set()
    for e in progress_entries(root):
        for l in e.splitlines():
            if "済んだタスク" in l:
                done |= {int(x) for x in re.findall(r"No\.(\d{1,3})", l)}
    return done


def build(root, today):
    recs = C.list_records(root, "診断")
    if not recs:
        return None
    rp = recs[-1]
    rec = C.read_record(rp)
    pl = latest_plan(root)
    L = [f"# ゼロ億診断 いまの状態（作り直した日：{today.isoformat()}）", "",
         "このファイルは state.py が、ほかのファイルから毎回作り直します。手で直さないでください。", "",
         f"- 最新の診断：{C.REC_DIR}/診断/{C.nfc(rp.name)}（今の段：{rec['dan']}・{rec['stage']['name']}・YES {rec['yes_total']}/70）",
         "- 2本柱の割合：" + "・".join(f"{x['name']} {x['yes']}/{x['of']}（{x['pct']}%）" for x in rec["pillars"])]
    done = done_all(root, rec)
    if pl:
        kind = "プラン" if C.nfc(pl.parent.name) == "プラン" else "レポート"
        t = pl.read_text(encoding="utf-8")
        wk = weeks_of(t)
        L.append(f"- 今のプラン：{C.REC_DIR}/{kind}/{C.nfc(pl.name)}（第1週 {wk[0]['from'] if wk else '－'} 〜 第13週 {wk[-1]['to'] if wk else '－'}）")
        cur = [w for w in wk if w["from"] <= today.isoformat() <= w["to"]]
        if cur:
            w = cur[0]
            L.append(f"- 今日は第{w['n']}週（{w['from']}〜{w['to']}）：" + "、".join(C.task_label(x) + ("（済み）" if x in done else "") for x in w["tasks"]))
        elif wk and today.isoformat() < wk[0]["from"]:
            L.append(f"- 第1週は {wk[0]['from']} から：" + "、".join(C.task_label(x) for x in wk[0]["tasks"]))
        elif wk:
            L.append("- 13週が終わりました。次の診断を受けて、新しいプランを作る時期です")
        rp_list = C.list_records(root, "レポート")
        tops = top_of(rp_list[-1].read_text(encoding="utf-8")) if rp_list else []
        if tops:
            L.append("- ボトルネック TOP3：" + "、".join(f"{n}. {i}「{C.ITEM_BY_ID[i]['q']}」" + ("（最優先）" if n == 1 else "") for n, i in enumerate(tops, 1) if i in C.ITEM_BY_ID))
        m = re.search(r"^- 最優先：([A-Z]{2}\d{2})", t, re.M)
        if kind == "プラン" and m:
            L.append(f"- 組み直したプランの最優先：{m.group(1)}「{C.ITEM_BY_ID[m.group(1)]['q']}」")
    else:
        L.append("- 今のプラン：まだ無い（レポートを作っていない）")
    L.append("- 済んだタスク：" + ("、".join(C.task_label(x) for x in sorted(done)) if done else "まだ無し"))
    nd = date.fromisoformat(rec["next_date"])
    left = (nd - today).days
    L.append(f"- 次の診断の日：{rec['next_date']}（" + (f"あと{left}日" if left > 0 else ("今日" if left == 0 else f"{-left}日過ぎています。次の診断をすすめる")) + "）")
    pe = progress_entries(root)
    L += ["", "## 進み具合の最後の3件", ""] + (["- " + e.replace("\n", " ／ ")[:200] for e in pe[-3:]] if pe else ["- まだ無し"])
    cp = C.rec_root(root) / "相談の記録.md"
    if cp.exists():
        ce = [x.strip() for x in re.split(r"(?m)^## ", cp.read_text(encoding="utf-8"))[1:]]
        L += ["", "## 相談の記録の最後の2件", ""] + ["- " + e.replace("\n", " ／ ")[:200] for e in ce[-2:]]
    return "\n".join(L) + "\n"


def show(root, today):
    s = build(root, today)
    if s is None:
        print("まだ診断がありません（ゼロ億診断/診断/ が空）。初めての診断から始めます")
        return 1
    (C.rec_root(root) / "_いまの状態.md").write_text(s, encoding="utf-8")
    print(s)
    return 0


def append(path, head, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write(f"# {path.stem}（日付つきで下に足していく。前の行は書き換えない）\n")
        f.write(f"\n## {head}\n" + "\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["show", "log"])
    ap.add_argument("what", nargs="?", choices=["progress", "consult"])
    ap.add_argument("--root")
    ap.add_argument("--date")
    ap.add_argument("--text")
    ap.add_argument("--done")
    ap.add_argument("--numbers")
    ap.add_argument("--next")
    ap.add_argument("--answer")
    ap.add_argument("--task")
    a = ap.parse_args()
    root = C.find_root(a.root)
    today = date.fromisoformat(a.date) if a.date else date.today()
    if a.cmd == "show":
        return show(root, today)
    if not a.text:
        ap.error("--text（本人の言葉のまま）が要ります")
    if a.what == "progress":
        lines = [f"- 報告（本人の言葉のまま）：{a.text}"]
        if a.done:
            ds = [int(x) for x in re.findall(r"\d+", a.done) if 1 <= int(x) <= 106]
            lines.append("- 済んだタスク：" + "、".join(C.task_label(x) for x in ds))
        if a.numbers:
            lines.append(f"- 数字（本人が言った物だけ）：{a.numbers}")
        if a.next:
            lines.append(f"- 次にやること：{a.next}")
        append(C.rec_root(root) / "進み具合.md", today.isoformat(), lines)
        print("進み具合.md に足しました")
    elif a.what == "consult":
        lines = [f"- 相談（本人の言葉のまま）：{a.text}"]
        if a.task:
            lines.append(f"- 今のタスク：{C.task_label(int(a.task))}")
        if a.answer:
            lines.append(f"- 返した次の一歩：{a.answer}")
        append(C.rec_root(root) / "相談の記録.md", today.isoformat(), lines)
        print("相談の記録.md に足しました")
    else:
        ap.error("log の後に progress か consult")
    return show(root, today)


if __name__ == "__main__":
    sys.exit(main())
