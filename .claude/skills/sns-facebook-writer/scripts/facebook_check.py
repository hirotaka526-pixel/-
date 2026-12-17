#!/usr/bin/env python3
"""facebook_check.py — Facebookの投稿の下書き（本文.md）が、決まった形・字数・決まり事を守っているかを機械で見る。

    python3 scripts/facebook_check.py 出力/Facebook/…/本文.md
    python3 scripts/facebook_check.py 出力/Facebook/…/本文.md --json
    python3 scripts/facebook_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/03_長い投稿の型.md §6・04 §5・05 §7）
    頭（--- の中）：種類（短い投稿／長い投稿／記事から広げる長文／1週間分のセット）
                    案内の形（コメント欄のリンク／本文の最後／なし）・作成日
                    記事から広げる長文は 元の記事（作業フォルダからの場所）も
    本文：1本の時は「## 本文」と「## コメント欄に置く文」（案内の形がコメント欄のリンクの時）
          1週間分は「## {n}日目 短い投稿1」「## {n}日目 短い投稿2」「## {n}日目 長い投稿」
                    「## {n}日目 コメント欄に置く文」「## 予備 短い投稿1」「## 予備 短い投稿2」

見ること（× が1つでもあれば不通過）
    形      種類・案内の形・見出し・1週間分の日と本数
    字数    短い投稿は125字まで（改行と空白を除く）。長い投稿・記事から広げる長文は長さの目安（注意だけ）
    改行    長い投稿の1行が長すぎないか（40字を超えたら×・25字を超えたら注意）・空行を2つ続けていないか
    書き出し あいさつ・自己紹介から入っていないか・最初の2行が長すぎないか（注意）
    数字    長い投稿は3個まで・短い投稿は1個まで。1週間分は、同じ数字を2日以上で使っていないか
    案内    本文にURLが無いか・案内が多すぎないか・コメント欄のリンクの案内の時にコメント欄に置く文があるか・頭の「案内の形」と本文の案内が食い違っていないか
    元の記事 記事から広げる長文の数字が、元の記事にあるか（元の記事の場所が頭に書いてある時）
    語尾    同じ語尾が3回続いていないか
    NG     references/07_AIっぽさと事故を防ぐ.md §1 の言葉・中身の無いつなぎ・二択であおる締め
    印      「**」・行の頭の「#」が残っていないか（絵文字・文の中の「・」・ひとつ目 は注意）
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

KINDS = {"短い投稿": "短い投稿", "短文": "短い投稿", "長い投稿": "長い投稿", "長文": "長い投稿",
         "記事から広げる長文": "記事から広げる長文", "記事から": "記事から広げる長文",
         "1週間分のセット": "1週間分のセット", "1週間分": "1週間分のセット", "週次": "1週間分のセット"}
CTA_KINDS = ("コメント欄のリンク", "本文の最後", "なし")
SHORT_MAX = 125
LINE_WARN, LINE_MAX = 25, 40
FIRST2_WARN = 60
LONG_RANGE = (500, 2000)
ARTICLE_RANGE = (1000, 4500)
BLANK = re.compile(r"〔[^〕]*〕")
URL = re.compile(r"https?://\S+")
FAKE_URL = re.compile(r"https?://(?:[\w.-]*\.)?(?:example\.(?:com|jp)|xxx|xxxx|dummy|test\.com)|bit\.ly/xxxx", re.I)
GREETING = re.compile(r"^(こんにちは|こんばんは|おはようございます|はじめまして|どうも、|自己紹介|Facebookで(繋|つな)がって)")
CTA = re.compile(r"(コメント欄のリンク|受け取ってみてください|受け取ってください|受け取れます|登録して|フォローして|お申し込み|申し込みは|購読して|購読は|[」』】]\s*とコメント)")
NAKAGURO = re.compile(r"[一-龥ぁ-んァ-ヶA-Za-z0-9]・[一-龥ぁ-んァ-ヶA-Za-z0-9]")
KANJI_COUNT = re.compile(r"(ひとつ目|ふたつ目|ひとつめ|ふたつめ|みっつ目)")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u2775\u2794-\u27BF\u2B50\u2B55]")  # ❶〜❿・➊〜➓（番号）は除く
NUMBER = re.compile(r"(\d[\d,，.．]*)\s*(万|億|千|円|人|名|件|本|社|倍|%|％|年|ヶ月|か月|カ月|日|時間|分|秒|歳|回|個|字|週|位|割|再生|リスト|フォロワー)")
# 漢字やかなで書いた期間・数（数字の照らし合わせで漏れる物。substack_check と同じ）
KANJI_NUM = re.compile(r"(半年|半月|[一二三四五六七八九十数何]+(?:年|か月|ヶ月|カ月|週間|日間)|[数何](?:百|千|万)(?:人|名|件|本|円)?)")
ZW = re.compile(r"[\s\u200b\u3000\ufeff]")

# references/07_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "魔法の杖", "第二の脳", "AIに神頼み", "ボーダーレスな意思疎通スキル", "世界標準の会話術",
    "デジタル職人", "情報技術の専門家", "デジタル領域の作り手",
    "順に書いていきます", "最後にまとめます", "今日の話を一文でまとめます", "ここからが本題です",
    "ここから僕がやっていくこと",
]
WARN_WORDS = ["の心臓部", "届く媒体", "の中の話なら"]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def zen2han(s: str) -> str:
    return s.translate(str.maketrans("０１２３４５６７８９，．％", "0123456789,.%"))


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


def chars(t: str) -> int:
    """改行と空白を除いて数える（おさるAIチームの短い投稿の決まり＝改行を除く）。"""
    return len(ZW.sub("", t))


def text_lines(t: str) -> list[str]:
    return [ln for ln in t.splitlines() if ln.strip()]


def unify(s: str) -> str:
    """数字の照らし合わせ用：全角→半角・桁の区切りを外す・「ヶ月／カ月」を「か月」にそろえる。"""
    s = zen2han(nfc(s)).replace(",", "").replace("，", "")
    return s.replace("ヶ月", "か月").replace("カ月", "か月").replace("ケ月", "か月")


def numbers(t: str) -> list[str]:
    """数字＋単位を全部拾う（元の記事との照らし合わせ用）。"""
    out = []
    for m in NUMBER.finditer(unify(t)):
        out.append(m.group(1) + m.group(2))
    return out


KEY_UNITS = ("万", "億", "千", "円", "人", "名", "件", "社", "倍", "%", "％", "割", "再生", "リスト", "フォロワー", "本")


def key_numbers(t: str) -> list[str]:
    """実績や成果に見える数字だけを、重ねずに拾う（数の決まり用）。
    「1回」「3日」「24時間」のような、ふだんの数え方は数えない。100以上の数は単位を問わず数える。"""
    out = []
    for x in numbers(t):
        m = re.match(r"([\d.]+)(.*)", x)
        val, unit = m.group(1), m.group(2)
        try:
            big = float(val) >= 100
        except ValueError:
            big = False
        if (unit in KEY_UNITS or big) and x not in out:
            out.append(x)
    return out


def ending(line: str) -> str:
    s = re.sub(r"[\s。、！!？?…・」』）)\]〕♪]+$", "", line.strip())
    return s[-2:] if len(s) >= 4 else ""


def classify(name: str, kind: str) -> str | None:
    """見出しから、その節が何の投稿かを返す（短い投稿／長い投稿／記事から広げる長文／コメント）。"""
    if "コメント欄に置く文" in name:
        return "コメント"
    if kind == "1週間分のセット":
        if re.search(r"短い投稿", name):
            return "短い投稿"
        if re.search(r"長い投稿", name):
            return "長い投稿"
        return None
    if name == "本文":
        return kind
    return None


def check_post(label: str, kind: str, t: str, bad, warn) -> dict:
    lines = text_lines(t)
    c = chars(t)
    info = {"見出し": label, "種類": kind, "字数": c, "行数": len(lines)}
    if not lines:
        bad("形", f"{label}が空です")
        return info
    first = lines[0].strip()
    if GREETING.search(first):
        bad("書き出し", f"{label}：あいさつ・自己紹介から入っています（「{first[:20]}」）。1行目から本題にしてください（references/02 §4）")
    nums = key_numbers(t)
    info["数字"] = nums
    if kind == "短い投稿":
        if c > SHORT_MAX:
            bad("字数", f"{label}が{c}字です（短い投稿は{SHORT_MAX}字まで・改行を除く）。言いたいことを1つに絞ってください")
        span = t.strip().splitlines()
        if len(span) > 7:
            warn.append(f"{label}が{len(span)}行あります（空行を含む）。短い投稿は4〜6行ほど。展開や列挙をしていないか見てください")
        if len(nums) > 1:
            bad("数字", f"{label}に数字が{len(nums)}個あります（短い投稿は1個まで）：{nums}")
        if any(CTA.search(ln) for ln in lines):
            warn.append(f"{label}に案内らしい言葉があります。短い投稿は案内なしが基本です")
        if URL.search(t):
            bad("案内", f"{label}にURLがあります。短い投稿にリンクは置きません")
    else:
        rng = LONG_RANGE if kind == "長い投稿" else ARTICLE_RANGE
        if c < rng[0]:
            warn.append(f"{label}が{c}字です。{kind}としては短めです（目安 {rng[0]}〜{rng[1]}字）。1つの考えを理由と具体まで書き切れているか見てください")
        elif c > rng[1]:
            warn.append(f"{label}が{c}字です。{kind}としては長めです（目安 {rng[0]}〜{rng[1]}字）。話が2つ入っていないか見てください")
        if kind == "長い投稿" and len(nums) > 3:
            bad("数字", f"{label}に数字が{len(nums)}個あります（1本に3個まで。4個以上は広告のように見える）：{nums}")
        elif kind == "記事から広げる長文" and len(nums) > 8:
            warn.append(f"{label}に数字が{len(nums)}個あります。元の記事にある数字でも、詰め込みすぎると広告のように見えます")
        if kind == "長い投稿":
            longest = max(chars(ln) for ln in lines)
            over_max = [ln for ln in lines if chars(ln) > LINE_MAX]
            over_warn = [ln for ln in lines if LINE_WARN < chars(ln) <= LINE_MAX]
            info["1行の最長"] = longest
            if over_max:
                bad("改行", f"{label}：{chars(over_max[0])}字の行があります（「{over_max[0].strip()[:20]}…」）。スマホで読みやすいよう15〜25字ほどで改行してください")
            if over_warn:
                warn.append(f"{label}：25字を超える行が{len(over_warn)}行あります。おさるの1行は中央15字ほどです")
            first2 = chars("".join(lines[:2]))
            info["最初の2行の字数"] = first2
            if first2 > FIRST2_WARN:
                warn.append(f"{label}：最初の2行が{first2}字です。「もっと見る」の手前に収まるよう、核の言葉を1行目に寄せてください（おさるは中央35字）")
        if kind == "記事から広げる長文":
            heads = [ln for ln in lines if ln.strip().startswith("▼")]
            info["章"] = len(heads)
            if len(heads) < 2:
                warn.append(f"{label}：「▼」で始まる章が{len(heads)}つです。元の記事の章に合わせて2〜4つに分けると読みやすくなります")
            for h in heads:
                if re.match(r"^▼\s", h.strip()):
                    warn.append(f"{label}：章の記号の直後に空白があります（「{h.strip()[:15]}」）。「▼理由①：〇〇」の形にそろえます")
                    break
            tail = "\n".join(lines[-10:])
            if "コメント" not in tail:
                warn.append(f"{label}：最後に読む人への問いかけ（コメントで〜教えてください）がありません")
        # 空行の続き
        if re.search(r"\n[ \t\u3000\u200b]*\n[ \t\u3000\u200b]*\n", t.strip()):
            bad("改行", f"{label}：空行が2つ以上続いている所があります。段落の間は空行1つにしてください")
        # 案内
        cta_lines = [ln.strip() for ln in lines if CTA.search(ln)]
        info["案内らしい行"] = [ln[:30] for ln in cta_lines]
        if len(set(cta_lines)) >= 3:
            bad("案内", f"{label}：案内らしい行が{len(set(cta_lines))}つあります。案内は1本に1つにしてください")
        early = [ln for ln in lines[: max(0, len(lines) - 10)] if CTA.search(ln)]
        if early:
            warn.append(f"{label}：本文の途中に案内らしい行があります（「{early[0].strip()[:25]}」）。案内は最後に1つだけ")
        if URL.search(t):
            bad("案内", f"{label}：本文にURLがあります。リンクは「## コメント欄に置く文」に置き、本文では「コメント欄のリンクから」と案内します")
    return info


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = KINDS.get(meta.get("種類", ""), "")
    info["種類"] = kind or None
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。短い投稿／長い投稿／記事から広げる長文／1週間分のセット のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    cta = next((c for c in CTA_KINDS if c in meta.get("案内の形", "")), "")
    info["案内の形"] = cta or None
    if not cta:
        bad("形", "頭の「案内の形」が読めません。コメント欄のリンク／本文の最後／なし のどれかにしてください")
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")

    posts = [(n, classify(n, kind), t) for n, t in secs]
    unknown = [n for n, k, _ in posts if k is None]
    if unknown:
        warn.append(f"読めない見出しがあります（{unknown[0]}）。見出しの名前は references の書き方に合わせてください")
    bodies = [(n, k, t) for n, k, t in posts if k in ("短い投稿", "長い投稿", "記事から広げる長文")]
    comments = {n: t for n, k, t in posts if k == "コメント"}
    if not bodies:
        bad("形", "投稿の本文の見出し（「## 本文」や「## 1日目 短い投稿1」）が見つかりません")
        return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}

    # ---- 1週間分の形 ----
    if kind == "1週間分のセット":
        days: dict[int, list[str]] = {}
        for n, k, _ in bodies:
            m = re.match(r"^(\d+)日目", n)
            if m:
                days.setdefault(int(m.group(1)), []).append(k)
        info["日"] = {d: days[d] for d in sorted(days)}
        if sorted(days) != list(range(1, 8)):
            bad("形", f"1日目〜7日目がそろっていません（{sorted(days)}）")
        for d, ks in days.items():
            if ks.count("短い投稿") != 2 or ks.count("長い投稿") != 1:
                bad("形", f"{d}日目が短い投稿{ks.count('短い投稿')}本・長い投稿{ks.count('長い投稿')}本です（短い投稿2本＋長い投稿1本）")
        spares = [n for n, k, _ in bodies if n.startswith("予備")]
        if len(spares) < 2:
            warn.append(f"差し替え用の短い投稿が{len(spares)}本です（おさるAIチームは2本用意していた）")

    # ---- 1本ずつ ----
    infos = [check_post(n, k, t, bad, warn) for n, k, t in bodies]
    info["投稿"] = infos

    # ---- 案内の形とコメント欄 ----
    long_bodies = [(n, t) for n, k, t in bodies if k != "短い投稿"]
    if cta == "コメント欄のリンク":
        if kind == "1週間分のセット":
            for n, t in long_bodies:
                d = re.match(r"^(\d+)日目", n)
                if d and not any(c.startswith(f"{d.group(1)}日目") for c in comments):
                    bad("案内", f"{n}の「コメント欄に置く文」がありません（「## {d.group(1)}日目 コメント欄に置く文」）")
        elif kind != "短い投稿" and not comments:
            bad("案内", "案内の形が「コメント欄のリンク」なのに、「## コメント欄に置く文」がありません")
        for n, t in long_bodies:
            if "コメント欄" not in t:
                cl = [ln.strip() for ln in text_lines(t) if CTA.search(ln)]
                if cl:  # 案内はあるのに、行き先がコメント欄ではない（5-E で足した：頭の案内の形との食い違い）
                    bad("案内", f"{n}：案内の形が「コメント欄のリンク」なのに、本文の案内（「{cl[-1][:20]}」）がコメント欄を指していません。"
                                "行き先を「コメント欄のリンク」にそろえるか、頭の案内の形を直します")
                else:
                    warn.append(f"{n}：案内の形が「コメント欄のリンク」なのに、本文に「コメント欄のリンクから」の案内が見当たりません")
    if cta in ("本文の最後", "なし"):
        for n, t in long_bodies:
            if "コメント欄" in t and CTA.search(t):
                bad("案内", f"{n}：案内の形が「{cta}」なのに、本文が「コメント欄のリンク」へ案内しています。"
                            "コメント欄に置く文が無いと、押した人に何も届きません。頭の案内の形と本文の案内をそろえます")
        if cta == "本文の最後" and comments:
            warn.append("案内の形が「本文の最後」なのに「## コメント欄に置く文」があります。コメント欄に置くなら、案内の形を「コメント欄のリンク」にします")
    if cta == "なし" and any(CTA.search(t) for _, t in long_bodies) and not any("コメント欄" in t for _, t in long_bodies):
        warn.append("案内の形が「なし」なのに、案内らしい言葉があります")

    # ---- 1週間分：同じ数字・同じ締め ----
    if kind == "1週間分のセット":
        by_day: dict[str, set] = {}
        for n, k, t in bodies:
            m = re.match(r"^(\d+)日目", n)
            if m:
                by_day.setdefault(m.group(1), set()).update(key_numbers(t))
        seen: dict[str, list[str]] = {}
        for d, ns in by_day.items():
            for x in ns:
                seen.setdefault(x, []).append(d)
        dup = {x: ds for x, ds in seen.items() if len(ds) >= 2}
        if dup:
            listed = "／".join(f"「{x}」{'・'.join(sorted(ds, key=int))}日目" for x, ds in list(dup.items())[:4])
            bad("数字", f"同じ数字を2日以上で使っています：{listed}。1週間で同じ数字を使い回しません（数字なしの日を混ぜる）")
        closings = [text_lines(t)[-1].strip() for _, t in long_bodies if text_lines(t)]
        if len(closings) != len(set(closings)):
            warn.append("長い投稿の最後の1行が、同じ文の日があります。案内の言い方（物の言い方・締めの言葉）を毎日変えます")

    # ---- 元の記事の数字 ----
    if kind == "記事から広げる長文":
        src = meta.get("元の記事", "")
        if not src:
            bad("元の記事", "頭に「元の記事」の場所がありません。元の記事に無い事実を足していないかを照らすために、場所を書いてください")
        else:
            cands = [Path(src), path.parent / src]
            cands += [p / src for p in path.parents]
            f = next((c for c in cands if c.is_file()), None)
            if not f:
                bad("元の記事", f"元の記事が見つかりません：{src}（作業フォルダからの場所で書いてください）")
            else:
                stext = re.sub(r"\s", "", unify(f.read_text(encoding="utf-8", errors="replace")))
                miss = []
                for n, k, t in bodies:
                    for x in numbers(t):
                        if x not in stext:
                            miss.append(x)
                    for m in KANJI_NUM.finditer(nfc(t)):
                        if m.group(1) not in stext:
                            miss.append(m.group(1))
                info["元の記事"] = str(f)
                if miss:
                    bad("元の記事", f"元の記事に無い数字があります：{sorted(set(miss))[:6]}。記事に無い事実は足しません（references/04 §3）")

    # ---- URL・語尾・NG・印 ----
    for m in URL.finditer(raw):
        if FAKE_URL.search(m.group(0)):
            bad("URL", f"仮のURLがあります：{m.group(0)[:40]}。決まっていなければ〔ここにリンクを入れてください〕にします")
    for n, k, t in bodies:
        lines = text_lines(t)
        run = 1
        for i in range(1, len(lines)):
            if re.match(r"^\s*(?:[・\-*▼]|[❶-❿➊-➓①-⑳]|\d+[.．)）]|【)", lines[i]) or \
               re.match(r"^\s*(?:[・\-*▼]|[❶-❿➊-➓①-⑳]|\d+[.．)）]|【)", lines[i - 1]):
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
                    bad("NG", f"{n} {i}行目：避ける言葉「{w}」（references/07 §1）")
            for w in WARN_WORDS:
                if w in s:
                    warn.append(f"{n} {i}行目：「{w}」は1本に1回まで・できれば具体の言葉に（references/07 §1）")
            if "**" in ln:
                bad("印", f"{n} {i}行目：「**」の印が残っています（Facebookでは記号のまま出ます）")
            if re.match(r"^\s*#{1,6}\s", ln):
                bad("印", f"{n} {i}行目：行の頭に「#」があります。投稿ではそのまま出ます")
            if NAKAGURO.search(s):
                warn.append(f"{n} {i}行目：文の中に「・」があります。並べる時は「、」でつなぐ決まり（使う人の 03 に決まりがあればそちら）")
            if KANJI_COUNT.search(s):
                warn.append(f"{n} {i}行目：「{KANJI_COUNT.search(s).group(1)}」→「1つ目／2つ目」と数字で書く決まり（references/07 §1）")
            if EMOJI.search(ln):
                warn.append(f"{n} {i}行目：絵文字があります。使わない決まり（使う人の 03 に決まりがあればそちら）")
        if len(re.findall(r"側に回るのか", t)) >= 2:
            bad("NG", f"{n}：二択であおる締め（〇〇側に回るのか／〇〇側に回るのか）があります。言い切りで終えてください")

    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" Facebookの下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    inf = res["info"]
    if inf.get("案内の形"):
        print(f"  案内の形：{inf['案内の形']}")
    for x in inf.get("投稿", []):
        extra = []
        if "1行の最長" in x:
            extra.append(f"1行の最長 {x['1行の最長']}字")
        if "最初の2行の字数" in x:
            extra.append(f"最初の2行 {x['最初の2行の字数']}字")
        if x.get("数字"):
            extra.append(f"数字 {len(x['数字'])}個")
        print(f"  {x['見出し']}（{x['種類']}）：{x['字数']}字" + (f" ／ {'・'.join(extra)}" if extra else ""))
    if res["ng"]:
        print("\n ▼ ×（直してから、もう一度このコマンドを実行）")
        for e in res["ng"]:
            print(f"   × [{e['code']}] {e['msg']}")
    if res["warn"]:
        print("\n ▼ 注意（×ではない。見て判断する）")
        for w in dict.fromkeys(res["warn"]):
            print(f"   △ {w}")
    print("\n" + line)
    print(" 不通過。×を直してください。" if res["ng"] else " 通過。形と決まり事は守れています。中身（事実・口調・主張）は selfcheck で見てください。")
    print(line)


GOOD_LONG = """---
種類: 長い投稿
案内の形: コメント欄のリンク
作成日: 2026-12-20
---

## 本文
家計簿は細かくつけるほど
続かなくなります。

「ちゃんと分けないと意味がない」
と思われがちですが、
続けるという点ではその逆です。

項目を細かく分けると、
毎日の記録に時間がかかります。

そして3日目あたりで
記録が止まります。

ではどうするか。

項目を3つに減らします。

❶食費
❷決まって出ていくお金
❸それ以外

これだけです。

でもこんなことを言うと、
「それで本当に見直せるの？」
と聞かれそうですが、
実際はこれで足ります。

見直しで見るのは、
どこが多すぎたかだけだからです。

細かさより、続くことの方が大事。

今日から項目を3つにして、
1週間だけ試してみてください。

今なら、

3つの項目の決め方を
まとめた資料を配っています。

「コメント欄のリンク」
から受け取ってみてください。

## コメント欄に置く文
3つの項目の決め方はこちらから受け取れます↓
〔ここにリンクを入れてください〕
"""

BAD_LONG = """---
種類: 長い投稿
案内の形: コメント欄のリンク
作成日: 2026-12-20
---

## 本文
こんにちは、家計の先生です。今日は家計簿が続かない人のための、最初に見直すべき設定の話を、順に書いていきます。

**ここが大事**です。相談は500人、続いた方は80%、記録は3万件、見直しで2倍、会員は1,200名です。


プロフィールから受け取ってください。
https://example.com/xxx
"""

GOOD_SHORT = """---
種類: 短い投稿
案内の形: なし
作成日: 2026-12-20
---

## 本文
家計簿は、細かいほど続きません。

項目を3つにしたら、毎日1分で終わるようになりました。

続けた人から、お金の流れが見えてきます。
"""

BAD_SHORT = """---
種類: 短い投稿
案内の形: なし
作成日: 2026-12-20
---

## 本文
家計簿は細かくつけるほど続かなくなります。項目を3つにすると毎日1分で終わります。相談に来た300人のうち、8割の方が3か月続くようになりました。食費、決まって出ていくお金、それ以外の3つに分けるだけです。続けた人から、お金の流れが見えてきます。今日から試してください。
"""

ARTICLE_SRC = """# 家計簿は3つでいい

今回は、家計簿の項目の話です。
項目を3つにしたら、記録が1日1分で終わるようになりました。
"""

ARTICLE_BAD = """---
種類: 記事から広げる長文
案内の形: 本文の最後
元の記事: 元.md
作成日: 2026-12-20
---

## 本文
今日のテーマは『家計簿は3つでいい』。

項目を3つにしたら、記録が1日1分で終わるようになりました。
相談に来た方の8割が、3か月で続くようになっています。
一年続けた方は、家計が変わります。

─────────────────

▼理由①：細かいほど止まる

（中身）

それでは、また。

記事の購読はこちらからどうぞ。
"""

WEEK_BAD_HEAD = """---
種類: 1週間分のセット
案内の形: コメント欄のリンク
作成日: 2026-12-20
---
"""


def week_bad() -> str:
    parts = [WEEK_BAD_HEAD]
    for d in range(1, 8):
        parts.append(f"\n## {d}日目 短い投稿1\n家計簿は、細かいほど続きません。\n\n今日は{d}日目の気づきを1つだけ。\n")
        parts.append(f"\n## {d}日目 短い投稿2\n項目を減らすと、見直しが楽になります。\n\n続く形が一番です。\n")
        num = "相談に来た200人と同じく" if d in (1, 2) else "毎朝"
        body = GOOD_LONG.split("## 本文\n", 1)[1].split("\n## コメント欄に置く文")[0]
        body = body.replace("今日から項目を3つにして、", f"今日から{num}で項目を見直して、")
        parts.append(f"\n## {d}日目 長い投稿\n{body}\n")
        parts.append(f"\n## {d}日目 コメント欄に置く文\nこちらから受け取れます↓\n〔ここにリンクを入れてください〕\n")
    return "".join(parts)


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        def run(name, text, extra=None):
            p = Path(tmp) / name / "本文.md"
            p.parent.mkdir()
            p.write_text(text, encoding="utf-8")
            if extra:
                for fn, ft in extra.items():
                    (p.parent / fn).write_text(ft, encoding="utf-8")
            return check(p)

        r = run("good_long", GOOD_LONG)
        c = not r["ng"]
        print(f"  {'○' if c else '×'} よい長い投稿は通過する" + ("" if c else f"：{r['ng']}"))
        ok &= c
        r = run("bad_long", BAD_LONG)
        codes = {e["code"] for e in r["ng"]}
        want = {"書き出し", "改行", "数字", "案内", "NG", "印", "URL"}
        c = want <= codes
        print(f"  {'○' if c else '×'} 悪い長い投稿で {sorted(want)} を見つける" + ("" if c else f"（見つけた：{sorted(codes)}）"))
        ok &= c
        r = run("good_short", GOOD_SHORT)
        c = not r["ng"]
        print(f"  {'○' if c else '×'} よい短い投稿は通過する" + ("" if c else f"：{r['ng']}"))
        ok &= c
        r = run("bad_short", BAD_SHORT)
        codes = {e["code"] for e in r["ng"]}
        c = {"字数", "数字"} <= codes
        print(f"  {'○' if c else '×'} 長すぎる短い投稿で、字数と数字の多さを見つける" + ("" if c else f"（見つけた：{sorted(codes)}）"))
        ok &= c
        r = run("article", ARTICLE_BAD, {"元.md": ARTICLE_SRC})
        msgs = " ".join(e["msg"] for e in r["ng"])
        c = any(e["code"] == "元の記事" for e in r["ng"]) and "8割" in msgs and "3か月" in msgs and "一年" in msgs and "1分" not in msgs
        print(f"  {'○' if c else '×'} 記事から広げる長文で、元の記事に無い数字（8割・3か月・一年）だけを見つける" + ("" if c else f"（{r['ng']}）"))
        ok &= c
        r = run("week", week_bad())
        c = any(e["code"] == "数字" and "200人" in e["msg"] for e in r["ng"])
        print(f"  {'○' if c else '×'} 1週間分で、同じ数字を2日で使ったのを見つける" + ("" if c else f"（{r['ng']}）"))
        ok &= c
    # 頭の「案内の形」と、本文の案内の食い違い（5-E で足した）
    mism = (("本文の最後なのにコメント欄へ案内", GOOD_LONG.replace("案内の形: コメント欄のリンク", "案内の形: 本文の最後").split("## コメント欄に置く文")[0]),
            ("コメント欄のリンクなのにプロフィールへ案内", GOOD_LONG.replace("「コメント欄のリンク」\nから受け取ってみてください。", "プロフィールのリンク\nから受け取ってみてください。")),
            ("なしなのにコメント欄へ案内", GOOD_LONG.replace("案内の形: コメント欄のリンク", "案内の形: なし").split("## コメント欄に置く文")[0]))
    with tempfile.TemporaryDirectory() as tmp2:
        for i, (lb, txt) in enumerate(mism):
            q = Path(tmp2) / f"m{i}" / "本文.md"
            q.parent.mkdir()
            q.write_text(txt, encoding="utf-8")
            r = check(q)
            c = any(e["code"] == "案内" for e in r["ng"])
            print(f"  {'○' if c else '×'} 案内の形と本文の案内の食い違い（{lb}）を見つける")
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
