#!/usr/bin/env python3
"""post_check.py — ローンチの募集投稿（投稿文.md）を、決まった形と媒体の決まりで確かめる。

    python3 scripts/post_check.py 出力/ローンチ集客と配信/募集投稿/{日付}_{範囲}/投稿文.md
    python3 scripts/post_check.py <投稿文.md> --json
    python3 scripts/post_check.py --selftest       # 確かめの仕組みそのものを試す（わざと悪い見本を入れる）

見ていること
  × 直さないと出せない：見出しの形（番号｜日付（曜）｜時刻｜媒体｜段階）・日付と曜日のずれ・知らない媒体・
    Xの企画ポストに「下書き」の印と「あなたが書く所」が無い・募集開始の企画ポストに参加方法が無い・企画発表に募集を始める日時が無い・
    Threads の1枚が500字を超える・YouTube の題名が100字を超える・
    本文の「〇月〇日（曜）」の曜日のずれ・データベースと答えに無い数字・値引きや「今だけ」で急がせる言葉・
    おさるの名前の書き写し・使う人が決めていない「早めに締め切る」「アーカイブなし」「再開催なし」「二度と配布しない」「値上げ」・裏の手順や引用元の書き込み
  △ 目で確かめる：1回の本数が12本を超える・企画ポストの骨組み（罫線の枠・✅の日程・段落の数）・企画の基本に無い日付・知らない段階の名前・媒体ごとの長さの目安・
    ストーリーズ1枚が長い・投稿文（TikTok・リール）が長い・Facebook の短文が125字を超える・送る順が時刻順でない・URLの書き込み

終了コード  0 = 通過（×が0）／ 1 = ×がある ／ 2 = 使い方の誤り
外のサービスには一切つながない。ファイルは1つも書き換えない。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # スキルのフォルダに __pycache__ を作らない
sys.path.insert(0, str(Path(__file__).resolve().parent))
import checklib as C  # noqa: E402

HEAD = re.compile(r"^##\s*(\d+)\s*｜\s*(\d{4}-\d{2}-\d{2})（(.)）\s*｜\s*([^｜]+?)\s*｜\s*([^｜]+?)\s*｜\s*(.+?)\s*$")
MEDIA = ["YouTubeショート", "YouTube", "X", "Instagram", "インスタ", "Threads", "TikTok", "リール", "Facebook"]
STAGES = ["長期予告", "予告", "ティザー", "企画発表", "特典公開", "事前LIVE", "前日予告", "募集開始", "告知LIVE",
          "募集期", "反響", "直前LIVE", "参加募集の締切", "締切", "リマインド", "LIVE", "感想", "まとめセミナー",
          "最終LIVE", "締切の後", "お礼"]
DRAFT_STAGES = ["企画発表", "募集開始", "まとめセミナー"]


def media_of(m: str) -> str | None:
    for w in MEDIA:
        if C.nfc(m).startswith(w):
            return {"インスタ": "Instagram"}.get(w, w)
    return None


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
        parts, name, buf = [], "本文", []
        for line in s["body"]:
            if line.startswith("### "):
                if buf or name != "本文":
                    parts.append((name, "\n".join(buf).strip()))
                name, buf = line[4:].strip(), []
            else:
                buf.append(line)
        parts.append((name, "\n".join(buf).strip()))
        s["parts"] = [(n, t) for n, t in parts if t or n != "本文"]
    return secs


def chars(t: str) -> int:
    return len(re.sub(r"\s", "", t))


def check(path: Path) -> dict:
    text = C.nfc(path.read_text(encoding="utf-8", errors="replace"))
    work = C.find_work(path)
    basics = C.read_basics(work)
    corpus = C.corpus_numbers(work)
    found: list[dict] = []

    def add(sev, where, msg):
        found.append({"sev": sev, "where": where, "msg": msg})

    if not text.startswith("---"):
        add("△", "1行目", "頭の情報（種類・範囲・作成日）が無い（references/06 §4 の形）")
    if not basics["_found"]:
        add("△", "全体", f"{C.OUT_DIR}/{C.BASICS} が無い。日程を照らせない（先に企画の基本を書く）")
    secs = split_sections(text)
    if not secs:
        add("×", "全体", "投稿が1本もない（見出し「## 番号｜日付（曜）｜時刻｜媒体｜段階」で1本ずつ書く）")
    if len(secs) > 12:
        add("△", "全体", f"投稿が{len(secs)}本。1回は12本まで（会話に全文で出し切れる量）。早い順に12本を届け、残りは「続きを出して」で次の回に")
    prev = None
    for s in secs:
        where = f"{s['line']}行目"
        m = HEAD.match(s["head"])
        if not m:
            add("×", where, f"見出しの形が違う：{s['head'][:60]}（## 番号｜YYYY-MM-DD（曜）｜時刻｜媒体｜段階）")
            continue
        no, dstr, wd, tm, media, stage = m.groups()
        d = C.parse_date(dstr)
        if not d:
            add("×", where, f"日付が読めない：{dstr}")
            continue
        if C.WD[d.weekday()] != wd:
            add("×", where, f"{dstr} は（{C.WD[d.weekday()]}）。見出しは（{wd}）")
        md = media_of(media)
        if not md:
            add("×", where, f"知らない媒体：{media}（X・Instagram・Threads・TikTok・リール・YouTube・YouTubeショート・Facebook）")
        if not any(w in stage for w in STAGES):
            add("△", where, f"段階の名前が一覧に無い：{stage[:20]}（references/01 の①〜⑫）")
        body = s["text"]
        if not body:
            add("×", where, "本文が空")
            continue
        is_plan_post = md == "X" and ("企画ポスト" in media or "重大発表" in body[:40] or any(w in stage for w in DRAFT_STAGES[:1]))
        if md == "X" and ("企画ポスト" in media or "企画発表" in stage):
            if "下書き" not in s["head"]:
                add("×", where, "Xの企画ポストなのに、見出しに「（下書き：最後はあなたが書く）」が無い")
            if not any("あなたが書く" in n for n, _ in s["parts"]):
                add("×", where, "Xの企画ポストなのに「### あなたが書く所」が無い（本人が書き直す所を示す）")
            # 骨組み：references/03 §1（募集開始）・§2（企画発表）の段落が立っているか
            main = next((t for n, t in s["parts"] if n == "本文"), body)
            paras = [p for p in re.split(r"\n\s*\n", main) if p.strip()]
            if "募集開始" in stage:
                if "参加方法" not in main:
                    add("×", where, "募集開始の企画ポストに「参加方法」の段落が無い（references/03 §1 の6・12）")
                for mark, what in (("◤", "罫線の枠で囲んだ企画の名前（§1 の4）"), ("✅", "✅募集期間・✅開催日程（§1 の8）")):
                    if mark not in main:
                        add("△", where, f"募集開始の企画ポストに、{what}が無い")
                if len(paras) < 9:
                    add("△", where, f"本文の段落が{len(paras)}つ。references/03 §1 の段落を上から順に立て、事実が無い段落も〔 〕で空けて残す")
            elif "企画発表" in stage:
                if "募集" not in main or not re.search(r"\d{1,2}月\d{1,2}日|\d{1,2}/\d{1,2}", main):
                    add("×", where, "企画発表の企画ポストに、募集を始める日時が無い（references/03 §2 の12）")
                if len(paras) < 8:
                    add("△", where, f"本文の段落が{len(paras)}つ。references/03 §2 の段落を上から順に立て、事実が無い段落も〔 〕で空けて残す")
        # 媒体ごとの長さ
        for name, t in s["parts"]:
            if name.startswith("あなたが書く"):
                continue
            n = chars(t)
            if md == "Threads" and n > 500:
                add("×", where, f"Threads の「{name}」が{n}字。1枚は500字まで（おさるAIチームの決まりは400〜500字ほど）")
            if md == "Instagram" and ("ストーリーズ" in media) and n > 150:
                add("△", where, f"ストーリーズの「{name}」が{n}字。1枚に収まるか画面で確かめる（1枚は数行）")
            if md in ("TikTok", "リール") and name in ("投稿文",) and t.count("\n") > 2:
                add("△", where, "投稿文が3行を超える（1〜2行：何の動画か＋案内）")
            if md == "Facebook" and "短文" in media and n > 125:
                add("△", where, f"Facebook の短文が{n}字。125字以内（改行を除く）が決まり")
            if md == "X" and not is_plan_post and name == "本文" and n > 140:
                add("△", where, f"Xの投稿が{n}字（140字を超える長文は、有料プランが要る場合がある）")
        if md in ("YouTube", "YouTubeショート"):
            tm_ = re.search(r"^題名[：:]\s*(.+)$", body, flags=re.M)
            if tm_ and len(tm_.group(1).strip()) > 100:
                add("×", where, f"題名が{len(tm_.group(1).strip())}字。YouTube の題名は100字まで")
        # 本文の曜日と日付
        for shown, mdt, w in C.weekday_mentions(body, d):
            if C.WD[mdt.weekday()] != w:
                add("×", where, f"本文の「{shown}」— {mdt.isoformat()} は（{C.WD[mdt.weekday()]}）")
        if basics["dates"]:
            for shown, mdt in C.date_mentions(body, d):
                if mdt not in basics["dates"]:
                    add("△", where, f"本文の「{shown}」は企画の基本の表に無い日付（日程なら表に書いてから写す）")
        if re.search(r"https?://", body):
            add("△", where, "URLが本文にある。使う人のURLか確かめる（分からない時は〔参加ページのURL〕で空ける）")
        key = (d, C.parse_time(tm) or "99:99")
        if prev and key < prev:
            add("△", where, "前の投稿より早い時刻。投稿の順（時刻順）に並べる")
        prev = key
        for sev, msg in C.common_findings(body, corpus):
            add(sev, where, msg)
        for sev, msg in C.decided_findings(body, basics):
            add(sev, where, msg)
    ph = [p for s in secs for p in C.placeholders(s["text"])]
    return {"file": str(path), "basics": basics["_path"], "sections": len(secs), "findings": found,
            "placeholders": ph, "x": sum(1 for f in found if f["sev"] == "×")}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" 募集投稿の確かめ — {res['sections']} 本")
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
| Day1 | 2027-02-19 |
| 募集開始 | 2027-02-13 18:00 |
| 参加募集の締切 | 2027-02-18 23:59 |
"""

GOOD = """---
種類: ローンチの募集投稿
範囲: 2027-02-10〜2027-02-13
作成日: 2027-01-20
---
# 募集投稿

## 01｜2027-02-10（水）｜20:00｜Threads｜② 予告
### 1枚目
キッチンが散らかる理由は、物の量ではありません。
### 2枚目
【残り3日で募集開始】
春のキッチン5日間チャレンジ
✅企画募集開始
2月13日（土）18時〜
✅Day1 2月19日（金）21時〜

## 02｜2027-02-13（土）｜17:45｜X 企画ポスト｜⑦ 募集開始（下書き：最後はあなたが書く）
〔あなたの実績〕の〔あなたの名前〕が、〔何を〕全部伝える企画を開催します

※〔合言葉〕とリプで〔受け取れる物〕が届きます
※2月18日（木）23:59で完全終了

🎁無料プレゼント企画開始🎁

◤￣￣￣￣￣￣￣￣◥
　春のキッチン5日間チャレンジ
◣＿＿＿＿＿＿＿＿◢

〔どんな実績の人が、何を受け継げる企画か〕

▼参加方法▼
①フォロー
②リポスト＆〔合言葉〕とリプ
③〔参加ページのURL〕

〔この企画のために、どれだけ準備してきたか〕

✅募集期間
2月13日（土）18時〜2月18日（木）23:59
✅開催日程
Day1 2月19日（金）21時〜

〔中身の一覧：回ごとのフックと中身〕

〔参加特典〕

▼参加方法▼
〔上と同じ〕

〔リプしても届かない時の案内〕
### あなたが書く所
1行目・なぜ今やるのか

## 03｜2027-02-13（土）｜18:00｜Instagram ストーリーズ｜⑦ 募集開始
### 1枚目
募集を開始します！
このストーリーズに〔合言葉〕とコメントすると、参加のご案内が届きます
"""

BAD = """# 募集投稿

## 01｜2027-02-10（木）｜20:00｜Threads｜② 予告
""" + ("あ" * 520) + """

## 02｜2027-02-13（土）｜17:45｜X 企画ポスト｜⑦ 募集開始
今だけ特別価格！すでに3,000名が参加予定です。おさる式で教えます。再開催はありません。特典は二度と配布しません。
2月13日（金）18時から募集を開始します。

## 03｜2027-02-13（土）｜18:00｜ミクシィ｜⑦ 募集開始
募集を開始します
"""


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / "work"
        out = w / "出力" / "ローンチ集客と配信"
        (out / "募集投稿" / "t").mkdir(parents=True)
        (w / "ナレッジ").mkdir()
        (w / "ナレッジ" / "_目次.md").write_text("# 目次\n", encoding="utf-8")
        (out / "_企画の基本.md").write_text(SAMPLE_BASICS, encoding="utf-8")
        g = out / "募集投稿" / "t" / "投稿文.md"
        g.write_text(GOOD, encoding="utf-8")
        r = check(g)
        c1 = r["x"] == 0
        print(f"  {'○' if c1 else '×'} 良い見本は × 0（{r['x']}）")
        if not c1:
            for f in r["findings"]:
                print("     ", f)
        ok &= c1
        b = out / "募集投稿" / "t" / "投稿文_悪い.md"
        b.write_text(BAD, encoding="utf-8")
        r = check(b)
        msgs = " ".join(f["msg"] for f in r["findings"] if f["sev"] == "×")
        want = {"曜日のずれ（見出し）": "（水）。見出しは（木）", "Threads の長さ": "Threads の", "企画ポストの下書きの印": "見出しに「（下書き",
                "あなたが書く所": "あなたが書く所", "今だけ": "今だけ", "作った数字": "3,000名", "おさるの名前": "おさる",
                "本文の曜日のずれ": "は（土）", "知らない媒体": "知らない媒体", "参加方法の段落": "「参加方法」の段落が無い",
                "決めていない再開催なし": "「再開催はありません」— 使う人が決めた時だけ",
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
