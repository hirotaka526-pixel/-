#!/usr/bin/env python3
"""checklib.py — delivery_check.py と post_check.py が使う、共通の確かめの部品。

2本のスキル（list-launch-writer・sns-launch-writer）に同じファイルが入っています。直す時は両方を同じにします。
外のサービスには一切つながない。ファイルは1つも書き換えない。
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from pathlib import Path

WD = "月火水木金土日"
OUT_DIR = "出力/ローンチ集客と配信"
BASICS = "_企画の基本.md"

# 事実が無いのに急がせる・値引きで急がせる言葉（使う人の事実で言えるなら、事実として書く）
HYPE = [
    (r"今だけ", "「今だけ」で急がせている（締切は日時で書く）"),
    (r"半額", "値引きで急がせている"),
    (r"[0-9０-９]+\s*[%％]\s*(?:オフ|OFF|off)", "値引きで急がせている"),
    (r"割引|値引き", "値引きで急がせている"),
    (r"最安値", "根拠の分からない言い切り"),
]
BACKSTAGE = [
    (r"データベースによると|ナレッジによると|データベースでは", "裏の手順を本文に書いている"),
    (r"\bS-\d{3}\b", "データベースの出どころの番号を本文に書いている"),
    (r"より（20\d\d|」より|）より|出どころ：|出典：", "引用元の表示を本文に書いている"),
]
# 使う人が決めた時だけ書く言葉（企画の基本の表に、決めた事として書いてある時だけ通す）
DECIDED = [
    (r"早めに締め切|早めに締切|早期に締め切|早期締切|早めに終了|早めの終了|定員になり次第|定員に達し|定員にな[っり]|先着|人数に(は)?限り|受け入れ(が|は)?(厳し|難し)|受け入れられな|枠(が|は)?(残り|埋ま|限ら)",
     "定員・早めの締切", r"^(?!.*(無い|なし|無し|ない)).+"),
    (r"アーカイブ(は|の配布は|配布は|の配布)?(なし|無し|ありません|残しません|残らない|残さない|配布しません|お配りしません)|アーカイブを残さない",
     "アーカイブ", r"残さない|なし|無し|しない|ありません"),
    (r"再開催(は|の予定は|の予定も)?(なし|無し|ありません|しません|しない|予定はありません)|二度と(開催|やり)|次はありません|次回(の企画)?の?開催は(ありません|しません)",
     "再開催", r"しない|なし|無し|ありません"),
    (r"二度と(配布|お配り|お渡し|受け取れ|手に入)|再配布(の予定)?(は|も)?(一切)?(ありません|しません|しない|なし|無し)|もう配りません",
     "特典の再配布", r"しない|なし|無し|ありません|二度と"),
    (r"値上げ|値上がり|(価格|値段|料金)(が|を|の)?(上が|改定|見直)|今の(条件|価格|値段)で[^。\n]{0,16}(今回|最後)|リニューアル",
     "締切の後の変更", r"^(?!.*(無い|なし|無し|ない|未定)).+"),
]
STRICT_UNITS = r"(?:万円|億円|千円|円|万人|万名|万件|万回|万|億|名|人|件|[%％]|倍|フォロワー|再生|回視聴|インプレッション|インプ|RT|リポスト|いいね)"
NUM_RE = re.compile(r"([0-9０-９][0-9０-９,，.．]*)\s*(" + STRICT_UNITS + r")")


def nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s if s is not None else ""))


def nfkc(s) -> str:
    return unicodedata.normalize("NFKC", str(s if s is not None else ""))


def fmt(d: dt.date | None) -> str:
    return f"{d.isoformat()}（{WD[d.weekday()]}）" if d else "（日付なし）"


def parse_date(s: str) -> dt.date | None:
    s = nfkc(s).strip()
    m = re.search(r"(\d{4})[/\-.年](\d{1,2})[/\-.月](\d{1,2})", s)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def parse_time(s: str) -> str | None:
    s = nfkc(s)
    m = re.search(r"(\d{1,2})\s*[:：時]\s*(\d{2})?", s)
    if not m:
        return None
    return f"{int(m.group(1)):02d}:{(m.group(2) or '00')}"


def strip_placeholders(text: str) -> str:
    return re.sub(r"〔[^〔〕]*〕", "〔〕", nfc(text))


def placeholders(text: str) -> list[str]:
    return re.findall(r"〔[^〔〕]*〕", nfc(text))


def find_work(target: Path) -> Path:
    """配信文・投稿文のファイルから、作業フォルダ（出力/ の1つ上）を探す。見つからなければ今のフォルダ。"""
    p = target.resolve().parent
    for cand in [p, *p.parents]:
        if nfc(cand.name) == "出力":
            return cand.parent
    return Path.cwd()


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


def find_db(work: Path) -> Path | None:
    for base in (work, work.parent, work.parent.parent):
        hit = child(base, "ナレッジ")
        if hit is not None and hit.is_dir():
            return hit
    return None


def read_basics(work: Path) -> dict:
    """_企画の基本.md の表（| 項目 | 中身 |）を読む。日付は date に、時刻は time にも入れる。"""
    p = resolve(work, f"{OUT_DIR}/{BASICS}")
    out: dict = {"_path": str(p) if p else None, "_found": bool(p), "items": {}, "dates": set()}
    if not p:
        return out
    text = nfc(p.read_text(encoding="utf-8", errors="replace"))
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and line.strip().startswith("|") and not set(cells[0]) <= set("-: "):
            key, val = cells[0], cells[1]
            if key in ("項目",):
                continue
            out["items"][key] = val
    for m in re.finditer(r"(\d{4})[/\-.年](\d{1,2})[/\-.月](\d{1,2})", nfkc(text)):
        try:
            out["dates"].add(dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    return out


def basics_date(basics: dict, *keys: str) -> dt.date | None:
    for k in keys:
        for key, val in basics["items"].items():
            if nfc(key).startswith(k):
                d = parse_date(val)
                if d:
                    return d
    return None


def number_tokens(text: str) -> list[tuple[str, str, str]]:
    """本文から「数字＋単位」を拾う（〔 〕の中・日付・時刻は除く）。(見えた形, 数字だけ, 単位)"""
    t = strip_placeholders(text)
    t = re.sub(r"[①-⑳❶-❿⓪⓵-⓾➀-➓➊-➓]", "#", t)  # 丸の数字（①②・❶❷）は数の実績ではない
    t = re.sub(r"\d{4}[/\-.年]\d{1,2}[/\-.月]\d{1,2}日?", " ", nfkc(t))
    t = re.sub(r"\d{1,2}[/月]\d{1,2}日?", " ", t)
    t = re.sub(r"\d{1,2}\s*[:：]\s*\d{2}", " ", t)
    out = []
    for m in NUM_RE.finditer(t):
        raw, unit = m.group(1), m.group(2)
        digits = re.sub(r"[^\d.]", "", raw).rstrip(".")
        if not digits:
            continue
        if unit in ("人", "名") and digits == "1":
            continue  # 「1人ずつ」「1名ずつ」は数の実績ではない
        out.append((m.group(0).strip(), digits, unit))
    return out


def corpus_numbers(work: Path) -> dict:
    """使ってよい数字の元：データベース（ナレッジ/）・企画の基本・聞き取りメモ・ローンチの企画書。スキルの references は入れない。
    返り値：{"digits": 3桁以上の数字の集まり, "text": カンマと空白を除いた全文}"""
    files: list[Path] = []
    db = find_db(work)
    if db:
        files += [p for p in db.rglob("*") if p.is_file() and p.suffix.lower() in (".md", ".txt", ".csv", ".tsv", ".yml", ".yaml", ".json")]
    out = resolve(work, OUT_DIR)
    if out:
        files += [p for p in out.glob("_*.md") if p.is_file()]
    plan = resolve(work, "出力/ローンチ企画")
    if plan:
        files += [p for p in plan.rglob("*.md") if p.is_file()]
    texts = []
    for f in files:
        try:
            texts.append(nfkc(f.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    text = re.sub(r"[,，\s]", "", "\n".join(texts))
    digits = {d for d in re.findall(r"\d+(?:\.\d+)?", text) if len(d.split(".")[0]) >= 3}
    return {"digits": digits, "text": text}


def number_known(digits: str, unit: str, corpus: dict) -> bool:
    """3桁以上の数字は数字だけで照らす。2桁以下は「数字＋単位」の形で照らす（小さい数は文書のどこにでもあるため）。"""
    if len(digits.split(".")[0]) >= 3:
        return digits in corpus["digits"] or digits.split(".")[0] in corpus["digits"]
    unit_alt = {"人": "(?:人|名)", "名": "(?:人|名)", "％": "[%％]", "%": "[%％]"}.get(unit, re.escape(unit))
    return re.search(rf"(?<![\d.]){re.escape(digits)}{unit_alt}", corpus["text"]) is not None


def year_for(month: int, day: int, ref: dt.date) -> dt.date | None:
    best = None
    for y in (ref.year - 1, ref.year, ref.year + 1):
        try:
            d = dt.date(y, month, day)
        except ValueError:
            continue
        if best is None or abs((d - ref).days) < abs((best - ref).days):
            best = d
    return best


def weekday_mentions(text: str, ref: dt.date) -> list[tuple[str, dt.date, str]]:
    """本文の「2月26日（金）」「2/26(金)」を拾い、(見えた形, 日付, 書いてある曜日)。"""
    t = nfkc(strip_placeholders(text))
    out = []
    for m in re.finditer(r"(?:(\d{4})年)?(\d{1,2})\s*(?:月|/)\s*(\d{1,2})\s*日?\s*[（(]\s*([月火水木金土日])\s*[）)]", t):
        mon, day = int(m.group(2)), int(m.group(3))
        if m.group(1):
            try:
                d = dt.date(int(m.group(1)), mon, day)
            except ValueError:
                continue
        else:
            d = year_for(mon, day, ref)
        if d:
            out.append((m.group(0), d, m.group(4)))
    return out


def date_mentions(text: str, ref: dt.date) -> list[tuple[str, dt.date]]:
    t = nfkc(strip_placeholders(text))
    out = []
    for m in re.finditer(r"(?:(\d{4})年)?(\d{1,2})\s*月\s*(\d{1,2})\s*日|(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", t):
        if m.group(2):
            mon, day = int(m.group(2)), int(m.group(3))
            if m.group(1):
                try:
                    d = dt.date(int(m.group(1)), mon, day)
                except ValueError:
                    continue
            else:
                d = year_for(mon, day, ref)
        else:
            mon, day = int(m.group(4)), int(m.group(5))
            if not (1 <= mon <= 12 and 1 <= day <= 31):
                continue
            d = year_for(mon, day, ref)
        if d:
            out.append((m.group(0), d))
    return out


def decided_findings(body: str, basics: dict) -> list[tuple[str, str]]:
    """「早めに締め切る」「アーカイブなし」「再開催なし」「二度と配布しない」「値上げ・今の条件で最後」は、
    企画の基本の表に使う人が決めた事がある時だけ通す。"""
    res = []
    plain = nfc(strip_placeholders(body))
    for pat, key, ok_pat in DECIDED:
        m = re.search(pat, plain)
        if not m:
            continue
        val = next((v for k, v in basics.get("items", {}).items() if nfc(k).startswith(key)), "")
        if not val or "〔" in val or not re.search(ok_pat, nfc(val)):
            res.append(("×", f"「{m.group(0)}」— 使う人が決めた時だけ書く言葉。企画の基本の表の「{key}」に、そう決めた事が無い"
                             "（決めていなければ消す。決めていれば表に書いてから写す）"))
    return res


def common_findings(body: str, corpus: dict, who_word: str = "おさる") -> list[tuple[str, str]]:
    """どの配信・投稿でも見ること。(重さ, 中身)。重さは × か △。"""
    res = []
    plain = strip_placeholders(body)
    for pat, why in HYPE:
        for m in re.finditer(pat, nfkc(plain)):
            res.append(("×", f"「{m.group(0)}」— {why}"))
    for pat, why in BACKSTAGE:
        for m in re.finditer(pat, nfc(plain)):
            res.append(("×", f"「{m.group(0)}」— {why}"))
    if who_word and who_word in plain:
        res.append(("×", f"「{who_word}」— おさるの名前・言い回しを、使う人の文に書き写している（使う人の名前で出す物）"))
    for shown, digits, unit in number_tokens(body):
        if not number_known(digits, unit, corpus):
            res.append(("×", f"「{shown}」— データベース・企画の基本・聞き取りメモのどこにも無い数字（実数が無いなら〔実数〕で空ける）"))
    return res
