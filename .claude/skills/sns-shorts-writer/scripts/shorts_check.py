#!/usr/bin/env python3
"""shorts_check.py — 縦の短い動画（TikTok・リール・YouTubeショート）の台本（本文.md）が、決まった形・長さ・決まり事を守っているかを機械で見る。

    python3 scripts/shorts_check.py 出力/ショート/…/本文.md
    python3 scripts/shorts_check.py 出力/ショート/…/本文.md --json
    python3 scripts/shorts_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/03_台本の型.md §7）
    頭（--- の中）：種類（ノウハウ型／お客さんの声型／切り出し型）・媒体（TikTok・リール・YouTubeショート の使う物）
                    尺の目安（例 60秒）・1分あたりの字数（無ければ550）・案内の形（プロフィール／コメント配布／締めの一言）・作成日
                    お客さんの声型は 許可（あり）、切り出し型は 元の動画 も
    本文：「## 台本」（1行ずつ。台本はそのまま画面の文字にもなる）
          「## 投稿文（TikTok）」「## 投稿文（リール）」「## 投稿文（YouTubeショート）」（使う媒体の分だけ）
          案内の形がコメント配布の時は「## 配る物」（返信の文と、配る物の本体）

見ること（× が1つでもあれば不通過）
    形      種類・媒体・見出し・案内の形と「## 配る物」の組
    冒頭    1行目が25字まで（15字までが目安）・あいさつや自己紹介から入っていないか
    1行     1行40字まで（おさるの台本の決まり：1文は15〜25字、長くても40字）
    長さ    台本の字数 ÷ 1分あたりの字数 ＝ 話す秒数。頭の「尺の目安」と3割以上ずれたら×
    案内    案内らしい行が3つ以上あれば×（締めの案内は1つ）。頭の「案内の形」と、台本の締め・TikTok／リールの投稿文の案内が違う形なら×
    題名    YouTubeショートの題名は100字まで（40字を超えたら注意）
    許可    お客さんの声型は、頭に「許可: あり」が無ければ×
    NG     references/06_AIっぽさと事故を防ぐ.md §1 の言葉
    印      「**」が残っていないか
    空欄    〔 〕の数（×にはしない。⑤で使う人に聞く一覧になる）

終了コード  0 = 通過 ／ 1 = 不通過 ／ 2 = 使い方の誤り
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

KINDS = {"ノウハウ型": "ノウハウ型", "ノウハウ": "ノウハウ型", "お客さんの声型": "お客さんの声型", "お客さんの声": "お客さんの声型",
         "切り出し型": "切り出し型", "切り出し": "切り出し型"}
CTA_KINDS = ("プロフィール", "コメント配布", "締めの一言")
MEDIA = ("TikTok", "リール", "YouTubeショート")
DEFAULT_CPM = 550
FIRST_MAX, FIRST_WARN, LINE_MAX = 25, 15, 40
TITLE_MAX, TITLE_WARN = 100, 40
BLANK = re.compile(r"〔[^〕]*〕")
DIRECTION = re.compile(r"^\s*[（(]")
GREETING = re.compile(r"^(こんにちは|こんばんは|おはようございます|はじめまして|どうも|皆さんこんにちは|自己紹介)")
CTA = re.compile(r"(とコメントで|コメントで送ります|プロフィールから|プロフィールのリンク|受け取ってください|受け取れます|登録して|フォローして|概要欄から)")
# 案内の形ごとの言葉（頭の「案内の形」と、締め・投稿文の案内が食い違っていないかを見る）
COMMENT_CTA = re.compile(r"([』」]\s*と?コメント|コメントで(?:送|受け取|届))")
PROFILE_CTA = re.compile(r"プロフィール")
NUM = re.compile(r"[0-9０-９][0-9０-９,，.．]*\s*(?:万|億|千)?\s*(?:円|人|名|件|本|社|倍|%|％|秒|分|時間|日|週間|ヶ月|か月|年)")

# references/06_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "シンプルな話で", "理由はシンプルで", "答えはシンプルで", "じゃあ何をやればいいか", "順番に語ります",
    "落とし穴を語ります", "完全に逆です", "結局これに尽きます", "全部一緒です", "してきた立場で書きます",
    "5年後の景色が決まります", "ここで決定的に分かれます", "ここで運命が分かれます", "効く構造", "という構造",
    "効く場所", "魔法の杖", "第二の脳", "デジタル職人", "業界の8割が", "業界の発信者の多くが", "圧倒的に",
    "桁違いに", "時代に個人は", "考えが浅すぎ", "舐めすぎ", "が誤解してます", "これは構造的に",
    "これは妄想じゃなくて", "いかがでしたか", "知らないと損", "なんと",
]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def parse(raw: str) -> tuple[dict, list[tuple[str, str]]]:
    meta: dict = {}
    body = raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", raw, flags=re.S)
    if m:
        for line in m.group(1).splitlines():
            k, sep, v = line.partition(":")
            if sep:
                meta[nfc(k.strip())] = nfc(v.strip().strip('"\''))
        body = raw[m.end():]
    secs: list[tuple[str, str]] = []
    cur, buf = None, []
    for line in body.splitlines():
        h = re.match(r"^##\s+(?!#)(.+?)\s*$", line)
        if h:
            if cur is not None:
                secs.append((cur, "\n".join(buf).strip("\n")))
            cur, buf = nfc(h.group(1)), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        secs.append((cur, "\n".join(buf).strip("\n")))
    return meta, secs


def get(secs, name):
    for n, t in secs:
        if n.startswith(name):
            return t
    return None


def spoken_lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines()
            if ln.strip() and not ln.strip().startswith("#") and not DIRECTION.match(ln.strip())
            and not re.fullmatch(r"[-ー─━=＝]{3,}", ln.strip())
            and not re.fullmatch(r"〔[^〕]*〕", ln.strip())]   # 空欄だけの行は、まだ話す言葉ではない


def seconds_of(meta: dict) -> float | None:
    s = meta.get("尺の目安", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*分", s)
    if m:
        return float(m.group(1)) * 60
    m = re.search(r"(\d+)\s*秒", s)
    return float(m.group(1)) if m else None


def cpm_of(meta: dict) -> int:
    m = re.search(r"(\d{3,4})", meta.get("1分あたりの字数", ""))
    return int(m.group(1)) if m else DEFAULT_CPM


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = KINDS.get(meta.get("種類", ""), "")
    info["種類"] = kind or None
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。ノウハウ型／お客さんの声型／切り出し型 のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    media = [m for m in MEDIA if m in meta.get("媒体", "")]
    info["媒体"] = media
    if not media:
        bad("形", "頭の「媒体」に TikTok・リール・YouTubeショート のどれもありません（使う物を書く）")
    cta = next((c for c in CTA_KINDS if c in meta.get("案内の形", "")), "")
    info["案内の形"] = cta or None
    if not cta:
        bad("形", "頭の「案内の形」が読めません。プロフィール／コメント配布／締めの一言 のどれかにしてください")
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")

    script = get(secs, "台本")
    if script is None:
        bad("形", "「## 台本」の見出しがありません")
        script = ""
    for m in media:
        if get(secs, f"投稿文（{m}）") is None and get(secs, f"投稿文({m})") is None:
            bad("形", f"「## 投稿文（{m}）」がありません（頭の媒体に書いた物は全部作る）")
    gift = get(secs, "配る物")
    if cta == "コメント配布":
        if gift is None or len(re.sub(r"\s", "", gift)) < 100:
            bad("案内", "案内の形がコメント配布なのに、「## 配る物」（返信の文と配る物の本体）が無いか薄すぎます。配る物が無いなら、プロフィールか締めの一言にします")
        if not re.search(r"[『「][^』」]{1,12}[』」]\s*と?コメント", script):
            bad("案内", "コメント配布なのに、台本に「『〇〇』とコメントで送ります」の合言葉がありません")
    elif gift is not None and cta:
        warn.append(f"案内の形が{cta}なのに「## 配る物」があります。配るならコメント配布にします")

    lines = spoken_lines(script)
    if lines:
        first = lines[0]
        info["1行目"] = {"文": first, "字数": len(first)}
        if len(first) > FIRST_MAX:
            bad("冒頭", f"1行目が{len(first)}字です（{FIRST_MAX}字まで。冒頭2秒の言葉は15字までが目安）。核だけ1行目に残し、残りを2行目へ")
        elif len(first) > FIRST_WARN:
            warn.append(f"1行目が{len(first)}字です。おさるの台本の決まりは、冒頭2秒の言葉は15字まで")
        if GREETING.search(first):
            bad("冒頭", "1行目があいさつ・自己紹介から入っています。1行目から本題にしてください")
    for ln in lines:
        if len(ln) > LINE_MAX:
            bad("1行", f"1行が{len(ln)}字です（{LINE_MAX}字まで。息継ぎで切る）：{ln[:24]}…")

    chars = len(re.sub(r"\s", "", "".join(lines)))
    cpm = cpm_of(meta)
    secs_est = chars / cpm * 60 if cpm else 0
    info["長さ"] = {"話す字数": chars, "1分あたりの字数": cpm, "話す秒数の目安": round(secs_est)}
    target = seconds_of(meta)
    if target:
        info["長さ"]["尺の目安（秒）"] = target
        diff = (secs_est - target) / target
        if abs(diff) > 0.30:
            bad("長さ", f"話す秒数の目安は{secs_est:.0f}秒で、頭の「尺の目安」{target:.0f}秒と{diff:+.0%}ずれています（3割まで）。"
                       "水増しせずに項目を足すか削るか、尺の目安を直してください")
    else:
        warn.append("頭に「尺の目安」（例：60秒）がありません。長さを確かめられません")

    cta_lines = list(dict.fromkeys(re.sub(r"\s+", "", ln) for ln in lines if CTA.search(ln)))
    info["案内の行"] = cta_lines
    if len(cta_lines) >= 3:
        bad("案内", f"案内らしい行が{len(cta_lines)}つあります。締めの案内は1つだけにしてください：{cta_lines[:3]}")
    if cta == "プロフィール" and not any("プロフィール" in ln for ln in lines):
        warn.append("案内の形がプロフィールなのに、台本に「プロフィール」の言葉がありません")
    # 頭の「案内の形」と、台本の締め・投稿文の案内の食い違い（references/04 §1・05 §2。案内は1本に1つの形）
    def kinds_of(ls):
        k = set()
        for ln in ls:
            if COMMENT_CTA.search(ln):
                k.add("コメント配布")
            elif PROFILE_CTA.search(ln) and CTA.search(ln):
                k.add("プロフィール")
        return k
    sk = kinds_of(lines)
    if cta == "プロフィール" and "コメント配布" in sk:
        bad("案内", "案内の形がプロフィールなのに、台本に「『〇〇』とコメントで送ります」の案内があります。"
                    "配るならコメント配布にして「## 配る物」をそろえ、配らないならプロフィールへの案内にそろえます")
    if cta == "コメント配布" and "プロフィール" in sk:
        bad("案内", "案内の形がコメント配布なのに、台本にプロフィールへの案内もあります。案内は1本に1つの形にそろえます")
    if cta == "締めの一言" and sk:
        bad("案内", f"案内の形が締めの一言なのに、台本に案内（{'・'.join(sorted(sk))}）があります。"
                    "締めの一言は案内を言わずに言い切って終える形です（案内するならその形に頭を直す）")
    for m in ("TikTok", "リール"):
        pt = get(secs, f"投稿文（{m}）") or get(secs, f"投稿文({m})")
        if not pt:
            continue
        pk = kinds_of(pt.splitlines())
        other = (pk - {cta}) if cta in ("プロフィール", "コメント配布") else (pk & {"コメント配布"})
        if other:
            bad("案内", f"投稿文（{m}）の案内が{'・'.join(sorted(other))}の形で、頭の「案内の形」（{cta}）と違います。"
                        "投稿文の案内は台本と同じ形・同じ行き先にします（references/05 §2）")

    nums = NUM.findall("\n".join(lines))
    info["数字の数"] = len(nums)
    if len(nums) > 4:
        warn.append(f"台本に数字が{len(nums)}個あります。おさるの台本は1本に1〜3個に絞っていました（多いと、どれも残らない）")

    if kind == "ノウハウ型":
        quoted = [ln for ln in lines[: max(3, len(lines) // 2)] if re.match(r"^[「『].+[」』]$", ln)]
        if len(quoted) < 2:
            warn.append("ノウハウ型なのに、前半に「」の“あるある”の行が2つ未満です（おさるの台本は3つ並べる形が多い）")
    if kind == "お客さんの声型" and "あり" not in meta.get("許可", ""):
        bad("許可", "お客さんの声型なのに、頭に「許可: あり」がありません。顔・声・言葉を出してよいと、本人から許可をもらってから作ります")
    if kind == "切り出し型" and not meta.get("元の動画"):
        warn.append("切り出し型なのに、頭に「元の動画」（どの動画の何分ごろか）がありません")

    yts = get(secs, "投稿文（YouTubeショート）") or get(secs, "投稿文(YouTubeショート)")
    if yts is not None:
        tm = re.search(r"^題名[:：]\s*(.+)$", yts, flags=re.M)
        if not tm:
            bad("題名", "投稿文（YouTubeショート）に「題名：」の行がありません")
        else:
            tt = tm.group(1).strip()
            info["ショートの題名"] = {"文": tt, "字数": len(tt)}
            if len(tt) > TITLE_MAX:
                bad("題名", f"YouTubeショートの題名が{len(tt)}字です（{TITLE_MAX}字まで）")
            elif len(tt) > TITLE_WARN:
                warn.append(f"YouTubeショートの題名が{len(tt)}字です。おさるのチャンネルのショートの題名は中央26字・長くて44字でした")

    for name, t in secs:
        for i, ln in enumerate(t.splitlines(), 1):
            for w in NG_WORDS:
                if w in nfc(ln):
                    bad("NG", f"{name} {i}行目：避ける言葉「{w}」（references/06 §1）")
            if "**" in ln:
                bad("印", f"{name} {i}行目：「**」の印が残っています（画面の文字にも投稿文にも記号のまま出ます）")
    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" ショートの下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    inf = res["info"]
    if inf.get("媒体"):
        print(f"  媒体：{'・'.join(inf['媒体'])} ／ 案内の形：{inf.get('案内の形')}")
    if inf.get("1行目"):
        print(f"  1行目：{inf['1行目']['字数']}字「{inf['1行目']['文'][:30]}」")
    if inf.get("長さ"):
        L = inf["長さ"]
        print(f"  台本：話す字数 {L['話す字数']}字 ÷ {L['1分あたりの字数']}字/分 ＝ 約{L['話す秒数の目安']}秒"
              + (f"（尺の目安 {L['尺の目安（秒）']:.0f}秒）" if L.get("尺の目安（秒）") else ""))
    if "数字の数" in inf:
        print(f"  数字：{inf['数字の数']}個")
    if res["ng"]:
        print("\n ▼ ×（直してから、もう一度このコマンドを実行）")
        for e in res["ng"]:
            print(f"   × [{e['code']}] {e['msg']}")
    if res["warn"]:
        print("\n ▼ 注意（×ではない。見て判断する）")
        for w in res["warn"]:
            print(f"   △ {w}")
    print("\n" + line)
    print(" 不通過。×を直してください。" if res["ng"] else " 通過。形と決まり事は守れています。中身（事実・口調）は selfcheck で見てください。")
    print(line)


GOOD = """---
種類: ノウハウ型
媒体: TikTok・YouTubeショート
尺の目安: 20秒
1分あたりの字数: 550
案内の形: プロフィール
作成日: 2026-12-20
---

## 台本
家計簿、続かない人へ
「毎日つけようと決めた」
「項目を細かく分けた」
「アプリを3つ試した」
って人、多いですよね
ぶっちゃけ、続かない原因は項目の数です
やることは3つだけ
①項目は食費と固定費とそれ以外
②入力は夜の歯みがきの後
③合計だけ週1で見る
続く人は、記録を減らしています
項目の決め方はプロフィールから受け取れます

## 投稿文（TikTok）
家計簿が続かない人がまず減らす物
〔ここにハッシュタグを入れるなら入れてください〕

## 投稿文（YouTubeショート）
題名: 家計簿が続かないのは項目の数でした
説明: 項目の決め方はチャンネルのリンクから
"""

BAD = """---
種類: ノウハウ型
媒体: TikTok・リール
尺の目安: 60秒
案内の形: コメント配布
作成日: 2026-12-20
---

## 台本
こんにちは、今日は家計簿が続かない人のための、最初に見直すべき設定の話を、順番にしていきたいと思います
シンプルな話で、項目が多すぎるだけです
**ここが大事**
フォローしてください
プロフィールから受け取ってください
概要欄から登録してください

## 投稿文（TikTok）
家計簿の話
"""


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp) / "good" / "本文.md"
        g.parent.mkdir()
        g.write_text(GOOD, encoding="utf-8")
        r = check(g)
        c1 = not r["ng"]
        print(f"  {'○' if c1 else '×'} よい見本は通過する" + ("" if c1 else f"：{r['ng']}"))
        ok &= c1
        b = Path(tmp) / "bad" / "本文.md"
        b.parent.mkdir()
        b.write_text(BAD, encoding="utf-8")
        r = check(b)
        codes = {e["code"] for e in r["ng"]}
        want = {"形", "冒頭", "1行", "長さ", "案内", "NG", "印"}
        c2 = want <= codes
        print(f"  {'○' if c2 else '×'} 悪い見本で {sorted(want)} を見つける" + ("" if c2 else f"（見つけた：{sorted(codes)}）"))
        ok &= c2
        v = Path(tmp) / "voice" / "本文.md"
        v.parent.mkdir()
        v.write_text(GOOD.replace("種類: ノウハウ型", "種類: お客さんの声型"), encoding="utf-8")
        r = check(v)
        c3 = any(e["code"] == "許可" for e in r["ng"])
        print(f"  {'○' if c3 else '×'} お客さんの声型で、許可の書き忘れを見つける")
        ok &= c3
        # 頭の「案内の形」と、締め・投稿文の案内の食い違い（5-E で足した）
        mism = (("プロフィールなのにコメントで配る締め", GOOD.replace("項目の決め方はプロフィールから受け取れます", "ほしい人は『家計簿』とコメントで送ります")),
                ("締めの一言なのにプロフィールへの案内", GOOD.replace("案内の形: プロフィール", "案内の形: 締めの一言")),
                ("投稿文の案内が台本と違う形", GOOD.replace("〔ここにハッシュタグを入れるなら入れてください〕", "『家計簿』とコメントで受け取れます")))
        for i, (lb, txt) in enumerate(mism):
            q = Path(tmp) / f"mism{i}" / "本文.md"
            q.parent.mkdir()
            q.write_text(txt, encoding="utf-8")
            r = check(q)
            c = any(e["code"] == "案内" for e in r["ng"])
            print(f"  {'○' if c else '×'} 案内の形と締めの食い違い（{lb}）を見つける")
            ok &= c
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body", nargs="?", help="本文.md")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.body:
        ap.print_help()
        return 2
    p = Path(a.body).expanduser()
    if not p.is_file():
        print(f"本文が見つかりません: {p}", file=sys.stderr)
        return 2
    res = check(p)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        show(res)
    return 1 if res["ng"] else 0


if __name__ == "__main__":
    sys.exit(main())
