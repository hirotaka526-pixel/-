#!/usr/bin/env python3
"""line_check.py — 公式LINEの導線の配信表（配信表.md）を、決まった形と型の決まりで確かめる。

    python3 scripts/line_check.py 出力/LINE導線/{入口|ステップ配信|オートウェビナー|ファシリテーターオート}/{日付}_{範囲}/配信表.md
    python3 scripts/line_check.py <配信表.md> --json
    python3 scripts/line_check.py --selftest      # 確かめの仕組みそのものを試す（わざと崩した見本を入れる）

見ていること
  × 直さないと出せない：
    見出しの形（## 番号｜流れ｜いつ｜媒体｜型）・知らない型の記号・読めない「いつ」・媒体の名前・
    LINEの吹き出し（見出し「### 吹き出しN（種類）」・1通に1〜5個・種類の名前）・ボタンの行き先・
    ボタンの本文（必ず。題名がある時60字・無い時160字まで）・題名40字・ボタン4個・ボタンの言葉20字・
    SMS の長さ（360字まで）と絵文字・メールの「件名：」と配信停止のリンク・
    申し込んだ人に誘導を送っている（送らない人の書き漏れ）・型ごとの必ず入れる物・
    締切の日の食い違い（「本日」「明日」「あと◯時間」と、_導線の基本.md の申込の締切）・
    アーカイブの日数の食い違い・データベースと答えに無い数字・_導線の基本.md に無い実物のURL・
    事実の記録が無い理由づけ（予定はなかったが・声が多かったので）・値引きや「殺到」で急がせる言葉・
    使う人が決めていない「アーカイブは残さない」「後からは受け付けない」「二度と…」・
    おさるの名前と言い回しの書き写し・裏の手順や引用元の書き込み・
    （ファシリテーターオート）送る日と「あと◯日」「明日」「本日」のずれ・本文の日付が開催日／締切と違う・
    締切の日時と「本日まで」「あと1日」「残り◯時間」「◯日間」のずれ・締切の後に送る・ページの締切の書き漏れ・
    決めていない「次の募集は…」「この◯日間だけ募集」
  △ 目で確かめる：
    頭の情報が無い・_導線の基本.md が無い・送る順が時刻順でない・型と媒体が違う・
    型ごとの入れた方がよい物・1回の通数が15通を超える・メールの発行者表示・「反響」「緊急」の言葉・
    申込LPの期限と締切のずれ

終了コード  0 = 通過（×が0）／ 1 = ×がある ／ 2 = 使い方の誤り
外のサービスには一切つながない。ファイルは1つも書き換えない。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # スキルのフォルダに __pycache__ を作らない
sys.path.insert(0, str(Path(__file__).resolve().parent))
import linelib as L  # noqa: E402

ARCHIVE_TYPES = {"B08", "B09", "B10", "W10", "W11", "W12", "C11", "C12", "C13"}
LUR_TYPES = {"B02", "B03", "B04", "B05", "B06", "B07"}  # 締切に向かう誘導
FAC_ANN = {"F01", "F02", "F03", "F04", "F05", "F06", "F07"}  # ファシリの告知（開催日に向かう）
FAC_ARC = {"F11", "F12", "F13"}  # ファシリのアーカイブ（固定の締切に向かう）
FAC_DECIDED = [  # ファシリの通だけで見る「使う人が決めた時だけ書く言葉」
    (r"次回の(?:新規)?募集|次の(?:新規)?募集|次に同じ条件", "次回の募集"),
    (r"[0-9０-９]+\s*日間(?:だけ|限定)[^。\n]{0,12}(?:募集|再開|開放)|(?:募集|再開|開放)[^。\n]{0,12}[0-9０-９]+\s*日間(?:だけ|限定)", "募集の期間"),
]


def _send_dt(when: str) -> dt.datetime | None:
    d = L.parse_date(when)
    mi = L.hm(when)
    if not d or mi is None:
        return None
    return dt.datetime.combine(d, dt.time(0, 0)) + dt.timedelta(minutes=mi)


def facili_checks(code: str, when: str, plain: str, body: str, fac: dict, basics: dict, add, where: str) -> None:
    """ファシリテーターオートの通・ページの日付を、_導線の基本.md の開催日と締切に照らす。"""
    for pat, key in FAC_DECIDED:
        m = re.search(pat, plain)
        if m and not L.decided(L.item(basics, key)):
            add("×", where, f"「{m.group(0)}」— 使う人が決めた時だけ書く言葉。_導線の基本.md の「{key}」に、決めた事が無い（決めていなければ消す）")
    d1, d2, dl = fac["d1"], fac["d2"], fac["deadline"]
    if code == "Q01" and dl:
        year = dl.year
        ok = any(dd == dl.date() for _, dd in L.mentioned_dates(body, year)) or dl.strftime("%Y-%m-%d") in L.nfkc(body) \
            or re.search(r"〔[^〔〕]*締切[^〔〕]*〕", body)
        if not ok:
            add("×", where, f"Q01：カウントダウンの締切（{dl:%Y-%m-%d %H:%M}）がページに無い。_導線の基本.md の「アーカイブの締切」を写す")
    if code not in FAC_ANN and code not in FAC_ARC:
        return
    send = _send_dt(when)
    if send is None:
        add("×", where, f"{code} は日時を決めて送る通。「いつ」を 2027-02-01 19:00 の形で書く（flow.py plan --flow ファシリの告知 --date が出す）")
        return
    sd = send.date()
    known = {x for x in (d1, d2, dl.date() if dl else None) if x}
    if (d2 or d1):
        known.add((d2 or d1) + dt.timedelta(days=1))  # アーカイブを開く日
    for shown, dd in L.mentioned_dates(plain, sd.year):
        if known and dd not in known:
            add("×", where, f"本文の日付「{shown}」が、開催日・アーカイブの締切のどれとも違う（_導線の基本.md）")
    if code in FAC_ANN and d1:
        last = d2 or d1
        if sd > last:
            add("×", where, f"告知を開催の後（{sd}）に送っている。開催日は {d1}" + (f"・{d2}" if d2 else ""))
        for m in re.finditer(r"あと\s*([0-9０-９]+)\s*日", plain):
            n = int(L.nfkc(m.group(1)))
            if (d1 - sd).days != n:
                add("×", where, f"「{m.group(0)}」と書いているが、{sd} から1日目（{d1}）までは {(d1 - sd).days} 日")
        if re.search(r"明日[^。\n]{0,14}(?:開催|開始|セミナー|会場|お待ち|[0-9０-９]{1,2}\s*[:：時])", plain) and \
                sd + dt.timedelta(days=1) not in (d1, d2):
            add("×", where, f"「明日」開催と書いているが、{sd} の翌日は開催日（{d1}" + (f"・{d2}" if d2 else "") + "）ではない")
        if re.search(r"(?:本日|今日|今夜)[^。\n]{0,14}(?:開催|開始|セミナー|会場|お待ち|[0-9０-９]{1,2}\s*[:：時])", plain) and sd not in (d1, d2):
            add("×", where, f"「本日」開催と書いているが、{sd} は開催日（{d1}" + (f"・{d2}" if d2 else "") + "）ではない")
    if code in FAC_ARC and dl:
        if send > dl:
            add("×", where, f"締切（{dl:%Y-%m-%d %H:%M}）の後に送っている")
        if re.search(r"(?:本日|今日)[^。\n]{0,24}(?:終わ|終了|締め|まで)", plain) and sd != dl.date():
            add("×", where, f"「本日」で終わると書いているが、この通は {sd}。締切は {dl:%Y-%m-%d}")
        if re.search(r"あと\s*[1１一]\s*日", plain) and sd != dl.date() - dt.timedelta(days=1):
            add("×", where, f"「あと1日」と書いているが、この通は {sd}。締切は {dl:%Y-%m-%d}")
        mm = re.search(r"(?:あと|残り)\s*([0-9０-９]+)\s*時間", plain)
        if mm:
            h = int(L.nfkc(mm.group(1)))
            gap = (dl - (send + dt.timedelta(hours=h))).total_seconds() / 60
            if abs(gap) > 60:
                add("×", where, f"「{mm.group(0)}」と書いているが、{send:%m/%d %H:%M} から締切（{dl:%m/%d %H:%M}）までは {(dl - send).total_seconds() / 3600:.1f} 時間")
        if fac["archive_days"]:
            for am in re.finditer(r"([0-9０-９]+)\s*日間", plain):
                n = int(L.nfkc(am.group(1)))
                if n != fac["archive_days"] and not re.search(r"募集|開催|セミナー", plain[max(0, am.start() - 10):am.end() + 10]):
                    add("×", where, f"「{am.group(0)}」— アーカイブは {fac['archive_days']} 日間（{(d2 or d1) + dt.timedelta(days=1)}〜{dl:%m/%d %H:%M}）")


def _search(pat: str, text: str) -> bool:
    return bool(re.search(pat, text) or re.search(pat, L.nfkc(text)))


def check(path: Path) -> dict:
    text = L.nfc(path.read_text(encoding="utf-8", errors="replace"))
    work = L.find_work(path)
    basics = L.read_basics(work)
    corpus = L.corpus_numbers(work)
    urls = L.known_urls(work)
    flow = L.load_flow()
    types = flow["types"]
    found: list[dict] = []

    def add(sev, where, msg):
        found.append({"sev": sev, "where": where, "msg": msg})

    if not text.startswith("---"):
        add("△", "1行目", "頭の情報（種類・流れ・範囲・状態・作成日）が無い（references/06 §3 の形）")
    if not basics["_found"]:
        add("△", "全体", f"{L.OUT_DIR}/{L.BASICS} が無い。締切・アーカイブの日数・URL を照らせない（先に基本の表を書く）")
    dl = L.deadline(basics)
    arc = L.archive_days(basics)
    fac = L.facili(basics)
    st = L.start_time(basics) or 21 * 60
    secs = []
    for s0 in L.split_sections(text):
        if "｜" not in s0["head"] and not re.match(r"^##\s*(?:[0-9０-９]+|[A-Z]\d{2})\b", s0["head"]):
            continue  # 「## 流入元の表」「## リッチメニューの段階」など、表の見出し（通ではない）
        secs.append(s0)
    if not secs:
        add("×", "全体", "配信が1通もない（見出し「## 番号｜流れ｜いつ｜媒体｜型」で1通ずつ書く）")
    if len(secs) > 15:
        add("△", "全体", f"{len(secs)}通。1回は15通まで（会話に全文で出し切れる量）。残りは「続きを出して」で次の回に")

    prev: dict[str, tuple] = {}
    for s in secs:
        where = f"{s['line']}行目"
        m = L.HEAD.match(s["head"])
        if not m:
            add("×", where, f"見出しの形が違う：{s['head'][:60]}（## 番号｜流れ｜いつ｜媒体｜型の記号 名前）")
            continue
        no, flow_name, when, media, code, tname = m.groups()
        t = types.get(code)
        if not t:
            add("×", where, f"知らない型の記号：{code}（python3 scripts/flow.py types で記号を確かめる）")
        if media not in L.MEDIA:
            add("×", where, f"媒体「{media}」は使えない名前（LINE・メール・SMS・アクション・ページ のどれか）")
        if t and t["media"] != media and not (code == "W07" and media in ("LINE", "メール")):
            add("△", where, f"{code} の媒体は「{t['media']}」。見出しは「{media}」")
        pw = L.parse_when(when, st)
        if pw is None:
            add("×", where, f"「いつ」が読めない：{when}（例：登録直後／登録15分後／1日後 07:01／参加日の前日 07:01／開始2時間前／参加日の2日後 19:01）")
        elif media != "ページ":
            k = prev.get(flow_name)
            if k and pw["key"] < k:
                add("△", where, "同じ流れの前の通より早い時刻。送る順（時刻順）に並べる")
            prev[flow_name] = pw["key"]
        body = s["text"]
        plain = L.strip_placeholders(body)
        if media == "アクション":
            if not s["meta"].get("次の動き") and code and code.startswith(("X", "M", "Z")):
                add("△", where, "アクションの中身（次の動き：〇〇の流れへ移す／メニューを〇〇に切り替える）を書く")
        elif not body:
            add("×", where, "本文が空")
            continue
        # 送らない人
        if t and t.get("exclude") and media != "ページ":
            ng = s["meta"].get("送らない人", "")
            need = t["exclude"]
            if need == "申込済み" and not re.search(r"申込|申し込", ng):
                add("×", where, f"{code} は申し込んだ人には送らない型。「- 送らない人：〔{need}〕」を書く")
            if need == "個別相談申込済み" and not re.search(r"個別相談|審査", ng):
                add("×", where, f"{code} は個別相談に申し込んだ人には送らない型。「- 送らない人：〔{need}〕」を書く")
            if need == "購入者" and not re.search(r"購入|受講|申込|申し込", ng):
                add("×", where, f"{code} は、もう買った人には送らない型。「- 送らない人：〔{need}〕」を書く")
        # 媒体ごとの形
        if media == "LINE":
            n = len(s["bubbles"])
            if n == 0:
                add("×", where, "LINEなのに吹き出しの見出しが無い（### 吹き出し1（文字） のように1つずつ書く）")
            if n > 5:
                add("×", where, f"吹き出しが{n}個。LINEは1通に5個まで（分けて2通にする）")
            for b in s["bubbles"]:
                if b["kind"] not in L.BUBBLE_KINDS:
                    add("×", where, f"吹き出しの種類「{b['kind']}」は使えない（{ '・'.join(L.BUBBLE_KINDS) }）")
                if b["kind"] == "ボタン":  # LINEのボタンの決まり（配信の仕組みに入れる時に要る）
                    bt = L.nfc(b["text"])
                    title = re.search(r"^\s*題名\s*[：:]\s*(.*)$", bt, flags=re.M)
                    main = re.search(r"^\s*本文\s*[：:]\s*(.*)$", bt, flags=re.M)
                    btns = re.findall(r"^\s*ボタン\s*[0-9０-９]*\s*[：:]\s*([^\n→]+?)\s*→", bt, flags=re.M)
                    tl = len(title.group(1).strip()) if title else 0
                    if not main or not main.group(1).strip():
                        add("×", where, f"吹き出し{b['no']}（ボタン）：本文が無い（LINEのボタンは、題名とボタンのほかに本文が要る。「本文：」を1行足す）")
                    elif len(main.group(1).strip()) > (60 if tl else 160):
                        add("×", where, f"吹き出し{b['no']}（ボタン）：本文が{len(main.group(1).strip())}字（題名がある時は60字・無い時は160字まで）")
                    if tl > 40:
                        add("×", where, f"吹き出し{b['no']}（ボタン）：題名が{tl}字（40字まで）")
                    if len(btns) > 4:
                        add("×", where, f"吹き出し{b['no']}（ボタン）：ボタンが{len(btns)}個（4個まで）")
                    for lab in btns:
                        if len(lab.strip()) > 20:
                            add("×", where, f"吹き出し{b['no']}（ボタン）：ボタンの言葉「{lab.strip()}」が{len(lab.strip())}字（20字まで）")
        if media == "SMS":
            sms = re.sub(r"^-\s.*$", "", body, flags=re.M).strip()
            if len(sms) > 360:
                add("×", where, f"SMSが{len(sms)}字。360字まで")
            if L.EMOJI_RE.search(sms):
                add("×", where, "SMSに絵文字がある（SMSでは使えない）")
        if media == "メール":
            if not re.search(r"^件名[：:]", body, flags=re.M):
                add("×", where, "メールなのに「件名：」の行が無い")
            if not re.search(r"配信停止|%cancel%", body):
                add("×", where, "メールに配信停止のリンク（〔配信停止のリンク〕）が無い")
            if not re.search(r"発行者", body):
                add("△", where, "メールの末尾に〔あなたの発行者表示〕が無い")
        # ボタンの行き先・実物のURL
        for bm in re.finditer(r"ボタン\s*[0-9０-９]*\s*[：:]\s*([^\n→]+?)\s*→\s*([^\n]+)", body):
            dest = bm.group(2).strip()
            if not (dest.startswith("〔") or L.URL_RE.match(dest) or re.search(r"移す|ラベル|印|返信|メッセージ", dest)):
                add("×", where, f"ボタン「{bm.group(1).strip()}」の行き先が分からない：{dest[:30]}（〔〇〇のURL〕で空けるか、基本の表のURLを写す）")
        for u in L.URL_RE.findall(body):
            if u not in urls:
                add("×", where, f"「{u[:50]}」— _導線の基本.md・聞き取りメモに無いURL。使う人が答えたURLだけを写す（無ければ〔〇〇のURL〕で空ける）")
        # 型ごとの必ず入れる物
        if t:
            for sev, name, pat in t.get("required", []):
                if not _search(pat, body):
                    add(sev, where, f"{code}：{name}が無い")
        # 締切の日
        if pw and pw["kind"] == "step" and code in LUR_TYPES and dl:
            dday, dmin = dl
            day = pw["day"] or 0
            if re.search(r"本日|今日", plain) and re.search(r"締切|締め切|終了|募集", plain) and day != dday:
                add("×", where, f"「本日」で締め切ると書いているが、この通は{day}日後。締切は{dday}日後（_導線の基本.md）")
            if re.search(r"明日[^。\n]{0,8}(?:締め切|締切|終了|まで)", plain) and day + 1 != dday:
                add("×", where, f"「明日」締め切ると書いているが、この通は{day}日後。締切は{dday}日後（_導線の基本.md）")
            mm = re.search(r"(?:あと|残り)\s*([0-9０-９]+)\s*時間", plain)
            if mm and pw.get("min") is not None:
                h = int(L.nfkc(mm.group(1)))
                end = pw["min"] + h * 60
                if day != dday or abs(end - dmin) > 60:
                    add("×", where, f"「あと{h}時間」と書いているが、{day}日後の{pw['min']//60}:{pw['min']%60:02d}から{h}時間は締切（{dday}日後 {dmin//60}:{dmin%60:02d}）と合わない")
        # アーカイブの日数
        if code in ARCHIVE_TYPES and arc:
            for am in re.finditer(r"([0-9０-９]+)\s*日間", plain):
                n = int(L.nfkc(am.group(1)))
                if n != arc:
                    add("×", where, f"「{am.group(0)}」— アーカイブの期間は{arc}日間（_導線の基本.md）。ページの期限と同じにする")
            if pw and pw.get("day") is not None and re.search(r"あと\s*[1１一]\s*日", plain):
                last = (dl[0] + arc) if (pw["kind"] == "step" and dl) else (arc if pw["kind"] == "rem" else None)
                if last is not None and pw["day"] != last:
                    add("×", where, f"「あと1日」と書いているが、この通は{pw['day']}日後。アーカイブの最終日は{last}日後")
        # ファシリテーターオート（日時を決めて送る通・ページ）
        if code and code[0] in "FGQ":
            facili_checks(code, when, plain, body, fac, basics, add, where)
        # 言葉の確かめ
        for pat, why in L.HYPE:
            for hm_ in re.finditer(pat, L.nfkc(plain)):
                add("×", where, f"「{hm_.group(0)}」— {why}")
        for word in ("反響", "緊急"):
            if word in plain:
                add("△", where, f"「{word}」— 事実か（数・出来事）を目で確かめる")
        for pat, key, okp in L.REASONS:
            rm = re.search(pat, plain)
            val = L.item(basics, key)
            if rm and not (L.decided(val) and re.search(okp, L.nfc(val))):
                add("×", where, f"「{rm.group(0)}」— 事実の記録が要る理由づけ。_導線の基本.md の「{key}」に、使う人が事実として書いた時だけ使う（自動で流す導線では毎回同じ文が届く）")
        for pat, key, okp in L.DECIDED:
            dm = re.search(pat, plain)
            if not dm:
                continue
            val = L.item(basics, key)
            if not L.decided(val) or not re.search(okp, L.nfc(val)):
                add("×", where, f"「{dm.group(0)}」— 使う人が決めた時だけ書く言葉。_導線の基本.md の「{key}」に、そう決めた事が無い（決めていなければ消す）")
        for pat, why in L.BACKSTAGE:
            for bm2 in re.finditer(pat, plain):
                add("×", where, f"「{bm2.group(0)}」— {why}")
        for w in L.OSARU:
            if w in plain and (w == "おさる" or w not in corpus["raw"]):
                add("×", where, f"「{w}」— おさるの名前・言い回しを使う人の配信に書き写している（借りるのは並びと順番だけ）")
        for shown, digits, unit in L.number_tokens(body):
            if not L.number_known(digits, unit, corpus):
                add("×", where, f"「{shown}」— データベース・_導線の基本.md・聞き取りメモのどこにも無い数字（実数が無いなら〔実数〕で空ける）")
    # 申込LPの期限と締切
    lp = L.nfkc(L.item(basics, "申込LPの期限"))
    lm = re.search(r"(\d+)\s*日", lp)
    if dl and lm and "〔" not in lp:
        lpd = int(lm.group(1))
        if lpd < dl[0]:
            add("×", "全体", f"申込LPの期限（{lpd}日）が、申込の締切（{dl[0]}日後）より先に来る。LPが閉じた後に誘導が届く")
        elif lpd > dl[0] + 1:
            add("△", "全体", f"申込LPの期限（{lpd}日）が締切（{dl[0]}日後）より長い。「本日で締め切る」の言い方と合っているか")
    ph = [p for s in secs for p in L.PLACE_RE.findall(s["text"] + "\n".join(b["text"] for b in s["bubbles"]))]
    return {"file": str(path), "basics": basics["_path"], "sections": len(secs), "findings": found,
            "placeholders": ph, "x": sum(1 for f in found if f["sev"] == "×")}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" 配信表の確かめ — {res['sections']} 通")
    print(line)
    for f in res["findings"]:
        print(f"  {f['sev']} {f['where']}：{f['msg']}")
    if not res["findings"]:
        print("  ○ 指摘はありません")
    ph = res["placeholders"]
    if ph:
        uniq = sorted(set(ph), key=ph.index)
        print(f"\n  空欄〔 〕：{len(ph)} か所（{len(uniq)} 種類）→ 最後にまとめて使う人に聞く")
        for p in uniq[:40]:
            print(f"    ・{p}")
    print("\n" + line)
    print(f" × {res['x']} 件。" + ("通過です。selfcheck.py の項目を○×と根拠で書いてください。" if res["x"] == 0 else "×を直して、もう一度動かしてください。"))
    print(line)


SAMPLE_BASICS = """# 導線の基本
| 項目 | 中身 |
|---|---|
| 売る物 | 朝ごはん作り置き講座 |
| 申込の形 | 個別相談（審査あり） |
| セミナー名 | 平日の朝が15分で回る作り置きセミナー |
| 参加日の選び方 | 申込LPで日程を選ぶ（毎日 21:00） |
| 申込LPのURL | https://example.test/lp |
| 申込の締切（登録日から） | 2日後 23:59 |
| 申込LPの期限 | 登録した日から3日と15分 |
| アーカイブの期間 | 2日間（初回に開いた時から） |
| 質問会 | なし |
| 当日のアーカイブ | 未定 |
| アーカイブ公開の理由 | 当日見られなかった方のため |
"""

GOOD = """---
種類: LINE導線の配信表
流れ: ステップ配信
範囲: 誘導（翌日から）の一部
状態: 確認待ち
作成日: 2027-01-10
---
# 配信表（誘導の一部）

## 流入元の表
| 流入元 | 付けるラベル |
|---|---|
| X | 〔流入元：X〕 |

## 01｜誘導（翌日から）｜1日後 19:01｜LINE｜B03 誘導②受講生の成果
- 送らない人：〔申込済み〕
### 吹き出し1（文字）
受講生の成果です。
〔成果の一言〕
申し込みは明日で締め切ります。
### 吹き出し2（ボタン）
題名：平日の朝が15分で回る作り置きセミナー
本文：申し込みは明日までです
ボタン：詳細を見る → https://example.test/lp

## 02｜誘導（翌日から）｜2日後 07:01｜LINE｜B04 誘導③締切日の朝（よくある不安への答え）
- 送らない人：〔申込済み〕
### 吹き出し1（文字）
本日23:59で募集を終了します。
「〔よくある不安〕」という質問をいただきました。
### 吹き出し2（ボタン）
本文：〔セミナー名〕の詳細はこちらです
ボタン：詳細を見る → 〔申込LPのURL〕

## 03｜誘導（翌日から）｜3日後 07:01｜LINE｜B08 アーカイブ①公開
- 送らない人：〔申込済み〕
### 吹き出し1（文字）
当日見られなかった方のために、2日間限定でアーカイブを公開します。
アーカイブはこちら ↓ 〔アーカイブのURL〕
個別相談は下記からお申し込みいただけます。↓ 〔審査フォームのURL〕
"""

BAD = """# 配信表

## 01｜誘導（翌日から）｜1日後 07:01｜LINE｜B02 誘導①反響と参加者特典
### 吹き出し1（文字）
予想を遥かに超える方々からお申し込みいただき、申込が殺到しています。おさるです。
すでに1,200名が参加しました。本日で締め切ります。
ボタン：詳細を見る → https://example.com/real-lp
### 吹き出し2（文字）
あ
### 吹き出し3（文字）
い
### 吹き出し4（文字）
う
### 吹き出し5（文字）
え
### 吹き出し6（文字）
お

## 02｜誘導（翌日から）｜2日後 19:01｜LINE｜B06 誘導⑤あと5時間（開いた理由）
- 送らない人：〔申込済み〕
### 吹き出し1（文字）
【あと2時間で終了です】
アーカイブは残さないので必ずご参加ください。
### 吹き出し2（ボタン）
題名：詳細
ボタン：詳細を見る → 〔申込LPのURL〕

## 03｜誘導（翌日から）｜3日後 07:01｜LINE｜B08 アーカイブ①公開
- 送らない人：〔申込済み〕
### 吹き出し1（文字）
本来はアーカイブを公開する予定はありませんでしたが、声をたくさんいただいたので3日間限定で公開します。
アーカイブはこちら 〔アーカイブのURL〕 個別相談は〔審査フォームのURL〕

## 04｜リマインダー｜申込直後｜SMS｜W02 申込直後（SMS）
お申し込みありがとうございます😊 参加リンク 〔視聴ページのURL〕

## 05｜リマインダー｜申込直後｜メール｜W01 申込直後（メール）
お申し込みありがとうございます。参加リンク 〔視聴ページのURL〕

## 06 誘導 5日後
### 吹き出し1（文字）
見出しの形が違う

## 07｜誘導（翌日から）｜5日後 7時｜LINE｜Q99 知らない型
### 吹き出し1（文字）
テスト
"""


SAMPLE_BASICS_F = """# 導線の基本
| 項目 | 中身 |
|---|---|
| 売る物 | 朝ごはん作り置き講座 |
| 申込の形 | 個別相談（審査あり） |
| セミナー名 | 作り置き 週末セミナー |
| 開催日（1日目） | 2027-02-06（土） 21:00〜 |
| 開催日（2日目） | 2027-02-07（日） 21:00〜 |
| 会場 | Zoom |
| 詳細のURL | https://example.test/detail |
| アーカイブの締切（日時） | 2027-02-10 23:59 |
| ファシリのアーカイブのURL | https://example.test/archive |
| 個別相談の入口のURL（イベント用） | https://example.test/consult-ev |
| 募集の期間 | 未定 |
| 次回の募集 | 未定 |
"""

GOOD_F = """---
種類: LINE導線の配信表
流れ: ファシリテーターオート
範囲: 告知とアーカイブの一部
状態: 確認待ち
作成日: 2027-01-20
---
# 配信表（ファシリ）

## 01｜ファシリの告知｜2027-02-02 19:00｜LINE｜F02 告知②中身の先出し（あと4日）
- 送らない人：〔購入者〕
### 吹き出し1（文字）
【作り置き 週末セミナーまであと4日】
2月6日（土）・2月7日（日）の21:00から、Zoomで開きます。
詳細はこちら ↓ https://example.test/detail

## 02｜ファシリの告知｜2027-02-05 19:00（金）｜LINE｜F05 告知⑤前日（手に入る物を全部）
- 送らない人：〔購入者〕
### 吹き出し1（文字）
明日21:00開始です。明日21:00、Zoomでお待ちしています。
詳細はこちら ↓ https://example.test/detail

## 03｜ファシリのアーカイブ｜2027-02-08 07:01｜LINE｜F11 アーカイブ①公開と個別相談
- 送らない人：〔購入者〕
### 吹き出し1（文字）
ご参加ありがとうございました。2月10日の23:59まで、アーカイブを公開します。3日間です。
アーカイブはこちら ↓ https://example.test/archive
個別相談は下記から ↓ https://example.test/consult-ev

## 04｜ファシリのアーカイブ｜2027-02-10 19:01｜LINE｜F13 アーカイブ③残り5時間
- 送らない人：〔購入者〕
### 吹き出し1（文字）
アーカイブは、あと5時間で終わります。
### 吹き出し2（ボタン）
本文：本日23:59までです
ボタン1：アーカイブを見る → https://example.test/archive
ボタン2：個別相談に申し込む → https://example.test/consult-ev

## 05｜ファシリのページ｜—｜ページ｜Q01 アーカイブ＋個別相談のページ（期間限定）
- 一番上：アーカイブの視聴と募集の締切まで＋カウントダウン（2027-02-10 23:59。切れたら終了ページへ）
- ボタン：今すぐ個別相談に申し込む → https://example.test/consult-ev
"""

BAD_F = GOOD_F.replace("まであと4日】", "まであと3日】").replace(
    "明日21:00開始です。", "明日21:00開始です。次回の募集は2ヶ月以上先です。").replace(
    "2月10日の23:59まで、アーカイブを公開します。3日間です。", "2月11日の23:59まで、アーカイブを公開します。2日間です。").replace(
    "あと5時間で終わります。", "あと8時間で終わります。").replace(
    "（2027-02-10 23:59。切れたら終了ページへ）", "（切れたら終了ページへ）").replace(
    "## 02｜ファシリの告知｜2027-02-05 19:00（金）｜", "## 02｜ファシリの告知｜2027-02-03 19:00｜").replace(
    "- 送らない人：〔購入者〕\n### 吹き出し1（文字）\n【作り置き", "### 吹き出し1（文字）\n【作り置き")


def selftest_facili() -> bool:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / "work"
        out = w / "出力" / "LINE導線"
        (out / "ファシリテーターオート" / "t").mkdir(parents=True)
        (w / "ナレッジ").mkdir()
        (w / "ナレッジ" / "_目次.md").write_text("# 目次\n", encoding="utf-8")
        (out / "_導線の基本.md").write_text(SAMPLE_BASICS_F, encoding="utf-8")
        g = out / "ファシリテーターオート" / "t" / "配信表.md"
        g.write_text(GOOD_F, encoding="utf-8")
        r = check(g)
        c1 = r["x"] == 0
        print(f"  {'○' if c1 else '×'} ファシリの良い見本は × 0（{r['x']}）")
        if not c1:
            for f in r["findings"]:
                print("     ", f)
        ok &= c1
        b = out / "ファシリテーターオート" / "t" / "配信表_崩した.md"
        b.write_text(BAD_F, encoding="utf-8")
        r = check(b)
        msgs = " ".join(f["msg"] for f in r["findings"] if f["sev"] == "×")
        want = {
            "あと何日の食い違い": "「あと3日」と書いているが",
            "明日の食い違い": "「明日」開催と書いているが",
            "決めていない次の募集": "「次回の募集」に、決めた事が無い",
            "知らない日付": "本文の日付「2月11日」",
            "アーカイブの日数": "アーカイブは 3 日間",
            "残り何時間の食い違い": "「あと8時間」と書いているが",
            "ページの締切の書き漏れ": "カウントダウンの締切",
            "買った人への送らない人の書き漏れ": "もう買った人には送らない型",
        }
        for k, v in want.items():
            hit = v in msgs
            print(f"  {'○' if hit else '×'} 崩したファシリの見本で「{k}」を止めた")
            ok &= hit
    return ok


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / "work"
        out = w / "出力" / "LINE導線"
        (out / "ステップ配信" / "t").mkdir(parents=True)
        (w / "ナレッジ").mkdir()
        (w / "ナレッジ" / "_目次.md").write_text("# 目次\n", encoding="utf-8")
        (out / "_導線の基本.md").write_text(SAMPLE_BASICS, encoding="utf-8")
        g = out / "ステップ配信" / "t" / "配信表.md"
        g.write_text(GOOD, encoding="utf-8")
        r = check(g)
        c1 = r["x"] == 0
        print(f"  {'○' if c1 else '×'} 良い見本は × 0（{r['x']}）")
        if not c1:
            for f in r["findings"]:
                print("     ", f)
        ok &= c1
        b = out / "ステップ配信" / "t" / "配信表_崩した.md"
        b.write_text(BAD, encoding="utf-8")
        r = check(b)
        msgs = " ".join(f["msg"] for f in r["findings"] if f["sev"] == "×")
        want = {
            "送らない人の書き漏れ": "申し込んだ人には送らない型",
            "吹き出しが6個": "吹き出しが6個",
            "締切の日の食い違い（本日）": "「本日」で締め切ると書いているが",
            "あと何時間の食い違い": "「あと2時間」と書いているが",
            "アーカイブの日数の食い違い": "アーカイブの期間は2日間",
            "無い数字": "「1,200名」",
            "実物のURL": "https://example.com/real-lp",
            "殺到": "「殺到」",
            "予想を超える": "予想を遥かに超え",
            "事実の記録が無い理由づけ": "事実の記録が要る理由づけ",
            "決めていないアーカイブなし": "「当日のアーカイブ」に、そう決めた事が無い",
            "おさるの名前": "「おさる」",
            "SMSの絵文字": "SMSに絵文字",
            "メールの件名なし": "「件名：」の行が無い",
            "メールの配信停止なし": "配信停止のリンク",
            "知らない型": "知らない型の記号：Q99",
            "読めない時刻": "「いつ」が読めない",
            "見出しの形": "見出しの形が違う：## 06 誘導",
            "ボタンの本文なし": "（ボタン）：本文が無い",
        }
        for k, v in want.items():
            hit = v in msgs
            print(f"  {'○' if hit else '×'} 崩した見本で「{k}」を止めた")
            ok &= hit
    ok &= selftest_facili()
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.file:
        ap.print_help()
        return 2
    p = Path(a.file)
    if not p.is_file():
        print(f"ファイルがありません：{p}", file=sys.stderr)
        return 2
    res = check(p)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    else:
        show(res)
    return 0 if res["x"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
