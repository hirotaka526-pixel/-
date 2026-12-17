#!/usr/bin/env python3
"""linelib.py — 公式LINEの導線のスキル（入口・ステップ配信・オートウェビナー・ファシリテーターオート・入稿）が使う共通の部品。

同じファイルを、セットのスキル全部に入れています。直す時は全部を同じにします。
外のサービスには一切つながない。ファイルは1つも書き換えない。
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSET = HERE.parent / "assets" / "evergreen_flow.json"
OUT_DIR = "出力/LINE導線"
BASICS = "_導線の基本.md"
MEMO = "_聞き取りメモ.md"
MEDIA = ["LINE", "メール", "SMS", "アクション", "ページ", "オプチャ", "進行"]
BUBBLE_KINDS = ["文字", "ボタン", "画像", "イメージマップ", "カルーセル", "音声", "動画", "スタンプ"]

URL_RE = re.compile(r"https?://[^\s〔〕「」（）()]+")
PLACE_RE = re.compile(r"〔[^〔〕]*〕")
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")

# 事実が無いのに急がせる・値引きで急がせる言葉
HYPE = [
    (r"今だけ", "「今だけ」で急がせている（締切は日時で書く）"),
    (r"半額|割引|値引き|[0-9０-９]+\s*[%％]\s*(?:オフ|OFF|off)", "値引きで急がせている"),
    (r"最安値", "根拠の分からない言い切り"),
    (r"殺到", "「殺到」は事実の数で言う（実数が答えかデータベースにある時だけ、その数を書く）"),
    (r"予想を(?:遥かに|はるかに)?(?:超え|上回)", "「予想を超える申込」は事実の数で言う（実数が無いなら書かない）"),
]
# 事実の記録が要る理由づけ（自動で流す導線では、毎回同じ文が届くため）
REASONS = [  # (本文の言葉, 基本の表の項目, その項目に事実として書いてあるべき言葉)
    (r"予定は(?:ありませんでした|なかった)", "アーカイブ公開の理由", r"予定"),
    (r"(?:声|お声|ご要望)を(?:たくさん|数多く|多く)?いただいた(?:ため|ので)", "アーカイブ公開の理由", r"声|要望"),
]
# 使う人が決めた時だけ書く言葉（_導線の基本.md の表に、決めた事として書いてある時だけ通す）
DECIDED = [
    (r"アーカイブ(?:は|を)?(?:残さない|残しません|ありません|なし)|見逃し配信の予定は(?:ございません|ありません)",
     "当日のアーカイブ", r"残さない|なし|無し|ありません"),
    (r"後から[^。\n]{0,20}(?:受付でき|受け付けでき|受付し|受け付けし)ない|締切(?:の)?後は[^。\n]{0,12}(?:受け付け|申し込め)",
     "締切の後の申込", r"受け付けない|受付しない|できない|終了"),
    (r"再開催(?:は|の予定は)?(?:なし|ありません|しません)|二度と(?:開催|やり)",
     "再開催", r"しない|なし|ありません"),
    (r"二度と(?:配布|お配り|お渡し|受け取れ)|再配布(?:の予定)?(?:は|も)?(?:一切)?(?:ありません|しません|なし)",
     "特典の再配布", r"しない|なし|ありません"),
    (r"二度と見られ|二度とご覧", "当日のアーカイブ", r"."),  # 期間を区切るなら、区切った事として表にある時だけ
]
BACKSTAGE = [
    (r"データベースによると|ナレッジによると|データベースでは", "裏の手順を本文に書いている"),
    (r"\bS-\d{3}\b", "データベースの出どころの番号を本文に書いている"),
    (r"より（20\d\d|」より|）より|出どころ：|出典：", "引用元の表示を本文に書いている"),
]
# おさるの名前・おさる固有の言い回し（使う人の配信に書き写さない。使う人のデータベースにある言葉なら通す）
OSARU = ["おさる", "伝説のセミナー", "伝説企画", "超有料級", "THE FINAL", "The Final", "ゼロ億", "0から億",
         "大特典", "シークレッツ", "着金率95"]
STRICT_UNITS = r"(?:万円|億円|千円|円|万人|万名|万件|万回|万部|万|億|名|人|件|部|社|本|枚|ページ|品|個|冊|講座|種類|[%％]|倍|フォロワー|再生|回視聴|インプレッション|インプ)"
NUM_RE = re.compile(r"([0-9０-９][0-9０-９,，.．]*)\s*(" + STRICT_UNITS + r")")


def nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s if s is not None else ""))


def nfkc(s) -> str:
    return unicodedata.normalize("NFKC", str(s if s is not None else ""))


def load_flow() -> dict:
    try:
        data = json.loads(ASSET.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"types": {}, "flows": {}, "basics_keys": []}
    return {"types": {t["code"]: t for t in data["types"]}, "flows": data["flows"], "basics_keys": data["basics_keys"]}


def child(d: Path, name: str) -> Path | None:
    try:
        for c in d.iterdir():
            if nfc(c.name) == nfc(name):
                return c
    except OSError:
        return None
    return None


def resolve(root: Path, rel: str) -> Path | None:
    cur = root
    for part in rel.split("/"):
        nxt = child(cur, part)
        if nxt is None:
            return None
        cur = nxt
    return cur


def find_work(target: Path) -> Path:
    """配信表のファイルから、作業フォルダ（出力/ の1つ上）を探す。"""
    p = target.resolve().parent
    for cand in [p, *p.parents]:
        if nfc(cand.name) == "出力":
            return cand.parent
    return Path.cwd()


def find_db(work: Path) -> Path | None:
    for base in (work, work.parent, work.parent.parent):
        hit = child(base, "ナレッジ")
        if hit is not None and hit.is_dir():
            return hit
    return None


def read_basics(work: Path) -> dict:
    """_導線の基本.md の表（| 項目 | 中身 |）を読む。"""
    p = resolve(work, f"{OUT_DIR}/{BASICS}")
    out: dict = {"_path": str(p) if p else None, "_found": bool(p), "items": {}, "text": ""}
    if not p:
        return out
    text = nfc(p.read_text(encoding="utf-8", errors="replace"))
    out["text"] = text
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) >= 2 and not set(cells[0]) <= set("-: ") and cells[0] not in ("項目",):
            out["items"].setdefault(cells[0], cells[1])
    return out


def item(basics: dict, *keys: str) -> str:
    for k in keys:
        for key, val in basics.get("items", {}).items():
            if nfc(key).startswith(k):
                return val
    return ""


def decided(val: str) -> bool:
    """〔 〕のまま・未定・空は、決めていない。"""
    v = nfc(val).strip()
    return bool(v) and "〔" not in v and not re.search(r"未定|まだ|要確認", v)


def known_urls(work: Path) -> set[str]:
    """使ってよいURL：_導線の基本.md・聞き取りメモに、使う人が書いた物だけ。"""
    urls: set[str] = set()
    for name in (BASICS, MEMO):
        p = resolve(work, f"{OUT_DIR}/{name}")
        if p:
            urls |= set(URL_RE.findall(nfc(p.read_text(encoding="utf-8", errors="replace"))))
    return urls


def corpus_numbers(work: Path) -> dict:
    """使ってよい数字の元：データベース（ナレッジ/）・_導線の基本.md・聞き取りメモ。スキルの references は入れない。"""
    files: list[Path] = []
    db = find_db(work)
    if db:
        files += [p for p in db.rglob("*") if p.is_file() and p.suffix.lower() in (".md", ".txt", ".csv", ".tsv", ".json")]
    out = resolve(work, OUT_DIR)
    if out:
        files += [p for p in out.glob("_*.md") if p.is_file()]
    texts = []
    for f in files:
        if nfc(f.name) in ("_目次.md", "_更新の記録.md"):
            continue  # 目次の字数・更新の記録の数は、事実の数ではない
        try:
            t = nfkc(f.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        t = re.sub(r"^(?:件数|サイズ|最終更新|読む時の注意|材料の注意)\s*[:：].*$", "", t, flags=re.M)
        texts.append(t)
    text = re.sub(r"[,，\s]", "", "\n".join(texts))
    digits = {d for d in re.findall(r"\d+(?:\.\d+)?", text) if len(d.split(".")[0]) >= 3}
    return {"digits": digits, "text": text, "raw": "\n".join(texts)}


def strip_placeholders(text: str) -> str:
    return PLACE_RE.sub("〔〕", nfc(text))


def number_tokens(text: str) -> list[tuple[str, str, str]]:
    """本文から「数字＋単位」を拾う（〔 〕の中・日付・時刻・％の差し込みは除く）。"""
    t = strip_placeholders(text)
    t = re.sub(r"%[a-z_]+[^%]*%", " ", t)
    t = re.sub(r"[①-⑳❶-❿➀-➓➊-➓]", "#", t)
    t = re.sub(r"\d{4}[/\-.年]\d{1,2}[/\-.月]\d{1,2}日?", " ", nfkc(t))
    t = re.sub(r"\d{1,2}[/月]\d{1,2}日?", " ", t)
    t = re.sub(r"\d{1,2}\s*[:：]\s*\d{2}", " ", t)
    out = []
    for m in NUM_RE.finditer(t):
        raw, unit = m.group(1), m.group(2)
        digits = re.sub(r"[^\d.]", "", raw).rstrip(".")
        if not digits:
            continue
        if unit in ("人", "名", "本", "枚", "件") and digits in ("1", "2", "3"):
            continue  # 「1人ずつ」「3本以上見て」などは実績の数ではない
        out.append((m.group(0).strip(), digits, unit))
    return out


def number_known(digits: str, unit: str, corpus: dict) -> bool:
    if len(digits.split(".")[0]) >= 3:
        return digits in corpus["digits"] or digits.split(".")[0] in corpus["digits"]
    unit_alt = {"人": "(?:人|名)", "名": "(?:人|名)", "％": "[%％]", "%": "[%％]"}.get(unit, re.escape(unit))
    return re.search(rf"(?<![\d.]){re.escape(digits)}{unit_alt}", corpus["text"]) is not None


# ---------------- いつ（送る時刻）を読む ----------------
def hm(s: str) -> int | None:
    m = re.search(r"(\d{1,2})\s*[:：]\s*(\d{2})", nfkc(s))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def parse_when(when: str, start_min: int = 21 * 60) -> dict | None:
    """配信表の「いつ」を読む。kind: step（登録日から）/ rem（参加日から）/ date（日時指定）/ page（ページ）/ next（次の流れ）。
    key は同じ流れの中で並べる時の値（日, 分）。"""
    w = nfkc(when).strip()
    if w in ("—", "-", "ー", "なし", ""):
        return {"kind": "page", "day": None, "min": None, "key": (0, 0)}
    if w in ("登録直後", "0日目 登録直後"):
        return {"kind": "step", "day": 0, "min": None, "key": (0, -1000)}
    m = re.fullmatch(r"(?:次の流れの)?登録\s*(\d+)\s*(分|時間)後", w)
    if m:
        mins = int(m.group(1)) * (60 if m.group(2) == "時間" else 1)
        return {"kind": "step", "day": 0, "min": None, "key": (0, -1000 + mins), "after_min": mins}
    if w == "次の流れの登録直後":
        return {"kind": "next", "day": 0, "min": None, "key": (0, -1000)}
    m = re.fullmatch(r"(次の流れの)?(\d+)\s*日(?:後|目)\s*(\d{1,2}[:：]\d{2})", w)
    if m:
        d, mi = int(m.group(2)), hm(m.group(3))
        return {"kind": "next" if m.group(1) else "step", "day": d, "min": mi, "key": (d, mi)}
    if w in ("申込直後", "申し込み直後"):
        return {"kind": "rem", "day": None, "min": None, "key": (-9, 0), "apply": True}
    m = re.fullmatch(r"参加日の(前日|当日|翌日|(\d+)日後|(\d+)日前)\s*(\d{1,2}[:：]\d{2})", w)
    if m:
        if m.group(1) == "前日":
            d = -1
        elif m.group(1) == "当日":
            d = 0
        elif m.group(1) == "翌日":
            d = 1
        elif m.group(2):
            d = int(m.group(2))
        else:
            d = -int(m.group(3))
        mi = hm(m.group(4))
        return {"kind": "rem", "day": d, "min": mi, "key": (d, mi)}
    m = re.fullmatch(r"開始\s*(\d+)\s*(時間|分)前", w)
    if m:
        mins = int(m.group(1)) * (60 if m.group(2) == "時間" else 1)
        return {"kind": "rem", "day": 0, "min": start_min - mins, "key": (0, start_min - mins), "before": mins}
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})\s+(\d{1,2}[:：]\d{2})(?:\s*[（(\[［]?[月火水木金土日]曜?[）)\]］]?)?", w)  # 曜日が付いていても読む
    if m:
        return {"kind": "date", "day": None, "min": hm(m.group(4)), "key": (int(m.group(1) + m.group(2) + m.group(3)), hm(m.group(4)))}
    return None


def deadline(basics: dict) -> tuple[int, int] | None:
    """申込の締切（登録日から）→（日, 分）。例：「2日後 23:59」"""
    v = nfkc(item(basics, "申込の締切"))
    m = re.search(r"(\d+)\s*日(?:後|目)\s*(\d{1,2}[:：]\d{2})", v)
    if not m or "〔" in v:
        return None
    return int(m.group(1)), hm(m.group(2))


def archive_days(basics: dict) -> int | None:
    v = nfkc(item(basics, "アーカイブの期間"))
    m = re.search(r"(\d+)\s*日", v)
    return int(m.group(1)) if m and "〔" not in v else None


def start_time(basics: dict) -> int | None:
    return hm(item(basics, "参加日の選び方", "開始時刻"))


# ---------------- 日時を決めてまとめて売るセミナー（ファシリテーターオート） ----------------
def parse_date(s: str) -> dt.date | None:
    m = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})", nfkc(s))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def parse_dt(s: str) -> dt.datetime | None:
    d, mi = parse_date(s), hm(s)
    if not d:
        return None
    return dt.datetime.combine(d, dt.time(0, 0)) + dt.timedelta(minutes=mi if mi is not None else 23 * 60 + 59)


def facili(basics: dict) -> dict:
    """_導線の基本.md のファシリテーターオートの日程。決めていない（〔 〕・未定）項目は None。"""
    def val(key: str) -> str:
        v = item(basics, key)
        return v if decided(v) else ""
    d1 = parse_date(val("開催日（1日目）"))
    d2 = parse_date(val("開催日（2日目）"))
    dl = parse_dt(val("アーカイブの締切"))
    st = hm(val("開催日（1日目）"))
    return {"d1": d1, "d2": d2, "deadline": dl, "start": st,
            "last_day": d2 or d1,
            "archive_days": ((dl.date() - (d2 or d1)).days if (dl and (d2 or d1)) else None)}


MD_RE = re.compile(r"(?<![0-9])(\d{1,2})\s*(?:月|/)\s*(\d{1,2})\s*日?(?![0-9])")


def mentioned_dates(text: str, year: int) -> list[tuple[str, dt.date]]:
    """本文の「2月6日」「2/6」を日付にする（〔 〕の中と差し込みは除く）。"""
    t = re.sub(r"%[a-z_]+[^%]*%", " ", strip_placeholders(text))
    t = re.sub(r"\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?", " ", nfkc(t))
    out = []
    for m in MD_RE.finditer(t):
        try:
            out.append((m.group(0), dt.date(year, int(m.group(1)), int(m.group(2)))))
        except ValueError:
            continue
    return out


# ---------------- 配信表を読む ----------------
HEAD = re.compile(r"^##\s*([^｜]+?)\s*｜\s*([^｜]+?)\s*｜\s*([^｜]+?)\s*｜\s*([^｜]+?)\s*｜\s*([A-Z]\d{2})\b\s*(.*)$")
META = re.compile(r"^-\s*(送る人|送らない人|付けるラベル|次の動き|条件)\s*[：:]\s*(.*)$")
BUB = re.compile(r"^###\s*吹き出し\s*([0-9０-９]+)\s*[（(]\s*([^）)]+)\s*[）)]")


def split_sections(text: str) -> list[dict]:
    secs, cur = [], None
    for i, line in enumerate(nfc(text).splitlines(), 1):
        if line.startswith("## "):
            if cur:
                secs.append(cur)
            cur = {"line": i, "head": line.strip(), "lines": []}
        elif cur is not None:
            cur["lines"].append(line)
    if cur:
        secs.append(cur)
    for s in secs:
        meta, bubbles, body = {}, [], []
        curb = None
        for ln in s["lines"]:
            m = META.match(ln.strip())
            if m and not bubbles and curb is None:
                meta[m.group(1)] = m.group(2).strip()
                continue
            b = BUB.match(ln.strip())
            if b:
                curb = {"no": b.group(1), "kind": b.group(2).strip(), "lines": []}
                bubbles.append(curb)
                continue
            if curb is not None:
                curb["lines"].append(ln)
            body.append(ln)
        for b in bubbles:
            b["text"] = "\n".join(b["lines"]).strip()
        s["meta"], s["bubbles"] = meta, bubbles
        s["text"] = "\n".join(x for x in body if not x.startswith("### ")).strip()
    return secs
