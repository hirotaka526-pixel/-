#!/usr/bin/env python3
"""delivery_check.py — リスト配信の配信文（配信文.md）を、決まった形と型の決まりで確かめる。

    python3 scripts/delivery_check.py 出力/ローンチ集客と配信/リスト配信/{日付}_{範囲}/配信文.md
    python3 scripts/delivery_check.py <配信文.md> --json
    python3 scripts/delivery_check.py --selftest       # 確かめの仕組みそのものを試す（わざと悪い見本を入れる）

見ていること
  × 直さないと出せない：見出しの形（番号｜日付（曜）｜時刻｜媒体｜型）・日付と曜日のずれ・知らない型の記号・
    型ごとの必ず入れる物・メールの件名・申込の締切の日付が企画の基本と違う・同じワークの期限が配信によって違う・
    本文の「〇月〇日（曜）」の曜日のずれ・データベースと答えに無い数字・値引きや「今だけ」で急がせる言葉・
    おさるの名前の書き写し・使う人が決めていない「早めに締め切る」「アーカイブなし」「再開催なし」「二度と配布しない」「値上げ・今の条件で最後」・裏の手順や引用元の書き込み
  △ 目で確かめる：1回の通数が12通を超える・型ごとの入れた方がよい物・予定表の日付と違う・送る順が時刻順でない・申込の受付が5日より短い・
    審査フォームの公開が長い・SNSの媒体の行（sns-launch-writer の仕事）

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
import checklib as C  # noqa: E402

HERE = Path(__file__).resolve().parent
ASSET = HERE.parent / "assets" / "golden_schedule.json"
HEAD = re.compile(r"^##\s*(\d+|追加)\s*｜\s*(\d{4}-\d{2}-\d{2})（(.)）\s*｜\s*([^｜]+?)\s*｜\s*([^｜]+?)\s*｜\s*(.+?)\s*$")
URLISH = r"〔[^〔〕]*(?:URL|ＵＲＬ|リンク|フォーム)[^〔〕]*〕|https?://"
DATEISH = r"\d{1,2}\s*[月/]\s*\d{1,2}|〔[^〔〕]*(?:月日|日時|日付)[^〔〕]*〕"

# 型ごとの決まり：(重さ, 名前, 探す言葉)。×＝必ず入れる物、△＝入れた方がよい物
REQUIRED: dict[str, list[tuple[str, str, str]]] = {
    "T01": [("△", "ノートの案内", r"ノート"), ("△", "連絡は要らないこと", r"連絡")],
    "T02": [("×", "質問の窓口（問い合わせ）", r"問い合わせ|問合せ|お問合せ")],
    "T03": [("△", "名乗り", r"です"), ("△", "実例の動画（タイトルとURL）", URLISH)],
    "T04": [("×", "LIVEの日時", DATEISH + r"|本日|今夜|明日"), ("×", "LIVEのURL", URLISH)],
    "T05": [("△", "LIVEのURL", URLISH)],
    "T06": [("×", "その回のタイトル", r"テーマ|タイトル|ーーー|───|━━━")],
    "T07": [("×", "特典", r"特典"), ("△", "ワークを出した人だけに渡すこと", r"提出")],
    "T08": [("×", "アーカイブ", r"アーカイブ"), ("△", "ワークの期限", r"期限")],
    "T09": [("△", "参加の実数か〔実数〕", r"\d|〔実数〕"), ("△", "フィードバック", r"フィードバック")],
    "T10": [("×", "期限", r"期限|締切|締め切")],
    "T11": [("×", "申込先（審査フォームなど）", r"審査|申込|申し込"), ("×", "申込の締切", r"締切|締め切")],
    "T12": [("×", "申込の実数か〔実数〕", r"\d|〔実数〕"), ("△", "こんな方に・申込先", r"方|URL|〔")],
    "T13": [("×", "問い", r"[？?]"), ("×", "申込先と締切", r"締切|締め切")],
    "T14": [("△", "名前は〔名前〕で空ける（本人の許可がある声だけ）", r"〔名前〕|〔[^〔〕]*さん〕|〔◯◯さん〕")],
    "T15": [("×", "締切か残りの時間", r"締切|締め切|残り|あと|本日"), ("△", "申込先", URLISH)],
    "R3": [("×", "事前の登録（ボタン・リンク）", r"登録|ボタン|URL")],
    "R4": [("×", "募集を始める日時", DATEISH)],
    "R5": [("×", "企画ポストか参加先のリンク", URLISH)],
    "R6": [("×", "反響の実数か〔実数〕", r"\d|〔実数〕")],
    "R7": [("×", "残りの日数", r"残り|あと")],
    "R8": [("×", "今日で終わること", r"本日|今日")],
    "R10": [("×", "まとめセミナーの日程", DATEISH + r"|本日|今日")],
    "R11": [("×", "オープンチャットの参加先", r"オープンチャット|オプチャ")],
    "N1": [("△", "次の企画の日程", DATEISH)],
    "N2": [("△", "再開の知らせ方", r"再開|オプチャ|オープンチャット")],
    "N3": [("×", "期限", r"期限|あと|終了")],
}
LIST_MEDIA = ["オプチャ", "オープンチャット", "メール", "LINE"]


def load_types() -> dict:
    try:
        data = json.loads(ASSET.read_text(encoding="utf-8"))
    except OSError:
        return {"types": {}, "rows": {}}
    return {"types": {t["code"]: t for t in data["types"]}, "rows": {r["no"]: r for r in data["rows"]},
            "milestones": data["milestones"]}


def split_sections(text: str) -> list[dict]:
    secs, cur = [], None
    for i, line in enumerate(C.nfc(text).splitlines(), 1):
        if line.startswith("## "):
            if cur:
                secs.append(cur)
            cur = {"line": i, "head": line.strip(), "body": []}
        elif cur is not None:
            cur["body"].append(line)
    if cur:
        secs.append(cur)
    for s in secs:
        s["text"] = "\n".join(s["body"]).strip()
    return secs


def planned_date(no: int, basics: dict, data: dict) -> dt.date | None:
    """企画の基本に Day1 があれば、スキルの予定表の日付を出す（使う人が変えた日数までは分からないので△）。"""
    day1 = C.basics_date(basics, "Day1")
    if not day1 or no not in data["rows"]:
        return None
    try:
        sys.path.insert(0, str(HERE))
        import launch_calendar as L  # noqa: PLC0415
        res = L.compute(day1, C.basics_date(basics, "申込の締切", "締切"), {})
        r = next((x for x in res["rows"] if x["no"] == no), None)
        return r["date"] if r else None
    except Exception:  # noqa: BLE001
        return None


def check(path: Path) -> dict:
    text = C.nfc(path.read_text(encoding="utf-8", errors="replace"))
    work = C.find_work(path)
    basics = C.read_basics(work)
    corpus = C.corpus_numbers(work)
    data = load_types()
    found: list[dict] = []

    def add(sev, where, msg):
        found.append({"sev": sev, "where": where, "msg": msg})

    if not text.startswith("---"):
        add("△", "1行目", "頭の情報（種類・範囲・作成日）が無い（references/06 §3 の形）")
    if not basics["_found"]:
        add("△", "全体", f"{C.OUT_DIR}/{C.BASICS} が無い。締切と日程を照らせない（先に企画の基本を書く）")
    deadline = C.basics_date(basics, "申込の締切", "締切")
    secs = split_sections(text)
    if not secs:
        add("×", "全体", "配信が1通もない（見出し「## 番号｜日付（曜）｜時刻｜媒体｜型」で1通ずつ書く）")
    if len(secs) > 12:
        add("△", "全体", f"配信が{len(secs)}通。1回は12通まで（会話に全文で出し切れる量）。送る順に12通を届け、残りは「続きを出して」で次の回に")
    works: dict[str, dict] = {}
    prev = None
    for s in secs:
        where = f"{s['line']}行目"
        m = HEAD.match(s["head"])
        if not m:
            add("×", where, f"見出しの形が違う：{s['head'][:60]}（## 番号｜YYYY-MM-DD（曜）｜時刻｜媒体｜型の記号 名前）")
            continue
        no, dstr, wd, tm, media, ty = m.groups()
        d = C.parse_date(dstr)
        if not d:
            add("×", where, f"日付が読めない：{dstr}")
            continue
        if C.WD[d.weekday()] != wd:
            add("×", where, f"{dstr} は（{C.WD[d.weekday()]}）。見出しは（{wd}）")
        code = re.match(r"([TRNS]\d{1,2})\b", ty)
        if not code or code.group(1) not in data["types"]:
            add("×", where, f"知らない型の記号：{ty[:30]}（references/02_配信の型.md の記号を使う）")
            code_s = ""
        else:
            code_s = code.group(1)
        if not any(w in media for w in LIST_MEDIA):
            add("△", where, f"媒体「{media}」はリスト配信ではない（SNSの投稿は sns-launch-writer で作る）")
        body = s["text"]
        if not body:
            add("×", where, "本文が空")
            continue
        if "メール" in media and not re.search(r"^件名[：:]", body, flags=re.M):
            add("×", where, "メールなのに「件名：」の行が無い")
        for sev, name, pat in REQUIRED.get(code_s, []):
            if not re.search(pat, C.nfkc(body)) and not re.search(pat, body):
                add(sev, where, f"{code_s}：{name}が無い")
        if code_s == "T11" and "オプチャ" in media and len(re.sub(r"\s", "", body)) > 600:
            add("△", where, "T11（審査フォームの公開）が長い。オープンチャットでは短く事務的に出し、説明は別の配信へ")
        if code_s == "T12" and re.search(r"見込み|予想|想定", body.replace("予想の数は書かない", "")):
            add("△", where, "T12：予想の数を書いていないか（実数が出てから使う型）")
        if no.isdigit() and int(no) in data["rows"]:
            row = data["rows"][int(no)]
            if code_s and not row["ty"].startswith(code_s):
                add("△", where, f"行{no}の型は「{row['ty'][:20]}」。見出しの型と違う")
            pd = planned_date(int(no), basics, data)
            if pd and pd != d:
                add("△", where, f"予定表では行{no}は {C.fmt(pd)}。日数を変えたなら、企画の基本かシートにも書く")
        # 本文の曜日
        for shown, md, w in C.weekday_mentions(body, d):
            if C.WD[md.weekday()] != w:
                add("×", where, f"本文の「{shown}」— {md.isoformat()} は（{C.WD[md.weekday()]}）")
        # 申込の締切の日付
        if deadline:
            for line in body.splitlines():
                if re.search(r"ワーク|特典|参加の募集|企画への参加|アーカイブ視聴期限|予約", line):
                    continue
                if re.search(r"(申込|申し込み|審査|講座|募集)[^。\n]{0,12}(締切|締め切|期限|終了)|完全締切|完全終了|募集終了|締切[：:]", line):
                    for shown, md in C.date_mentions(line, d):
                        if md != deadline:
                            add("×", where, f"「{shown}」— 申込の締切は企画の基本では {C.fmt(deadline)}")
        # ワークの期限
        for mm in re.finditer(r"ワーク\s*([①-⑩0-9０-９]+)\s*(?:の提出)?(?:期限|締切|締め切り)\s*[：:は]?\s*(〔[^〔〕]*〕|[0-9０-９]{1,2}\s*[/月]\s*[0-9０-９]{1,2}\s*日?\s*[0-9０-９:：時分]*)", body):
            val = C.nfkc(mm.group(2)).replace(" ", "")
            if val.startswith("〔"):
                continue
            ent = works.setdefault(C.nfkc(mm.group(1)), {"label": mm.group(1), "vals": {}})
            ent["vals"].setdefault(val, re.sub(r"\s+", " ", mm.group(2)).strip())
        # 送る順
        key = (d, C.parse_time(tm) or "99:99")
        if prev and key < prev:
            add("△", where, "前の配信より早い時刻。送る順（時刻順）に並べる")
        prev = key
        for sev, msg in C.common_findings(body, corpus):
            add(sev, where, msg)
        for sev, msg in C.decided_findings(body, basics):
            add(sev, where, msg)
    for ent in works.values():
        if len(ent["vals"]) > 1:
            shown = " ／ ".join(sorted(ent["vals"].values()))
            add("×", "全体", f"ワーク{ent['label']}の期限が配信によって違う：{shown}（前回の事故と同じ。企画の基本の表から写す）")
    day4 = C.basics_date(basics, "Day4", "オファー")
    if deadline and day4 and (deadline - day4).days < 5:
        add("△", "全体", f"申込の受付が{(deadline - day4).days}日しかない。おさるは最低5日、できれば7日（短期で煽らない）")
    ph = [p for s in secs for p in C.placeholders(s["text"])]
    return {"file": str(path), "basics": basics["_path"], "sections": len(secs), "findings": found,
            "placeholders": ph, "x": sum(1 for f in found if f["sev"] == "×")}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" 配信文の確かめ — {res['sections']} 通")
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


SAMPLE_BASICS = """# ローンチの基本
| 項目 | 中身 |
|---|---|
| 企画名 | 春のキッチン5日間チャレンジ |
| 売る物 | 伴走プラン |
| 申込の形 | 審査フォーム |
| Day1 | 2027-02-19 |
| Day4 | 2027-02-25 |
| 申込の締切 | 2027-03-05 23:59 |
| 定員・早めの締切 | 申し込みが多い時は早めに締め切る |
"""

GOOD = """---
種類: ローンチのリスト配信
範囲: 2027-02-26
作成日: 2027-02-20
---
# リスト配信（2027-02-26）

## 80｜2027-02-26（金）｜0:30｜メール（LPの登録者）｜T11 審査フォームの公開（メール）
件名：【限定募集】伴走プランの審査フォームを公開！
本日もLIVEにご参加いただき、ありがとうございました。
▼審査フォームはこちら
〔審査フォームのURL〕
申込締切：3月5日（金）23:59
お申込みが多い場合は早期に締め切ることもございます。

## 81｜2027-02-26（金）｜0:44｜オプチャ｜T11 審査フォームの公開
【伴走プランに参加ご希望の方へ】
▼審査フォームはこちら
〔審査フォームのURL〕
※申込締切：3月5日 23:59
※申し込みが多い場合、早めに締め切る場合もございます

## 82｜2027-02-26（金）｜1:39｜オプチャ｜T08 LIVE直後のアーカイブ＋ワーク＋審査フォーム
▼第4回のアーカイブです！
〔アーカイブのURL〕
ワーク④期限：2/27 21:00
"""

BAD = """# リスト配信

## 80｜2027-02-26（木）｜0:30｜メール（LPの登録者）｜T11 審査フォームの公開（メール）
本日もありがとうございました。おさるです。
今だけ半額でご案内します。締切：3月6日（土）23:59
すでに1,200名が集まりました。
アーカイブはありません。
伴走プランは4月から値上げになるので、今の条件で参加できるのは今回が最後になります。

## 82｜2027-02-26（金）｜1:39｜オプチャ｜T08 LIVE直後のアーカイブ＋ワーク＋審査フォーム
ワーク④期限：2/27 21:30

## 83｜2027-02-26（金）｜12:00｜オプチャ｜T10 ワーク締切のリマインド
ワーク④期限：2/27 21:00
再配布の予定は一切ありません。
"""


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / "work"
        out = w / "出力" / "ローンチ集客と配信"
        (out / "リスト配信" / "t").mkdir(parents=True)
        (w / "ナレッジ").mkdir()
        (w / "ナレッジ" / "_目次.md").write_text("# 目次\n", encoding="utf-8")
        (out / "_企画の基本.md").write_text(SAMPLE_BASICS, encoding="utf-8")
        g = out / "リスト配信" / "t" / "配信文.md"
        g.write_text(GOOD, encoding="utf-8")
        r = check(g)
        c1 = r["x"] == 0
        print(f"  {'○' if c1 else '×'} 良い見本は × 0（{r['x']}）")
        if not c1:
            for f in r["findings"]:
                print("     ", f)
        ok &= c1
        b = out / "リスト配信" / "t" / "配信文_悪い.md"
        b.write_text(BAD, encoding="utf-8")
        r = check(b)
        msgs = " ".join(f["msg"] for f in r["findings"] if f["sev"] == "×")
        want = {"曜日のずれ": "（金）。見出しは（木）", "件名なし": "件名", "今だけ": "今だけ", "半額": "半額",
                "締切の日付": "申込の締切は企画の基本では", "作った数字": "1,200名", "おさるの名前": "おさる",
                "ワーク期限のずれ": "ワーク④の期限が配信によって違う", "T11の必ず入れる物": "T11：申込先",
                "決めていないアーカイブなし": "「アーカイブはありません」— 使う人が決めた時だけ",
                "決めていない値上げ・今回が最後": "「締切の後の変更」に、そう決めた事が無い",
                "決めていない特典の再配布なし": "「特典の再配布」に、そう決めた事が無い"}
        for k, v in want.items():
            hit = v in msgs
            print(f"  {'○' if hit else '×'} 悪い見本で「{k}」を見つけた")
            ok &= hit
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
