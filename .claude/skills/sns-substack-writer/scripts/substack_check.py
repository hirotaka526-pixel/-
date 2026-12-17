#!/usr/bin/env python3
"""substack_check.py — Substackの記事・ノート・始める時の設定（本文.md）が、決まった形と決まり事を守っているかを機械で見る。

    python3 scripts/substack_check.py 出力/Substack/…/本文.md
    python3 scripts/substack_check.py 出力/Substack/…/本文.md --json
    python3 scripts/substack_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/03_記事の型.md §8）
    頭（--- の中）：種類（記事（話した音声から）／記事（書き下ろし）／ノート／始める時の設定）・タイトル・作成日
                    話した音声から作った時は 元の文字起こし（作業フォルダからの場所）
    記事：「## タイトル」「## 本文」「## 告知」
    ノート：「## ノート1」「## ノート2」…
    始める時の設定：「## プロフィール」「## ウェルカムメール」「## 概要ページ」

見ること（× が1つでもあれば不通過）
    形        種類・見出し
    数字      元の文字起こしがある時、本文の数字が文字起こしにあるか（話していない数字を足さない）
    話し言葉  「〜で。」で切れる文（音声の名残）・前置きのつなぎ言葉
    NG       references/05_AIっぽさと事故を防ぐ.md §1 の言葉
    印        「**」・「#」の見出し
    設定      プロフィールの4点（何をしている人か・発信・実績・案内先）
    注意（×ではない）：タイトルの句点・名乗りの長さ・章の番号の後の空白・章の区切り・長さ・数え方・文の中の「・」・告知・空欄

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

KINDS = {"記事（話した音声から）": "記事（話した音声から）", "記事(話した音声から)": "記事（話した音声から）", "音声から": "記事（話した音声から）",
         "記事（書き下ろし）": "記事（書き下ろし）", "記事(書き下ろし)": "記事（書き下ろし）", "書き下ろし": "記事（書き下ろし）", "記事": "記事（書き下ろし）",
         "ノート": "ノート", "始める時の設定": "始める時の設定", "設定": "始める時の設定"}
CHAP = re.compile(r"^\s*([❶-❿])(\s?)(.*)$")
BLANK = re.compile(r"〔[^〕]*〕")
NUM = re.compile(r"([0-9][0-9,.]*)\s*(万|億|千)?\s*(円|人|名|件|本|社|倍|%|割|年|ヶ月|か月|カ月|日|週間|時間|分|秒|回|つ|個|通|枚)")
CTA = re.compile(r"(LINEに登録|LINEから受け取|受け取れます|受け取ってください|こちらから|はこちら|↓\s*$)")
NAKAGURO = re.compile(r"[一-龥ぁ-んァ-ヶA-Za-z0-9]・[一-龥ぁ-んァ-ヶA-Za-z0-9]")
KANJI_COUNT = re.compile(r"(ひとつ目|ふたつ目|ひとつめ|ふたつめ)")
# 漢字やかなで書いた期間・数（数字の照らし合わせで漏れる物。テストで「半年」が素通りした）
KANJI_NUM = re.compile(r"(半年|半月|[一二三四五六七八九十数何]+(?:年|か月|ヶ月|カ月|週間|日間)|[数何](?:百|千|万)(?:人|名|件|本|円)?)")

# references/05_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "お話していけたらいいのかなと", "お話していこうと思います", "について話していきます", "ここからが本題です",
    "ちょっと話が変わるんですけど", "じゃあ早速", "順に書いていきます", "最後にまとめます", "今日の話を一文でまとめます",
    "音声を撮っていきたいな", "理由は明白で", "理由は明らかで", "理由はシンプルで", "シンプルな話で", "答えはシンプルで",
    "ここで重要なのは", "ここで重要なのが", "魔法の杖", "第二の脳",
]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def zen2han(s: str) -> str:
    return nfc(s).translate(str.maketrans("０１２３４５６７８９，．％", "0123456789,.%"))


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


def find_transcript(spec: str, here: Path) -> Path | None:
    if not spec:
        return None
    p = Path(spec).expanduser()
    cands = [p] if p.is_absolute() else [Path.cwd() / p] + [b / p for b in [here.parent, *here.parents][:6]]
    for c in cands:
        if c.is_file():
            return c
    return None


def numbers(text: str) -> list[tuple[str, str]]:
    out = []
    for m in NUM.finditer(zen2han(text)):
        digits = m.group(1).replace(",", "").rstrip(".")
        out.append((digits, m.group(0)))
    return out


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = KINDS.get(meta.get("種類", ""), "")
    info["種類"] = kind or None
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。記事（話した音声から）／記事（書き下ろし）／ノート／始める時の設定 のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")

    texts_to_scan: list[tuple[str, str]] = []

    if kind.startswith("記事"):
        body = get(secs, "本文")
        title = get(secs, "タイトル") or meta.get("タイトル", "")
        notice = get(secs, "告知")
        if body is None or not body.strip():
            bad("形", "「## 本文」が無いか空です")
            body = ""
        title = (title or "").strip().splitlines()[0] if (title or "").strip() else ""
        info["タイトル"] = {"文": title, "字数": len(title)}
        if not title:
            bad("形", "タイトルがありません（「## タイトル」か頭の「タイトル」）")
        else:
            if title.endswith("。"):
                warn.append("タイトルの最後に句点があります（おさるの清書ではSubstackのタイトルは句点で終えない）")
            if len(title) > 60:
                warn.append(f"タイトルが{len(title)}字です（おさるの34回分は中央 約37字・長くて40字台）")
        lines = [ln for ln in body.splitlines() if ln.strip()]
        if lines:
            first = lines[0].strip()
            if len(first) > 30 or re.match(r"^(こんにちは|こんばんは|おはようございます)", first):
                warn.append(f"名乗りが長いか、あいさつから入っています（「{first[:20]}…」）。おさるの清書は「〇〇です。」の1行")
        chaps = [CHAP.match(ln) for ln in body.splitlines()]
        chaps = [c for c in chaps if c]
        info["章の数"] = len(chaps)
        if not chaps:
            warn.append("章の番号（❶❷…）がありません。おさるの記事は4〜9章")
        elif len(chaps) > 12:
            warn.append(f"章が{len(chaps)}あります。話の柱をまとめられないか見てください")
        for c in chaps:
            if c.group(2):
                warn.append(f"章の番号の後に空白があります（「{c.group(0).strip()[:16]}」）。おさるの清書は空白なし")
            if c.group(3).rstrip().endswith("。"):
                warn.append(f"章の名前に句点があります（「{c.group(0).strip()[:16]}」）")
        if len(chaps) >= 2 and not re.search(r"^==\s*$", body, flags=re.M):
            warn.append("章の間に「==」の区切りがありません（おさるの清書の形）")
        chars = len(re.sub(r"\s", "", body))
        info["本文の字数"] = chars
        if chars < 800:
            warn.append(f"本文が{chars}字です。話の柱が書き切れているか見てください（おさるの記事は中央 約3,050字）")
        elif chars > 8000:
            warn.append(f"本文が{chars}字です。話した量より長くなっていないか見てください")
        for ln in body.splitlines():
            if CTA.search(ln) and notice is not None:
                warn.append(f"本文の中に案内らしい行があります（告知は最後に1つ）：「{ln.strip()[:24]}」")
                break
        if notice is None:
            warn.append("「## 告知」がありません（案内なしと決めた時はこのままでよい）")
        elif re.search(r"(Substack|サブスタ)", notice) and "購読" in notice:
            warn.append("告知で購読を勧めています。Substackで読んでいる人はもう購読しているので、次の行き先（LINEなど）にする形もあります")
        extra = [(n, t) for n, t in secs if not n.startswith(("タイトル", "本文", "告知"))]
        for n, _ in extra:
            bad("形", f"記事に「## {n}」の見出しがあります。使う見出しは「## タイトル」「## 本文」「## 告知」だけ。章は ❶❷… の行で書きます")
        texts_to_scan = [("タイトル", title), ("本文", body)] + ([("告知", notice)] if notice else []) + extra
        body_all = body + "\n" + "\n".join(t for _, t in extra)

        # ---- 文字起こしとの照らし合わせ ----
        spec = meta.get("元の文字起こし", "")
        tr = find_transcript(spec, path)
        if kind == "記事（話した音声から）":
            if not spec:
                warn.append("話した音声から作った記事なのに、頭に「元の文字起こし」がありません。数字を照らせません")
            elif tr is None:
                bad("数字", f"頭の「元の文字起こし」（{spec}）が見つかりません。場所を直してください")
        if tr is not None:
            ttext = zen2han(tr.read_text(encoding="utf-8", errors="replace"))
            tnorm = ttext.replace(",", "")
            tchars = len(re.sub(r"\s", "", ttext))
            info["文字起こしの字数"] = tchars
            if tchars:
                ratio = round(chars / tchars, 2)
                info["記事÷文字起こし"] = ratio
                if ratio > 1.0:
                    warn.append(f"記事が文字起こしより長くなっています（{ratio}倍）。話していないことを足していないか見てください")
            missing = []
            for digits, shown in numbers(title + "\n" + body_all):
                if not re.search(r"(?<![0-9])" + re.escape(digits) + r"(?![0-9])", tnorm):
                    missing.append(shown)
            for m in KANJI_NUM.finditer(title + "\n" + body_all):
                if m.group(1) not in ttext:
                    missing.append(m.group(1))
            info["文字起こしに無い数字"] = missing
            for s in dict.fromkeys(missing):
                bad("数字", f"文字起こしに無い数字があります：「{s}」。話した数字に戻すか、使う人に確かめて〔 〕で空けてください")
    elif kind == "ノート":
        notes = [(n, t) for n, t in secs if n.startswith("ノート")]
        info["ノートの数"] = len(notes)
        if not notes:
            bad("形", "「## ノート1」の見出しが見つかりません")
        for n, t in notes:
            c = len(re.sub(r"\s", "", t))
            if c == 0:
                bad("形", f"{n}が空です")
            elif c > 140:
                warn.append(f"{n}が{c}字です。おさるの説明ではノートは140字以内の軽い投稿")
        texts_to_scan = notes
    else:
        prof = get(secs, "プロフィール")
        if prof is None:
            bad("設定", "「## プロフィール」がありません")
        else:
            for label, pat in (("何をしている人か", r"何をしている"), ("どんな発信か", r"発信"), ("実績", r"実績"), ("案内先", r"案内|誘導")):
                if not re.search(pat, prof):
                    bad("設定", f"プロフィールに「{label}」がありません（おさるの4点セット：何をしている人か・発信・実績・案内先）")
        for need in ("ウェルカムメール", "概要ページ"):
            if get(secs, need) is None:
                bad("設定", f"「## {need}」がありません")
        texts_to_scan = [(n, t) for n, t in secs]

    # ---- 話し言葉の名残・NG・印 ----
    for name, t in texts_to_scan:
        for i, ln in enumerate((t or "").splitlines(), 1):
            s = nfc(ln)
            for w in NG_WORDS:
                if w in s:
                    bad("NG", f"{name} {i}行目：避ける言葉・前置き「{w}」（references/05 §1）")
            for sent in re.findall(r"[^。]*。", s):
                if sent.endswith("で。") and not sent.endswith("ので。") and len(sent) > 4:
                    bad("話し言葉", f"{name} {i}行目：「〜で。」で切れる文があります（「…{sent[-14:]}」）。言い切りの形にしてください")
            if "**" in ln:
                bad("印", f"{name} {i}行目：「**」の印が残っています")
            if re.match(r"^\s*#{1,6}\s", ln):
                bad("印", f"{name} {i}行目：「#」の見出しがあります。章は ❶❷… の行で書きます")
            if re.search(r"[“”]", ln) or re.search(r"\"[^\"]+\"", ln):
                warn.append(f"{name} {i}行目：強めるための “ ” があります。『』にするか外す")
            if KANJI_COUNT.search(s):
                warn.append(f"{name} {i}行目：「ひとつ目／ふたつ目」は「1つ目／2つ目」に（おさるの清書の決まり。使う人の 03 に決まりがあればそちら）")
            if NAKAGURO.search(s) and not s.strip().startswith("・"):
                warn.append(f"{name} {i}行目：文の中に「・」があります。並べる時は「、」でつなぐか、行頭の「・」の箇条書きに")
    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" Substackの下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    inf = res["info"]
    if inf.get("タイトル"):
        print(f"  タイトル：{inf['タイトル']['字数']}字「{inf['タイトル']['文'][:30]}」")
    for k in ("本文の字数", "章の数", "文字起こしの字数", "記事÷文字起こし", "ノートの数"):
        if k in inf:
            print(f"  {k}：{inf[k]}")
    if res["ng"]:
        print("\n ▼ ×（直してから、もう一度このコマンドを実行）")
        for e in res["ng"]:
            print(f"   × [{e['code']}] {e['msg']}")
    if res["warn"]:
        print("\n ▼ 注意（×ではない。見て判断する）")
        for w in dict.fromkeys(res["warn"]):
            print(f"   △ {w}")
    print("\n" + line)
    print(" 不通過。×を直してください。" if res["ng"] else " 通過。形と決まり事は守れています。中身（話した中身との一致・口調）は selfcheck で見てください。")
    print(line)


TRANSCRIPT = """えーっと、こんにちは。今日は家計簿の話をしようかなと思います。
家計簿が続かない人って、項目を最初に20個とか作っちゃうんですよね。
僕も最初そうで。3日でやめました。
で、項目を3つにしたら、1回の入力が30秒で終わるようになって、そこから半年続いてます。
"""

GOOD = """---
種類: 記事（話した音声から）
タイトル: 家計簿は項目を減らした人から続く。3つに絞る理由
元の文字起こし: transcript.txt
作成日: 2026-12-20
---

## タイトル
家計簿は項目を減らした人から続く。3つに絞る理由

## 本文
〇〇です。

今回は、家計簿が続かない理由をお話しします。

==

❶最初に項目を作りすぎる

家計簿が続かない人は、項目を最初に20個ほど作ってしまうんですよね。
僕も最初はそうで、3日でやめました。

==

❷3つに絞る

項目を3つにしたら、1回の入力が30秒で終わるようになりました。
そこから半年続いています。

ありがとうございました。

## 告知
【告知です！】
項目の決め方は〔ここに案内の名前を入れてください〕で受け取れます。
"""

BAD = """---
種類: 記事（話した音声から）
タイトル: 家計簿の話。
元の文字起こし: transcript.txt
作成日: 2026-12-20
---

## タイトル
家計簿の話。

## 本文
こんにちは、今日は家計簿について話していきます。よろしくお願いします。

### 1. 項目
**ここが大事**です。項目は5つにすると3ヶ月続くというところで。
順に書いていきます。

## 告知
【告知です！】
"""

SETTING_BAD = """---
種類: 始める時の設定
作成日: 2026-12-20
---

## プロフィール
・何をしている人か：家計の見直しを教えています
・どんな発信をしているか：続く家計簿のやり方

## ウェルカムメール
購読ありがとうございます。
"""


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "transcript.txt").write_text(TRANSCRIPT, encoding="utf-8")
        g = base / "good" / "本文.md"
        g.parent.mkdir()
        g.write_text(GOOD, encoding="utf-8")
        r = check(g)
        c1 = not r["ng"]
        print(f"  {'○' if c1 else '×'} よい見本は通過する（文字起こしの数字だけを使っている）" + ("" if c1 else f"：{r['ng']}"))
        ok &= c1
        b = base / "bad" / "本文.md"
        b.parent.mkdir()
        b.write_text(BAD, encoding="utf-8")
        r = check(b)
        codes = {e["code"] for e in r["ng"]}
        want = {"数字", "話し言葉", "NG", "印"}
        c2 = want <= codes
        print(f"  {'○' if c2 else '×'} 悪い見本で {sorted(want)} を見つける" + ("" if c2 else f"（見つけた：{sorted(codes)}）"))
        ok &= c2
        k = base / "kanji" / "本文.md"
        k.parent.mkdir()
        k.write_text(GOOD.replace("そこから半年続いています。", "そこから半年続いています。\n一年続けた人は、家計が変わります。"), encoding="utf-8")
        r = check(k)
        ck = any(e["code"] == "数字" and "一年" in e["msg"] for e in r["ng"]) and not any("半年" in e["msg"] for e in r["ng"])
        print(f"  {'○' if ck else '×'} 漢字で書いた期間（一年）が文字起こしに無いのを見つけ、話した「半年」は通す" + ("" if ck else f"（{r['ng']}）"))
        ok &= ck
        s = base / "setting" / "本文.md"
        s.parent.mkdir()
        s.write_text(SETTING_BAD, encoding="utf-8")
        r = check(s)
        msgs = " ".join(e["msg"] for e in r["ng"])
        c3 = ("実績" in msgs) and ("案内先" in msgs) and ("概要ページ" in msgs)
        print(f"  {'○' if c3 else '×'} 始める時の設定で、プロフィールの抜け（実績・案内先）と概要ページの抜けを見つける")
        ok &= c3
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
