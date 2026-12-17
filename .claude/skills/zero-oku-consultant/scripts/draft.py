#!/usr/bin/env python3
"""精密診断レポート（①〜④）か、プランの組み直しの「下書き」を、診断の記録とコンプリートシートから作る。

  python3 draft.py --root <作業フォルダ> --top SH03,LI04,SE01                 （レポートの下書き。ゼロ億診断/レポート/<診断日>.md に書く）
  python3 draft.py --root <作業フォルダ> --kind plan --top SH03,LI04,SE01 --date 2026-11-03   （組み直しの下書き。ゼロ億診断/プラン/<日付>.md）
  オプション：--record <診断の記録>（既定は最新）・--print（書かずに画面に出す）

- 番号・名前・特典・頼み方・記入欄は、データから機械で入れる（打ち直さない）
- 〔 〕の所だけ、AIがあなたの答えと数字から書く。〔 〕が残っていると check_report.py が止まる
- 週の順番：最優先の項目の進む先 → 2番目 → 3番目 → 残りの NO の項目の進む先（コンプリートシートの順）→ 足りなければ「確かめるだけ」のタスク
- 1週に1〜2個（1週目は1個）。済んだタスク（記録と 進み具合.md）は入れない
"""
import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import diagnose as DG  # noqa: E402

PH_REASON = "〔ここに、この項目が今のボトルネックである理由を書く（上の「この項目が大事な理由」と、あなたの答え・数字から。数字はあなたの答えにある物だけ）〕"
PH_CHAIN = "〔ここに、ここを直すと続けて良くなることを書く（進む先のタスクと、その次のタスクの名前を使う）〕"
PH_NOW = "〔ここに、あなたの答えと数字から見た今の状態を2〜3文で書く（数字はあなたの答えにある物だけ）〕"
PH_MORNING = "〔ここに、明日の朝一番にやることを1つ書く〕（かかる時間：〔〇分〕／終わりの基準：〔ここに終わりの基準〕）"
PH_NUM = "〔ここに、この週に見る数字を書く（あなたの答えにある数字だけ。持っていない数字は「今は分からない → 測り始める」と書く）〕"
PH_WHY_PLAN = "〔ここに、組み直した理由を、あなたの言葉のまま書く〕"


def done_from_progress(root, upto=None):
    """進み具合.md の「済んだタスク」（upto の日までの報告だけ）"""
    p = C.rec_root(root) / "進み具合.md"
    if not p.exists():
        return set()
    out, cur = set(), None
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            cur = C.parse_date(line)
        elif "済んだタスク" in line and (upto is None or cur is None or cur <= upto):
            out |= {int(x) for x in re.findall(r"No\.(\d{1,3})", line) if 1 <= int(x) <= 106}
    return out


def rng(nums):
    """[17,18,19,22] → 'タスク No.17〜19、タスク No.22'"""
    nums = sorted(nums)
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(f"タスク No.{nums[i]}" + (f"〜{nums[j]}" if j > i else ""))
        i = j + 1
    return "、".join(out)


def memo_to_mark(no):
    parts = []
    for line in C.TASKS[no]["memo"].split("\n"):
        s = line.strip().strip("[]")
        m = re.match(r"^ここに[、\s]*(.+?)を(?:1つ)?入力(?:（.*）)?$", s)
        parts.append((m.group(1) if m else s).strip())
    return f"コンプリートシートのタスク No.{no} の記入欄（{'・'.join(parts)}）を書けたら終わり"


def week_bonus(tasks):
    out = []
    for t in tasks:
        for b in C.TASKS[t]["bonus"]:
            if b not in out:
                out.append(b)
    for t in tasks:
        for it in C.ITEMS["items"]:
            if t in it["tasks"]:
                for b in it["bonus"]:
                    if b not in out:
                        out.append(b)
    return out[:3]


def plan_tasks(r, top, done):
    """週に入れるタスクの並び（最大26）と、そのうち「確かめるだけ」の物。"""
    di = r["dan_index"]
    order, seen = [], set(done)

    def add(ts, tag):
        for t in sorted(ts):
            if t not in seen and C.task_dan(t) <= min(3, di + 1):
                order.append((t, tag))
                seen.add(t)

    for i in top:
        add(C.ITEM_BY_ID[i]["tasks"], "do")
    rest = set()
    for i in r["candidates"]:
        rest |= {t for t in C.ITEM_BY_ID[i]["tasks"] if C.task_dan(t) <= di}
    add(rest, "do")  # TOP3 の後は、残りの NO の進む先をコンプリートシートの順に（今の段の中だけ）
    start, end = path_bounds(r)
    if len(order) < 13:
        add([t for t in range(start, end + 1)], "check")
    if len(order) < 13 and di < 3:
        nd = C.ROADMAP["dan"][di + 1]["range"]
        add(list(range(nd[0], nd[1] + 1)), "check")
    return order[:26]


def path_bounds(r):
    di = r["dan_index"]
    D = C.ROADMAP["dan"][di]
    if di == 0:
        st = C.ROADMAP["stages"][r["stage"]["no"] - 1]
        start = st["next_tasks"][0][0]
    else:
        start = D["range"][0]
    return start, D["check_task"]


def render_path(r, done):
    di = r["dan_index"]
    D = C.ROADMAP["dan"][di]
    do = set()
    for i in r["candidates"]:
        do |= set(C.ITEM_BY_ID[i]["tasks"])
    start, end = path_bounds(r)
    L = [f"- 今の段：{r['dan']}（{r['stage']['name']}・YES {r['yes_total']}/70）→ この段の終わりの確かめ：{C.task_label(end)}"]
    gap = sorted(t for t in do if t < start and t not in done)
    if gap:
        L.append(f"- 先に埋める抜け（{(r['stage']['name'].split(' ')[0]) if di == 0 else r['dan'] + 'の段'}の始まりのタスク No.{start} より前で、NO だった所の進む先）：" + "、".join(C.task_label(t) for t in gap))
    for dd in range(0, di + 1):
        DD = C.ROADMAP["dan"][dd]
        for (a, z), lab in zip(DD["steps"], DD["step_labels"]):
            if z < start:
                continue
            ts = list(range(max(a, start), z + 1))
            dos = [t for t in ts if t in do and t not in done]
            dn = [t for t in ts if t in done]
            chk = [t for t in ts if t not in do and t not in done]
            seg = []
            if dos:
                seg.append("やる＝" + "、".join(C.task_label(t) for t in dos))
            if chk:
                seg.append("確かめるだけ＝" + rng(chk))
            if dn:
                seg.append("済み＝" + rng(dn))
            L.append(f"- {lab}（{rng(ts)}）：" + "／".join(seg))
    if di < 3:
        N = C.ROADMAP["dan"][di + 1]
        L.append(f"- その次の段：{N['name']}（{rng(range(N['range'][0], N['range'][1] + 1))}）：{N['band']}")
    L.append("- NO の項目の進む先を中心に進め、YES の所は確かめるだけにします")
    return L


def render_weeks(order, start):
    n = len(order)
    per = [1] * 13
    extra = max(0, n - 13)
    for k in range(1, 13):
        if extra == 0:
            break
        per[k] = 2
        extra -= 1
    L, pos = [], 0
    for k, (a, z) in enumerate(C.week_ranges(start)):
        ts = order[pos:pos + per[k]]
        pos += per[k]
        L += ["", f"### 第{k + 1}週（{a.isoformat()}〜{z.isoformat()}）"]
        if not ts:
            L += ["- タスク：〔ここに、この週にやるタスクを コンプリートシートのタスク から1つ書く〕", "- 使う特典：〔…〕", "- 終わりの印：〔…〕", f"- 見る数字：{PH_NUM}"]
            continue
        for t, tag in ts:
            L.append(f"- {C.task_label(t)}" + ("（確かめるだけ：済んでいれば印を付けて次へ）" if tag == "check" else ""))
        L.append("- 使う特典：" + "、".join(C.bonus_label(b) for b in week_bonus([t for t, _ in ts])))
        for t, _ in ts:
            ask = C.TASKS[t]["ask"]
            if ask:
                L.append(f"- 頼み方（タスク No.{t}）：「{ask}」")
        if k == 0:
            L.append(f"- 明日の朝一番：{PH_MORNING}")
        L.append("- 終わりの印：" + "／".join(memo_to_mark(t) for t, _ in ts))
        L.append(f"- 見る数字：{PH_NUM}")
    return L


def render_top(r, top):
    L = []
    for n, i in enumerate(top, 1):
        it = C.ITEM_BY_ID[i]
        L += ["", f"### {n}. " + ("最優先：" if n == 1 else "") + f"{i}「{it['q']}」",
              f"- あなたの答え：NO（{it['domain']}・{it['pillar']}）",
              f"- この項目が大事な理由：{it['why']}",
              f"- なぜボトルネックか：{PH_REASON}",
              f"- 直すと続けて良くなること：{PH_CHAIN}",
              "- 進む先：" + "、".join(C.task_label(t) for t in it["tasks"]),
              "- 使う特典：" + ("、".join(C.bonus_label(b) for b in it["bonus"]) if it["bonus"] else "なし")]
    later = r["later"]
    L += ["", "- 後で効く項目（今の段より後ろの段の項目なので、TOP3 には入れていません。段が上がった時に見直します）：" + ("・".join(later) + f"（{len(later)}項目）" if later else "なし")]
    return L


def render_now(r):
    st = C.ROADMAP["stages"][r["stage"]["no"] - 1]
    L = ["## ① 現在地のレポート", ""] + DG.lines_summary(r)
    L.append("- このステージの傾向：" + "".join(st["trend"]))
    L.append("- このステージの主な課題：" + "".join(st["issue"]))
    if r["dan_index"] >= 1:
        L.append("- " + C.ROADMAP["over_1oku"])
    L += ["", PH_NOW]
    return L


def render(r, rec_file, top, kind, d, root):
    done = set(r["done_tasks"]) | done_from_progress(root, d if kind == "plan" else date.fromisoformat(r["date"]) - timedelta(days=1))
    if kind == "report":
        start = date.fromisoformat(r["date"]) + timedelta(days=1)
        L = [f"# ゼロ億ロードマップ4.0 精密診断レポート（{r['date']}）", "",
             f"おさる式のAIコンサルとして、あなたの73問の答えと事業のことから、現在地・ボトルネック TOP3・あなたオリジナルの0→億達成プラン・次の診断の日をまとめました。もとにした記録：{rec_file}", ""]
        L += render_now(r)
        L += ["", "## ② ボトルネック TOP3"] + render_top(r, top)
    else:
        start = d + timedelta(days=1)
        L = [f"# 0→億達成プランの組み直し（{d.isoformat()}）", "",
             f"- もとにした診断：{rec_file}（今の段：{r['dan']}・{r['stage']['name']}）",
             f"- 組み直した理由：{PH_WHY_PLAN}",
             "- 済んだタスク：" + ("、".join(C.task_label(t) for t in sorted(done)) if done else "まだ無し"),
             "- 前のプランは消さずに残しています",
             "- 最優先：" + f"{top[0]}「{C.ITEM_BY_ID[top[0]]['q']}」"]
    L += ["", "## ③ あなたオリジナルの0→億達成プラン", "", "### 億までの道筋", ""] + render_path(r, done)
    L += ["", "### 直近90日（13週）の行動", "", "1週に1〜2個ずつ進めます。売上の予想は書きません。数字はあなたの答えにある物だけを使います。"]
    L += render_weeks(plan_tasks(r, top, done), start)
    L += ["", "## ④ 次の診断の日", "", f"- 次の診断の日：{r['next_date']}（1か月ごとに受け直して、前回の自分と比べます）", "",
          "## 最後に", "", "このプランで直したい所はありますか？ 直したい所をそのまま伝えてください。プランを日付つきで新しく作り直します。", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--record")
    ap.add_argument("--top", required=True)
    ap.add_argument("--kind", choices=["report", "plan"], default="report")
    ap.add_argument("--date")
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    root = C.find_root(a.root)
    recs = C.list_records(root, "診断")
    rec = Path(a.record) if a.record else (recs[-1] if recs else None)
    if not rec:
        print("× 診断の記録がありません。先に diagnose.py で記録してください")
        return 2
    r = C.read_record(rec)
    top = [x.strip() for x in a.top.split(",") if x.strip()]
    bad = [i for i in top if i not in C.ITEM_BY_ID]
    if bad:
        print("× 知らない ID：" + "、".join(bad))
        return 2
    if len(top) != 3 or len(set(top)) != 3:
        print("× TOP3 は違う ID を3つ渡してください（候補が3つ無い時は references/03_ボトルネックの決め方.md）")
        return 2
    notno = [i for i in top if r["answers"][i] != "N"]
    late = [i for i in top if i in r["later"]]
    if notno or late:
        print("× TOP3 に入れられない ID：" + "、".join(notno + late) + "（YES の項目と、今の段より後ろの段の項目は入れない）")
        return 2
    d = date.fromisoformat(a.date) if a.date else date.today()
    rec_file = f"{C.REC_DIR}/診断/{C.nfc(rec.name)}"
    text = render(r, rec_file, top, a.kind, d, root)
    if a.print:
        print(text)
        return 0
    kind_dir = "レポート" if a.kind == "report" else "プラン"
    out_dir = C.sub_dir(root, kind_dir)
    base = r["date"] if a.kind == "report" else d.isoformat()
    name, k = f"{base}.md", 2
    while (out_dir / name).exists():
        name = f"{base}_{k}.md"
        k += 1
    (out_dir / name).write_text(text, encoding="utf-8")
    print(f"下書きを書きました：{C.REC_DIR}/{kind_dir}/{name}")
    print("〔 〕の所を書いてから、check_report.py で確かめてください")
    return 0


if __name__ == "__main__":
    sys.exit(main())
