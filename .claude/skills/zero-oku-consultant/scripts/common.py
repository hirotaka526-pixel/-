"""zero-oku-consultant の共通の部品（ほかのスクリプトが読み込む）。

- データ（診断項目・コンプリートシートのタスク・特典の一覧・段とステージ）を読む
- 作業フォルダの記録の場所（ゼロ億診断/）を決める
- 名前を比べる時は NFC にそろえる（macOS は「パ」を「ハ＋゜」で返すことがある）
外のサービスにはつながない。標準の Python だけで動く。
"""
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SKILL = HERE.parent
REC_DIR = "ゼロ億診断"
DAN_NAMES = ["0→1億", "1億→10億", "10億→30億", "30億→50億"]


def nfc(s):
    return unicodedata.normalize("NFC", s)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


ITEMS = load("diagnosis_items.json")
TASKS = {t["no"]: t for t in load("no1_tasks.json")["tasks"]}
BONUS = {b["no"]: b["name"] for b in load("bonuses.json")["bonuses"]}
ROADMAP = load("roadmap.json")
DOMAINS = ITEMS["domains"]
ITEM_BY_ID = {it["id"]: it for it in ITEMS["items"]}
ORDER = [it["id"] for it in ITEMS["items"]]
CHECK_IDS = [s["id"] for s in ITEMS["stage_checks"]]


def dan_index(name):
    return DAN_NAMES.index(name)


def task_dan(no):
    return dan_index(TASKS[no]["stage"])


def task_label(no):
    return f"タスク No.{no}「{TASKS[no]['title']}」"


def bonus_label(no):
    return f"特典 No.{no}『{BONUS[no]}』"


def stage_of(yes):
    for s in ROADMAP["stages"]:
        if s["yes"][0] <= yes <= s["yes"][1]:
            return s
    raise ValueError(yes)


def add_month(d: date) -> date:
    """1か月後の同じ日（無い日は、その月の最後の日）。"""
    y, m = (d.year + (d.month // 12), d.month % 12 + 1)
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def parse_date(s):
    m = re.search(r"(20\d\d)[-/年](\d{1,2})[-/月](\d{1,2})", s)
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def find_root(root=None):
    return Path(root).resolve() if root else Path.cwd().resolve()


def rec_root(root):
    return Path(root) / REC_DIR


def list_records(root, kind):
    """kind = 診断 / レポート / プラン。日付の古い順に返す（NFC で比べる）。"""
    base = rec_root(root)
    if not base.exists():
        return []
    sub = None
    for p in base.iterdir():
        if p.is_dir() and nfc(p.name) == kind:
            sub = p
    if not sub:
        return []
    out = [p for p in sub.iterdir() if p.is_file() and p.suffix == ".md" and parse_date(p.name)]
    return sorted(out, key=lambda p: (parse_date(p.name), nfc(p.name)))


def sub_dir(root, kind):
    base = rec_root(root)
    if base.exists():
        for p in base.iterdir():
            if p.is_dir() and nfc(p.name) == kind:
                return p
    d = base / kind
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_record(path):
    """診断の記録（diagnose.py が書いた md）の中の機械用の json を読む。"""
    t = Path(path).read_text(encoding="utf-8")
    m = re.search(r"```json\n(.*?)\n```", t, re.S)
    if not m:
        raise ValueError(f"診断の記録に機械用の部分がありません：{path}")
    return json.loads(m.group(1))


def match_bracket(s, i, open_c="「", close_c="」"):
    """s[i] が open_c の時、対応する close_c の位置を返す（入れ子に対応）。無ければ -1。"""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == open_c:
            depth += 1
        elif s[j] == close_c:
            depth -= 1
            if depth == 0:
                return j
    return -1


def week_ranges(start: date, n=13):
    return [(start + timedelta(days=7 * k), start + timedelta(days=7 * k + 6)) for k in range(n)]
