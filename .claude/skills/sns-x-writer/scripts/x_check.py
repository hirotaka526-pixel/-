#!/usr/bin/env python3
"""x_check.py — Xの投稿の下書き（本文.md）が、決まった形・長さ・決まり事を守っているかを機械で見る。

    python3 scripts/x_check.py 出力/X/…/本文.md
    python3 scripts/x_check.py 出力/X/…/本文.md --json
    python3 scripts/x_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/03_ポストの型.md §6・04_X記事の型.md §9）
    頭（--- の中）：種類（短文ポスト／ツリー／長文ポスト／X記事）・有料プラン（入っている／入っていない）
                    X記事は タイトル・サムネ文言（3行を／で区切る）も
    本文：「## 1本目」「## 2本目」…「## 追いリプ（案内）」で分ける。X記事は「## 本文」

見ること（× が1つでもあれば不通過）
    形      種類・見出し・ツリーの本数・X記事のタイトルとサムネ文言
    長さ    1本ずつXの数え方で数える（日本語は1字＝2、半角は1、リンクは23。280までが有料プランなしの上限）
    1行目   長すぎないか（41字以上は×）・あいさつや自己紹介から入っていないか
    回収    1行目のあとに2行以上あるか（ツリー・長文・X記事）
    リンク  ツリー・長文の1本目にリンクが無いか（案内とリンクは追いリプへ）
    案内    締めの案内が多すぎないか・リプで配る案内と追いリプのリンクの案内が混ざっていないか（案内は1つの形）
    語尾    同じ語尾が3回続いていないか
    NG     references/06_AIっぽさと事故を防ぐ.md §1 の言葉
    印      「**」が残っていないか
    画像    本文の画像の行と images/ のファイルがそろっているか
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

KINDS = {"短文ポスト": "短文ポスト", "短文": "短文ポスト", "ツリー": "ツリー", "長文ポスト": "長文ポスト",
         "長文": "長文ポスト", "X記事": "X記事", "x記事": "X記事", "記事": "X記事"}
URL = re.compile(r"https?://\S+")
IMG = re.compile(r"!\[([^\]]*)\]\(\s*([^)\s]+)\s*\)")
HEAD_NUM = re.compile(r"^\s*(?:[❶❷❸❹❺❻❼❽❾❿➊-➓①-⑳]|【|■|\d+[.．、]|STEP)")
GREETING = re.compile(r"^(こんにちは|こんばんは|おはようございます|はじめまして|僕のことを知らない方|私のことを知らない方|自己紹介)")
CTA = re.compile(r"(とリプで送ります|とリプください|受け取れます|受け取ってください|登録してください|こちらから|はこちら|詳しくは)")
REPLY_CTA = re.compile(r"(とリプで送ります|とリプください|とリプで受け取|とリプしてくれた)")
BLANK = re.compile(r"〔[^〕]*〕")
FIRST_LINE_MAX = 40
WEIGHT_LIMIT = 280      # 有料プランなしの1本の上限（日本語だと140字）
THIN_REPLY = 60         # ツリーの返信1本が、これより短いと「見出しだけ」とみなす

# references/06_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "シンプルな話で", "理由はシンプルで", "答えはシンプルで", "じゃあ何をやればいいか", "順番に語ります",
    "落とし穴を語ります", "完全に逆です", "結局これに尽きます", "全部一緒です", "してきた立場で書きます",
    "5年後の景色が決まります", "ここで決定的に分かれます", "ここで運命が分かれます", "効く構造", "という構造",
    "効く場所", "魔法の杖", "第二の脳", "デジタル職人", "業界の8割が", "業界の発信者の多くが", "圧倒的に",
    "桁違いに", "時代に個人は", "考えが浅すぎ", "舐めすぎ", "が誤解してます", "これは構造的に",
    "これは妄想じゃなくて",
]
NG_REGEX = [(re.compile(r"^\s*なぜか[？?]\s*$"), "単独の行の「なぜか？」")]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def weighted(text: str) -> int:
    """Xの数え方（twitter-text の重み）：基本の欧文は1、それ以外（日本語など）は2、リンクは23。"""
    n = 0
    for part in re.split(r"(https?://\S+)", text):
        if URL.fullmatch(part or ""):
            n += 23
            continue
        for ch in part:
            cp = ord(ch)
            light = (cp <= 0x10FF) or (0x2000 <= cp <= 0x200D) or (0x2010 <= cp <= 0x201F) or (0x2032 <= cp <= 0x2037)
            n += 1 if light else 2
    return n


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
    sections: list[tuple[str, str]] = []
    cur, buf = None, []
    for line in body.splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            if cur is not None:
                sections.append((cur, "\n".join(buf).strip("\n")))
            cur, buf = nfc(h.group(1)), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        sections.append((cur, "\n".join(buf).strip("\n")))
    return meta, sections


def text_lines(t: str) -> list[str]:
    return [ln for ln in t.splitlines() if ln.strip() and not IMG.search(ln)]


def plain(t: str) -> str:
    return "\n".join(text_lines(t))


def ending(line: str) -> str:
    s = re.sub(r"[\s。、！!？?…・」』）)\]〕♪☺️🐵🙇]+$", "", line.strip())
    return s[-2:] if len(s) >= 4 else ""


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = KINDS.get(meta.get("種類", ""), "")
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。短文ポスト／ツリー／長文ポスト／X記事 のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    paid = "入っている" in meta.get("有料プラン", "")
    if "有料プラン" not in meta:
        warn.append("頭に「有料プラン」がありません（入っている／入っていない）。①で確かめた答えを書いてください")
    posts = [(n, t) for n, t in secs if re.match(r"^\d+本目", n)]
    tail = [(n, t) for n, t in secs if "追いリプ" in n]
    article = [(n, t) for n, t in secs if n.startswith("本文")]
    info["種類"] = kind

    # ---- 形 ----
    if kind == "X記事":
        if not article:
            bad("形", "X記事は「## 本文」の見出しの下に本文を書いてください")
        if not meta.get("タイトル"):
            bad("形", "X記事の頭に「タイトル」がありません")
        thumb = [s for s in re.split(r"[／/]", meta.get("サムネ文言", "")) if s.strip()]
        if len(thumb) != 3:
            bad("形", f"サムネ文言は3行（／で区切る）にしてください（今は{len(thumb)}行）")
        for s in thumb:
            if len(s.strip()) > 15:
                bad("形", f"サムネ文言の1行が長すぎます（{len(s.strip())}字・15字まで）：{s.strip()}")
        units = article
    else:
        if not posts:
            bad("形", "「## 1本目」の見出しが見つかりません")
        if kind == "ツリー":
            if len(posts) < 3:
                bad("形", f"ツリーは親＋返信2本以上にしてください（今は全部で{len(posts)}本）")
            elif len(posts) - 1 > 10:
                warn.append(f"返信が{len(posts) - 1}本あります。おさるのツリーは2〜10本でした。分けられないか見てください")
        elif len(posts) > 1:
            bad("形", f"{kind}は1本です（「## 2本目」以降があります）。分けたいならツリーにしてください")
        units = posts
    info["本数"] = len(units)

    # ---- 長さ ----
    lens = []
    for name, t in units + tail:
        w = weighted(plain(t))
        lens.append({"見出し": name, "字数": len(plain(t).replace("\n", "")), "Xの数え方": w})
        if kind in ("短文ポスト", "ツリー") and name in [n for n, _ in units] and w > WEIGHT_LIMIT and not paid:
            bad("長さ", f"{name}が有料プランなしの上限を超えています（Xの数え方で{w}／{WEIGHT_LIMIT}）")
        if kind == "短文ポスト" and w > WEIGHT_LIMIT:
            bad("長さ", f"短文ポストが長すぎます（Xの数え方で{w}／{WEIGHT_LIMIT}＝日本語140字）。長文ポストかツリーにしてください")
        if "追いリプ" in name and w > WEIGHT_LIMIT and not paid:
            bad("長さ", f"追いリプが有料プランなしの上限を超えています（{w}／{WEIGHT_LIMIT}）")
    if kind in ("長文ポスト", "X記事") and not paid:
        bad("長さ", f"{kind}は有料プランが要る場合があります。頭の「有料プラン」が「入っている」でない時は、短文ポストかツリーにしてください")
    if kind == "長文ポスト" and units and weighted(plain(units[0][1])) <= WEIGHT_LIMIT:
        warn.append("長文ポストが280（日本語140字）以内です。短文ポストにしませんか")
    if kind == "X記事" and units:
        n = len(plain(units[0][1]).replace("\n", ""))
        if n < 3000:
            warn.append(f"X記事が{n}字です。おさるの記事の7割は3,000〜7,000字でした（短い速報の記事は4月以降なくなった）")
    info["長さ"] = lens

    # ---- 1行目・回収 ----
    if units:
        first_unit = text_lines(units[0][1])
        if first_unit:
            fl = first_unit[0].strip()
            info["1行目"] = {"文": fl, "字数": len(fl)}
            if len(fl) > FIRST_LINE_MAX:
                bad("1行目", f"1行目が{len(fl)}字です（{FIRST_LINE_MAX}字まで。保存の多かった投稿の1行目は中央22字）。言い切りの核だけ残し、残りを2行目へ")
            if GREETING.search(fl):
                bad("1行目", "1行目があいさつ・自己紹介から入っています。1行目から本題にしてください")
            if kind in ("長文ポスト", "X記事") and len(first_unit) < 3:
                bad("回収", "1行目のあとに2行以上ありません。2〜4行目で、何の話か・何がもらえるかを回収してください")
            if kind == "ツリー" and len(first_unit) < 2:
                bad("回収", "親ポストが1行だけです。1行目のあとに、何を渡すか（〜を全部書きます↓）か保存のひと言を置いてください")
            elif kind == "ツリー" and len(first_unit) < 3:
                warn.append("親ポストが2行です（おさるにも「1行目＋保存推奨」の2行の親がある）。回収は返信の1本目の頭でしてください")
        else:
            bad("形", f"{units[0][0]}が空です")

    # ---- リンク ----
    if kind in ("ツリー", "長文ポスト") and units and URL.search(units[0][1]):
        bad("リンク", "1本目にリンクがあります。リンクは追いリプ（「## 追いリプ（案内）」）に置いてください")
    if kind == "短文ポスト" and units and URL.search(units[0][1]):
        warn.append("短文ポストにリンクがあります。案内なら追いリプに置く形もあります")

    # ---- 案内の数 ----
    all_text = "\n".join(t for _, t in units + tail)
    cta_lines = list(dict.fromkeys(re.sub(r"\s+", "", ln) for ln in all_text.splitlines() if CTA.search(ln)))
    info["案内の行"] = cta_lines  # 同じ案内をくり返した行は1つに数える
    if len(cta_lines) >= 3:
        bad("案内", f"案内らしい行が{len(cta_lines)}つあります。締めの案内は1つだけにしてください：{cta_lines[:3]}")
    elif len(cta_lines) == 2:
        warn.append(f"案内らしい行が2つあります。同じ案内の説明なら問題ありません：{cta_lines}")
    # 締めの案内の形が2つ混ざっていないか（リプで配る案内と、リンクから受け取る案内。references/03 §4。5-E で足した）
    reply_cta = [ln for ln in cta_lines if REPLY_CTA.search(ln)]
    tail_text = "\n".join(t for _, t in tail)
    link_cta = [ln for ln in cta_lines if not REPLY_CTA.search(ln)] + (["（追いリプのリンク）"] if (URL.search(tail_text) or re.search(r"〔[^〕]*リンク[^〕]*〕", tail_text)) else [])
    if reply_cta and link_cta:
        bad("案内", f"締めの案内が2つの形になっています（リプで配る：「{reply_cta[0][:20]}」／リンクから受け取る：「{link_cta[0][:20]}」）。"
                    "案内は1つだけ。リプで配るなら追いリプのリンクを外し、リンクにするならリプの案内を外します")

    # ---- 語尾・NG・印 ----
    for name, t in units + tail:
        lines = text_lines(t)
        run = 1
        for i in range(1, len(lines)):
            # 箇条書きの行（・- 番号 【 で始まる行）は並べるための行なので、語尾の続きには数えない
            if re.match(r"^\s*(?:[・\-*]|[❶-❿➊-➓①-⑳]|\d+[.．)）]|【)", lines[i]) or \
               re.match(r"^\s*(?:[・\-*]|[❶-❿➊-➓①-⑳]|\d+[.．)）]|【)", lines[i - 1]):
                run = 1
                continue
            a, b = ending(lines[i - 1]), ending(lines[i])
            run = run + 1 if a and a == b else 1
            if run == 3:
                bad("語尾", f"{name}：同じ語尾「〜{b}」が3行続いています（{lines[i].strip()[:30]}…）")
        for i, ln in enumerate(t.splitlines(), 1):
            for w in NG_WORDS:
                if w in nfc(ln):
                    bad("NG", f"{name} {i}行目：避ける言葉「{w}」（references/06 §1）")
            for rx, label in NG_REGEX:
                if rx.search(ln):
                    bad("NG", f"{name} {i}行目：{label}")
            if "**" in ln:
                bad("印", f"{name} {i}行目：「**」の印が残っています（投稿では記号のまま出ます）")

    # ---- ツリーの返信の厚さと見出し ----
    if kind == "ツリー":
        for name, t in posts[1:]:
            tl = text_lines(t)
            n = len("".join(tl))
            if n < THIN_REPLY:
                bad("ツリー", f"{name}が{n}字です。返信1本ずつを、それだけで保存したくなる厚さにしてください（見出しだけの返信にしない）")
            if tl and not HEAD_NUM.search(tl[0]):
                warn.append(f"{name}の1行目が番号（❶❷…）や見出しで始まっていません")

    # ---- 画像 ----
    refs = [(m.group(1).strip(), m.group(2)) for m in IMG.finditer(raw)]
    imgdir = path.parent / "images"
    on_disk = sorted(p for p in imgdir.rglob("*") if p.is_file() and p.suffix.lower() in
                     {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov"} and "_rejected" not in p.parts) if imgdir.is_dir() else []
    resolved = set()
    for alt, src in refs:
        p = (path.parent / src).resolve()
        if not p.is_file():
            bad("画像", f"本文にあるのにファイルがありません：{src}")
        else:
            resolved.add(p)
        if not alt:
            bad("画像", f"画像の説明（[ ] の中）が空です：{src}")
    for p in on_disk:
        if p.resolve() not in resolved and p.name != "thumbnail.png":
            bad("画像", f"作ったのに本文から呼ばれていない画像があります：images/{p.name}")
    if kind == "X記事" and not (imgdir / "thumbnail.png").is_file():
        warn.append("X記事のサムネ（images/thumbnail.png）がまだありません。⑤までに用意するか、使う人が作るなら一覧に書いてください")
    info["画像"] = {"本文の画像の行": len(refs), "images のファイル": len(on_disk)}

    # ---- 空欄 ----
    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" Xの下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    for x in res["info"].get("長さ", []):
        print(f"  {x['見出し']}：{x['字数']}字（Xの数え方 {x['Xの数え方']}）")
    fl = res["info"].get("1行目")
    if fl:
        print(f"  1行目：{fl['字数']}字「{fl['文'][:40]}」")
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
種類: ツリー
有料プラン: 入っていない
作成日: 2026-12-20
---

## 1本目
家計簿が続かないのは設定のせいです

「自分は続かない性格だ」と思っているかもしれませんが
続く人と続かない人の差は、最初に入れる項目の数でした

最初の3日でやる事を4つ書きます↓

## 2本目
❶記録する項目を3つにする
20項目のまま始めると、3日目で入力が止まります
食費・固定費・それ以外の3つだけにすると、1回の入力が30秒で終わります

## 3本目
❷入力する時間を決める
思い出した時に入れると、入れ忘れた日から崩れます
夜の歯みがきの後など、毎日必ずする事の直後に決めます

## 追いリプ（案内）
3つの項目の決め方は〔ここに案内の名前を入れてください〕で受け取れます
〔ここにリンクを入れてください〕
"""

BAD = """---
種類: ツリー
有料プラン: 入っていない
作成日: 2026-12-20
---

## 1本目
家計簿が続かない人がやっている設定の間違いと、続けられる人の設定の違いを全部まとめました
詳しくはこちら https://example.com
シンプルな話で、項目が多すぎるだけです

## 2本目
❶項目を減らす

## 3本目
**ここが大事です**
最初は多めに書きます
毎日つけます
夜につけます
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
        want = {"1行目", "リンク", "NG", "ツリー", "印", "語尾"}
        c2 = want <= codes
        print(f"  {'○' if c2 else '×'} 悪い見本で {sorted(want)} を見つける" + ("" if c2 else f"（見つけた：{sorted(codes)}）"))
        ok &= c2
        a = Path(tmp) / "art" / "本文.md"
        a.parent.mkdir()
        a.write_text("---\n種類: X記事\n有料プラン: 入っている\nタイトル: 例\nサムネ文言: 一行目／二行目\n---\n\n## 本文\nこんにちは、今日は家計簿の話です\nよろしくお願いします\n", encoding="utf-8")
        r = check(a)
        c3 = any(e["code"] == "形" and "サムネ" in e["msg"] for e in r["ng"]) and any(e["code"] == "1行目" for e in r["ng"])
        print(f"  {'○' if c3 else '×'} X記事のサムネ文言の行数・あいさつから入る1行目を見つける")
        ok &= c3
    # 締めの案内の形が2つ（リプで配る＋追いリプのリンク）を見つける（5-E で足した）
    with tempfile.TemporaryDirectory() as tmp2:
        q = Path(tmp2) / "two" / "本文.md"
        q.parent.mkdir()
        q.write_text(GOOD.replace("夜の歯みがきの後など、毎日必ずする事の直後に決めます",
                                  "夜の歯みがきの後など、毎日必ずする事の直後に決めます\n決め方の表が欲しい人は 家計簿 とリプで送ります"), encoding="utf-8")
        r = check(q)
        c = any(e["code"] == "案内" for e in r["ng"])
        print(f"  {'○' if c else '×'} 締めの案内が2つの形（リプで配る＋追いリプのリンク）を見つける")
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
