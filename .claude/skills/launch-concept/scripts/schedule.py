#!/usr/bin/env python3
"""schedule.py — ローンチの当日（D-Day）から逆算して、日付と曜日の表を出す。

    python3 scripts/schedule.py --dday 2027-03-06 --type 03
    python3 scripts/schedule.py --dday 2027-03-06 --type 03 --notice-days 10 --prepre-days 45
    python3 scripts/schedule.py --dday 2027-03-06 --type 05 --offer-days 2
    python3 scripts/schedule.py --dday 2027-03-06 --type 10 --live 2027-03-06,2027-03-07,2027-03-08,2027-03-09,2027-03-10
    python3 scripts/schedule.py --dday 2027-03-06 --type 03 --markdown     # 企画書に貼る表
    python3 scripts/schedule.py --selftest

--type は 12種の番号（01〜12）。references/06_日程.md の §1（期間）と §3（売り方ごとに決める日）を機械にした物。
初めの値：プリプリローンチ＝当日の30日前から（おさるのシートの「〜30日前」）／告知日＝当日の14日前（シートの例「7〜14日前」）。
オファーの締め切り：03 と 11 は当日の3日後が初めの値（おさるの流れの例）。ほかは --offer-days を渡した時だけ日付を出す。
使う人が決める日は、日付を空けて「〔使う人が決める〕」と出す（作った日付で埋めない）。

終了コード  0 = 表を出した ／ 1 = 日付のつじつまが合わない（理由を出す） ／ 2 = 使い方の誤り
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

sys.dont_write_bytecode = True

WD = "月火水木金土日"
NAMES = {
    "01": "個別相談ローンチ", "02": "VSLローンチ", "03": "VSL→セミナーローンチ",
    "04": "VSL→セミナー→個別相談ローンチ", "05": "LIVEセミナーローンチ", "06": "LIVEセミナー→個別相談ローンチ",
    "07": "オートウェビナーローンチ", "08": "オートウェビナー→個別相談ローンチ", "09": "バリューラダーローンチ",
    "10": "チャレンジローンチ", "11": "ファシリテーターオートローンチ", "12": "Brainローンチ",
}
DECIDE = "〔使う人が決める〕"


def parse_date(s: str) -> dt.date:
    return dt.date.fromisoformat(s.strip())


def wd(d: dt.date) -> str:
    return WD[d.weekday()]


def build(dday: dt.date, typ: str, notice_days: int, prepre_days: int, offer_days: int | None,
          live: list[dt.date] | None, today: dt.date) -> tuple[list[dict], list[str], list[str]]:
    """rows, errors, notes を返す。row = {date|None, what, how}"""
    rows: list[dict] = []
    errors: list[str] = []
    notes: list[str] = []

    if dday <= today:
        errors.append(f"ローンチの当日 {dday} が、今日（{today}）より前か今日です。先の日付にしてください")
    if notice_days < 1:
        errors.append("--notice-days は1以上にしてください")
    if prepre_days <= notice_days and typ != "12":
        errors.append(f"プリプリローンチ（{prepre_days}日前）が、告知日（{notice_days}日前）より後になっています。"
                      "プリプリローンチは告知日より前に始めます")

    def add(date, what, how):
        rows.append({"date": date, "what": what, "how": how})

    if typ != "12":
        add(dday - dt.timedelta(days=prepre_days), "プリプリローンチを始める（売上ゼロ・告知はしない・期待感をつくる）",
            f"当日の{prepre_days}日前（おさるのシートの目安は〜30日前）")
        add(dday - dt.timedelta(days=notice_days), "告知日（プリローンチの始まり・リスト集めを始める）",
            f"当日の{notice_days}日前（おさるのシートの例は7〜14日前）")

    def offer_end(label: str, default: int | None, base: dt.date):
        n = offer_days if offer_days is not None else default
        if n is None:
            add(None, label, DECIDE)
        else:
            src = "おさるの流れの例" if offer_days is None else "使う人の指定"
            add(base + dt.timedelta(days=n), label, f"{base}の{n}日後（{src}）")

    if typ in ("01", "02"):
        add(dday, "当日：個別相談を始める", "先に決め打ちする日")
        add(None, "集客の期間", "例：告知日から当日の前日まで。" + DECIDE)
        offer_end("個別相談の締め切り日", None, dday)
        add(None, "公式LINEの配信の予定", "当日を起点に組む（1通ずつの日時は配信を作るスキルで）")
        notes.append("申し込まなかった人には、3〜5日のあいだ後追いをする（おさるの流れ）")
    elif typ in ("03", "04"):
        add(dday, "当日：セミナーの開催日（LIVE）", "先に決め打ちする日")
        add(None, "集客の期間", "例：告知日から当日の前日まで。" + DECIDE)
        if typ == "03":
            offer_end("オファーの締め切り", 3, dday)
        else:
            offer_end("個別相談の締め切り日", None, dday)
        add(None, "公式LINEの配信の予定", "セミナーの開催日を起点に組む")
    elif typ in ("05", "06"):
        add(dday, "当日：セミナーの開催日", "先に決め打ちする日")
        if typ == "05":
            offer_end("オファーの締め切り", None, dday)
        else:
            offer_end("個別相談の締め切り日", None, dday)
        add(None, "公式LINEの配信の予定", "セミナーの開催日を起点に組む")
    elif typ in ("07", "08"):
        add(dday, "当日：オートウェビナーへの入り口を開ける", "先に決め打ちする日")
        add(dday, "オートウェビナーへ人を集める期間の始まり", "当日から")
        add(None, "オートウェビナーへ人を集める期間の終わり", DECIDE + "（期間を区切らずに続けるなら「続ける」）")
        if typ == "08":
            add(None, "個別相談を受ける曜日と時間", DECIDE)
        notes.append("売れたライブのセミナーの録画が、当日までにあることが前提（無ければ 07・08 は選ばない）")
    elif typ == "09":
        add(dday, "当日：セミナーの開催日", "先に決め打ちする日")
        add(None, "オートウェビナーへ人を集める期間", DECIDE)
        add(None, "個別相談の締め切り日", DECIDE)
    elif typ == "10":
        example = False
        if not live:
            live = [dday + dt.timedelta(days=i) for i in range(5)]
            example = True
        if len(live) != 5:
            errors.append(f"--live は5日分の日付を渡してください（今は{len(live)}日分）")
        if live and live[0] != dday:
            errors.append(f"LIVEの1回目（{live[0]}）と当日（{dday}）がそろっていません。当日＝LIVEの1回目にしてください")
        if live and any(b <= a for a, b in zip(live, live[1:])):
            errors.append("LIVEの日付が、前の回より後になっていない所があります")
        add(dday - dt.timedelta(days=1), "集客を終える日（1回目のLIVEの前日）",
            "「1回目のセミナーの参加人数が企画集客数の上限になる」ため")
        for i, d in enumerate(live or [], 1):
            how = "例：当日から5日続けた場合。" + DECIDE if example else "使う人の指定"
            extra = "・オファー" if i in (4, 5) else ""
            add(d, f"LIVE {i}回目{extra}", how)
        add(None, "課題1〜5の提出の期限", DECIDE)
        add(None, "特典1〜5を渡す期限", DECIDE)
        add(None, "個別相談の締め切り日", DECIDE)
    elif typ == "11":
        if dday.weekday() != 5:
            notes.append(f"当日 {dday}（{wd(dday)}）が土曜ではありません。おさるの形は土日の2日間の開催です")
        add(dday, "当日：セミナー1日目（土）", "先に決め打ちする日")
        add(dday + dt.timedelta(days=1), "セミナー2日目（日）", "当日の翌日")
        n = offer_days if offer_days is not None else 3
        start = dday + dt.timedelta(days=2)
        add(start, "アーカイブの動画と個別相談のページを出す（始まり）", "例：セミナーの翌日から")
        add(start + dt.timedelta(days=n - 1), f"アーカイブと個別相談の締め切り（{n}日間）",
            "おさるの形は3日間だけ出す" if offer_days is None else "使う人の指定")
    elif typ == "12":
        add(dday, "当日：Brainに教材を出す", "先に決め打ちする日")
        notes.append("Brainは、決まった日程の型がこのスキルに入っていません。教材を出す日と、"
                     "買った人を受け止める場所を開く日だけ決めます")
    else:
        errors.append(f"--type は 01〜12 のどれかにしてください（今は {typ}）")

    dated = sorted([r for r in rows if r["date"]], key=lambda r: r["date"])
    undated = [r for r in rows if not r["date"]]
    return dated + undated, errors, notes


def to_markdown(dday: dt.date, typ: str, rows: list[dict], notes: list[str]) -> str:
    out = [f"ローンチの当日：{dday}（{wd(dday)}）／売り方：{typ} {NAMES.get(typ, '')}", "",
           "| 日付 | 曜日 | やること | 決め方 |", "|---|---|---|---|"]
    for r in rows:
        if r["date"]:
            out.append(f"| {r['date']} | {wd(r['date'])} | {r['what']} | {r['how']} |")
        else:
            out.append(f"| 〔日付を決める〕 | — | {r['what']} | {r['how']} |")
    if notes:
        out.append("")
        for n in notes:
            out.append(f"- {n}")
    return "\n".join(out)


def selftest() -> int:
    ok = True
    today = dt.date(2026, 12, 1)
    # 1) 03：プリプリ30日前・告知14日前・締め切り3日後・曜日
    rows, err, _ = build(dt.date(2027, 3, 6), "03", 14, 30, None, None, today)
    dates = {r["what"]: r["date"] for r in rows}
    c1 = (not err and dates["告知日（プリローンチの始まり・リスト集めを始める）"] == dt.date(2027, 2, 20)
          and dates["プリプリローンチを始める（売上ゼロ・告知はしない・期待感をつくる）"] == dt.date(2027, 2, 4)
          and dates["オファーの締め切り"] == dt.date(2027, 3, 9) and wd(dt.date(2027, 3, 6)) == "土")
    print(f"  {'○' if c1 else '×'} 03：逆算の日付・締め切り・曜日が合う")
    ok &= c1
    # 2) 当日が過去・告知がプリプリより前 → 止まる
    _, err2, _ = build(dt.date(2026, 11, 1), "03", 30, 14, None, None, today)
    c2 = len(err2) == 2
    print(f"  {'○' if c2 else '×'} 当日が過去・告知日がプリプリローンチより前：止める")
    ok &= c2
    # 3) 10：LIVE が4日分 → 止まる／無ければ例で5日
    _, err3, _ = build(dt.date(2027, 3, 6), "10", 14, 30, None,
                       [dt.date(2027, 3, 6), dt.date(2027, 3, 7), dt.date(2027, 3, 8), dt.date(2027, 3, 9)], today)
    rows4, err4, _ = build(dt.date(2027, 3, 6), "10", 14, 30, None, None, today)
    c3 = bool(err3) and not err4 and sum(1 for r in rows4 if r["what"].startswith("LIVE")) == 5 \
        and any("例：" in r["how"] for r in rows4 if r["what"].startswith("LIVE"))
    print(f"  {'○' if c3 else '×'} 10：LIVEの数の誤りを止め、無い時は例と書いて5日出す")
    ok &= c3
    # 4) 11：土曜でない時の注意・3日間
    rows5, err5, notes5 = build(dt.date(2027, 3, 8), "11", 14, 30, None, None, today)
    c4 = not err5 and any("土曜ではありません" in n for n in notes5) \
        and any(r["date"] == dt.date(2027, 3, 12) for r in rows5 if "締め切り" in r["what"])
    print(f"  {'○' if c4 else '×'} 11：土曜でない時に注意を出し、アーカイブを3日間出す")
    ok &= c4
    # 5) 使う人が決める日は日付を作らない
    rows6, _, _ = build(dt.date(2027, 3, 6), "05", 14, 30, None, None, today)
    c5 = any(r["date"] is None and r["how"] == DECIDE for r in rows6)
    print(f"  {'○' if c5 else '×'} 05：締め切りを渡さない時は日付を空ける")
    ok &= c5
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dday", help="ローンチの当日 YYYY-MM-DD")
    ap.add_argument("--type", help="12種の番号 01〜12")
    ap.add_argument("--notice-days", type=int, default=14)
    ap.add_argument("--prepre-days", type=int, default=30)
    ap.add_argument("--offer-days", type=int, default=None)
    ap.add_argument("--live", default="", help="チャレンジのLIVE1〜5の日付（カンマ区切り）")
    ap.add_argument("--today", default="", help="今日の日付（確かめ用。ふだんは渡さない）")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.dday or not a.type:
        print("--dday と --type を渡してください（例：--dday 2027-03-06 --type 03）", file=sys.stderr)
        return 2
    try:
        dday = parse_date(a.dday)
        live = [parse_date(x) for x in a.live.split(",") if x.strip()] or None
        today = parse_date(a.today) if a.today else dt.date.today()
    except ValueError as e:
        print(f"日付は YYYY-MM-DD の形で渡してください（{e}）", file=sys.stderr)
        return 2
    typ = a.type.zfill(2)
    rows, errors, notes = build(dday, typ, a.notice_days, a.prepre_days, a.offer_days, live, today)
    if errors:
        print("日付のつじつまが合いません：")
        for e in errors:
            print(f"  × {e}")
        return 1
    if a.json:
        print(json.dumps({"dday": str(dday), "type": typ, "name": NAMES.get(typ),
                          "rows": [{"date": str(r["date"]) if r["date"] else None,
                                    "weekday": wd(r["date"]) if r["date"] else None,
                                    "what": r["what"], "how": r["how"]} for r in rows],
                          "notes": notes}, ensure_ascii=False, indent=2))
    else:
        print(to_markdown(dday, typ, rows, notes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
