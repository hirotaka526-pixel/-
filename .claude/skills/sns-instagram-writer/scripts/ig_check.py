#!/usr/bin/env python3
"""ig_check.py — Instagram の下書き（本文.md）が、決まった形・長さ・決まり事を守っているかを機械で見る。

    python3 scripts/ig_check.py 出力/Instagram/…/本文.md
    python3 scripts/ig_check.py 出力/Instagram/…/本文.md --json
    python3 scripts/ig_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/01_4つの出し方.md §5）
    頭（--- の中）：種類（フィード／ストーリーズ／ローンチ／プロフィール）・案内の形・作成日
                    フィードは 枚数、ストーリーズは 形（短文／長文／続き物／やりとり）も
                    案内の形＝キーワードでDM／プロフィールのリンク／ストーリーズのリンク／ハイライト／保存・フォロー／なし
    本文：フィード      「## 1枚目」〜「## N枚目」と「## キャプション」
          ストーリーズ  「## 1枚目」〜（1枚＝ストーリーズの1画面）
          ローンチ      「## 1本目（13日前）」のように、1本＝1画面。見出しに いつ出すか を書く
          プロフィール  「## 名前欄」「## 自己紹介」「## リンク」「## ハイライト」「## 固定投稿」
          キーワードでDM の時は「## 配る物」（DMで届く文と、配る物の本体）
          画面に載せない指示は（ ）で始まる行に書く：（背景：…）（スタンプ：アンケート／位置：右下）

見ること（× が1つでもあれば不通過）
    形      種類・案内の形・見出し・枚数の上限（カルーセル20枚・固定投稿3つ）
    長さ    自己紹介150字・名前欄30字・キャプション2,200字（公式の上限）。1枚の文字の量は注意だけ
    案内    キーワードでDM の時は 合言葉の行・「## 配る物」・合言葉がそろっているか
    数字    ローンチの実況の数（〇名突破 など）を、実数が無いのに書いていないか
    リンク  画像に載せる文字に URL が無いか（画像の中のリンクは押せない）
    タグ    ハッシュタグが5個まで（公式の上限）
    NG     references/09_AIっぽさと事故を防ぐ.md §1 の言葉
    印      「**」が残っていないか
    空欄    〔 〕の数（×にはしない。⑤で使う人に聞く一覧になる）

終了コード  0 = 通過 ／ 1 = 不通過 ／ 2 = 使い方の誤り
"""
from __future__ import annotations

import argparse
import json
import re
import statistics as st
import sys
import tempfile
import unicodedata
from pathlib import Path

KINDS = {"フィード": "フィード", "カルーセル": "フィード", "ストーリーズ": "ストーリーズ", "ストーリー": "ストーリーズ",
         "ローンチ": "ローンチ", "ストーリーローンチ": "ローンチ", "告知": "ローンチ",
         "プロフィール": "プロフィール", "ハイライト": "プロフィール", "固定投稿": "プロフィール"}
CTA_KINDS = ("キーワードでDM", "プロフィールのリンク", "ストーリーズのリンク", "ハイライト", "保存・フォロー", "なし")
STORY_FORMS = ("短文", "長文", "続き物", "やりとり")

# 公式の上限（2026-10-20 に確かめた。アプリの更新で変わることがある → references/10 §1）
CAROUSEL_MAX, PINNED_MAX, BIO_MAX, NAME_MAX, CAPTION_MAX, TAG_MAX = 20, 3, 150, 30, 2200, 5
# おさる（とおさるAIチーム）の実物の目安（references/08）。超えても × にはしない
FEED_PAGES_HINT = 10
PAGE_CHARS_WARN = 150
SERIES_FRAME_WARN, SERIES_FIRST_WARN = 120, 60
SHORT_WARN, LONG_MIN, LONG_WARN = 150, 300, 1500
HIGHLIGHT_HINT = 5

BLANK = re.compile(r"〔[^〕]*〕")
DIRECTION = re.compile(r"^\s*[（(]")
URL = re.compile(r"https?://|www\.|\.com/|\.jp/|lin\.ee|bit\.ly", re.I)
KEYWORD = re.compile(r"[『「]([^』」]{1,15})[』」]\s*(?:と|を)?\s*(?:コメント|送って|送る|DM)")
CTA = re.compile(r"(コメント|送って|送ると|DMで|DMに|プロフィール|リンク|ハイライト|保存|フォロー|登録|受け取|タップ|予約)")
LIVE_COUNT = re.compile(r"[0-9０-９][0-9０-９,，]*\s*(?:名|人)\s*(?:突破|超え|を超え|以上|達成|満席)|残り\s*[0-9０-９][0-9０-９,，]*\s*(?:名|人|枠|席)")
HASHTAG = re.compile(r"(?:^|\s)[#＃][^\s#＃]+")
# 案内の形ごとに、フィードの最後の枚（誘導）に要る言葉
CTA_WORD = {"キーワードでDM": r"コメント|送って|送ると|DM", "プロフィールのリンク": r"プロフィール",
            "ストーリーズのリンク": r"ストーリーズ", "ハイライト": r"ハイライト", "保存・フォロー": r"保存|フォロー"}

# references/09_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "シンプルな話で", "理由はシンプルで", "答えはシンプルで", "じゃあ何をやればいいか", "順番に語ります",
    "落とし穴を語ります", "完全に逆です", "結局これに尽きます", "全部一緒です", "してきた立場で書きます",
    "5年後の景色が決まります", "ここで決定的に分かれます", "ここで運命が分かれます", "効く構造", "という構造",
    "効く場所", "魔法の杖", "第二の脳", "AIに神頼み", "デジタル職人", "デジタル領域の作り手", "情報技術の専門家",
    "世界標準の会話術", "業界の8割が", "業界の発信者の多くが", "圧倒的に", "桁違いに", "時代に個人は",
    "考えが浅すぎ", "舐めすぎ", "が誤解してます", "これは構造的に", "これは妄想じゃなくて",
    "いかがでしたか", "知らないと損",
]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def chars(t: str) -> int:
    return len(re.sub(r"\s", "", t or ""))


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


def shown(text: str) -> list[str]:
    """画面（画像）に載る行だけ。（ ）の指示・見出し・区切り・空欄だけの行は除く。"""
    return [ln.strip() for ln in (text or "").splitlines()
            if ln.strip() and not ln.strip().startswith("#") and not DIRECTION.match(ln.strip())
            and not re.fullmatch(r"[-ー─━=＝]{3,}", ln.strip())
            and not re.fullmatch(r"〔[^〕]*〕", ln.strip())]


def directions(text: str) -> list[str]:
    return [ln.strip() for ln in (text or "").splitlines() if DIRECTION.match(ln.strip() or "x")]


def pages(secs, unit="枚目"):
    out = []
    for n, t in secs:
        m = re.match(rf"^([0-9０-９]+)\s*{unit}", n)
        if m:
            out.append((int(unicodedata.normalize("NFKC", m.group(1))), n, t))
    return out


def items(text: str) -> list[str]:
    return [ln for ln in (text or "").splitlines() if re.match(r"^\s*(?:[-*・]\s+|###\s+|[0-9０-９]+[.．)）]\s*)", ln)]


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = next((v for k, v in KINDS.items() if k == meta.get("種類", "").strip()), "") or \
        next((v for k, v in KINDS.items() if k in meta.get("種類", "")), "")
    info["種類"] = kind or None
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。フィード／ストーリーズ／ローンチ／プロフィール のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    cta = next((c for c in CTA_KINDS if c in meta.get("案内の形", "")), "")
    info["案内の形"] = cta or None
    if not cta and kind != "プロフィール":
        bad("形", "頭の「案内の形」が読めません。" + "／".join(CTA_KINDS) + " のどれかにしてください")
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")

    screen_text: list[tuple[str, list[str]]] = []   # 画像に載る文字（URL と NG を見る）

    # ---------------- フィード
    if kind == "フィード":
        ps = pages(secs)
        info["枚数"] = len(ps)
        if not ps:
            bad("形", "「## 1枚目」〜「## N枚目」がありません")
        if len(ps) > CAROUSEL_MAX:
            bad("形", f"{len(ps)}枚あります。カルーセルは{CAROUSEL_MAX}枚までです（公式の上限）")
        nums = [p[0] for p in ps]
        if nums and nums != list(range(1, len(nums) + 1)):
            warn.append(f"枚の番号が1から順に並んでいません：{nums}")
        m = re.search(r"\d+", meta.get("枚数", ""))
        if m and ps and int(m.group()) != len(ps):
            bad("形", f"頭の「枚数」は{m.group()}枚、本文は{len(ps)}枚です。どちらかに合わせてください")
        if ps and 1 < len(ps) < 5:
            warn.append(f"{len(ps)}枚です。おさるの講座の目安は{FEED_PAGES_HINT}枚（長く見てもらうため）。"
                        "中身が足りないなら項目を足す。水増しはしない")
        for no, name, t in ps:
            lines = shown(t)
            screen_text.append((name, lines))
            c = chars("".join(lines))
            if c == 0:
                bad("形", f"{name}に、画像に載せる文字がありません（指示だけの枚にしない）")
            elif c > PAGE_CHARS_WARN:
                warn.append(f"{name}の文字が{c}字です。スマホで読み切れる量か、1枚に言うことが1つかを目で見てください")
            if not directions(t):
                warn.append(f"{name}に（背景：…）（図：…）のような画像の指示がありません")
        if ps:
            first = shown(ps[0][2])
            if first:
                info["1枚目"] = {"文": first[0], "字数": len(first[0])}
                if len(first[0]) > 30:
                    warn.append(f"1枚目の1行目が{len(first[0])}字です。一覧で目に入るのは短い言葉です（02 §2）")
        cap = get(secs, "キャプション")
        if cap is None:
            bad("形", "「## キャプション」がありません")
            cap = ""
        info["キャプション"] = {"字数": len(cap.strip())}
        if len(cap.strip()) > CAPTION_MAX:
            bad("長さ", f"キャプションが{len(cap.strip())}字です（{CAPTION_MAX}字まで。公式の上限）")
        tags = HASHTAG.findall(cap)
        info["ハッシュタグ"] = len(tags)
        if len(tags) > TAG_MAX:
            bad("タグ", f"ハッシュタグが{len(tags)}個あります（{TAG_MAX}個まで。公式の上限）")
        if URL.search(cap):
            warn.append("キャプションに URL があります。キャプションのリンクは押せません。プロフィールのリンクへ案内します")
        if cta and cta != "なし" and ps:
            last = "\n".join(shown(ps[-1][2]))
            tail = last + "\n" + cap
            if not CTA.search(tail):
                bad("案内", f"案内の形が{cta}なのに、最後の枚にもキャプションにも案内の言葉がありません（並びの最後は「誘導」）")
            elif CTA_WORD.get(cta) and not re.search(CTA_WORD[cta], last):
                bad("案内", f"案内の形が{cta}なのに、最後の枚（誘導）がその案内になっていません：「{last[:30]}」。"
                           "案内は1つにそろえます（最後の枚とキャプションで別の案内にしない）")

    # ---------------- ストーリーズ
    if kind == "ストーリーズ":
        form = next((f for f in STORY_FORMS if f in meta.get("形", "")), "")
        info["形"] = form or None
        if not form:
            bad("形", "頭の「形」が読めません。短文／長文／続き物／やりとり のどれかにしてください")
        ps = pages(secs)
        info["枚数"] = len(ps)
        if not ps:
            bad("形", "「## 1枚目」がありません（1枚＝ストーリーズの1画面）")
        counts = []
        for no, name, t in ps:
            lines = shown(t)
            screen_text.append((name, lines))
            counts.append(chars("".join(lines)))
            if not any("背景" in d for d in directions(t)):
                warn.append(f"{name}に（背景：…）の指示がありません（文字だけなら「黒い背景に白い文字」と書く）")
        info["1枚の字数"] = counts
        if form == "短文":
            if len(ps) > 1:
                warn.append(f"短文なのに{len(ps)}枚あります。短文は1枚で言い切る形です")
            if counts and counts[0] > SHORT_WARN:
                warn.append(f"短文が{counts[0]}字です。おさるの2026年の短文は100〜140字ほど。長いなら長文にします")
        if form == "長文":
            if counts and max(counts) < LONG_MIN:
                warn.append(f"長文なのに、いちばん長い枚が{max(counts)}字です。短文か続き物の形かを見直してください")
            if counts and max(counts) > LONG_WARN:
                warn.append(f"1枚が{max(counts)}字です。おさるの1枚の長文でも長くて1,430字でした。2枚に分けるかを見てください")
        if form == "続き物":
            if ps and not 3 <= len(ps) <= 5:
                warn.append(f"続き物が{len(ps)}枚です。目安は3〜4枚（フック → 共感の深掘り → 答え → 案内）")
            for (no, name, t), c in zip(ps, counts):
                if c > SERIES_FRAME_WARN:
                    warn.append(f"{name}が{c}字です。続き物の1枚の目安は80〜100字")
            if counts and counts[0] > SERIES_FIRST_WARN:
                warn.append(f"1枚目が{counts[0]}字です。続き物の1枚目は短い言葉で止める形です（2025年の実物の中央は54字）")
        if form == "やりとり":
            st_lines = [d for _, _, t in ps for d in directions(t) if "スタンプ" in d]
            if not st_lines:
                bad("形", "やりとりの形なのに、（スタンプ：質問／アンケート／クイズ… 位置：右下）の指示がありません")
            for d in st_lines:
                if re.search(r"位置[:：]\s*(?:上|左上|右上|真ん中の上)", d):
                    warn.append(f"スタンプが上にあります：{d}。押してもらうスタンプは右下に置きます（08 §3）")
        if ps:
            last = "\n".join(shown(ps[-1][2]))
            n_cta = sum(1 for _, _, t in ps if CTA.search("\n".join(shown(t))))
            if cta == "なし" and n_cta:
                warn.append("案内の形が「なし」なのに、案内らしい言葉がある枚があります（価値を渡す日は売らない）")
            if cta and cta not in ("なし", "キーワードでDM") and not CTA.search(last) and \
                    not any(re.search(r"リンク|スタンプ", d) for d in directions(ps[-1][2])):
                warn.append(f"案内の形が{cta}なのに、最後の枚に案内（またはリンクのスタンプの指示）がありません")

    # ---------------- ローンチ
    if kind == "ローンチ":
        ps = pages(secs, unit="本目")
        info["本数"] = len(ps)
        if len(ps) < 5:
            bad("形", f"「## 1本目（13日前）」の形の見出しが{len(ps)}本です。ローンチは前・最中・後の並びで作ります")
        when = []
        for no, name, t in ps:
            lines = shown(t)
            screen_text.append((name, lines))
            m = re.search(r"[（(]([^）)]*)[）)]", name)
            when.append(m.group(1) if m else "")
            if not m or not re.search(r"日前|前日|当日|日目|日後|翌日|最終日|締切|開始|中", m.group(1)):
                warn.append(f"{name}の見出しに、いつ出すか（〇日前・当日・最終日・翌日 など）がありません")
        joined = " ".join(when)
        for need, label in ((r"日前", "前の予告（〇日前）"), (r"当日|開始", "募集の開始（当日）"),
                            (r"最終日|締切", "最終日"), (r"翌日|日後|後", "終わった後のお礼・報告")):
            if ps and not re.search(need, joined):
                warn.append(f"並びに「{label}」がありません（05 §1）")
        per_day: dict = {}
        for w in when:
            per_day[w] = per_day.get(w, 0) + 1
        many = {k: v for k, v in per_day.items() if k and v > 4}
        if many:
            warn.append(f"1日に5本以上の日があります：{many}。2023年のおさるのローンチは1日1本が基本・多い日で4本")
        if "あり" not in meta.get("実数", ""):
            for no, name, t in ps:
                for ln in shown(t):
                    for m in LIVE_COUNT.finditer(BLANK.sub("", ln)):
                        bad("数字", f"{name}：「{m.group(0)}」— 実況の数は、その日の実際の数だけ。"
                                   "下書きでは〔ここにその日の申込数〕と空けます（実数を入れた時は頭に「実数: あり」）")

    # ---------------- プロフィール
    if kind == "プロフィール":
        name = get(secs, "名前欄")
        bio = get(secs, "自己紹介")
        link = get(secs, "リンク")
        hl = get(secs, "ハイライト")
        pin = get(secs, "固定投稿")
        for label, v in (("名前欄", name), ("自己紹介", bio), ("リンク", link)):
            if v is None:
                bad("形", f"「## {label}」がありません")
        if name is not None:
            n = chars(BLANK.sub("", "".join(shown(name))))
            info["名前欄"] = n
            if n > NAME_MAX:
                bad("長さ", f"名前欄が{n}字です（{NAME_MAX}字まで。公式の上限）")
        if bio is not None:
            b = len("\n".join(shown(bio)))
            info["自己紹介"] = b
            if b > BIO_MAX:
                bad("長さ", f"自己紹介が{b}字です（改行も入れて{BIO_MAX}字まで。公式の上限）")
            screen_text.append(("自己紹介", shown(bio)))
        if link is not None and not shown(link) and not BLANK.search(link):
            bad("案内", "「## リンク」が空です。プロフィールのリンク（LINE など）は売上につながる入口なので必ず置きます")
        if hl is not None:
            hs = items(hl)
            info["ハイライト"] = len(hs)
            if len(hs) < HIGHLIGHT_HINT:
                warn.append(f"ハイライトが{len(hs)}つです。おさるの講座の目安は5つ以上")
            if hs and not re.search(r"実績|声|事例|対談|特典|プレゼント|受け取", hl):
                warn.append("ハイライトに「実績・お客さんの声」と「特典」が見当たりません（最低限の2つ・07 §2）")
        else:
            warn.append("「## ハイライト」がありません（作らない時は、理由を書きます）")
        if pin is not None:
            pn = items(pin)
            info["固定投稿"] = len(pn)
            if len(pn) > PINNED_MAX:
                bad("形", f"固定投稿が{len(pn)}つあります（{PINNED_MAX}つまで。公式の上限）")

    # ---------------- キーワードでDM（全種類）
    gift = get(secs, "配る物")
    all_text = "\n".join("\n".join(t) for _, t in screen_text) + "\n" + (get(secs, "キャプション") or "")
    kws = sorted(set(KEYWORD.findall(all_text)))
    info["合言葉"] = kws
    if cta == "キーワードでDM":
        if not kws:
            bad("案内", "キーワードでDM なのに、「『〇〇』とコメント」「『〇〇』と送って」の合言葉の行がありません")
        if len(kws) > 1 and "使い分け" not in meta.get("合言葉", ""):
            bad("案内", f"合言葉が{len(kws)}種類あります：{kws}。1つにそろえます（経路で分ける時だけ、頭に「合言葉: 使い分け」）")
        if gift is None or chars(gift) < 100:
            bad("案内", "キーワードでDM なのに、「## 配る物」（DMで届く文と配る物の本体）が無いか薄すぎます。配る物が無いなら案内の形を変えます")
    elif gift is not None and cta:
        warn.append(f"案内の形が{cta}なのに「## 配る物」があります。配るならキーワードでDM にします")

    # ---------------- 画像の中の URL・NG・印・空欄
    for name, lines in screen_text:
        for ln in lines:
            if URL.search(ln):
                bad("リンク", f"{name}：画像に載せる文字に URL があります（画像の中のリンクは押せません）：{ln[:30]}")
    for name, t in secs:
        for i, ln in enumerate(t.splitlines(), 1):
            for w in NG_WORDS:
                if w in nfc(ln):
                    bad("NG", f"{name} {i}行目：避ける言葉「{w}」（references/09 §1）")
            if "**" in ln:
                bad("印", f"{name} {i}行目：「**」の印が残っています（画像にも投稿文にも記号のまま出ます）")
    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" Instagram の下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    inf = res["info"]
    for k in ("案内の形", "形", "枚数", "本数", "1枚目", "1枚の字数", "キャプション", "ハッシュタグ",
              "名前欄", "自己紹介", "ハイライト", "固定投稿", "合言葉"):
        if inf.get(k) not in (None, [], ""):
            print(f"  {k}：{json.dumps(inf[k], ensure_ascii=False)}")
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


GOOD_FEED = """---
種類: フィード
枚数: 5
案内の形: 保存・フォロー
作成日: 2026-12-20
---

## 1枚目
家計簿が続かない人へ
（背景：テンプレの表紙・題を大きく）

## 2枚目
毎日つけようとして
3日で止まっていませんか
（背景：テンプレの本文の枚）

## 3枚目
項目は3つだけ
食費・固定費・それ以外
（図：3つの箱）

## 4枚目
まとめ
項目を減らす・夜につける・週1で合計だけ見る
（背景：まとめの枚）

## 5枚目
あとで見返すなら保存
ほかの投稿はプロフィールから
（背景：案内の枚）

## キャプション
家計簿が続かない人がまず減らす物
項目の数を減らすと、つける時間が短くなります
"""

BAD_FEED = """---
種類: フィード
枚数: 3
案内の形: キーワードでDM
作成日: 2026-12-20
---

## 1枚目
こんにちは、今日は家計簿が続かない人のための最初に見直す設定の話をします
https://example.com/form
（背景：表紙）

## 2枚目
シンプルな話で、項目が多すぎるだけです
**ここが大事**

## キャプション
#家計簿 #節約 #貯金 #お金 #家計 #主婦
"""

GOOD_STORY = """---
種類: ストーリーズ
形: 続き物
案内の形: プロフィールのリンク
作成日: 2026-12-20
---

## 1枚目
家計簿、何日続きましたか
（背景：手元の写真）

## 2枚目
毎日つけようとして止まる人が多いです
理由は、項目が多すぎることです
（背景：黒い背景に白い文字）

## 3枚目
項目は3つでいい
食費・固定費・それ以外
（背景：黒い背景に白い文字）

## 4枚目
項目の決め方はプロフィールのリンクから
（背景：手元の写真）（スタンプ：リンク／位置：右下）
"""

BAD_STORY = """---
種類: ストーリーズ
形: やりとり
案内の形: キーワードでDM
作成日: 2026-12-20
---

## 1枚目
どれが気になりますか
（背景：黒）
"""

BAD_LAUNCH = """---
種類: ローンチ
案内の形: キーワードでDM
作成日: 2026-12-20
---

## 1本目（7日前）
説明会をやります

## 2本目（当日）
『家計』とコメントで予約フォームが届きます

## 3本目（当日）
1,200名突破しました
『家計簿』とコメントで予約

## 4本目（最終日）
残り30名です

## 5本目（翌日）
ありがとうございました
"""

BAD_PROFILE = """---
種類: プロフィール
作成日: 2026-12-20
---

## 名前欄
家計簿の先生｜共働き夫婦の家計を立て直す人｜毎日つけなくていい家計簿

## 自己紹介
共働き夫婦の家計を、毎日つけなくていい家計簿で立て直しています。項目は3つだけ。夜に1回、週に1回合計を見るだけで続きます。これまでの相談の内容はハイライトにまとめました。家計の見直しの相談はリンクから。毎週の家計のコツはストーリーズで出しています。

## リンク

## 固定投稿
- 1つ目
- 2つ目
- 3つ目
- 4つ目
"""


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        def run(name, text):
            p = Path(tmp) / name / "本文.md"
            p.parent.mkdir()
            p.write_text(text, encoding="utf-8")
            return check(p)

        for label, text in (("フィード", GOOD_FEED), ("ストーリーズ（続き物）", GOOD_STORY)):
            r = run("good_" + label, text)
            c = not r["ng"]
            print(f"  {'○' if c else '×'} よい見本（{label}）は通過する" + ("" if c else f"：{r['ng']}"))
            ok &= c
        cases = (
            ("フィード", BAD_FEED, {"リンク", "NG", "印", "タグ", "案内", "形"}),
            ("ストーリーズ", BAD_STORY, {"形", "案内"}),
            ("ローンチ", BAD_LAUNCH, {"数字", "案内"}),
            ("プロフィール", BAD_PROFILE, {"長さ", "案内", "形"}),
        )
        mismatch = GOOD_FEED.replace("案内の形: 保存・フォロー", "案内の形: プロフィールのリンク").replace("ほかの投稿はプロフィールから\n", "")
        cases = cases + (("フィード・最後の枚と案内の形が違う", mismatch, {"案内"}),)
        for label, text, want in cases:
            r = run("bad_" + label, text)
            codes = {e["code"] for e in r["ng"]}
            c = want <= codes
            print(f"  {'○' if c else '×'} 悪い見本（{label}）で {sorted(want)} を見つける" + ("" if c else f"（見つけた：{sorted(codes)}）"))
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
