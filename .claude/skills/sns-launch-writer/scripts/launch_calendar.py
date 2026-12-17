#!/usr/bin/env python3
"""launch_calendar.py — 黄金スケジュール（ローンチの配信の予定表）を読んで、日付と曜日つきで出す。

日付と曜日は手で数えない。必ずこのスクリプトで出す。

読む物（上から順に探す）
  1. --sheet で渡したファイル（黄金スケジュールシートを「ファイル → ダウンロード」で落とした CSV・TSV・XLSX）
  2. --sheet が無い時は、作業フォルダ（--start）とその1つ下のフォルダから、見出しに「配信の型」「文面のひな型」がある CSV・TSV・XLSX を探す
  3. どれも無い時は、このスキルに入っている assets/golden_schedule.json（シートと同じ中身）を、--day1 の日付から計算する

使い方
  python3 scripts/launch_calendar.py milestones --day1 2027-02-19            # 節目（Part 1）の日付
  python3 scripts/launch_calendar.py list --day1 2027-02-19 --period オファー〜締切 --kind list
  python3 scripts/launch_calendar.py list --sheet 黄金スケジュール.csv --date 2027-02-26
  python3 scripts/launch_calendar.py show 79 80 81 --day1 2027-02-19        # 行の狙いと文面のひな型
  python3 scripts/launch_calendar.py when 募集開始-3 Day1+0 締切-1 --day1 2027-02-19
  python3 scripts/launch_calendar.py type T11 R5                            # 配信の型の骨格と気をつけること
  python3 scripts/launch_calendar.py --selftest

よく使うオプション
  --day1 YYYY-MM-DD      1回目のLIVEの日（シートを使わない時は必須）
  --deadline YYYY-MM-DD  申込の締切の日（決まっていれば。無ければ Day1 の14日後）
  --set 節目=日数        節目の日数を変える（例：--set 事前LIVE=-2 --set まとめセミナー=2）。何度でも書ける
  --period 期の名前      募集前 / 募集期 / 5日間のLIVE / オファー〜締切 / 締切後（シートの「期」）
  --kind sns|list|all    SNS の投稿の行だけ／リスト配信（公式LINE・オプチャ・メール）の行だけ
  --date / --from / --to 日付で絞る（YYYY-MM-DD）
  --rows 79-90,93        行の番号で絞る
  --todo                 シートで「済んだチェック」が付いた行を外す
  --json                 JSON で出す

終了コード  0 = 出せた ／ 1 = 読めない・日付が決まらない ／ 2 = 使い方の誤り
外のサービスには一切つながない。ファイルは1つも書き換えない。
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import re
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ASSET = HERE.parent / "assets" / "golden_schedule.json"
WD = "月火水木金土日"
PERIODS = ["募集前", "募集期", "5日間のLIVE", "オファー〜締切", "締切後"]
SNS_WORDS = ["X", "Instagram", "インスタ", "TikTok", "Threads", "YouTube", "Facebook", "ブログ"]
LIST_WORDS = ["公式LINE", "オプチャ", "オープンチャット", "メール", "LINE"]


def nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s if s is not None else ""))


def norm_head(s: str) -> str:
    return re.sub(r"\s+", "", nfc(s))


def fmt(d: dt.date | None) -> str:
    return f"{d.isoformat()}（{WD[d.weekday()]}）" if d else "（日付は空）"


def parse_date(s: str) -> dt.date | None:
    s = nfc(s).strip()
    m = re.match(r"^(\d{4})[/\-.年](\d{1,2})[/\-.月](\d{1,2})", s)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def kind_of(media: str) -> str:
    m = nfc(media)
    if "YouTube LIVE" in m:
        return "event"
    is_list = any(w in m for w in LIST_WORDS)
    is_sns = any(re.search(rf"(^|[^A-Za-z]){re.escape(w)}([^A-Za-z]|$)", m) for w in SNS_WORDS)
    if is_list:
        return "list"
    if is_sns:
        return "sns"
    return "other"


# ---------------------------------------------------------------- 読む（シートの書き出し）
def read_xlsx(path: Path) -> list[list[str]]:
    """XLSX の1枚目のシートを、表示されていた値（式は計算済みの値）で読む。"""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        names = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not names:
            return []
        first = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in names else names[0]
        root = ET.fromstring(z.read(first))
    out: list[list[str]] = []
    for row in root.iter(f"{{{ns['m']}}}row"):
        cells: dict[int, str] = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r", "")
            letters = re.match(r"[A-Z]+", ref)
            col = 0
            for ch in (letters.group(0) if letters else "A"):
                col = col * 26 + (ord(ch) - 64)
            t = c.get("t", "")
            v = c.find("m:v", ns)
            val = ""
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{ns['m']}}}t"))
            elif t == "b" and v is not None:
                val = "TRUE" if v.text == "1" else "FALSE"
            elif v is not None:
                val = v.text or ""
            cells[col - 1] = val
        if cells:
            width = max(cells) + 1
            out.append([cells.get(i, "") for i in range(width)])
        else:
            out.append([])
    return out


def read_table(path: Path) -> list[list[str]]:
    suf = path.suffix.lower()
    if suf == ".xlsx":
        return read_xlsx(path)
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp932", "utf-8"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    delim = "\t" if suf == ".tsv" else ","
    return [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)]


HEADS = {"no": "番号", "ph": "期", "base": "基準の日", "d": "何日後", "date": "日付", "wd": "曜", "t": "時刻",
         "m": "媒体", "ty": "配信の型", "aim": "狙い", "tp": "文面のひな型", "done": "済んだ"}


def find_header(table: list[list[str]]) -> tuple[int, dict] | None:
    for i, row in enumerate(table[:20]):
        heads = [norm_head(c) for c in row]
        if "配信の型" in heads and "文面のひな型" in heads:
            cols = {}
            for key, word in HEADS.items():
                for j, h in enumerate(heads):
                    if h.startswith(word) and key not in cols:
                        cols[key] = j
            return i, cols
    return None


def load_sheet(path: Path) -> dict:
    table = read_table(path)
    hit = find_header(table)
    if not hit:
        raise ValueError(f"見出し（配信の型・文面のひな型）が見つかりません：{path.name}")
    hi, cols = hit
    get = lambda r, k: nfc(r[cols[k]]).strip() if k in cols and cols[k] < len(r) else ""  # noqa: E731
    milestones, rows = [], []
    ph = ""
    for r in table[hi + 1:]:
        if not any(nfc(c).strip() for c in r):
            continue
        no, ty = get(r, "no"), get(r, "ty")
        if get(r, "ph"):
            ph = get(r, "ph").replace("\n", "")
        if ty.startswith("【節目】"):
            milestones.append({"key": no, "base": get(r, "base"), "d": get(r, "d"), "t": get(r, "t"),
                               "m": get(r, "m").replace("\n", ""), "name": ty.replace("\n", ""), "aim": get(r, "aim"), "tp": get(r, "tp"),
                               "date": parse_date(get(r, "date"))})
        elif re.fullmatch(r"\d+", no):
            done = get(r, "done").upper() in ("TRUE", "1", "✓", "☑", "済", "YES")
            rows.append({"no": int(no), "ph": ph, "base": get(r, "base"), "d": get(r, "d"), "t": get(r, "t"),
                         "m": get(r, "m").replace("\n", ""), "ty": ty.replace("\n", ""), "aim": get(r, "aim"),
                         "tp": get(r, "tp"), "date": parse_date(get(r, "date")), "done": done})
    if not rows:
        raise ValueError(f"配信の行が1つもありません：{path.name}")
    return {"source": f"シートの書き出し（{path.name}）", "milestones": milestones, "rows": rows}


def find_sheet(start: Path) -> Path | None:
    cands = []
    for base in [start] + [p for p in sorted(start.iterdir()) if p.is_dir() and not p.name.startswith(".")]:
        try:
            files = list(base.iterdir())
        except OSError:
            continue
        for f in files:
            if f.is_file() and f.suffix.lower() in (".csv", ".tsv", ".xlsx"):
                try:
                    t = read_table(f)
                except Exception:  # noqa: BLE001
                    continue
                if find_header(t):
                    cands.append(f)
    if not cands:
        return None
    return max(cands, key=lambda p: p.stat().st_mtime)


# ---------------------------------------------------------------- 計算（シートが無い時）
def to_int(v) -> int | None:
    s = nfc(v).strip().replace("−", "-").replace("ー", "-").replace("＋", "+").replace("+", "")
    if s in ("", "—", "-"):
        return None
    try:
        return int(s)
    except ValueError:
        return None


def compute(day1: dt.date, deadline: dt.date | None, sets: dict) -> dict:
    data = json.loads(ASSET.read_text(encoding="utf-8"))
    ms = data["milestones"]
    for m in ms:
        if m["key"] in sets:
            m["d"] = sets[m["key"]]
    dates: dict[str, dt.date | None] = {}

    def date_of(key: str, depth=0):
        if key in dates:
            return dates[key]
        if depth > 20:
            return None
        m = next((x for x in ms if x["key"] == key), None)
        if m is None:
            return None
        if key == "Day1":
            dates[key] = day1
        elif key == "締切" and deadline:
            dates[key] = deadline
        else:
            d = to_int(m["d"])
            b = date_of(m["base"], depth + 1) if m["base"] else None
            dates[key] = (b + dt.timedelta(days=d)) if (b and d is not None) else None
        return dates[key]

    for m in ms:
        m["date"] = date_of(m["key"])
    rows = []
    for r in data["rows"]:
        d = to_int(r["d"])
        b = dates.get(r["base"]) if r["base"] else None
        if r["base"] and r["base"] not in dates:
            b = date_of(r["base"])
        rows.append({**r, "date": (b + dt.timedelta(days=d)) if (b and d is not None) else None, "done": False})
    src = f"スキルに入っている黄金スケジュール（Day1＝{fmt(day1)}）"
    return {"source": src, "milestones": ms, "rows": rows, "types": data["types"]}


def load(a) -> dict:
    sets = {}
    for s in a.set or []:
        if "=" not in s:
            raise SystemExit(f"--set は 節目=日数 の形で書いてください：{s}")
        k, v = s.split("=", 1)
        iv = to_int(v)
        sets[nfc(k).strip()] = "" if iv is None else iv
    sheet = Path(a.sheet).expanduser() if a.sheet else None
    if sheet is None and not a.day1:
        sheet = find_sheet(Path(a.start).expanduser().resolve())
    if sheet is not None:
        if not sheet.is_file():
            raise SystemExit(f"ファイルがありません：{sheet}")
        res = load_sheet(sheet)
        res["types"] = json.loads(ASSET.read_text(encoding="utf-8"))["types"]
        if sets or a.day1 or a.deadline:
            print("※ シートを読んだので、--day1・--deadline・--set は使っていません（日付はシートの値）", file=sys.stderr)
        return res
    if not a.day1:
        raise SystemExit("シートの書き出し（CSV・TSV・XLSX）が見つかりません。--sheet でファイルを渡すか、--day1 で1回目のLIVEの日を渡してください。")
    day1 = parse_date(a.day1)
    if not day1:
        raise SystemExit(f"--day1 の日付が読めません：{a.day1}（例：2027-02-19）")
    deadline = parse_date(a.deadline) if a.deadline else None
    return compute(day1, deadline, sets)


# ---------------------------------------------------------------- 絞る・出す
def parse_rows(spec: str) -> set[int]:
    out = set()
    for part in nfc(spec).replace("、", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def time_key(t: str) -> str:
    m = re.search(r"(\d{1,2}):(\d{2})", nfc(t))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else "99:99"


def select(res: dict, a) -> list[dict]:
    rows = res["rows"]
    if a.rows:
        want = parse_rows(a.rows)
        rows = [r for r in rows if r["no"] in want]
    if a.period:
        p = nfc(a.period).replace("～", "〜").replace("~", "〜")
        rows = [r for r in rows if nfc(r["ph"]).replace("\n", "") == p]
    if a.kind and a.kind != "all":
        rows = [r for r in rows if kind_of(r["m"]) == a.kind or (a.kind == "sns" and kind_of(r["m"]) == "event")]
    if a.media:
        rows = [r for r in rows if nfc(a.media) in nfc(r["m"])]
    import operator
    for attr, op in (("date", operator.eq), ("from_", operator.ge), ("to", operator.le)):
        v = getattr(a, attr)
        if v:
            d = parse_date(v)
            if not d:
                raise SystemExit(f"日付が読めません：{v}")
            rows = [r for r in rows if r["date"] and op(r["date"], d)]
    if a.todo:
        rows = [r for r in rows if not r.get("done")]
    return rows


def show_list(res, rows, as_json):
    if as_json:
        print(json.dumps([{**r, "date": r["date"].isoformat() if r["date"] else None,
                           "weekday": WD[r["date"].weekday()] if r["date"] else None,
                           "kind": kind_of(r["m"])} for r in rows], ensure_ascii=False, indent=1))
        return
    print(f"読んだ物：{res['source']}　／　{len(rows)} 行")
    print("番号 | 日付 | 時刻 | 媒体 | 配信の型 | 済み")
    for r in rows:
        print(f"{r['no']:>3} | {fmt(r['date'])} | {r['t']} | {r['m']} | {r['ty']} | {'済' if r.get('done') else ''}")
    blank = [r["no"] for r in rows if not r["date"]]
    if blank:
        print(f"※ 日付が空の行：{', '.join(map(str, blank))}（シートの「何日後」が空。使う人と日を決める）")


def show_rows(res, nos):
    want = set(nos)
    for r in res["rows"]:
        if r["no"] in want:
            print("=" * 60)
            print(f"行 {r['no']}｜{fmt(r['date'])} {r['t']}｜{r['m']}｜{r['ty']}")
            print(f"期：{r['ph']}　基準の日：{r['base'] or '—'}　何日後：{r['d'] if r['d'] != '' else '空'}")
            print(f"狙い：{r['aim']}")
            print("文面のひな型：")
            print(r["tp"])
    print("=" * 60)


def show_milestones(res, as_json):
    if as_json:
        print(json.dumps([{**m, "date": m["date"].isoformat() if m.get("date") else None} for m in res["milestones"]],
                         ensure_ascii=False, indent=1))
        return
    print(f"読んだ物：{res['source']}")
    for m in res["milestones"]:
        print(f"{m['key']:<8} | {fmt(m.get('date'))} | {m['t']} | {m['name'].replace('【節目】', '')}")


def when(res, exprs):
    dates = {m["key"]: m.get("date") for m in res["milestones"]}
    ok = True
    for e in exprs:
        m = re.fullmatch(r"(.+?)([+\-−]\d+)?", nfc(e).strip())
        key = m.group(1)
        off = int(m.group(2).replace("−", "-")) if m.group(2) else 0
        base = dates.get(key)
        if base is None:
            print(f"{e} → （{key} の日付が決まっていません。節目の名前：{'・'.join(dates)}）")
            ok = False
            continue
        print(f"{e} → {fmt(base + dt.timedelta(days=off))}")
    return 0 if ok else 1


def show_types(res, codes):
    types = res.get("types") or json.loads(ASSET.read_text(encoding="utf-8"))["types"]
    for c in codes:
        t = next((x for x in types if x["code"].upper() == c.upper()), None)
        if not t:
            print(f"{c}：その記号の型はありません（{', '.join(x['code'] for x in types)}）")
            continue
        print("=" * 60)
        print(f"{t['code']} {t['name']}（{t['group']}）")
        print(f"いつ：{t['when']}")
        print(f"骨格：{t['skeleton']}")
        print(f"気をつけること：{t['tip']}")
        print(f"シートで使っている行：{t['rows']}")
    print("=" * 60)


# ---------------------------------------------------------------- 試す
def selftest() -> int:
    ok = True
    a = argparse.Namespace(set=["まとめセミナー=2"], sheet=None, day1="2027-02-19", deadline=None, start=".")
    res = load(a)
    ms = {m["key"]: m["date"] for m in res["milestones"]}
    c1 = ms["締切"] == dt.date(2027, 3, 5) and ms["募集開始"] == dt.date(2027, 2, 13) and ms["まとめセミナー"] == dt.date(2027, 3, 1)
    print(f"  {'○' if c1 else '×'} 節目の計算（Day1＋14日＝締切・Day1−6日＝募集開始・Day5＋2日＝まとめセミナー）")
    ok &= c1
    r79 = next(r for r in res["rows"] if r["no"] == 79)
    c2 = r79["date"] == dt.date(2027, 2, 25) and r79["ty"].startswith("T05")
    print(f"  {'○' if c2 else '×'} 行79（オファーの回の開始）＝ Day4 の日")
    ok &= c2
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        f = t / "黄金スケジュール.csv"
        with f.open("w", encoding="utf-8", newline="") as fo:
            w = csv.writer(fo)
            w.writerow(["このシートは…"])
            w.writerow(["番号\n・節目", "期", "基準の日", "何日後\n（−は前）", "日付\n（自動）", "曜", "時刻", "媒体", "配信の型", "狙い", "文面のひな型", "済んだ\nチェック"])
            w.writerow(["【Part 1】…"])
            w.writerow(["Day1", "あなたの\nローンチの日程", "（入力）", "", "2027/02/19", "金", "21:00", "YouTube LIVE", "【節目】Day1（1回目のLIVE）", "", "", "FALSE"])
            w.writerow(["締切", "", "Day1", "14", "2027/03/05", "金", "23:59", "審査フォーム", "【節目】申込の締切", "", "", "FALSE"])
            w.writerow(["② 5日間の LIVE"])
            w.writerow(["79", "オファー〜締切", "Day4", "0", "2027/02/25", "木", "21:00", "オプチャ", "T05 Day当日のリマインド（開始・オファーの回）", "狙い", "本文", "TRUE"])
            w.writerow(["80", "", "Day4", "1", "2027/02/26", "金", "0:30", "メール（LPの登録者）", "T11 審査フォームの公開（メール）", "狙い", "本文", "FALSE"])
        found = find_sheet(t)
        res2 = load_sheet(found) if found else None
        c3 = bool(res2) and len(res2["rows"]) == 2 and res2["rows"][1]["ph"] == "オファー〜締切" and res2["rows"][0]["done"]
        print(f"  {'○' if c3 else '×'} シートの CSV を見つけて読めた（期の結合・済んだチェック）")
        ok &= bool(c3)
        a2 = argparse.Namespace(rows=None, period=None, kind="list", media=None, date=None, from_=None, to=None, todo=True)
        c4 = bool(res2) and [r["no"] for r in select(res2, a2)] == [80]
        print(f"  {'○' if c4 else '×'} 済んだ行を外す（--todo）")
        ok &= bool(c4)
        # XLSX（共有文字列・式の値・真偽）
        x = t / "シート.xlsx"
        with zipfile.ZipFile(x, "w") as z:
            z.writestr("xl/sharedStrings.xml",
                       '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       '<si><t>配信の型</t></si><si><t>文面のひな型</t></si><si><t>番号</t></si><si><t>T11 審査フォームの公開</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml",
                       '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                       '<row r="1"><c r="A1" t="s"><v>2</v></c><c r="E1" t="inlineStr"><is><t>日付</t></is></c><c r="I1" t="s"><v>0</v></c><c r="K1" t="s"><v>1</v></c></row>'
                       '<row r="2"><c r="A2"><v>81</v></c><c r="E2" t="str"><f>TEXT(1,"yyyy/mm/dd")</f><v>2027/02/26</v></c><c r="I2" t="s"><v>3</v></c><c r="K2" t="inlineStr"><is><t>本文</t></is></c><c r="L2" t="b"><v>1</v></c></row>'
                       '</sheetData></worksheet>')
        res3 = load_sheet(x)
        c5 = res3["rows"][0]["no"] == 81 and res3["rows"][0]["date"] == dt.date(2027, 2, 26)
        print(f"  {'○' if c5 else '×'} XLSX を読めた（式の値・共有文字列）")
        ok &= c5
    c6 = kind_of("オプチャ") == "list" and kind_of("X（企画ポストの引用）") == "sns" and kind_of("YouTube LIVE") == "event" \
        and kind_of("集客LP → メール→ オプチャ") == "list"
    print(f"  {'○' if c6 else '×'} 媒体の分け方（SNS／リスト配信／LIVE）")
    ok &= c6
    print("selftest：" + ("問題なし" if ok else "問題あり"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="list", help="milestones / list / show / when / type")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--sheet")
    ap.add_argument("--start", default=".")
    ap.add_argument("--day1")
    ap.add_argument("--deadline")
    ap.add_argument("--set", action="append")
    ap.add_argument("--period")
    ap.add_argument("--kind", choices=["sns", "list", "all"])
    ap.add_argument("--media")
    ap.add_argument("--date")
    ap.add_argument("--from", dest="from_")
    ap.add_argument("--to")
    ap.add_argument("--rows")
    ap.add_argument("--todo", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.cmd == "type":
        show_types({}, a.args)
        return 0
    try:
        res = load(a)
    except (ValueError, OSError) as e:
        print(str(e), file=sys.stderr)
        return 1
    if a.cmd == "milestones":
        show_milestones(res, a.json)
    elif a.cmd == "list":
        show_list(res, select(res, a), a.json)
    elif a.cmd == "show":
        show_rows(res, [int(x) for x in a.args])
    elif a.cmd == "when":
        return when(res, a.args)
    else:
        print(f"知らない使い方です：{a.cmd}（milestones / list / show / when / type）", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
