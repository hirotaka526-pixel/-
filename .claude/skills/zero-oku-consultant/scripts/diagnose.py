#!/usr/bin/env python3
"""達成度診断の答え（73問）と事業のことから、現在地を計算して記録する。

  python3 diagnose.py --root <作業フォルダ> --answers <答えのファイル> --profile <事業のことのファイル> [--date 2026-10-20]
  python3 diagnose.py --root <作業フォルダ> --answers <答えのファイル> --check      （数えるだけ・書かない）
  python3 diagnose.py --selftest

- 答えのファイル：ページの診断カードの「AIに渡す文」をそのまま貼った物か、「SH01=Y」「SH01 はい」のように ID と答えを並べた物
  （D1〜D3 と70問。はい／いいえ・Y／N・YES／NO・○／× のどれでもよい）
- 事業のことのファイル：「ジャンル：〜」のように1行1項目（references/01_聞くこと.md の形）。分からない数字は「分からない」と書く
- 書く物：<作業フォルダ>/ゼロ億診断/診断/<診断日>.md（同じ日が既にあれば _2 を付ける。前の記録は消さない）
- 計算すること：今の段（D1〜D3 の最初の NO）・ステージ（YES の数）・7つの領域の YES・まず見直す領域・2本柱の割合・
  NO の項目と進む先（No.1 の順番）・ボトルネックの候補の順番・前回の記録との違い・次の診断の日（1か月後）
"""
import argparse
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ID_RE = re.compile(r"(D[1-3]|SH\d\d|SN\d\d|LI\d\d|SE\d\d|LA\d\d|AI\d\d|MI\d\d)\s*[=:：]?\s*(はい|いいえ|YES|NO|Yes|No|yes|no|Y|N|y|n|○|×|◯)(?![A-Za-z])")
YES = {"はい", "YES", "Yes", "yes", "Y", "y", "○", "◯"}

PROFILE_KEYS = ["ジャンル", "商品と価格", "いちばんの悩み", "直近3か月の月の売上", "リストの数", "月の登録数",
                "月の相談・面談の数", "成約率", "週に使える時間", "一緒にやる人", "済んだタスク", "そのほかの数字"]
REQUIRED = ["ジャンル", "商品と価格", "いちばんの悩み"]


def parse_answers(text):
    text = C.nfc(text)
    ans, dup = {}, []
    for m in ID_RE.finditer(text):
        k, v = m.group(1), m.group(2)
        if k in ans and ans[k] != (v in YES):
            dup.append(k)
        ans[k] = v in YES
    card = {}
    m = re.search(r"診断日[：:]\s*(20\d\d-\d\d-\d\d)", text)
    if m:
        card["date"] = m.group(1)
    m = re.search(r"YESの数[：:]\s*(\d+)\s*/\s*70", text)
    if m:
        card["yes"] = int(m.group(1))
    m = re.search(r"今の段[：:]\s*([0-9億→]+)", text)
    if m:
        card["dan"] = m.group(1)
    return ans, dup, card


def parse_profile(text):
    prof = {}
    for line in C.nfc(text).splitlines():
        line = line.strip().lstrip("-・* ").strip()
        m = re.match(r"^([^：:]{1,20})[：:]\s*(.*)$", line)
        if m and m.group(1).strip() in PROFILE_KEYS:
            prof[m.group(1).strip()] = m.group(2).strip()
    return prof


def done_tasks(text):
    return sorted({int(x) for x in re.findall(r"No\.?\s*(\d{1,3})", text or "") if 1 <= int(x) <= 106})


def compute(ans, prof, d: date, prev=None):
    checks = {k: ans[k] for k in C.CHECK_IDS}
    di = 3
    for i, k in enumerate(C.CHECK_IDS):
        if not checks[k]:
            di = i
            break
    dan = C.DAN_NAMES[di]
    yes_total = sum(1 for i in C.ORDER if ans[i])
    st = C.stage_of(yes_total)
    doms = []
    for dm in C.DOMAINS:
        ids = [it["id"] for it in C.ITEMS["items"] if it["domain"] == dm]
        doms.append({"name": dm, "yes": sum(1 for i in ids if ans[i]), "of": len(ids)})
    low = min(doms, key=lambda x: (x["yes"], C.DOMAINS.index(x["name"])))
    pillars = []
    for pn, of in C.ROADMAP["pillars"].items():
        ids = [it["id"] for it in C.ITEMS["items"] if it["pillar"] == pn]
        assert len(ids) == of
        y = sum(1 for i in ids if ans[i])
        pillars.append({"name": pn, "yes": y, "of": of, "pct": round(y * 100 / of)})
    no_items = [C.ITEM_BY_ID[i] for i in C.ORDER if not ans[i]]
    no_items.sort(key=lambda it: (it["tasks"][0], it["n"]))  # 進む先の1つ目（その項目の主な行き先）のコンプリートシートの順
    cand = [it["id"] for it in no_items if C.dan_index(it["stage"]) <= di]
    later = [it["id"] for it in no_items if C.dan_index(it["stage"]) > di]
    res = {
        "date": d.isoformat(), "dan": dan, "dan_index": di,
        "checks": {k: ("はい" if v else "いいえ") for k, v in checks.items()},
        "yes_total": yes_total, "stage": {"no": st["no"], "name": st["name"], "yes": st["yes"]},
        "domains": doms, "lowest": {"name": low["name"], "yes": low["yes"]},
        "pillars": pillars, "no_items": [it["id"] for it in no_items], "candidates": cand, "later": later,
        "next_date": C.add_month(d).isoformat(),
        "answers": {k: ("Y" if ans[k] else "N") for k in C.CHECK_IDS + C.ORDER},
        "profile": prof, "done_tasks": done_tasks(prof.get("済んだタスク", "")),
        "prev": None,
    }
    if prev:
        p = prev["data"]
        pd = {x["name"]: x["yes"] for x in p["domains"]}
        pp = {x["name"]: x["yes"] for x in p["pillars"]}
        res["prev"] = {
            "file": prev["file"], "date": p["date"], "dan": p["dan"], "stage": p["stage"]["name"],
            "yes_total": p["yes_total"], "yes_diff": yes_total - p["yes_total"],
            "domains": [{"name": x["name"], "before": pd[x["name"]], "after": x["yes"], "diff": x["yes"] - pd[x["name"]]} for x in doms],
            "pillars": [{"name": x["name"], "before": pp[x["name"]], "after": x["yes"], "diff": x["yes"] - pp[x["name"]]} for x in pillars],
            "now_yes": [i for i in C.ORDER if ans[i] and p["answers"][i] == "N"],
            "now_no": [i for i in C.ORDER if not ans[i] and p["answers"][i] == "Y"],
        }
    return res


def sign(n):
    return f"+{n}" if n > 0 else (f"±0" if n == 0 else f"{n}")


def lines_summary(r):
    """レポートの①にそのまま使う行（check_report.py も同じ関数で照らす）。"""
    ck = " ".join(f"{k}={v}" for k, v in r["checks"].items())
    L = [
        f"- 診断日：{r['date']}",
        f"- 今の段：{r['dan']}（段の確かめ：{ck}）",
        f"- ステージ：{r['stage']['name']}（YES {r['yes_total']}/70）",
        "- 7つの領域の YES：" + "・".join(f"{x['name']} {x['yes']}/{x['of']}" for x in r["domains"]),
        f"- まず見直す領域：{r['lowest']['name']}（{r['lowest']['yes']}/10）",
        "- 2本柱の割合：" + "・".join(f"{x['name']} {x['yes']}/{x['of']}（{x['pct']}%）" for x in r["pillars"]),
    ]
    if r["prev"]:
        p = r["prev"]
        dd = "・".join(f"{x['name']} {sign(x['diff'])}" for x in p["domains"])
        pl = "・".join(f"{x['name']} {x['before']}→{x['after']}" for x in p["pillars"])
        L.append(f"- 前回からの伸び：前回（{p['date']}）から YES {sign(p['yes_diff'])}（{p['yes_total']}→{r['yes_total']}）。領域：{dd}。2本柱：{pl}")
        L.append(f"- 新しく YES になった項目：{('・'.join(p['now_yes']) if p['now_yes'] else 'なし')}／YES から NO に戻った項目：{('・'.join(p['now_no']) if p['now_no'] else 'なし')}")
    else:
        L.append("- 前回からの伸び：初めての診断です（次の診断から、前回との違いをここに出します）")
    return L


def record_md(r):
    L = ["---", "種類: 達成度診断の記録", f"診断日: {r['date']}", "---",
         f"# 達成度診断の記録（{r['date']}）", "",
         "このファイルは diagnose.py が書きました。手で直さず、答えが変わった時は診断し直してください（前の記録は残します）。", "",
         "## 事業のこと・数字（あなたの答えのまま）", "", "| 項目 | 答え |", "|---|---|"]
    for k in PROFILE_KEYS:
        L.append(f"| {k} | {r['profile'].get(k, '（まだ聞いていない）')} |")
    L += ["", "## 結果", ""] + lines_summary(r)
    L += ["", "## NO だった項目と進む先（コンプリートシートの順番）", "",
          "| 順 | ID | 問い | 段 | 進む先 | 使う特典 | 候補 |", "|---|---|---|---|---|---|---|"]
    for n, i in enumerate(r["no_items"], 1):
        it = C.ITEM_BY_ID[i]
        L.append(f"| {n} | {i} | {it['q']} | {it['stage']} | " + "、".join(C.task_label(t) for t in it["tasks"]) + " | "
                 + ("、".join(C.bonus_label(b) for b in it["bonus"]) if it["bonus"] else "なし") + " | "
                 + ("TOP3 の候補" if i in r["candidates"] else "後で効く項目") + " |")
    L += ["", "## 答え（73問）", "", " ".join(f"{k}={'はい' if v == 'Y' else 'いいえ'}" for k, v in r["answers"].items()), "",
          "## 機械用（さわらない）", "", "```json", json.dumps(r, ensure_ascii=False, indent=1), "```", ""]
    return "\n".join(L)


def latest_prev(root, d):
    recs = [p for p in C.list_records(root, "診断") if C.parse_date(p.name) <= d]
    if not recs:
        return None
    p = recs[-1]
    return {"file": f"{C.REC_DIR}/診断/{C.nfc(p.name)}", "data": C.read_record(p)}


def run(root, answers_text, profile_text, d=None, check_only=False):
    ans, dup, card = parse_answers(answers_text)
    missing = [k for k in C.CHECK_IDS + C.ORDER if k not in ans]
    if dup:
        print("× 同じ ID に違う答えが2つあります：" + "、".join(dup) + "（どちらが正しいかを聞いてください）")
        return 2
    if missing:
        print(f"答えがそろっていません：{len(C.CHECK_IDS + C.ORDER) - len(missing)}/73 問")
        print("まだの問い：" + "、".join(missing))
        print("→ questions.py --next でまだの問いを出して聞くか、ページの診断カードの答えを貼ってもらいます")
        return 3
    if d is None:
        d = date.fromisoformat(card["date"]) if "date" in card else date.today()
    prof = parse_profile(profile_text or "")
    lack = [k for k in REQUIRED if not prof.get(k)]
    if check_only:
        prev = latest_prev(root, d) if root else None
        r = compute(ans, prof, d, prev)
        print("\n".join(lines_summary(r)))
        return 0
    if lack:
        print("× 事業のことが足りません：" + "、".join(lack) + "（references/01_聞くこと.md の形で聞いてください）")
        return 4
    prev = latest_prev(root, d)
    r = compute(ans, prof, d, prev)
    warn = []
    if "yes" in card and card["yes"] != r["yes_total"]:
        warn.append(f"カードの YES の数（{card['yes']}）と数え直した数（{r['yes_total']}）が違います。数え直した数を使います")
    if "dan" in card and card["dan"] != r["dan"]:
        warn.append(f"カードの段（{card['dan']}）と決め直した段（{r['dan']}）が違います。決め直した段を使います")
    out_dir = C.sub_dir(root, "診断")
    name = f"{r['date']}.md"
    k = 2
    while (out_dir / name).exists():
        name = f"{r['date']}_{k}.md"
        k += 1
    if r["prev"] and r["prev"]["file"].endswith(name):
        r["prev"] = None
    (out_dir / name).write_text(record_md(r), encoding="utf-8")
    print(f"記録しました：{C.REC_DIR}/診断/{name}")
    for w in warn:
        print("注意：" + w)
    print("\n".join(lines_summary(r)))
    print("\nボトルネック TOP3 の候補（この順に見る。数字で弱い所に近い物は上げてよい）：")
    for n, i in enumerate(r["candidates"][:8], 1):
        it = C.ITEM_BY_ID[i]
        print(f"  {n}. {i}「{it['q']}」→ " + "、".join(f"タスク No.{t}" for t in it["tasks"]))
    if r["later"]:
        print("後で効く項目（今の段より後ろの段・TOP3 に入れない）：" + "、".join(r["later"]))
    if not r["candidates"]:
        print("TOP3 の候補がありません（今の段までの項目が全部 YES）。references/03_ボトルネックの決め方.md の「候補が3つ無い時」を読む")
    print(f"次の診断の日：{r['next_date']}")
    return 0


def selftest():
    import shutil
    tmp = Path(tempfile.mkdtemp(prefix="zero_oku_selftest_"))
    try:
        ids = C.CHECK_IDS + C.ORDER
        yes_set = set(C.ORDER[:30])
        card = "【ゼロ億ロードマップ4.0 達成度診断の答え】\n診断日：2026-01-10\n段の確かめ：D1=いいえ D2=いいえ D3=いいえ → 今の段：0→1億\nYESの数：30/70 → ステージ2（確立フェーズ）\n答え：" + " ".join(f"{i}={'Y' if i in yes_set else 'N'}" for i in C.ORDER) + "\n"
        prof = "ジャンル：テスト\n商品と価格：テスト講座 1万円\nいちばんの悩み：テスト\n直近3か月の月の売上：分からない\n済んだタスク：No.1、No.2\n"
        ok = []
        ans, dup, c = parse_answers(card)
        ok.append(("73問を読める", len(ans) == 73 and not dup and c.get("date") == "2026-01-10"))
        r = compute(ans, parse_profile(prof), date(2026, 1, 10))
        ok.append(("段＝0→1億", r["dan"] == "0→1億"))
        ok.append(("YES 30 → ステージ2", r["yes_total"] == 30 and r["stage"]["no"] == 2))
        ok.append(("2本柱の数", [x["of"] for x in r["pillars"]] == [23, 22]))
        ok.append(("次の診断の日＝1か月後", r["next_date"] == "2026-02-10"))
        ok.append(("1/31 の1か月後は2/28", C.add_month(date(2026, 1, 31)).isoformat() == "2026-02-28"))
        ok.append(("12月の1か月後は翌年1月", C.add_month(date(2026, 12, 11)).isoformat() == "2027-01-11"))
        ok.append(("済んだタスクを読む", r["done_tasks"] == [1, 2]))
        a2 = dict(ans); a2["D1"] = True; a2["D2"] = False; a2["D3"] = True
        ok.append(("D1 YES・D2 NO・D3 YES → 1億→10億", compute(a2, {}, date(2026, 1, 10))["dan"] == "1億→10億"))
        a3 = dict(ans); a3["D1"] = False; a3["D2"] = True
        ok.append(("D1 NO・D2 YES → 0→1億", compute(a3, {}, date(2026, 1, 10))["dan"] == "0→1億"))
        for y, s in ((27, 1), (28, 2), (41, 2), (42, 3), (55, 3), (56, 4), (0, 1), (70, 4)):
            ok.append((f"境目 {y} → ステージ{s}", C.stage_of(y)["no"] == s))
        ok.append(("後ろの段の項目は候補に入らない", all(C.dan_index(C.ITEM_BY_ID[i]["stage"]) == 0 for i in r["candidates"])))
        ok.append(("候補は No.1 の順番", [C.ITEM_BY_ID[i]["tasks"][0] for i in r["candidates"]] == sorted(C.ITEM_BY_ID[i]["tasks"][0] for i in r["candidates"])))
        # 足りない答え・食い違う答え
        ok.append(("答えが足りないと止まる", run(tmp, card.replace("MI10=N", ""), prof) == 3))
        ok.append(("同じ ID に違う答えで止まる", run(tmp, card + "\nSH01=Y SH01=N", prof) == 2))
        ok.append(("事業のことが無いと止まる", run(tmp, card, "") == 4))
        # 書く・2回目で前回と比べる
        ok.append(("1回目を書ける", run(tmp, card, prof) == 0))
        yes2 = set(C.ORDER[:36])
        card2 = card.replace("2026-01-10", "2026-02-10")
        card2 = re.sub(r"答え：.*", "答え：" + " ".join(f"{i}={'Y' if i in yes2 else 'N'}" for i in C.ORDER), card2)
        ok.append(("2回目を書ける", run(tmp, card2, prof) == 0))
        recs = C.list_records(tmp, "診断")
        r2 = C.read_record(recs[-1])
        ok.append(("2回目に前回との差が出る", r2["prev"] and r2["prev"]["yes_diff"] == 6 and len(r2["prev"]["now_yes"]) == 6))
        bad = [n for n, v in ok if not v]
        for n, v in ok:
            print(("○ " if v else "× ") + n)
        print("selftest：" + ("問題なし" if not bad else f"{len(bad)}件の問題"))
        return 0 if not bad else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--answers")
    ap.add_argument("--profile")
    ap.add_argument("--date")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.answers:
        ap.error("--answers が要ります")
    root = C.find_root(a.root)
    at = Path(a.answers).read_text(encoding="utf-8")
    pt = Path(a.profile).read_text(encoding="utf-8") if a.profile else ""
    d = date.fromisoformat(a.date) if a.date else None
    return run(root, at, pt, d, a.check)


if __name__ == "__main__":
    sys.exit(main())
