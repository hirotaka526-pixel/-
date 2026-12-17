#!/usr/bin/env python3
"""threads_check.py — Threadsの投稿の下書き（本文.md）が、決まった形・字数・決まり事を守っているかを機械で見る。

    python3 scripts/threads_check.py 出力/Threads/…/本文.md
    python3 scripts/threads_check.py 出力/Threads/…/本文.md --json
    python3 scripts/threads_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/03_ツリーの型.md §7）
    頭（--- の中）：種類（通常のツリー／長文ツリー／プロンプト配布ツリー）・案内の形（固定ポスト／プロフィール／合言葉／なし）
                    作成日。プロンプト配布ツリーは 合言葉 も
    本文：「## 1枚目」「## 2枚目」…（最後の枚は「## 〇枚目（案内）」）
          プロンプト配布ツリーは「## 返信の文」「## 配る物」も

見ること（× が1つでもあれば不通過）
    形      種類・案内の形・見出し・枚数
    1行目   1枚目が2行までか・40字までか（30字を超えたら注意。おさるの1行目は中央23字）・あいさつから入っていないか
    字数    1枚500字まで（Threadsの上限。改行も1字として数える＝画面より少し厳しめ）
    案内    案内らしい行が最後の枚以外に無いか・多すぎないか・頭の「案内の形」と最後の枚の案内が食い違っていないか
    合言葉  プロンプト配布の時、合言葉・返信の文・配る物がそろっているか、投稿の中のプロンプトが配る物と同じか
    URL     仮のURL（example・xxx など）が無いか
    語尾    同じ語尾が3回続いていないか
    NG     references/06_AIっぽさと事故を防ぐ.md §1 の言葉・いつの話か分からない言葉（最近・直近）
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

KINDS = {"通常のツリー": "通常のツリー", "通常": "通常のツリー", "ツリー": "通常のツリー",
         "長文ツリー": "長文ツリー", "長文": "長文ツリー",
         "プロンプト配布ツリー": "プロンプト配布ツリー", "プロンプト配布": "プロンプト配布ツリー", "配布": "プロンプト配布ツリー"}
CTA_KINDS = ("固定ポスト", "プロフィール", "合言葉", "なし")
POST_MAX = 500
FIRST_MAX, FIRST_WARN = 40, 30
THIN = 100
BLANK = re.compile(r"〔[^〕]*〕")
URL = re.compile(r"https?://\S+")
FAKE_URL = re.compile(r"https?://(?:[\w.-]*\.)?(?:example\.(?:com|jp)|xxx|xxxx|dummy|test\.com)|x\.gd/xxxx|bit\.ly/xxxx", re.I)
GREETING = re.compile(r"^(こんにちは|こんばんは|おはようございます|はじめまして|どうも|自己紹介)")
CTA = re.compile(r"(固定ポスト|プロフィールのリンク|プロフィールから|受け取れます|受け取ってください|登録して|フォローして|[」』】]\s*と返信|[」』】]\s*とリプ|[」』】]\s*とコメント)")
TIME_VAGUE = re.compile(r"(ここ最近|最近|直近|ここ数日|ここ数週間|近頃)")
NAKAGURO = re.compile(r"[一-龥ぁ-んァ-ヶA-Za-z0-9]・[一-龥ぁ-んァ-ヶA-Za-z0-9]")

# references/06_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "ここで業界の盲点として", "業界の盲点として", "ここで重要なのは", "ここで重要なのが", "何を意味するか",
    "本丸は", "本丸です", "という構造です", "という事件です", "構造変化です", "整理します", "提示します",
    "まとめます", "の正体は", "時代に入っています", "時代に入ってます", "一言で言うと", "半分の答えです",
    "シンプルな話で", "理由はシンプルで", "答えはシンプルで", "じゃあ何をやればいいか", "順番に語ります",
    "結局これに尽きます", "桁違い", "圧倒的に", "完全に効きます", "魔法の杖", "第二の脳", "穴の開いたバケツ",
    "業界の8割が", "業界の発信者の多くが", "と確信しています", "と確信してます", "業界の構造として", "分厚く",
    "分厚い", "僕の見立てでは", "経験論ベース", "実体感として", "推測になりますが", "多く見かけます",
    "周りで見", "が流行っていますが", "が流行ってますが", "によく言っている", "によく言ってる", "に渡している",
    "に渡してる",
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


def count(text: str) -> int:
    """改行も1字として数える（Threadsの画面より少し厳しめ）。前後の空白は数えない。"""
    return len(text.strip())


def ending(line: str) -> str:
    s = re.sub(r"[\s。、！!？?…・」』）)\]〕♪]+$", "", line.strip())
    return s[-2:] if len(s) >= 4 else ""


def text_lines(t: str) -> list[str]:
    return [ln for ln in t.splitlines() if ln.strip()]


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = KINDS.get(meta.get("種類", ""), "")
    info["種類"] = kind or None
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。通常のツリー／長文ツリー／プロンプト配布ツリー のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    cta = next((c for c in CTA_KINDS if c in meta.get("案内の形", "")), "")
    info["案内の形"] = cta or None
    if not cta:
        bad("形", "頭の「案内の形」が読めません。固定ポスト／プロフィール／合言葉／なし のどれかにしてください")
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")

    panels = [(n, t) for n, t in secs if re.match(r"^\d+枚目", n)]
    reply = next((t for n, t in secs if n.startswith("返信の文")), None)
    gift = next((t for n, t in secs if n.startswith("配る物")), None)
    info["枚数"] = len(panels)
    nums = [int(re.match(r"^(\d+)", n).group(1)) for n, _ in panels]
    if not panels:
        bad("形", "「## 1枚目」の見出しが見つかりません")
        return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}
    if nums != list(range(1, len(nums) + 1)):
        bad("形", f"枚の番号が1から順になっていません（{nums}）")
    need = {"通常のツリー": 3, "長文ツリー": 5, "プロンプト配布ツリー": 4}[kind]
    if len(panels) < need:
        bad("形", f"{kind}が{len(panels)}枚です。{need}枚以上にしてください（1枚目＝1行目、最後＝案内）")
    if kind == "通常のツリー" and len(panels) > 10:
        warn.append(f"通常のツリーが{len(panels)}枚あります。話が2つ入っていないか、長文ツリーにしないか見てください")

    # ---- 1行目 ----
    first = text_lines(panels[0][1])
    if not first:
        bad("形", "1枚目が空です")
    else:
        fl = first[0].strip()
        info["1行目"] = {"文": fl, "字数": len(fl), "行数": len(first)}
        if len(first) > 2:
            bad("1行目", f"1枚目が{len(first)}行あります。1枚目は1行目だけにし、続きは2枚目へ回してください")
        elif len(first) == 2:
            warn.append("1枚目が2行です。おさるAIチームの決まりは1行にまとめる形。補いは2枚目の頭へ")
        if len(fl) > FIRST_MAX:
            bad("1行目", f"1行目が{len(fl)}字です（{FIRST_MAX}字まで。おさるの1行目は中央23字・36字以上から10万インプ超は出ていない）")
        elif len(fl) > FIRST_WARN:
            warn.append(f"1行目が{len(fl)}字です。短くできないか見てください（おさるの1行目は中央23字）")
        if GREETING.search(fl):
            bad("1行目", "1行目があいさつ・自己紹介から入っています。1行目から本題にしてください")

    # ---- 字数 ----
    lens = []
    for i, (n, t) in enumerate(panels):
        c = count(t)
        lens.append({"見出し": n, "字数": c})
        if c > POST_MAX:
            bad("字数", f"{n}が{c}字です（1つの投稿は{POST_MAX}字まで）。話を2枚に分けるか、言い直しを削ってください")
        if 0 < i < len(panels) - 1 and c < THIN:
            warn.append(f"{n}が{c}字です。1枚に1つの話を書き切れているか見てください（見出しだけの枚にしない）")
    for n, t in ((("返信の文", reply),) if reply is not None else ()):
        if count(t) > POST_MAX:
            bad("字数", f"返信の文が{count(t)}字です（{POST_MAX}字まで）")
    info["字数"] = lens

    # ---- 案内 ----
    word = meta.get("合言葉", "").strip("【】「」『』 ")
    cta_hits = []
    for i, (n, t) in enumerate(panels):
        for ln in text_lines(t):
            if CTA.search(ln):
                is_word_line = bool(word) and word in ln
                cta_hits.append((i, n, ln.strip(), is_word_line))
    info["案内らしい行"] = [f"{n}：{ln[:30]}" for _, n, ln, _ in cta_hits]
    middle = [(n, ln) for i, n, ln, w in cta_hits if i < len(panels) - 1 and not w]
    if middle and cta != "なし":
        bad("案内", f"最後の枚より前に案内らしい行があります（案内は最後の枚に1つだけ）：{middle[0][0]}「{middle[0][1][:30]}」")
    if len({ln for _, _, ln, w in cta_hits if not w}) >= 3:
        bad("案内", "案内らしい行が3つ以上あります。案内は1つにしてください")
    if cta in ("固定ポスト", "プロフィール") and not any(i == len(panels) - 1 for i, *_ in cta_hits):
        warn.append("案内の形が固定ポスト・プロフィールなのに、最後の枚に案内らしい言葉が見当たりません")
    # 頭の「案内の形」と、最後の枚の案内の食い違い（references/03 §6・01 §5。5-E で足した）
    last_text = "\n".join(text_lines(panels[-1][1]))
    lk = set()
    if "固定ポスト" in last_text:
        lk.add("固定ポスト")
    if re.search(r"プロフィール(のリンク|から|に)", last_text):
        lk.add("プロフィール")
    if re.search(r"[」』】]\s*と(返信|リプ|コメント)", last_text):
        lk.add("合言葉")
    if cta in ("固定ポスト", "プロフィール"):
        if lk and cta not in lk and (lk & {"固定ポスト", "プロフィール"}):
            bad("案内", f"案内の形が{cta}なのに、最後の枚の案内が{'・'.join(sorted(lk))}になっています。頭の案内の形と最後の枚の行き先をそろえます")
        if "合言葉" in lk and kind != "プロンプト配布ツリー":
            bad("案内", f"案内の形が{cta}なのに、最後の枚が合言葉の返信で配る案内です。配るならプロンプト配布ツリー（案内の形：合言葉）にして、返信の文と配る物をそろえます")
    if cta == "なし" and any(i == len(panels) - 1 for i, *_ in cta_hits):
        bad("案内", "案内の形が「なし」なのに、最後の枚に案内らしい行があります。案内するなら頭の案内の形を直し、しないなら案内の行を消します")

    # ---- 合言葉と配る物 ----
    if kind == "プロンプト配布ツリー" or cta == "合言葉":
        if not word:
            bad("合言葉", "頭に「合言葉」がありません（プロンプト配布・合言葉の案内の時は必ず）")
        else:
            if not any(word in t for _, t in panels):
                bad("合言葉", f"本文に合言葉「{word}」が見当たりません")
            if reply is not None and word not in reply:
                warn.append(f"返信の文に合言葉「{word}」がありません（何への返信か分かるように入れると迷わない）")
        if reply is None or count(reply) < 40:
            bad("合言葉", "「## 返信の文」（合言葉をくれた人へ送る文）が無いか短すぎます")
        if gift is None or len(re.sub(r"\s", "", gift)) < 200:
            bad("合言葉", "「## 配る物」（配るプロンプトなどの全文）が無いか薄すぎます。配る物が無いなら、合言葉の案内をやめて通常のツリーにします")
        else:
            gift_lines = {re.sub(r"\s", "", ln) for ln in gift.splitlines() if len(ln.strip()) >= 8}
            shown = []
            for n, t in panels:
                in_code = False
                for ln in t.splitlines():
                    s = ln.strip()
                    if s.startswith("```"):
                        in_code = not in_code
                        continue
                    if in_code and len(s) >= 8:
                        shown.append((n, s))
            diff = [(n, s) for n, s in shown if re.sub(r"\s", "", s) not in gift_lines]
            info["投稿の中のプロンプトの行"] = len(shown)
            if diff:
                bad("合言葉", f"投稿の中で見せたプロンプトの行が、配る物にありません（一字一句そろえる）：{diff[0][0]}「{diff[0][1][:30]}」")
    elif gift is not None:
        warn.append("通常のツリー・長文ツリーなのに「## 配る物」があります。配るならプロンプト配布ツリーにします")

    # ---- URL ----
    for m in URL.finditer(raw):
        if FAKE_URL.search(m.group(0)):
            bad("URL", f"仮のURLがあります：{m.group(0)[:40]}。決まっていなければ〔ここに配布先のURLを入れてください〕にします")
    if URL.search("\n".join(t for _, t in panels)):
        warn.append("本文にURLがあります。案内の行き先は固定ポストかプロフィールにまとめる形もあります")

    # ---- 語尾・NG・印 ----
    for n, t in panels + ([("返信の文", reply)] if reply else []):
        lines = text_lines(t)
        run = 1
        for i in range(1, len(lines)):
            if re.match(r"^\s*(?:[・\-*]|[❶-❿➊-➓①-⑳]|\d+[.．)）]|【)", lines[i]) or \
               re.match(r"^\s*(?:[・\-*]|[❶-❿➊-➓①-⑳]|\d+[.．)）]|【)", lines[i - 1]):
                run = 1
                continue
            a, b = ending(lines[i - 1]), ending(lines[i])
            run = run + 1 if a and a == b else 1
            if run == 3:
                bad("語尾", f"{n}：同じ語尾「〜{b}」が3行続いています（{lines[i].strip()[:30]}…）")
        for i, ln in enumerate(t.splitlines(), 1):
            s = nfc(ln)
            for w in NG_WORDS:
                if w in s:
                    bad("NG", f"{n} {i}行目：避ける言葉「{w}」（references/06 §1）")
            mt = TIME_VAGUE.search(s)
            if mt:
                bad("NG", f"{n} {i}行目：いつの話か分からない言葉「{mt.group(1)}」。日付か状態で書いてください（references/06 §1）")
            if "**" in ln:
                bad("印", f"{n} {i}行目：「**」の印が残っています（Threadsでは記号のまま出ます）")
            if re.match(r"^\s*(#{1,6}\s|-\s)", ln):
                warn.append(f"{n} {i}行目：行の頭に「#」「-」の印があります。投稿ではそのまま出ます")
            if NAKAGURO.search(s):
                warn.append(f"{n} {i}行目：文の中に「・」があります。並べる時は「、」でつなぐ決まり（使う人の 03 に決まりがあればそちら）")

    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" Threadsの下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    inf = res["info"]
    if inf.get("案内の形"):
        print(f"  案内の形：{inf['案内の形']} ／ 枚数：{inf.get('枚数')}")
    if inf.get("1行目"):
        print(f"  1行目：{inf['1行目']['字数']}字「{inf['1行目']['文'][:30]}」")
    for x in inf.get("字数", []):
        print(f"  {x['見出し']}：{x['字数']}字")
    if res["ng"]:
        print("\n ▼ ×（直してから、もう一度このコマンドを実行）")
        for e in res["ng"]:
            print(f"   × [{e['code']}] {e['msg']}")
    if res["warn"]:
        print("\n ▼ 注意（×ではない。見て判断する）")
        for w in dict.fromkeys(res["warn"]):
            print(f"   △ {w}")
    print("\n" + line)
    print(" 不通過。×を直してください。" if res["ng"] else " 通過。形と決まり事は守れています。中身（事実・口調・出口）は selfcheck で見てください。")
    print(line)


GOOD = """---
種類: 通常のツリー
案内の形: 固定ポスト
作成日: 2026-12-20
---

## 1枚目
家計簿アプリの新しい自動分類、注意が要ります

## 2枚目
12月からアプリの自動分類が、全部の明細に入るようになりました。
便利ですが、分類を任せたままにすると、使った額が見えなくなります。
何に気をつけるかをお伝えします↓

## 3枚目
自動分類は、項目を細かく分けすぎます。
食費だけで5つに分かれると、月末に合計を見ても多いのか少ないのか分かりません。
だから僕は、最初の1ヶ月は分類を3つに戻しています。
食費と固定費とそれ以外です。
これだけで、月末の見直しが5分で終わります。

## 4枚目
新しい機能は追いかけなくて大丈夫です。
続く人がやっているのは、記録を減らすことでした。
今日から、項目を3つにするところから始めてください。

## 5枚目（案内）
3つの項目の決め方は、固定ポストから受け取れます。
"""

BAD = """---
種類: 通常のツリー
案内の形: 固定ポスト
作成日: 2026-12-20
---

## 1枚目
こんにちは、今日は家計簿が続かない人のための、最初に見直すべき設定の話をしていきたいと思います
続きます
よろしくお願いします

## 2枚目
最近、こういう相談が多いです。**ここが大事**です。
ここで業界の盲点として、項目が多すぎます。
プロフィールから受け取ってください。

## 3枚目
""" + "項目を減らすと続きます。" * 45 + """

## 4枚目（案内）
固定ポストから受け取れます。
"""

PROMPT_BAD = """---
種類: プロンプト配布ツリー
案内の形: 合言葉
合言葉: 家計
作成日: 2026-12-20
---

## 1枚目
家計の見直しプロンプト、配ります

## 2枚目
毎月の見直しが続かない人へ。
AIに明細を貼るだけで、見直す所が出てくる形にしました。

## 3枚目
中身はこれです。
```
あなたは家計の見直しの手伝いをします。
次の明細から、使いすぎの項目を3つ出してください。
```

## 4枚目（案内）
【家計】と返信してくれた人に、全文を送ります。

## 返信の文
返信ありがとうございます！こちらからどうぞ https://example.com/xxx

## 配る物
あなたは家計の見直しの手伝いをします。
"""


MISMATCH = (("固定ポストなのにプロフィールのリンク", lambda g: g.replace("3つの項目の決め方は、固定ポストから受け取れます。", "3つの項目の決め方は、プロフィールのリンクから受け取れます。")),
            ("なしなのに最後の枚に案内", lambda g: g.replace("案内の形: 固定ポスト", "案内の形: なし")),
            ("固定ポストなのに合言葉で配る", lambda g: g.replace("3つの項目の決め方は、固定ポストから受け取れます。", "【家計簿】と返信してくれた人に、3つの項目の決め方を送ります。")))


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
        want = {"1行目", "字数", "案内", "NG", "印"}
        c2 = want <= codes
        print(f"  {'○' if c2 else '×'} 悪い見本で {sorted(want)} を見つける" + ("" if c2 else f"（見つけた：{sorted(codes)}）"))
        ok &= c2
        p = Path(tmp) / "prompt" / "本文.md"
        p.parent.mkdir()
        p.write_text(PROMPT_BAD, encoding="utf-8")
        r = check(p)
        msgs = " ".join(e["msg"] for e in r["ng"])
        c3 = ("配る物" in msgs) and any(e["code"] == "URL" for e in r["ng"])
        print(f"  {'○' if c3 else '×'} プロンプト配布で、配る物の食い違い・薄さと仮のURLを見つける" + ("" if c3 else f"（{r['ng']}）"))
        ok &= c3
    with tempfile.TemporaryDirectory() as tmp2:
        for i, (lb, fn) in enumerate(MISMATCH):
            q = Path(tmp2) / f"m{i}" / "本文.md"
            q.parent.mkdir()
            q.write_text(fn(GOOD), encoding="utf-8")
            r = check(q)
            c = any(e["code"] == "案内" for e in r["ng"])
            print(f"  {'○' if c else '×'} 案内の形と最後の枚の食い違い（{lb}）を見つける")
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
