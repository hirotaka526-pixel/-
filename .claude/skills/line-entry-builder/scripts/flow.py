#!/usr/bin/env python3
"""flow.py — おさる式の公式LINEの導線（エバー）の型と並びを出す。日数と時刻は手で数えない。

    python3 scripts/flow.py types [--skill 入口|ステップ配信|オートウェビナー]   # 型の記号の一覧
    python3 scripts/flow.py show B04 B08                                       # 型の骨格・必ず入れる物・気をつけること・おさるの実際
    python3 scripts/flow.py plan --flow 誘導 [--deadline-day 2] [--archive-days 2] [--qa あり|なし]
    python3 scripts/flow.py plan --flow リマインダー [--archive-days 2] [--start 21:00] [--qa あり|なし]
    python3 scripts/flow.py plan --flow 登録直後 / 入口の通 / 参加特典 / 個別相談 / 次の売り方①別のセミナー / ページ …
    python3 scripts/flow.py plan --flow ファシリの告知 --date 2027-02-06 [--day2 2027-02-07] [--announce-days 5] [--gift あり|なし]
    python3 scripts/flow.py plan --flow ファシリのアーカイブ --date 2027-02-06 [--day2 2027-02-07] --until "2027-02-10 23:59"
    python3 scripts/flow.py basics                                             # _導線の基本.md のひな形
    python3 scripts/flow.py --selftest

plan は、おさるの導線の並びを、使う人の締切・アーカイブの日数に合わせて組み直して出す（配信表の見出しの「いつ」の書き方で出す）。
外のサービスには一切つながない。ファイルは1つも書き換えない。
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import linelib as L  # noqa: E402


def fmt_min(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def flow_alias(name: str, flows: dict) -> str | None:
    n = L.nfc(name)
    if n in flows:
        return n
    for k in flows:
        if k.startswith(n) or n in k:
            return k
    return None


def plan(flow_name: str, deadline_day: int, archive: int, qa: bool, start: int) -> tuple[list[dict], list[str]]:
    data = L.load_flow()
    flows, types = data["flows"], data["types"]
    key = flow_alias(flow_name, flows)
    notes: list[str] = []
    if not key:
        raise SystemExit(f"流れ「{flow_name}」がありません。使える流れ：{' ／ '.join(flows)}")
    rows = []
    for code in flows[key]:
        t = types[code]
        when = t["when"]
        if key.startswith("誘導"):
            when = {
                "B02": f"1日後 07:01", "B03": f"1日後 19:01",
                "B04": f"{deadline_day}日後 07:01", "B05": f"{deadline_day}日後 12:01",
                "B06": f"{deadline_day}日後 19:01", "B07": f"{deadline_day}日後 22:01",
                "B08": f"{deadline_day + 1}日後 07:01",
                "B09": f"{deadline_day + archive}日後 07:01", "B10": f"{deadline_day + archive}日後 19:01",
                "X01": f"{deadline_day + archive}日後 23:59",
            }.get(code, when)
            if deadline_day < 2 and code in ("B02", "B03"):
                continue
            if archive < 2 and code == "B09":
                continue
        if key.startswith("リマインダー"):
            when = {
                "W10": "参加日の翌日 07:01",
                "W11": f"参加日の{archive}日後 07:01", "W12": f"参加日の{archive}日後 19:01",
                "X03": f"参加日の{archive}日後 23:59",
            }.get(code, when)
            if archive < 2 and code == "W11":
                continue
        rows.append({"code": code, "when": when, "media": t["media"], "name": t["name"], "aim": t["aim"]})
    if key.startswith("誘導"):
        if deadline_day > 2:
            notes.append(f"締切が{deadline_day}日後なので、2日後〜{deadline_day - 1}日後の朝と夜が空きます。B02・B03 の型で、同じ話を続けない通を足してください（受講生の成果の別の人・よくある質問の別の問いなど）")
        if archive < 2:
            notes.append("アーカイブが1日なので、B09（あと1日）は外しました。B08 と B10 だけです")
    if key.startswith(("誘導", "リマインダー")) and not qa:
        notes.append("質問会なし：B09・B10・W11・W12 の質問会の行は消し、「質問はこのLINEに送ってください」と書いてください")
    if key.startswith("リマインダー"):
        notes.append(f"開始時刻 {fmt_min(start)} として「開始◯時間前」を並べています。W07 はLINE とメールの2通です")
    return rows, notes


WD = "月火水木金土日"


def _fmt(d: dt.datetime) -> str:
    return f"{d:%Y-%m-%d %H:%M}"


def plan_facili(key: str, d1: dt.date, d2: dt.date | None, announce: int, gift: bool, until: dt.datetime | None,
                at: str = "19:00") -> tuple[list[dict], list[str]]:
    """日時を決めてまとめて売るセミナー（ファシリテーターオート）の並び。いつ＝日時（配信表の書き方のまま）。"""
    data = L.load_flow()
    types = data["types"]
    notes: list[str] = []
    rows: list[dict] = []
    hh = L.hm(at) or 19 * 60

    def at_day(d: dt.date, mins: int) -> dt.datetime:
        return dt.datetime.combine(d, dt.time(0, 0)) + dt.timedelta(minutes=mins)

    def add(code: str, when: str) -> None:
        t = types[code]
        rows.append({"code": code, "when": when, "media": t["media"], "name": t["name"], "aim": t["aim"]})

    if key.startswith("ファシリの告知"):
        announce = max(2, min(7, announce))
        add("F01", _fmt(at_day(d1 - dt.timedelta(days=announce), hh)))
        for code, k in (("F02", 4), ("F03", 3), ("F04", 2)):
            if k < announce:
                add(code, _fmt(at_day(d1 - dt.timedelta(days=k), hh)))
        add("F05", _fmt(at_day(d1 - dt.timedelta(days=1), hh)))
        add("F06", _fmt(at_day(d1, 8 * 60)))
        if gift:
            add("F07", _fmt(at_day(d1, 12 * 60)))
        else:
            notes.append("参加特典なし：F07（当日の昼）は作りません")
        if announce < 5:
            notes.append(f"告知を{announce}日前から始めるので、F02〜F04 のうち入らない通を外しました（おさるの4月回は5日前の月曜から毎日）")
        notes.append("F02〜F04 の見出しの「あと〇日」は、送る日から1日目までの日数です（line_check.py が照らします）")
    elif key.startswith("ファシリのアーカイブ"):
        start = (d2 or d1) + dt.timedelta(days=1)
        if until is None:
            until = at_day(start + dt.timedelta(days=2), 23 * 60 + 59)
            notes.append(f"締切を決めていないので、おさるの回と同じ「最後の開催日の3日後 23:59」＝ {_fmt(until)} を〔案〕にしました（_導線の基本.md に〔案：…〕で書く）")
        add("F11", _fmt(at_day(start, 7 * 60 + 1)))
        if until.date() > start:
            add("F12", _fmt(at_day(until.date(), 7 * 60 + 1)))
        else:
            notes.append("アーカイブが1日だけなので、F12（最終日の朝）は外しました")
        add("F13", _fmt(until - dt.timedelta(hours=5) + dt.timedelta(minutes=2)))
        notes.append(f"アーカイブは {start:%m/%d}（{WD[start.weekday()]}）〜 {until:%m/%d}（{WD[until.weekday()]}）{until:%H:%M} の {(until.date() - (d2 or d1)).days} 日間。ページ（Q01）のカウントダウンも同じ日時にします")
    else:
        for code in data["flows"][key]:
            add(code, types[code]["when"])
    return rows, notes


def cmd_types(skill: str | None) -> int:
    data = L.load_flow()
    print("=" * 62)
    print(" 型の一覧（記号｜いつ｜媒体｜名前）")
    print("=" * 62)
    cur = None
    for code, t in data["types"].items():
        if skill and t["skill"] != skill:
            continue
        if t["skill"] != cur:
            cur = t["skill"]
            print(f"\n【{cur}】")
        print(f"  {code}｜{t['when']}｜{t['media']}｜{t['name']}")
    print("\n流れ：" + " ／ ".join(data["flows"]))
    return 0


def cmd_show(codes: list[str]) -> int:
    data = L.load_flow()
    rc = 0
    for c in codes:
        t = data["types"].get(c.upper())
        if not t:
            print(f"型「{c}」はありません（python3 scripts/flow.py types）")
            rc = 2
            continue
        print("=" * 62)
        print(f" {t['code']} {t['name']}（{t['skill']}・{t['flow']}）")
        print("=" * 62)
        print(f"  いつ（初期値）：{t['when']}　媒体：{t['media']}")
        print(f"  狙い：{t['aim']}")
        if t["skeleton"]:
            print("  骨格（〔 〕を使う人の事実で埋める。並びは変えない）：")
            for s in t["skeleton"]:
                print(f"    ・{s}")
        if t["required"]:
            print("  必ず入れる物（×）／入れた方がよい物（△）：" + "、".join(f"{r[0]}{r[1]}" for r in t["required"]))
        if t.get("exclude"):
            print(f"  送らない人：〔{t['exclude']}〕を必ず書く")
        for n in t["notes"]:
            print(f"  気をつけること：{n}")
        if t["osaru"]:
            print(f"  おさるの実際：{t['osaru']}")
        print()
    return rc


def cmd_plan(a) -> int:
    start = L.hm(a.start) or 21 * 60
    key = flow_alias(a.flow, L.load_flow()["flows"]) or ""
    if key.startswith(("ファシリの告知", "ファシリのアーカイブ")):
        d1 = L.parse_date(a.date or "")
        if not d1:
            print("ファシリの並びは --date（1日目。例：2027-02-06）が要ります。_導線の基本.md の「開催日（1日目）」を渡してください")
            return 2
        d2 = L.parse_date(a.day2) if a.day2 and a.day2 not in ("なし", "無し") else None
        until = L.parse_dt(a.until) if a.until else None
        rows, notes = plan_facili(key, d1, d2, a.announce_days, a.gift != "なし", until, a.time)
        print("=" * 62)
        print(f" 並び（{key}）— 配信表の見出しの「いつ」にそのまま写す")
        print("=" * 62)
        for i, r in enumerate(rows, 1):
            d = L.parse_date(r["when"])
            wd = f"　［{WD[d.weekday()]}曜］" if d else ""
            print(f"  {i:02d}｜{r['when']}｜{r['media']}｜{r['code']} {r['name']}{wd}")
            print(f"      狙い：{r['aim']}")
        for n in notes:
            print(f"\n  ※ {n}")
        return 0
    rows, notes = plan(a.flow, a.deadline_day, a.archive_days, a.qa != "なし", start)
    print("=" * 62)
    print(f" 並び（{a.flow}）— 配信表の見出しの「いつ」にそのまま写す")
    print("=" * 62)
    for i, r in enumerate(rows, 1):
        print(f"  {i:02d}｜{r['when']}｜{r['media']}｜{r['code']} {r['name']}")
        print(f"      狙い：{r['aim']}")
    for n in notes:
        print(f"\n  ※ {n}")
    return 0


def cmd_basics() -> int:
    data = L.load_flow()
    print("# 導線の基本（入口・ステップ配信・オートウェビナーのスキルが読む）\n")
    print("| 項目 | 中身 |\n|---|---|")
    for k, v in data["basics_keys"]:
        print(f"| {k} | {v} |")
    print("\n## 変えた記録\n| 日付 | 項目 | 前 | 後 | 理由 |\n|---|---|---|---|---|")
    return 0


def selftest() -> int:
    ok = True
    data = L.load_flow()
    c0 = len(data["types"]) > 0 and all(c in data["types"] for f in data["flows"].values() for c in f)
    print(f"  {'○' if c0 else '×'} 型と流れが読めた（型 {len(data['types'])}・流れ {len(data['flows'])}）")
    ok &= c0
    rows, _ = plan("誘導", 2, 2, True, 21 * 60)
    w = {r["code"]: r["when"] for r in rows}
    c1 = w.get("B04") == "2日後 07:01" and w.get("B09") == "4日後 07:01" and w.get("X01") == "4日後 23:59"
    print(f"  {'○' if c1 else '×'} 誘導（締切2日後・アーカイブ2日）＝おさるの並びと同じ日")
    ok &= c1
    rows, notes = plan("誘導", 3, 1, False, 21 * 60)
    w = {r["code"]: r["when"] for r in rows}
    c2 = w.get("B04") == "3日後 07:01" and "B09" not in w and w.get("B10") == "4日後 19:01" and len(notes) >= 3
    print(f"  {'○' if c2 else '×'} 締切3日後・アーカイブ1日・質問会なし に組み直した")
    ok &= c2
    rows, _ = plan("リマインダー", 2, 3, True, 20 * 60)
    w = {r["code"]: r["when"] for r in rows}
    c3 = w.get("W11") == "参加日の3日後 07:01" and w.get("W06") == "開始2時間前"
    print(f"  {'○' if c3 else '×'} リマインダー（アーカイブ3日）")
    ok &= c3
    for r in rows:
        if L.parse_when(r["when"], 20 * 60) is None:
            print(f"  × 「いつ」が読めない：{r['when']}")
            ok = False
    rows, _ = plan_facili("ファシリの告知", dt.date(2026, 4, 18), dt.date(2026, 4, 19), 5, True, None)
    w = {r["code"]: r["when"] for r in rows}
    c4 = w.get("F01") == "2026-04-13 19:00" and w.get("F05") == "2026-04-17 19:00" and w.get("F06") == "2026-04-18 08:00"
    print(f"  {'○' if c4 else '×'} ファシリの告知（土日開催・5日前から）＝おさるの4月回と同じ曜日（月〜金19時）")
    ok &= c4
    rows, _ = plan_facili("ファシリのアーカイブ", dt.date(2026, 4, 18), dt.date(2026, 4, 19), 5, True, None)
    w = {r["code"]: r["when"] for r in rows}
    c5 = w.get("F11") == "2026-04-20 07:01" and w.get("F12") == "2026-04-22 07:01" and w.get("F13") == "2026-04-22 19:01"
    print(f"  {'○' if c5 else '×'} ファシリのアーカイブ（締切を決めない時）＝最後の開催日の3日後 23:59（おさるの4月回と同じ水曜）")
    ok &= c5
    for r in rows:
        if L.parse_when(r["when"]) is None:
            print(f"  × 「いつ」が読めない：{r['when']}")
            ok = False
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("types")
    p.add_argument("--skill")
    p = sub.add_parser("show")
    p.add_argument("codes", nargs="+")
    p = sub.add_parser("plan")
    p.add_argument("--flow", required=True)
    p.add_argument("--deadline-day", type=int, default=2)
    p.add_argument("--archive-days", type=int, default=2)
    p.add_argument("--qa", default="あり")
    p.add_argument("--start", default="21:00")
    p.add_argument("--date", help="ファシリ：1日目（例 2027-02-06）")
    p.add_argument("--day2", help="ファシリ：2日目（例 2027-02-07／なし）")
    p.add_argument("--announce-days", type=int, default=5, help="ファシリ：告知を何日前から始めるか（2〜7）")
    p.add_argument("--gift", default="あり", help="ファシリ：参加特典 あり／なし")
    p.add_argument("--until", help="ファシリ：アーカイブの締切（例 \"2027-02-10 23:59\"）")
    p.add_argument("--time", default="19:00", help="ファシリ：告知を送る時刻")
    sub.add_parser("basics")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.cmd == "types":
        return cmd_types(a.skill)
    if a.cmd == "show":
        return cmd_show(a.codes)
    if a.cmd == "plan":
        return cmd_plan(a)
    if a.cmd == "basics":
        return cmd_basics()
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
