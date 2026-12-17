#!/usr/bin/env python3
"""yt_check.py — YouTube の企画案・台本一式（本文.md）が、決まった形・長さ・決まり事を守っているかを機械で見る。

    python3 scripts/yt_check.py 出力/YouTube/…/本文.md
    python3 scripts/yt_check.py 出力/YouTube/…/本文.md --json
    python3 scripts/yt_check.py 出力/YouTube/…/本文.md --chapters   # 台本の章から、チャプターの時刻の目安を出す
    python3 scripts/yt_check.py --selftest                          # わざと悪い見本を入れて、見つけられるかを試す

本文.md の形（references/03_台本の型.md §8・01_作る物と企画の決め方.md §6）
    頭（--- の中）：種類（企画案／台本一式／概要欄）・作成日
                    台本一式は タイトル・尺の目安（例 20分）・1分あたりの字数（無ければ550）も
    台本一式の本文：「## タイトル」「## サムネ文言」「## 台本」「## 概要欄」「## 撮影メモ」
                    台本の中の章は「### 冒頭」「### STEP1 〇〇」…「### まとめ」「### 締め」
    企画案の本文：「## 企画1」「## 企画2」…（各企画に タイトル：・サムネ文言：・骨組み）
    概要欄の本文：「## 概要欄」

見ること（× が1つでもあれば不通過）
    形      種類・見出し・台本の章の数
    題名    100字まで（YouTube の入力欄の上限）。60字を超えたら注意
    サムネ  文字の行が2〜5行・1行15字まで（（ ）で始まる行は構図のメモとして数えない）
    長さ    台本の字数 ÷ 1分あたりの字数 ＝ 話す時間。頭の「尺の目安」と3割以上ずれたら×
    回収    題名の核の言葉が、台本の最初の約1分（1分あたりの字数ぶん）に1つ以上あるか
    概要欄  チャプターが3つ以上・00:00 から始まる・時刻が順に増える・5,000字まで
    案内    台本に案内（概要欄・登録・受け取り など）の行が1つ以上あるか（無ければ注意）。台本の締めと概要欄の食い違い
            （台本の案内がプロフィール・コメントの形／締めで名前を出した物が概要欄に無い／概要欄の最初の4行に案内が無い）は×
    NG     references/06_AIっぽさと事故を防ぐ.md §1 の言葉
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

KINDS = {"企画案": "企画案", "企画": "企画案", "台本一式": "台本一式", "台本": "台本一式", "概要欄": "概要欄"}
DEFAULT_CPM = 550          # 1分あたりの字数の初期値（おさるの語り系21本の中央）。使う人の値が分かったら頭に書く
TITLE_MAX = 100            # YouTube の題名の入力欄の上限
TITLE_WARN = 60
THUMB_LINE_MAX = 15
DESC_MAX = 5000
BLANK = re.compile(r"〔[^〕]*〕")
STAMP = re.compile(r"^\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s+(\S.*)$")
CTA = re.compile(r"(概要欄|チャンネル登録|受け取|プロフィール|登録して|リンク|特典|LINE|メルマガ)")
DIRECTION = re.compile(r"^\s*[（(]")      # （画面：〜）のような、話さない行

# references/06_AIっぽさと事故を防ぐ.md §1 と同じ一覧（片方を直したら、もう片方も直す）
NG_WORDS = [
    "シンプルな話で", "理由はシンプルで", "答えはシンプルで", "じゃあ何をやればいいか", "順番に語ります",
    "落とし穴を語ります", "完全に逆です", "結局これに尽きます", "全部一緒です", "してきた立場で書きます",
    "5年後の景色が決まります", "ここで決定的に分かれます", "ここで運命が分かれます", "効く構造", "という構造",
    "効く場所", "魔法の杖", "第二の脳", "デジタル職人", "業界の8割が", "業界の発信者の多くが", "圧倒的に",
    "桁違いに", "時代に個人は", "考えが浅すぎ", "舐めすぎ", "が誤解してます", "これは構造的に",
    "これは妄想じゃなくて", "いかがでしたか", "知らないと損",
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


def chapters(script: str) -> list[tuple[str, str]]:
    """台本を ### の章に分ける。"""
    out, cur, buf = [], None, []
    for line in script.splitlines():
        h = re.match(r"^###\s+(.+?)\s*$", line)
        if h:
            if cur is not None:
                out.append((cur, "\n".join(buf)))
            cur, buf = nfc(h.group(1)), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out.append((cur, "\n".join(buf)))
    return out


def spoken(text: str) -> str:
    """話す字だけ（見出し・（画面：〜）の行・空欄だけの行・空白・記号の区切り線を除く）。"""
    keep = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or DIRECTION.match(s) or re.fullmatch(r"[-ー─━=＝]{3,}", s):
            continue
        if re.fullmatch(r"〔[^〕]*〕", s):      # 空欄だけの行は、まだ話す言葉ではないので数えない
            continue
        keep.append(s)
    return re.sub(r"\s+", "", "".join(keep))


def minutes_of(meta: dict) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*分", meta.get("尺の目安", ""))
    return float(m.group(1)) if m else None


def cpm_of(meta: dict) -> int:
    m = re.search(r"(\d{3,4})", meta.get("1分あたりの字数", ""))
    return int(m.group(1)) if m else DEFAULT_CPM


def title_tokens(title: str) -> list[str]:
    t = re.sub(r"[【】「」『』！!？?。、]", " ", nfc(title))
    parts = re.split(r"[\s｜|×・/／]+", t)
    return [p for p in parts if len(p) >= 2]


def fmt(sec: float) -> str:
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def check(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    ng, warn, info = [], [], {}

    def bad(code, msg):
        ng.append({"code": code, "msg": msg})

    kind = KINDS.get(meta.get("種類", ""), "")
    info["種類"] = kind or None
    if not kind:
        bad("形", f"頭の「種類」が読めません（{meta.get('種類', '無し')}）。企画案／台本一式／概要欄 のどれかにしてください")
        return {"file": str(path), "kind": None, "ng": ng, "warn": warn, "info": info}
    if "作成日" not in meta:
        warn.append("頭に「作成日」がありません")

    all_text = "\n".join(t for _, t in secs)

    # ---- 企画案 ----
    if kind == "企画案":
        plans = [(n, t) for n, t in secs if re.match(r"^企画\s*\d+", n)]
        info["企画の数"] = len(plans)
        if not plans:
            bad("形", "「## 企画1」の見出しが見つかりません")
        for n, t in plans:
            tm = re.search(r"^タイトル[:：]\s*(.+)$", t, flags=re.M)
            th = re.search(r"^サムネ文言[:：]\s*(.+)$", t, flags=re.M)
            if not tm:
                bad("形", f"{n}：「タイトル：」の行がありません")
            elif len(tm.group(1).strip()) > TITLE_MAX:
                bad("題名", f"{n}：題名が{len(tm.group(1).strip())}字です（{TITLE_MAX}字まで）")
            if not th:
                bad("形", f"{n}：「サムネ文言：」の行がありません（行は／で区切る）")
            else:
                lines = [x.strip() for x in re.split(r"[／/]", th.group(1)) if x.strip()]
                if not 2 <= len(lines) <= 5:
                    bad("サムネ", f"{n}：サムネ文言が{len(lines)}行です（2〜5行。おさるの実物は3〜4行）")
                for x in lines:
                    if len(x) > THUMB_LINE_MAX:
                        bad("サムネ", f"{n}：サムネ文言の1行が{len(x)}字です（{THUMB_LINE_MAX}字まで）：{x}")
            if not re.search(r"(骨組み|章)", t):
                bad("形", f"{n}：骨組み（章の並び）がありません")
            if not re.search(r"(狙う流入|検索|関連)", t):
                warn.append(f"{n}：狙う流入（検索・関連・おすすめ）が書かれていません")

    # ---- 台本一式 ----
    script = get(secs, "台本")
    script_cta: list[str] = []
    desc = get(secs, "概要欄")
    if kind == "台本一式":
        for need in ("タイトル", "サムネ文言", "台本", "概要欄"):
            if get(secs, need) is None:
                bad("形", f"「## {need}」の見出しがありません")
        if get(secs, "撮影メモ") is None:
            warn.append("「## 撮影メモ」がありません（⑤で使う人に渡す物。references/07）")
        title_sec = get(secs, "タイトル") or ""
        title = meta.get("タイトル") or next((ln.strip() for ln in title_sec.splitlines() if ln.strip()), "")
        info["題名"] = {"文": title, "字数": len(title)}
        if not title:
            bad("題名", "題名が空です")
        elif len(title) > TITLE_MAX:
            bad("題名", f"題名が{len(title)}字です（{TITLE_MAX}字まで＝YouTube の入力欄の上限）")
        elif len(title) > TITLE_WARN:
            warn.append(f"題名が{len(title)}字です。おさるの2026年6月以降の題名は30〜55字ほどでした（一覧では後ろが切れる）")
        thumb = get(secs, "サムネ文言") or ""
        tl = [ln.strip() for ln in thumb.splitlines() if ln.strip() and not DIRECTION.match(ln.strip())]
        info["サムネ文言"] = tl
        if not 2 <= len(tl) <= 5:
            bad("サムネ", f"サムネ文言が{len(tl)}行です（2〜5行。おさるの実物は3〜4行。構図のメモは（ ）で始める）")
        for x in tl:
            if len(x) > THUMB_LINE_MAX:
                bad("サムネ", f"サムネ文言の1行が{len(x)}字です（{THUMB_LINE_MAX}字まで）：{x}")

        if script is not None:
            chs = chapters(script)
            info["章"] = [c for c, _ in chs]
            if len(chs) < 3:
                bad("形", f"台本の章（### 見出し）が{len(chs)}つです。冒頭・本編の章・締めの3つ以上に分けてください")
            elif not re.search(r"(冒頭|オープニング)", chs[0][0]):
                warn.append(f"台本の最初の章が「{chs[0][0]}」です。最初は冒頭（オープニング）の章にします")
            cpm = cpm_of(meta)
            total = len(spoken(script))
            mins = total / cpm if cpm else 0
            info["長さ"] = {"話す字数": total, "1分あたりの字数": cpm, "話す時間の目安（分）": round(mins, 1)}
            target = minutes_of(meta)
            if target:
                diff = (mins - target) / target
                info["長さ"]["尺の目安（分）"] = target
                if abs(diff) > 0.30:
                    bad("長さ", f"話す時間の目安は{mins:.1f}分で、頭の「尺の目安」{target:g}分と{diff:+.0%}ずれています（3割まで）。"
                               "水増しせずに章を足すか、尺の目安を直してください")
            else:
                warn.append("頭に「尺の目安」（例：20分）がありません。長さを確かめられません")
            # 回収：題名の核の言葉が最初の約1分にあるか
            first_min = spoken(chs[0][1] if chs else script)[:cpm]
            toks = title_tokens(title)
            hit = [t for t in toks if nfc(t) in first_min]
            info["回収"] = {"題名の言葉": toks, "最初の約1分にあった言葉": hit}
            if toks and not hit:
                bad("回収", f"題名の言葉（{'・'.join(toks[:6])}）が、台本の最初の約1分（{cpm}字）に1つもありません。"
                          "テーマの宣言と、強い言葉の意味・条件・根拠を冒頭で言ってください")
            if not re.search(r"(今回は|今日は|テーマ)", first_min):
                warn.append("最初の約1分に「今回は〜」「今日は〜」のテーマの宣言が見つかりません（おさるの21本中19本は44秒以内に宣言）")
            cta_lines = [ln for ln in script.splitlines() if CTA.search(ln) and not DIRECTION.match(ln.strip())]
            script_cta = cta_lines
            info["案内の行"] = len(cta_lines)
            # YouTube の案内の行き先は概要欄（references/03 §7・04 §1）。プロフィール・コメントで配る形はショートの形（5-E で足した）
            if cta_lines and any(re.search(r"(プロフィール|[』」]\s*と?コメント|コメントで送)", ln) for ln in cta_lines) \
                    and not any(re.search(r"(概要欄|説明欄)", ln) for ln in cta_lines):
                bad("案内", "台本の案内がプロフィール・コメントの形になっています。YouTube の横の動画の案内は、概要欄（1行目）と同じ行き先へ「概要欄から」で案内します")
            if not cta_lines:
                warn.append("台本に案内（概要欄から受け取る・登録 など）の行がありません。締めに1つの行き先を置きます")

    # ---- 概要欄（台本一式・概要欄） ----
    if kind in ("台本一式", "概要欄"):
        if desc is None:
            if kind == "概要欄":
                bad("形", "「## 概要欄」の見出しがありません")
        else:
            info["概要欄の字数"] = len(desc)
            if len(desc) > DESC_MAX:
                bad("概要欄", f"概要欄が{len(desc)}字です（{DESC_MAX}字まで）")
            stamps = []
            for ln in desc.splitlines():
                m = STAMP.match(ln)
                if m:
                    a, b, c = m.group(1), m.group(2), m.group(3)
                    sec = int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)
                    stamps.append((sec, m.group(4)))
            info["チャプター"] = len(stamps)
            if len(stamps) < 3:
                bad("概要欄", f"チャプター（00:00 見出し）が{len(stamps)}つです。3つ以上にします（おさるの語り系27本は全部にあり、中央7つ）")
            else:
                if stamps[0][0] != 0:
                    bad("概要欄", "チャプターの最初が 00:00 ではありません")
                if any(b[0] <= a[0] for a, b in zip(stamps, stamps[1:])):
                    bad("概要欄", "チャプターの時刻が順に増えていません")
                if kind == "台本一式" and script is not None:
                    n = len(chapters(script))
                    if n and abs(n - len(stamps)) > 2:
                        warn.append(f"台本の章は{n}つ、チャプターは{len(stamps)}個です。章とチャプターをそろえてください")
            head4 = "\n".join(desc.strip().splitlines()[:4])
            if not desc.strip().splitlines()[0:1] or not CTA.search(head4):
                if script_cta:  # 台本で案内しているのに、概要欄の頭に同じ行き先が無い（5-E で足した：締めと概要欄の食い違い）
                    bad("案内", "台本の締めで案内しているのに、概要欄の最初の4行に案内（受け取り・登録など）がありません。概要欄の1行目を、台本の締めと同じ行き先にします")
                else:
                    warn.append("概要欄の最初の4行に案内（受け取り・登録など）がありません。おさるの概要欄は1行目から案内です")
            for nm in re.findall(r"[「『]([^」』〔〕]{2,30})[」』]", "\n".join(script_cta)):
                if nm in ("概要欄", "LINE", "公式LINE", "チャンネル登録", "高評価") or nfc(nm) in nfc(desc):
                    continue
                bad("案内", f"台本の締めで案内している「{nm}」が、概要欄にありません。台本と概要欄で、案内する物の名前と行き先をそろえます")
            if "**" in desc:
                bad("印", "概要欄に「**」の印があります（YouTube ではそのまま記号で出ます）")

    # ---- NG・空欄 ----
    for name, t in secs:
        for i, ln in enumerate(t.splitlines(), 1):
            for w in NG_WORDS:
                if w in nfc(ln):
                    bad("NG", f"{name} {i}行目：避ける言葉「{w}」（references/06 §1）")
    blanks = BLANK.findall(raw)
    info["空欄"] = blanks
    if blanks:
        warn.append(f"空欄〔 〕が{len(blanks)}か所あります。⑤で使う人に聞く一覧に入れてください")
    return {"file": str(path), "kind": kind, "ng": ng, "warn": warn, "info": info}


def chapter_plan(path: Path) -> int:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, secs = parse(raw)
    script = get(secs, "台本")
    if script is None:
        print("「## 台本」がありません", file=sys.stderr)
        return 2
    cpm = cpm_of(meta)
    t = 0.0
    print(f"チャプターの目安（1分あたり{cpm}字で計算。編集後の動画で必ず合わせ直す）")
    for i, (name, body) in enumerate(chapters(script)):
        label = "オープニング" if i == 0 and re.search(r"(冒頭|オープニング)", name) else name
        print(f"{fmt(t)} {label}")
        t += len(spoken(body)) / cpm * 60
    print(f"（話す時間の合計の目安 {fmt(t)}）")
    return 0


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" YouTube の下書きの確かめ — {Path(res['file']).name}（{res.get('kind') or '種類不明'}）")
    print(line)
    inf = res["info"]
    if inf.get("題名"):
        print(f"  題名：{inf['題名']['字数']}字「{inf['題名']['文'][:40]}」")
    if inf.get("サムネ文言"):
        print(f"  サムネ文言：{' ／ '.join(inf['サムネ文言'])}")
    if inf.get("長さ"):
        L = inf["長さ"]
        print(f"  台本：話す字数 {L['話す字数']}字 ÷ {L['1分あたりの字数']}字/分 ＝ 約{L['話す時間の目安（分）']}分"
              + (f"（尺の目安 {L['尺の目安（分）']:g}分）" if L.get("尺の目安（分）") else ""))
    if inf.get("章"):
        print(f"  章：{' → '.join(inf['章'])}")
    if "チャプター" in inf:
        print(f"  概要欄：{inf.get('概要欄の字数', 0)}字・チャプター {inf['チャプター']}個")
    if inf.get("企画の数") is not None:
        print(f"  企画：{inf['企画の数']}本")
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
種類: 台本一式
タイトル: 家計簿アプリ 3つの設定 完全ロードマップ
尺の目安: 0.3分
1分あたりの字数: 550
作成日: 2026-12-20
---

## タイトル
家計簿アプリ 3つの設定 完全ロードマップ

## サムネ文言
家計簿アプリ
3つの設定
完全ロードマップ
（構図：右に本人・左に文字）

## 台本
### 冒頭
今回は、家計簿アプリが続かない人のための、3つの設定というテーマでお話しします。
こう言うと、設定を変えるだけで本当に続くのかと思いますよね。
ここで言う設定は、記録する項目の数のことです。
実際に〔ここに使う人の実例を入れてください〕。

### STEP1 記録する項目を3つにする
項目を3つにします。食費と固定費とそれ以外です。

### STEP2 入力する時間を決める
夜の歯みがきの後に入れます。

### 締め
今日の3つの設定をまとめた表は、概要欄から受け取れます。

## 概要欄
今日の3つの設定の表はこちら↓
〔ここにリンクを入れてください〕

■目次
00:00 オープニング
00:20 STEP1　記録する項目を3つにする
00:40 STEP2　入力する時間を決める

## 撮影メモ
尺の目安は20秒ほど。
"""

BAD = """---
種類: 台本一式
タイトル: 【完全版】家計簿が続かない人が今すぐやめるべき最悪な設定と、続く人だけがやっている入力の習慣を全部まとめて大公開する完全保存版の決定版の動画で、明日から30秒で入力が終わるようになる方法と、続けるための考え方まで全部お話しします
尺の目安: 20分
作成日: 2026-12-20
---

## タイトル
【完全版】家計簿が続かない人が今すぐやめるべき最悪な設定と、続く人だけがやっている入力の習慣を全部まとめて大公開する完全保存版の決定版の動画で、明日から30秒で入力が終わるようになる方法と、続けるための考え方まで全部お話しします

## サムネ文言
家計簿が続かない人が今すぐやめるべき設定

## 台本
### 自己紹介
こんにちは。シンプルな話で、項目が多すぎるだけです。

### 締め
ありがとうございました。

## 概要欄
**ここが大事**
01:00 はじめに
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
        want = {"題名", "サムネ", "形", "長さ", "回収", "概要欄", "印", "NG"}
        c2 = want <= codes
        print(f"  {'○' if c2 else '×'} 悪い見本で {sorted(want)} を見つける" + ("" if c2 else f"（見つけた：{sorted(codes)}）"))
        ok &= c2
        k = Path(tmp) / "plan" / "本文.md"
        k.parent.mkdir()
        k.write_text("---\n種類: 企画案\n作成日: 2026-12-20\n---\n\n## 企画1\nタイトル: 家計簿 完全ロードマップ\n"
                     "サムネ文言: 家計簿が続かない人が最初に消す設定\n", encoding="utf-8")
        r = check(k)
        c3 = any(e["code"] == "サムネ" for e in r["ng"]) and any("骨組み" in e["msg"] for e in r["ng"])
        print(f"  {'○' if c3 else '×'} 企画案のサムネ文言の行数・骨組みの抜けを見つける")
        ok &= c3
        # 台本の締めと概要欄の食い違い（5-E で足した）
        mism = (("台本の締めがプロフィールへの案内", GOOD.replace("今日の3つの設定をまとめた表は、概要欄から受け取れます。", "今日の3つの設定をまとめた表は、プロフィールのリンクから受け取れます。")),
                ("締めで名前を出した物が概要欄に無い", GOOD.replace("今日の3つの設定をまとめた表は、概要欄から受け取れます。", "「3つの設定シート」は、概要欄から受け取れます。")),
                ("概要欄の頭に案内が無い", GOOD.replace("今日の3つの設定の表はこちら↓\n〔ここにリンクを入れてください〕\n", "家計簿の3つの設定の話です。\n\n")))
        for i, (lb, txt) in enumerate(mism):
            q = Path(tmp) / f"mism{i}" / "本文.md"
            q.parent.mkdir()
            q.write_text(txt, encoding="utf-8")
            r = check(q)
            c = any(e["code"] == "案内" for e in r["ng"])
            print(f"  {'○' if c else '×'} 台本の締めと概要欄の食い違い（{lb}）を見つける")
            ok &= c
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body", nargs="?", help="本文.md")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--chapters", action="store_true", help="台本の章からチャプターの時刻の目安を出す")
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
    if a.chapters:
        return chapter_plan(p)
    res = check(p)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        show(res)
    return 1 if res["ng"] else 0


if __name__ == "__main__":
    sys.exit(main())
