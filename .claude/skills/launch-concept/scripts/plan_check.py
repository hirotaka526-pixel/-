#!/usr/bin/env python3
"""plan_check.py — ローンチ企画書（企画書.md）が、決まった形と決まり事を守っているかを機械で見る。

    python3 scripts/plan_check.py 出力/ローンチ企画/…/企画書.md
    python3 scripts/plan_check.py 出力/ローンチ企画/…/企画書.md --memo 出力/ローンチ企画/_聞き取りメモ.md --knowledge ナレッジ
    python3 scripts/plan_check.py 出力/ローンチ企画/…/企画書.md --json
    python3 scripts/plan_check.py --selftest          # わざと悪い見本を入れて、見つけられるかを試す

企画書の形は references/08_企画書の形.md §2。見ること（× が1つでもあれば不通過）
    形        頭（--- の中）の6項目・状態（骨子／完成）・章の見出し（骨子は 1〜4 と 8、完成は 1〜8 を順に）
    売り方    選んだローンチが12種の名前か・2章に同じ名前があるか
    理由      2章に5つの見方（フェーズ・単価・リスト・人と時間・自動）と「次点」があるか
    コンセプト 3章に 3-1・3-3 と「決めた企画コンセプト」があるか
    タイトル  4章に A・B・C の3案と「決めたタイトル」があるか
    オファー  （完成の時）5章に 本命の商品と値段・提供のしかた があるか
    日程      （完成の時）当日の日付が6章にあるか。文書の中の「日付と曜日」の組が全部合っているか
    作る物    （完成の時）7章に表の行があるか
    空欄      〔 〕が本文にあるのに、8章の空欄の一覧が空でないか
    裏の手順  「データベースによると」「S-012」「ナレッジ元本」「出どころ」が本文に無いか（約束8）
    避ける言葉 references/05_オファー.md §6 の言葉が無いか
    数字      金額・期間・人数・件数・割合・倍の数字が、聞き取りメモ・データベース・このスキルの references の
              どれかにあるか（6章の日程と、〔 〕の中は見ない）。無い数字は × にして行を出す
    商品名    データベースの商品の名前と1字だけ違う書き方（字の抜け・似た字）が無いか
    見直す字  （△・不通過にはしない）メモ・データベース・references のどこにも無い漢字を、その言葉ごと出す。
              誤字（似た字の取り違え）でないかを1つずつ見る

終了コード  0 = 通過 ／ 1 = 不通過 ／ 2 = 使い方の誤り
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_DIR = Path(__file__).resolve().parent.parent
NAMES = ["個別相談ローンチ", "VSLローンチ", "VSL→セミナーローンチ", "VSL→セミナー→個別相談ローンチ",
         "LIVEセミナーローンチ", "LIVEセミナー→個別相談ローンチ", "オートウェビナーローンチ",
         "オートウェビナー→個別相談ローンチ", "バリューラダーローンチ", "チャレンジローンチ",
         "ファシリテーターオートローンチ", "Brainローンチ"]
HEAD_KEYS = ["種類", "状態", "作成日", "選んだローンチ", "企画タイトル", "ローンチの当日"]
STATES = {"骨子（確認待ち）": "骨子", "完成": "完成"}
SECTION_TITLES = {1: "今の状態", 2: "選んだローンチと理由", 3: "企画コンセプト", 4: "企画タイトル",
                  5: "オファー", 6: "日程", 7: "この売り方で作る物", 8: "空欄の一覧"}
REASON_WORDS = ["フェーズ", "単価", "リスト", "人と時間", "自動"]
BACKSTAGE = [(re.compile(r"データベースによると"), "「データベースによると」"),
             (re.compile(r"\bS-\d{3}\b"), "データベースの番号（S-012 など）"),
             (re.compile(r"ナレッジ元本"), "「ナレッジ元本」"),
             (re.compile(r"出どころ"), "「出どころ」")]
# references/05_オファー.md §6 と同じ一覧（片方を直したら、もう片方も直す）
AVOID = ["必ず稼げ", "必ず成果", "絶対に", "誰でも", "100%", "何もしなくても", "放置で", "楽して", "確実に稼げ"]
NUM = re.compile(r"[0-9]+(?:[,.][0-9]+)*\s*(?:万円|億円|千円|円|万|億|時間|分|日間|日|週間|ヶ月|か月|カ月|年|倍|%|人|名|件|本|社|回|個|部|枚)")
DATE_LIKE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{4}年\d{1,2}月\d{1,2}日|\d{1,2}月\d{1,2}日|\d{4}年\d{1,2}月|\d{1,2}月")
BLANK = re.compile(r"〔[^〕]*〕")
WD = "月火水木金土日"
DATE_WD = [re.compile(r"(\d{4}-\d{2}-\d{2})\s*\|\s*([月火水木金土日])\s*\|"),
           re.compile(r"(\d{4}-\d{2}-\d{2})\s*[（(]([月火水木金土日])[）)]")]


def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "")


def split_head(text: str) -> tuple[dict, str, int]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, flags=re.S)
    if not m:
        return {}, text, 0
    head = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^\s*([^:：]+?)\s*[:：]\s*(.*?)\s*$", line)
        if mm:
            head[mm.group(1)] = mm.group(2)
    return head, text[m.end():], m.group(0).count("\n")


def sections(body: str, offset: int) -> tuple[list[tuple[int, str]], dict]:
    order, secs, cur = [], {}, None
    for i, line in enumerate(body.splitlines(), offset + 1):
        m = re.match(r"^##\s*(\d+)\s*[.．]\s*(.*)$", line)
        if m:
            cur = int(m.group(1))
            order.append((cur, m.group(2).strip()))
            secs[cur] = []
            continue
        if re.match(r"^#\s", line):
            continue
        if cur is not None:
            secs[cur].append((i, line))
    return order, secs


def sec_text(secs: dict, n: int) -> str:
    return "\n".join(l for _, l in secs.get(n, []))


def find_up(start: Path, name: str, levels: int = 6) -> Path | None:
    cur = start
    for _ in range(levels):
        try:
            for c in cur.iterdir():
                if unicodedata.normalize("NFC", c.name) == name:
                    return c
        except OSError:
            pass
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def read_tree(d: Path | None, limit: int = 4_000_000) -> str:
    if not d or not d.exists():
        return ""
    if d.is_file():
        return d.read_text(encoding="utf-8", errors="replace")
    parts, size = [], 0
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt", ".csv"):
            t = p.read_text(encoding="utf-8", errors="replace")
            parts.append(t)
            size += len(t)
            if size > limit:
                break
    return "\n".join(parts)


def num_key(token: str) -> str:
    t = nfkc(token).replace(",", "").replace(" ", "")
    return re.match(r"[0-9.]+", t).group(0)


def product_names(knowledge: Path | None) -> list[str]:
    """データベースの商品の名前（01_商品一覧.md の表の1列目・商品_〇〇.md の〇〇）。"""
    out: list[str] = []
    if not knowledge or not knowledge.is_dir():
        return out
    for p in knowledge.rglob("*.md"):
        n = unicodedata.normalize("NFC", p.name)
        if n.startswith("商品_"):
            out.append(n[3:-3])
        if n == "01_商品一覧.md":
            header = None
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip().startswith("|"):
                    header = None
                    continue
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if cells and cells[0] == "商品名":
                    header = cells
                    continue
                if header and cells and not re.match(r"^[-:]+$", cells[0]):
                    out.append(cells[0])
    return sorted({nfkc(x) for x in out if len(x) >= 4})


def edit1(a: str, b: str) -> bool:
    """a と b の違いが、ちょうど1字（置きかえ・抜け・足し）なら True。"""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def near_misses(line: str, name: str) -> list[str]:
    hits = []
    L = len(name)
    for n in (L - 1, L, L + 1):
        for s in range(0, max(0, len(line) - n + 1)):
            w = line[s:s + n]
            if w[0] != name[0] and w[-1] != name[-1]:
                continue
            if edit1(w, name) and name not in line[max(0, s - 1):s + n + 1]:
                hits.append(w)
    return sorted(set(hits))


def check(plan: Path, memo: Path | None, knowledge: Path | None) -> dict:
    raw = plan.read_text(encoding="utf-8", errors="replace")
    head, body, off = split_head(raw)
    order, secs = sections(body, off)
    results: list[dict] = []

    def add(code, ok, msg, lines=None):
        results.append({"code": code, "ok": bool(ok), "msg": msg, "lines": lines or []})

    # 形
    missing = [k for k in HEAD_KEYS if not head.get(k)]
    add("形-頭", not missing, "頭の6項目がある" if not missing else f"頭に無い項目：{'・'.join(missing)}")
    state = STATES.get(head.get("状態", ""))
    add("形-状態", state is not None, f"状態＝{head.get('状態', '（無し）')}" +
        ("" if state else "（「骨子（確認待ち）」か「完成」にする）"))
    need = [1, 2, 3, 4, 8] if state == "骨子" else list(range(1, 9))
    got = [n for n, _ in order]
    seq = [n for n in got if n in need]
    title_ng = [f"{n}. {t}" for n, t in order if n in SECTION_TITLES and not t.startswith(SECTION_TITLES[n])]
    ok = all(n in got for n in need) and seq == sorted(seq) and not title_ng
    add("形-章", ok, "章の見出しがそろっている" if ok else
        f"章が足りない・順番や名前が違う（要る章：{need}／ある章：{got}{'／名前違い：' + '・'.join(title_ng) if title_ng else ''}）")

    # 売り方
    chosen = head.get("選んだローンチ", "")
    name = next((n for n in sorted(NAMES, key=len, reverse=True) if n in chosen), None)
    s2 = sec_text(secs, 2)
    add("売り方", name is not None and name in s2,
        f"選んだローンチ＝{name}" if name and name in s2 else
        "選んだローンチが12種の名前になっていないか、2章に同じ名前が無い（references/01_ローンチ12種.md の名前で書く）")

    # 理由
    lack = [w for w in REASON_WORDS if w not in s2]
    add("理由", not lack and "次点" in s2,
        "5つの見方と次点がある" if not lack and "次点" in s2 else
        f"2章に無い：{'・'.join(lack + ([] if '次点' in s2 else ['次点']))}")

    # コンセプト
    s3 = sec_text(secs, 3)
    lack3 = [w for w in ("3-1", "3-3", "決めた企画コンセプト") if w not in s3]
    add("コンセプト", not lack3, "3-1・3-3・決めた企画コンセプトがある" if not lack3 else f"3章に無い：{'・'.join(lack3)}")

    # タイトル
    s4 = sec_text(secs, 4)
    abc = {m.group(1) for m in re.finditer(r"^\|\s*(?:案\s*)?([ABC])\s*\|", s4, flags=re.M)}
    add("タイトル", abc == {"A", "B", "C"} and "決めたタイトル" in s4,
        "3案と決めたタイトルがある" if abc == {"A", "B", "C"} and "決めたタイトル" in s4 else
        f"4章の3案（A・B・C の行）か「決めたタイトル」が無い（ある案：{sorted(abc)}）")

    if state == "完成":
        s5 = sec_text(secs, 5)
        lack5 = [w for w in ("本命の商品と値段", "提供のしかた") if w not in s5]
        add("オファー", not lack5, "オファーの主な項目がある" if not lack5 else f"5章に無い：{'・'.join(lack5)}")
        s6 = sec_text(secs, 6)
        dday_raw = head.get("ローンチの当日", "")
        mday = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s*(?:[（(]([月火水木金土日])[）)])?", dday_raw)
        if mday:
            dday = mday.group(1)
            try:
                wd_ok = mday.group(2) is None or WD[dt.date.fromisoformat(dday).weekday()] == mday.group(2)
            except ValueError:
                wd_ok = False
            ok6 = dday in s6 and wd_ok
            add("日程-当日", ok6, "当日の日付が6章にある" if ok6 else
                (f"6章に当日 {dday} が無い" if dday not in s6 else f"頭の当日 {dday_raw} の曜日が合わない"))
        else:
            ok6 = "未定" in dday_raw and ("決める" in s6 or "未定" in s6)
            add("日程-当日", ok6, "当日は未定（決める日の一覧がある）" if ok6 else
                "ローンチの当日が日付でも「未定」でもない、または未定なのに6章に決める日の一覧が無い")
        s7 = sec_text(secs, 7)
        rows7 = [l for l in s7.splitlines() if l.strip().startswith("|") and not re.match(r"^\|\s*[-:]+", l.strip())]
        add("作る物", len(rows7) >= 2, "7章に作る物の表がある" if len(rows7) >= 2 else "7章に作る物の表が無い")

    # 曜日（文書の全部）
    bad_wd = []
    for i, line in enumerate(raw.splitlines(), 1):
        for pat in DATE_WD:
            for m in pat.finditer(line):
                try:
                    d = dt.date.fromisoformat(m.group(1))
                except ValueError:
                    bad_wd.append((i, f"{m.group(1)} は無い日付"))
                    continue
                if WD[d.weekday()] != m.group(2):
                    bad_wd.append((i, f"{m.group(1)} は（{WD[d.weekday()]}）なのに（{m.group(2)}）と書いてある"))
    add("日付と曜日", not bad_wd, "日付と曜日が合っている" if not bad_wd else "日付と曜日が合わない所がある（schedule.py で出し直す）",
        bad_wd)

    # 空欄
    s8 = sec_text(secs, 8)
    blanks_outside = []
    for n, lines in secs.items():
        if n == 8:
            continue
        for i, l in lines:
            for m in BLANK.finditer(l):
                blanks_outside.append((i, m.group(0)))
    items8 = [l for l in s8.splitlines() if re.match(r"^\s*[-*]\s+\S", l) and "なし" not in l]
    ok8 = not blanks_outside or bool(items8)
    add("空欄", ok8, f"空欄 {len(blanks_outside)} か所・8章の一覧 {len(items8)} 行" if ok8 else
        f"本文に空欄が {len(blanks_outside)} か所あるのに、8章の空欄の一覧が空", blanks_outside[:10] if not ok8 else None)

    # 裏の手順・避ける言葉（本文）
    hits_b, hits_a = [], []
    for i, line in enumerate(body.splitlines(), off + 1):
        for pat, label in BACKSTAGE:
            if pat.search(line):
                hits_b.append((i, label))
        for w in AVOID:
            if w in nfkc(line):
                hits_a.append((i, w))
    add("裏の手順", not hits_b, "裏の手順の書き込みは無い" if not hits_b else "企画書の本文に裏の手順が書いてある（確認結果.md へ移す）", hits_b)
    add("避ける言葉", not hits_a, "避ける言葉は無い" if not hits_a else "避ける言葉がある（references/05_オファー.md §6）", hits_a)

    # 数字
    src = "\n".join([read_tree(memo), read_tree(knowledge), read_tree(SKILL_DIR / "references")])
    src_n = nfkc(src).replace(",", "")
    unknown = []
    for n, lines in secs.items():
        if n == 6:
            continue
        for i, l in lines:
            text = BLANK.sub("", nfkc(l))
            text = re.sub(r"^\s*(?:[-*+]\s*)?[0-9]+[.)]\s", "", text)   # 番号つきの行の番号は数字として見ない
            text = DATE_LIKE.sub("", text)
            for m in NUM.finditer(text):
                tok = m.group(0).strip()
                key = num_key(tok)
                if not key or key in ("0",):
                    continue
                tok_n = tok.replace(",", "").replace(" ", "")
                if tok_n in src_n:
                    continue
                # 1桁の数字は、単位まで同じ時だけ通す（「3」はどこにでもあるため）
                if len(key.replace(".", "")) >= 2 and re.search(rf"(?<![0-9.]){re.escape(key)}(?![0-9])", src_n):
                    continue
                unknown.append((i, tok))
    add("数字", not unknown, "数字はすべて、メモ・データベース・references のどれかにある" if not unknown else
        "どこにも無い数字がある（作った数字なら消して〔 〕にする。使う人が会話で言った数字なら、聞き取りメモに書いてから使う）",
        unknown)
    # 商品名（データベースの名前と1字だけ違う書き方）
    names = product_names(knowledge)
    near = []
    plain = nfkc(body)
    for nm in names:
        for i, line in enumerate(body.splitlines(), off + 1):
            for w in near_misses(nfkc(line), nfkc(nm)):
                near.append((i, f"「{w}」→ データベースの名前は「{nm}」"))
    add("商品名", not near, f"商品の名前はデータベースと同じ（{len(names)}件を照らした）" if not near else
        "商品の名前の書き方が、データベースと1字だけ違う所がある（字の抜け・似た字）", near)
    # 見直す字（△）
    src_k = {c for c in src_n if "\u4e00" <= c <= "\u9fff"}
    rare = {}
    for i, line in enumerate(body.splitlines(), off + 1):
        for m in re.finditer(r"[\u4e00-\u9fff]+", nfkc(line)):
            for c in m.group(0):
                if c not in src_k and c not in rare:
                    rare[c] = (i, m.group(0))
    notes = []
    if rare:
        notes.append("見直す字（メモ・データベース・references に無い漢字。誤字でないかを1つずつ見る）：" +
                     "・".join(f"{c}（{i}行目「{w}」）" for c, (i, w) in rare.items()))
    if not memo or not Path(memo).exists():
        notes.append("聞き取りメモが見つかりません（--memo）。使う人の答えの数字は、メモに書いてから確かめてください")
    if not knowledge or not Path(knowledge).exists():
        notes.append("データベース（ナレッジ/）が見つかりません（--knowledge）。数字はメモと references だけで照らしました")
    return {"plan": str(plan), "state": state, "results": results, "notes": notes,
            "pass": all(r["ok"] for r in results)}


def show(res: dict) -> None:
    line = "=" * 62
    print(line)
    print(f" 企画書の確かめ — {res['plan']}（{res['state'] or '状態不明'}）")
    print(line)
    for r in res["results"]:
        print(f"  {'○' if r['ok'] else '×'} [{r['code']}] {r['msg']}")
        for i, x in (r["lines"] or [])[:12]:
            print(f"        {i}行目：{x}")
    for n in res["notes"]:
        print(f"  △ {n}")
    print(line)
    bad = sum(1 for r in res["results"] if not r["ok"])
    print(" 0 = 通過" if res["pass"] else f" 1 = 不通過（× {bad}件）。直して、もう一度動かしてください")
    print(line)


GOOD = """---
種類: ローンチ企画書
状態: 完成
作成日: 2026-12-20
選んだローンチ: 02 VSLローンチ
企画タイトル: 試しのタイトル
ローンチの当日: 2027-03-06（土）
---

# 試しのタイトル ローンチ企画書

## 1. 今の状態

| 項目 | 中身 |
|---|---|
| 売る商品 | 試し講座 |
| 値段 | 48,000円 |
| リストの数 | 620人 |

## 2. 選んだローンチと理由

**選んだ売り方：02 VSLローンチ**

| 見たこと | あなたの今 | だからこう決めた |
|---|---|---|
| フェーズ | 実績者の声がまだ無い | A |
| 単価 | 48,000円 | 個別相談 |
| リストの数 | 620人 | 少ない |
| 人と時間 | 一人 | 回せる形 |
| 自動にしてよいか | 録画なし | 自動にしない |

次点：01 個別相談ローンチ

## 3. 企画コンセプト

### 3-1 商品のコンセプト
| 問い | 答え |
|---|---|
| 悩み | 〔ここにお客さんの悩みを入れてください〕 |

**決めた企画コンセプト：「試し」**

### 3-3 企画のコンセプト
| 問い | 答え |
|---|---|
| なぜ今 | 3日間だけ |

## 4. 企画タイトル

| 案 | タイトル | 切り口 |
|---|---|---|
| A | 試しA | 未来の約束 |
| B | 試しB | 常識を壊す |
| C | 試しC | 形と期間・実績 |

**決めたタイトル：試しA**

## 5. オファー

| 項目 | 中身 |
|---|---|
| 本命の商品と値段 | 試し講座・48,000円 |
| 提供のしかた | 〔ここにサポートの回数を入れてください〕 |

## 6. 日程

| 日付 | 曜日 | やること | 決め方 |
|---|---|---|---|
| 2027-02-20 | 土 | 告知日 | 当日の14日前 |
| 2027-03-06 | 土 | 当日 | 先に決め打ちする日 |

## 7. この売り方で作る物

| いつまでに | 段 | 作る物 | もう有るか | 任せられるスキル |
|---|---|---|---|---|
| 2027-02-20（土） | 中身を作る | 個別相談の集客ページ | 作る | — |

## 8. 空欄の一覧と次にやること

### 空欄（埋める情報）
- 〔お客さんの悩み〕
- 〔サポートの回数〕

### 次にやること
1. 告知日の準備
5. 日程を見直す
"""


def selftest() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "ナレッジ").mkdir()
        (t / "ナレッジ" / "商品_試し講座.md").write_text("| 試し講座 | 48,000円 |", encoding="utf-8")
        memo = t / "_聞き取りメモ.md"
        memo.write_text("リストは620人くらいです", encoding="utf-8")
        good = t / "企画書_good.md"
        good.write_text(GOOD, encoding="utf-8")
        r = check(good, memo, t / "ナレッジ")
        c1 = r["pass"]
        print(f"  {'○' if c1 else '×'} 正しい見本：通過する")
        if not c1:
            for x in r["results"]:
                if not x["ok"]:
                    print("      ", x["code"], x["msg"], x["lines"][:3])
        ok &= c1
        bad_text = (GOOD.replace("次点：01 個別相談ローンチ", "")
                    .replace("| 2027-03-06 | 土 |", "| 2027-03-06 | 日 |")
                    .replace("| C | 試しC | 形と期間・実績 |\n", "")
                    .replace("| リストの数 | 620人 |", "| リストの数 | 620人（データベースによると） |")
                    .replace("| なぜ今 | 3日間だけ |", "| なぜ今 | 受講生150名が成果・誰でもできる |")
                    .replace("- 〔お客さんの悩み〕\n- 〔サポートの回数〕\n", "")
                    .replace("| 本命の商品と値段 | 試し講座・48,000円 |", "| 本命の商品と値段 | 試し講・48,000円 |")
                    .replace("ローンチの当日: 2027-03-06（土）", "ローンチの当日: 2027-03-06（日）"))
        bad = t / "企画書_bad.md"
        bad.write_text(bad_text, encoding="utf-8")
        r = check(bad, memo, t / "ナレッジ")
        failed = {x["code"] for x in r["results"] if not x["ok"]}
        want = {"理由", "日付と曜日", "タイトル", "裏の手順", "避ける言葉", "数字", "空欄", "商品名", "日程-当日"}
        c2 = (not r["pass"]) and want <= failed
        print(f"  {'○' if c2 else '×'} 悪い見本：次点なし・曜日違い（表と頭）・2案だけ・裏の手順・避ける言葉・作った数字・空欄の一覧なし・商品名の字の抜け を見つける"
              + ("" if c2 else f"（見つけた：{sorted(failed)}）"))
        ok &= c2
        sk = t / "企画書_skel.md"
        sk.write_text(GOOD.replace("状態: 完成", "状態: 骨子（確認待ち）").split("## 5. オファー")[0]
                      + "## 8. 空欄の一覧と次にやること\n\n### 空欄（埋める情報）\n- 〔お客さんの悩み〕\n", encoding="utf-8")
        r = check(sk, memo, t / "ナレッジ")
        c3 = r["pass"]
        print(f"  {'○' if c3 else '×'} 骨子の見本：1〜4 と 8 だけで通過する")
        ok &= c3
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", nargs="?")
    ap.add_argument("--memo", default="")
    ap.add_argument("--knowledge", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.plan:
        print("企画書.md のパスを渡してください", file=sys.stderr)
        return 2
    plan = Path(a.plan).expanduser().resolve()
    if not plan.is_file():
        print(f"ファイルがありません: {plan}", file=sys.stderr)
        return 2
    memo = Path(a.memo).expanduser().resolve() if a.memo else None
    if memo is None:
        cand = plan.parent.parent / "_聞き取りメモ.md"
        memo = cand if cand.exists() else find_up(plan.parent, "_聞き取りメモ.md", 3)
    knowledge = Path(a.knowledge).expanduser().resolve() if a.knowledge else find_up(plan.parent, "ナレッジ", 6)
    res = check(plan, memo, knowledge)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
    else:
        show(res)
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
