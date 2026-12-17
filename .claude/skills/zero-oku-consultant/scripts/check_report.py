#!/usr/bin/env python3
"""精密診断レポート・プランの組み直しを、出す前に機械で確かめる。止まる所が0になるまで直す。

  python3 check_report.py --root <作業フォルダ>                 （いちばん新しいレポートかプランを確かめる）
  python3 check_report.py --root <作業フォルダ> --file <ファイル>
  python3 check_report.py --selftest                            （わざと崩した出力で、止まるべき所で止まるかを確かめる）

止まる（×）こと
  R1  〔 〕の書きかけが残っている
  R2  ① 現在地の行（段・ステージ・YES・7つの領域・まず見直す領域・前回からの伸び）が、診断の記録と違う・無い
  R3  ① の「2本柱の割合」（AIで集客 ○/23・AIでセールス・ローンチ ○/22 と割合）が無い・違う
  R4  ② TOP3 が3つでない・最優先が無い・YES の項目や今の段より後ろの段の項目が入っている・進む先や特典がその項目の物でない・問いの文が違う
  R5  ③ 億までの道筋が無い
  R6  ③ 13週がそろっていない・週の日付が違う・1週に0個か3個以上・タスクの番号か名前が違う・今の段より2つ以上後ろの段のタスク・
      TOP3 の進む先のタスクが13週のどこにも無い・
      特典がその週のタスクと結びついていない・終わりの印／見る数字が無い・1週目に「明日の朝一番」（かかる時間と終わりの基準）が無い・
      1週目が最優先のボトルネックから始まっていない
  R7  ④ 次の診断の日が無い・違う（診断日の1か月後）
  R8  タスク・特典の番号と名前がコンプリートシート／特典の一覧と違う・無い番号・「タスク」「特典」の付かない「No.」
  R9  頼み方がコンプリートシートの頼み方と違う
  R10 あなたの答え・データベース・スキルの資料のどこにも無い数字（円・万・億・%・人・件・名・リスト・倍）／「見る数字」の数字があなたの答えに無い
  R11 売上の予想・約束（「90日で月商〇〇万円」「売上が〇倍」「達成できます」など）
  R12 おさる本人を名乗っている
  R13 引用元の表示・裏の手順（「〜より（日付）」「出どころ：」「データベースによると」「S-012」など）
  R14 講座の案内・価格などのセールスの文
  R15 おさるの言葉が原文と違う（references/08_おさるの言葉.md・診断項目・コンプリートシートに無い）
  R16 「この項目が大事な理由」が診断項目の文と違う
  R17 組み直し：理由が無い・済んだタスクを週に入れている

  python3 check_report.py --root <作業フォルダ> --reply <返す文のファイル>
      チャットで返す前の文を確かめる（R1・R8〜R16 だけ。24時間サポートの答えも、これを通してから返す）
"""
import argparse
import re
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import diagnose as DG  # noqa: E402

REF = C.SKILL / "references"
UNIT = r"(万円|億円|千円|円|万人|万|億|%|％|人|件|名|リスト|倍)"
NUM_RE = re.compile(r"(\d[\d,，]*(?:\.\d+)?)\s*" + UNIT)
FORECAST = [
    re.compile(r"(売上|月商|年商|利益|収入|売り上げ)[^。\n]{0,24}(見込み|見込め|予想|予測|見通し|期待でき|達成でき|達成します|到達|届きます|伸びます|上がります|増えます|になります|稼げ)"),
    re.compile(r"\d+\s*(日|週間|週|か月|ヶ月|カ月|年)(後|で|以内|までに)[^。\n]{0,20}(売上|月商|年商|利益|収入)"),
    re.compile(r"(売上|月商|年商|利益)[^。\n]{0,10}\d[\d,]*\s*倍"),
    re.compile(r"(必ず|確実に|間違いなく)[^。\n]{0,12}(売れ|稼げ|伸び|達成)"),
]
NEG = re.compile(r"(書きません|しません|書かない|約束しません|予想は|予想を書|約束はでき)")
IMPERSONATE = re.compile(r"おさるです|私はおさる|僕はおさる|おさる本人です|おさるが(お答え|答え)します")
CITE = re.compile(r"より（20\d\d|）より|」より|出どころ：|出典：|20\d\d年\d+月\d+日より|おさるのX（|データベースによると|ナレッジによると|\bS-\d{3}\b|\bE\d{2}\b|根拠\.md")
SALES = re.compile(r"無料入会面談|入会面談|受講料|講座のお申し込み|申し込みはこちら|お申し込みはこちら|おさるマーケ大学に入|入会はこちら")


def norm(s):
    return re.sub(r"[\s「」『』、。，．・！？!?（）()…:：/／\-ー〜~\"'“”‘’]", "", C.nfc(s))


def corpus_quotes():
    t = []
    for p in (REF / "08_おさるの言葉.md",):
        if p.exists():
            t.append(p.read_text(encoding="utf-8"))
    for it in C.ITEMS["items"]:
        t += [it["why"], it["q"]]
    for tk in C.TASKS.values():
        t += [tk["body"], tk["title"]]
    return norm("\n".join(t))


_QC = None


def strip_verified_quotes(l):
    """おさるの言葉として原文どおりに引いた「…」は、予想・約束の確かめから外す（原文の言葉なので）。"""
    global _QC
    if "おさる" not in l:
        return l
    if _QC is None:
        _QC = corpus_quotes()
    out, i = [], 0
    while True:
        j = l.find("「", i)
        if j < 0:
            out.append(l[i:])
            break
        k = C.match_bracket(l, j)
        if k < 0:
            out.append(l[i:])
            break
        inner = l[j + 1:k]
        out.append(l[i:j])
        out.append("「」" if norm(inner) and norm(inner) in _QC else l[j:k + 1])
        i = k + 1
    return "".join(out)


def numtokens(text):
    out = set()
    for m in NUM_RE.finditer(C.nfc(text)):
        n = m.group(1).replace(",", "").replace("，", "")
        u = m.group(2).replace("億円", "億").replace("万円", "万").replace("％", "%")
        out.add(n + u)
    return out


def ref_numbers():
    t = []
    for p in REF.glob("*.md"):
        t.append(p.read_text(encoding="utf-8"))
    for it in C.ITEMS["items"] + C.ITEMS["stage_checks"]:
        t += [it["q"], it.get("why", "")]
    for tk in C.TASKS.values():
        t += [tk["body"], tk["ai"], tk["memo"], tk["title"]]
    t += list(C.BONUS.values())
    return numtokens("\n".join(t))


def find_db(root):
    root = Path(root)
    for base in (root, root.parent, root.parent.parent):
        if base.exists():
            for p in base.iterdir():
                if p.is_dir() and C.nfc(p.name) == "ナレッジ":
                    return p
    return None


def db_text(root):
    db = find_db(root)
    if not db:
        return ""
    out = []
    for p in db.rglob("*.md"):
        try:
            out.append(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return "\n".join(out)


def blocks(text, head_re):
    """見出しで区切った塊（見出しの行番号・見出し・中の行）"""
    lines = text.split("\n")
    idx = [i for i, l in enumerate(lines) if re.match(head_re, l)]
    out = []
    for k, i in enumerate(idx):
        j = idx[k + 1] if k + 1 < len(idx) else len(lines)
        end = j
        for x in range(i + 1, j):
            if lines[x].startswith("## "):
                end = x
                break
        out.append((i + 1, lines[i], lines[i + 1:end]))
    return out


def section(text, title_prefix):
    lines = text.split("\n")
    s = None
    for i, l in enumerate(lines):
        if l.startswith("## ") and l[3:].startswith(title_prefix):
            s = i
            continue
        if s is not None and l.startswith("## "):
            return "\n".join(lines[s:i])
    return "\n".join(lines[s:]) if s is not None else None


def task_refs(s):
    """'タスク No.n「name」' と 'タスク No.n'（名前なし）の一覧 (n, name or None)"""
    out = []
    for m in re.finditer(r"タスク No\.(\d+)", s):
        n = int(m.group(1))
        j = m.end()
        if j < len(s) and s[j] == "「":
            k = C.match_bracket(s, j)
            out.append((n, s[j + 1:k] if k > 0 else "", m.start()))
        else:
            out.append((n, None, m.start()))
    return out


def bonus_refs(s):
    out = []
    for m in re.finditer(r"特典 No\.(\d+)", s):
        n = int(m.group(1))
        j = m.end()
        if j < len(s) and s[j] == "『":
            k = s.find("』", j)
            out.append((n, s[j + 1:k] if k > 0 else "", m.start()))
        else:
            out.append((n, None, m.start()))
    return out


def check(text, r, root, kind):
    E, Wn = [], []

    def err(code, msg):
        E.append(f"{code} {msg}")

    lines = text.split("\n")
    di = r["dan_index"] if r else 0
    # R1
    for i, l in enumerate(lines, 1):
        if l.startswith("- 頼み方"):
            continue
        if "〔" in l or "〕" in l:
            err("R1", f"{i}行目：〔 〕の書きかけが残っています → 中を書いて〔 〕を消す：{l.strip()[:60]}")
    # R12・R13・R14・R11
    for i, l in enumerate(lines, 1):
        if IMPERSONATE.search(l):
            err("R12", f"{i}行目：おさる本人を名乗っています → 「おさる式のAIコンサル」として書く：{l.strip()[:50]}")
        m = CITE.search(l)
        if m:
            err("R13", f"{i}行目：引用元の表示・裏の手順「{m.group(0)}」→ 消す（出どころは使う人への報告にだけ）")
        m = SALES.search(l)
        if m:
            err("R14", f"{i}行目：講座の案内・セールスの文「{m.group(0)}」→ 消す")
        if l.startswith("- 頼み方") or l.startswith("- この項目が大事な理由"):
            continue
        lq = strip_verified_quotes(l)
        for fr in FORECAST:
            m = fr.search(lq)
            if m and not NEG.search(lq):
                err("R11", f"{i}行目：売上の予想・約束に読める「{m.group(0)}」→ 予想を消し、やることと見る数字だけにする")
    # R8・R9（番号と名前）
    for i, l in enumerate(lines, 1):
        for n, name, _ in task_refs(l):
            if n not in C.TASKS:
                err("R8", f"{i}行目：タスク No.{n} はコンプリートシートにありません（1〜106）")
            elif name is not None and name != C.TASKS[n]["title"]:
                err("R8", f"{i}行目：タスク No.{n} の名前が違います → 「{C.TASKS[n]['title']}」")
        for m in re.finditer(r"タスク No\.(\d+)〜(\d+)", l):
            a, b = int(m.group(1)), int(m.group(2))
            if not (1 <= a < b <= 106):
                err("R8", f"{i}行目：タスクの範囲 No.{a}〜{b} が正しくありません")
        for n, name, _ in bonus_refs(l):
            if n not in C.BONUS:
                err("R8", f"{i}行目：特典 No.{n} は特典の一覧にありません（1〜100）")
            elif name is None:
                err("R8", f"{i}行目：特典 No.{n} の名前が無い → 『{C.BONUS[n]}』を付ける")
            elif name != C.BONUS[n]:
                err("R8", f"{i}行目：特典 No.{n} の名前が違います → 『{C.BONUS[n]}』")
        if not l.startswith("- 頼み方"):
            for m in re.finditer(r"No\.(\d+)", l):
                pre = l[max(0, m.start() - 4):m.start()]
                if not (pre.endswith("タスク ") or pre.endswith("特典 ")):
                    err("R8", f"{i}行目：「No.{m.group(1)}」に「タスク」か「特典」が付いていません → 「タスク No.{m.group(1)}「名前」」か「特典 No.{m.group(1)}『名前』」と書く")
        m = re.match(r"^- 頼み方（タスク No\.(\d+)）：(.*)$", l)
        if m:
            n = int(m.group(1))
            body = m.group(2).strip()
            if n in C.TASKS and body != f"「{C.TASKS[n]['ask']}」":
                err("R9", f"{i}行目：タスク No.{n} の頼み方がコンプリートシートと違います → そのまま写す")
    # R10（数字）
    pf = C.rec_root(root) / "_事業のこと.md"
    prof_text = "\n".join(f"{k}：{v}" for k, v in r["profile"].items()) if r else (pf.read_text(encoding="utf-8") if pf.exists() else "")
    pg_text = (C.rec_root(root) / "進み具合.md").read_text(encoding="utf-8") if (C.rec_root(root) / "進み具合.md").exists() else ""
    # 本人の数字は、今回と前回までの記録（事業のこと）・進み具合.md・データベースにある物（過去の数字を「前は〇人」と書くのは作り話ではない）
    hist = []
    for hp in C.list_records(root, "診断"):
        try:
            hist.append(C.read_record(hp))
        except Exception:
            pass
    prof_text += "\n" + "\n".join(f"{k}：{v}" for h in hist for k, v in h["profile"].items())
    allowed = ref_numbers() | (numtokens(DG.record_md(r)) if r else set()) | numtokens(db_text(root)) | numtokens(prof_text) | numtokens(pg_text)
    for i, l in enumerate(lines, 1):
        if l.startswith("- 頼み方") or l.startswith("- 終わりの印") or l.startswith("- この項目が大事な理由"):
            continue
        for tok in numtokens(l) - allowed:
            err("R10", f"{i}行目：「{tok}」は、あなたの答え・データベース・スキルの資料のどこにもありません → 消すか、本人に聞く")
    # 見る数字は「本人が持っている数字」だけ：事業のこと（本人の答え）と、進み具合.md に本人が言った数字
    own_text = prof_text
    pg0 = C.rec_root(root) / "進み具合.md"
    if pg0.exists():
        own_text += "\n" + "\n".join(l for l in pg0.read_text(encoding="utf-8").splitlines() if l.startswith("- 数字") or l.startswith("- 報告"))
    own = set(re.findall(r"\d+(?:\.\d+)?", own_text.replace(",", "")))
    for i, l in enumerate(lines, 1):
        if l.startswith("- 見る数字："):
            for x in re.findall(r"\d[\d,]*(?:\.\d+)?", l[len("- 見る数字："):]):
                if x.replace(",", "") not in own:
                    err("R10", f"{i}行目：見る数字の「{x}」があなたの答えにありません → あなたが持っている数字だけを書く（無ければ「今は分からない → 測り始める」）")
    # R15（おさるの言葉）
    qc = corpus_quotes()
    for i, l in enumerate(lines, 1):
        for m in re.finditer("「", l):
            if "おさる" not in l[max(0, m.start() - 30):m.start()]:
                continue
            k = C.match_bracket(l, m.start())
            if k < 0:
                continue
            inner = l[m.start() + 1:k]
            if len(norm(inner)) >= 6 and norm(inner) not in qc:
                err("R15", f"{i}行目：おさるの言葉「{inner[:30]}…」が原文に見つかりません → references/08_おさるの言葉.md から一字も変えずに引く")
    # R16
    for i, l in enumerate(lines, 1):
        if l.startswith("- この項目が大事な理由："):
            whys = {it["why"] for it in C.ITEMS["items"]}
            if l[len("- この項目が大事な理由："):] not in whys:
                err("R16", f"{i}行目：「この項目が大事な理由」が診断項目の文と違います → references/診断項目.md の「なぜ大事か」をそのまま写す")

    if kind == "reply":
        return E, Wn  # チャットで返す文：番号と名前・数字・予想・名乗り・引用元・セールス・おさるの言葉だけを見る
    top_ids = []
    if kind == "report":
        # R2・R3
        want = DG.lines_summary(r)
        sec1 = section(text, "① 現在地") or ""
        for w in want:
            if w.startswith("- 2本柱の割合"):
                if w not in sec1:
                    err("R3", "① に2本柱の割合が無い・数が違います → 次の1行をそのまま入れる：" + w)
            elif w not in sec1:
                err("R2", "① の行が診断の記録と違う・無い → 次の1行をそのまま入れる：" + w)
        # R4
        sec2 = section(text, "② ボトルネック") or ""
        tb = blocks(sec2, r"^### ")
        if len(tb) != 3:
            err("R4", f"② TOP3 の見出しが {len(tb)} 個です → 「### 1. 最優先：ID「問い」」「### 2. …」「### 3. …」の3つにする")
        for n, (ln, head, body) in enumerate(tb, 1):
            m = re.match(r"^### (\d)\. (最優先：)?([A-Z]{2}\d{2})(.*)$", head)
            if not m:
                err("R4", f"② の見出し「{head}」の形が違います → 「### {n}. " + ("最優先：" if n == 1 else "") + "ID「問い」」")
                continue
            i = m.group(3)
            top_ids.append(i)
            if int(m.group(1)) != n:
                err("R4", f"② の {n} つ目の番号が {m.group(1)} です")
            if n == 1 and not m.group(2):
                err("R4", "② の1つ目に「最優先：」がありません（最優先は1つに絞る）")
            if n > 1 and m.group(2):
                err("R4", f"② の {n} つ目に「最優先：」があります（最優先は1つだけ）")
            if i not in C.ITEM_BY_ID:
                err("R4", f"② {i} は診断項目にありません")
                continue
            it = C.ITEM_BY_ID[i]
            if r["answers"][i] != "N":
                err("R4", f"② {i} は YES の項目です → NO の項目から選ぶ")
            if i in r["later"]:
                err("R4", f"② {i} は、今の段（{r['dan']}）の後ろの段の項目です → TOP3 に入れず「後で効く項目」に書く")
            rest = m.group(4)
            if rest.startswith("「"):
                k = C.match_bracket(rest, 0)
                if rest[1:k] != it["q"]:
                    err("R4", f"② {i} の問いの文が違います → 「{it['q']}」")
            blk = "\n".join(body)
            if "- なぜボトルネックか：" not in blk or "- 直すと続けて良くなること：" not in blk:
                err("R4", f"② {i} に「なぜボトルネックか」「直すと続けて良くなること」がありません")
            for l in body:
                if l.startswith("- 進む先："):
                    for t, _, _ in task_refs(l):
                        if t not in it["tasks"]:
                            err("R4", f"② {i} の進む先にタスク No.{t} があります → この項目の進む先は " + "、".join(f"タスク No.{x}" for x in it["tasks"]))
                if l.startswith("- 使う特典："):
                    ok = set(it["bonus"])
                    for t in it["tasks"]:
                        ok |= set(C.TASKS[t]["bonus"])
                    for b, _, _ in bonus_refs(l):
                        if b not in ok:
                            err("R4", f"② {i} の使う特典に 特典 No.{b} があります → この項目と進む先のタスクの特典から選ぶ")
        start = date.fromisoformat(r["date"]) + timedelta(days=1)
    else:
        if not re.search(r"^- 組み直した理由：.+", text, re.M):
            err("R17", "組み直した理由がありません → 「- 組み直した理由：（本人の言葉のまま）」")
        m = re.search(r"^- 最優先：([A-Z]{2}\d{2})", text, re.M)
        top_ids = [m.group(1)] if m else []
        if not m:
            err("R17", "「- 最優先：ID「問い」」の行がありません")
        hm = re.search(r"組み直し（(20\d\d-\d\d-\d\d)）", text)
        start = (date.fromisoformat(hm.group(1)) if hm else date.today()) + timedelta(days=1)
    # R5
    sec3 = section(text, "③ あなたオリジナルの0→億達成プラン")
    if not sec3 or "### 億までの道筋" not in sec3 or f"- 今の段：{r['dan']}" not in sec3:
        err("R5", f"③ の「### 億までの道筋」と「- 今の段：{r['dan']}…」の行がありません")
    # R6
    wk = blocks(sec3 or "", r"^### 第\d+週")
    if len(wk) != 13:
        err("R6", f"週の見出しが {len(wk)} 個です → 第1週〜第13週の13個にする（直近90日＝13週）")
    # 済んだタスク：記録の「済んだタスク」と、レポートは診断日まで・組み直しは組み直した日までの 進み具合.md の報告
    # （後から済んだタスクで、前に作ったレポートが止まらないように）
    done = set(r["done_tasks"])
    pg = C.rec_root(root) / "進み具合.md"
    upto = start - timedelta(days=1) if kind == "plan" else start - timedelta(days=2)  # レポートは診断日より前の報告だけ
    if pg.exists():
        cur = None
        for l in pg.read_text(encoding="utf-8").splitlines():
            if l.startswith("## "):
                cur = C.parse_date(l)
            elif "済んだタスク" in l and (cur is None or cur <= upto):
                done |= {int(x) for x in re.findall(r"No\.(\d{1,3})", l)}
    all_week_tasks = set()
    for k, (ln, head, body) in enumerate(wk, 1):
        all_week_tasks |= {t for t, _, _ in sum((task_refs(l)[:1] for l in body if l.startswith("- タスク No.")), [])}
    for i in top_ids:
        if i in C.ITEM_BY_ID:
            need = [t for t in C.ITEM_BY_ID[i]["tasks"] if t not in done and C.task_dan(t) <= di + 1]
            lack = [t for t in need if t not in all_week_tasks]
            if wk and lack:
                err("R6", f"TOP3 の {i} の進む先 " + "、".join(f"タスク No.{t}" for t in lack) + " が13週のどこにもありません → 13週のどこかの週に入れる（入りきらない時は、TOP3 でないタスクを億までの道筋へ送る）")
    for k, (ln, head, body) in enumerate(wk, 1):
        m = re.match(r"^### 第(\d+)週（(20\d\d-\d\d-\d\d)〜(20\d\d-\d\d-\d\d)）", head)
        a = start + timedelta(days=7 * (k - 1))
        z = a + timedelta(days=6)
        if not m or int(m.group(1)) != k or m.group(2) != a.isoformat() or m.group(3) != z.isoformat():
            err("R6", f"第{k}週の見出しが違います → 「### 第{k}週（{a.isoformat()}〜{z.isoformat()}）」")
        tlines = [l for l in body if l.startswith("- タスク No.")]
        ts = []
        for l in tlines:
            for t, name, _ in task_refs(l)[:1]:
                ts.append(t)
                if name is None:
                    err("R6", f"第{k}週：タスク No.{t} に名前がありません")
        if not (1 <= len(ts) <= 2):
            err("R6", f"第{k}週のタスクが {len(ts)} 個です → 1週に1〜2個")
        for t in ts:
            if t in C.TASKS and C.task_dan(t) > di + 1:
                err("R6", f"第{k}週：タスク No.{t}（{C.TASKS[t]['stage']}）は、今の段（{r['dan']}）の2つ以上後ろの段です")
            if kind == "plan" and t in done:
                err("R17", f"第{k}週：タスク No.{t} は済んでいます → 済んでいないタスクにする")
        bl = [l for l in body if l.startswith("- 使う特典：")]
        if not bl:
            err("R6", f"第{k}週に「- 使う特典：」がありません")
        else:
            ok = set()
            for t in ts:
                if t in C.TASKS:
                    ok |= set(C.TASKS[t]["bonus"])
                for it in C.ITEMS["items"]:
                    if t in it["tasks"]:
                        ok |= set(it["bonus"])
            bs = bonus_refs(bl[0])
            if not bs:
                err("R6", f"第{k}週の使う特典に、特典の番号と名前がありません")
            for b, _, _ in bs:
                if b not in ok:
                    err("R6", f"第{k}週：特典 No.{b} は、この週のタスクと結びついていません → その週のタスクの「AIで片付ける」の特典から選ぶ")
        if not any(l.startswith("- 終わりの印：") and len(l) > 9 for l in body):
            err("R6", f"第{k}週に「- 終わりの印：」がありません")
        if not any(l.startswith("- 見る数字：") and len(l) > 8 for l in body):
            err("R6", f"第{k}週に「- 見る数字：」がありません")
        if k == 1:
            mo = [l for l in body if l.startswith("- 明日の朝一番：")]
            if not mo:
                err("R6", "第1週に「- 明日の朝一番：」がありません")
            elif not (re.search(r"かかる時間：[^／]*\d+\s*(分|時間)", mo[0]) and re.search(r"終わりの基準：.{2,}", mo[0])):
                err("R6", "第1週の「明日の朝一番」に、かかる時間（〇分）と終わりの基準がありません")
            if top_ids and top_ids[0] in C.ITEM_BY_ID:
                tt = [t for t in C.ITEM_BY_ID[top_ids[0]]["tasks"] if t not in done]
                if tt and not (set(ts) & set(tt)):
                    err("R6", f"第1週が最優先のボトルネック（{top_ids[0]}）の進む先から始まっていません → " + "、".join(f"タスク No.{x}" for x in tt) + " のどれかにする")
    # R7
    sec4 = section(text, "④ 次の診断の日") or ""
    if f"- 次の診断の日：{r['next_date']}" not in sec4:
        err("R7", f"④ 次の診断の日が無い・違います → 「- 次の診断の日：{r['next_date']}（1か月ごとに…）」")
    # 注意
    if kind == "report" and top_ids and r["candidates"] and top_ids[0] not in r["candidates"][:5]:
        Wn.append(f"最優先 {top_ids[0]} は、コンプリートシートの順番では {r['candidates'].index(top_ids[0]) + 1 if top_ids[0] in r['candidates'] else '－'} 番目の候補です。数字で弱い所に近い理由を「なぜボトルネックか」に書いてください")
    return E, Wn


def kind_of(text):
    if text.startswith("# ゼロ億ロードマップ4.0 精密診断レポート"):
        return "report"
    if text.startswith("# 0→億達成プランの組み直し"):
        return "plan"
    return None


def latest_output(root):
    c = C.list_records(root, "レポート") + C.list_records(root, "プラン")
    return max(c, key=lambda p: (C.parse_date(p.name), p.stat().st_mtime)) if c else None


def run(root, file=None, record=None, quiet=False, reply=False):
    root = Path(root)
    f = Path(file) if file else latest_output(root)
    if not f or not f.exists():
        print("× 確かめるレポートかプランがありません")
        return 2
    text = f.read_text(encoding="utf-8")
    kind = "reply" if reply else kind_of(text)
    if kind == "reply":
        rs = C.list_records(root, "診断")
        r = C.read_record(Path(record)) if record else (C.read_record(rs[-1]) if rs else None)
        E, Wn = check(text, r, root, "reply")
        if not quiet:
            print(f"確かめた返す文：{C.nfc(f.name)}")
            for e in E:
                print("× " + e)
            print("結果：" + ("止まる所 0（返してよい）" if not E else f"止まる所 {len(E)}（直して、もう一度流す）"))
        return 0 if not E else 1, E
    if not kind:
        print("× 1行目が「# ゼロ億ロードマップ4.0 精密診断レポート（日付）」か「# 0→億達成プランの組み直し（日付）」ではありません")
        return 2
    rec = Path(record) if record else None
    if not rec:
        m = re.search(r"(ゼロ億診断/診断/[^\s（）]+\.md)", text)
        if m:
            for p in C.list_records(root, "診断"):
                if C.nfc(p.name) == Path(m.group(1)).name:
                    rec = p
        if not rec:
            rs = C.list_records(root, "診断")
            rec = rs[-1] if rs else None
    if not rec:
        print("× 診断の記録がありません")
        return 2
    r = C.read_record(rec)
    E, Wn = check(text, r, root, kind)
    if not quiet:
        print(f"確かめたファイル：{C.nfc(f.name)}（{'レポート' if kind == 'report' else 'プランの組み直し'}）／もとにした記録：{C.nfc(rec.name)}")
        for e in E:
            print("× " + e)
        for w in Wn:
            print("注意：" + w)
        print("結果：" + ("止まる所 0（出してよい）" if not E else f"止まる所 {len(E)}（直して、もう一度流す）"))
    return 0 if not E else 1, E


def selftest():
    import draft as DR
    tmp = Path(tempfile.mkdtemp(prefix="zero_oku_check_"))
    ok = []
    try:
        yes_set = set(C.ORDER[10:45])
        card = "診断日：2026-03-01\n段の確かめ：D1=いいえ D2=いいえ D3=いいえ\n答え：" + " ".join(f"{i}={'Y' if i in yes_set else 'N'}" for i in C.ORDER)
        prof = "ジャンル：テストの教室\n商品と価格：テスト講座 3万円\nいちばんの悩み：相談が来ない\n直近3か月の月の売上：12万円・9万円・15万円\nリストの数：LINE 80人\n月の登録数：分からない\n月の相談・面談の数：月2件\n成約率：分からない\n週に使える時間：10時間\n一緒にやる人：いない\n済んだタスク：なし\n"
        (tmp / "a.txt").write_text(card, encoding="utf-8")
        (tmp / "p.txt").write_text(prof, encoding="utf-8")
        assert DG.run(tmp, card, prof) == 0
        rec = C.list_records(tmp, "診断")[-1]
        r = C.read_record(rec)
        top = r["candidates"][:3]
        text = DR.render(r, f"ゼロ億診断/診断/{C.nfc(rec.name)}", top, "report", date(2026, 3, 1), tmp)
        t1 = C.ITEM_BY_ID[top[0]]["tasks"][0]
        text = (text.replace(DR.PH_REASON, "答えが NO で、ここが一番前の抜けです。")
                .replace(DR.PH_CHAIN, f"{C.task_label(t1)}が済むと、次のタスクに進めます。")
                .replace(DR.PH_NOW, "相談の数は月2件で、リストは LINE 80人です。")
                .replace(DR.PH_MORNING, "相談の記録を見直して、顧客の言葉を3つ書き出す（かかる時間：30分／終わりの基準：3つ書けたら終わり）")
                .replace(DR.PH_NUM, "相談の数（今は月2件）"))
        out = C.sub_dir(tmp, "レポート") / "2026-03-01.md"
        out.write_text(text, encoding="utf-8")
        code, E = run(tmp, out, quiet=True)
        ok.append(("正しいレポートは止まらない", code == 0))
        if code != 0:
            for e in E:
                print("   ", e)

        def mut(name, fn, want):
            t2 = fn(text)
            out.write_text(t2, encoding="utf-8")
            c, E2 = run(tmp, out, quiet=True)
            hit = any(e.startswith(want + " ") for e in E2)
            ok.append((f"{name} → {want} で止まる", c == 1 and hit))

        wk1 = re.search(r"### 第1週.*?\n- (タスク No\.(\d+)「([^\n]*)」)", text)
        mut("売上の予想", lambda t: t.replace("## ④", "この90日で月商100万円が見込めます。\n\n## ④"), "R11")
        mut("タスクの名前の打ち間違い", lambda t: t.replace(wk1.group(1), f"タスク No.{wk1.group(2)}「{wk1.group(3)[:-2]}」", 1), "R8")
        mut("無いタスク番号", lambda t: t.replace("## ④", "- 追加：タスク No.107「何か」\n\n## ④"), "R8")
        mut("2本柱の割合が無い", lambda t: "\n".join(l for l in t.split("\n") if not l.startswith("- 2本柱の割合")), "R3")
        b0 = re.search(r"特典 No\.(\d+)『([^』]+)』", text)
        mut("特典の名前の打ち間違い", lambda t: t.replace(b0.group(0), f"特典 No.{b0.group(1)}『{b0.group(2)}改』", 1), "R8")
        mut("おさる本人を名乗る", lambda t: t.replace("おさる式のAIコンサルとして", "こんにちは、おさるです。おさる式のAIコンサルとして"), "R12")
        yid = [i for i in C.ORDER if r["answers"][i] == "Y" and C.ITEM_BY_ID[i]["stage"] == "0→1億"][0]
        mut("YES の項目を TOP3 に", lambda t: re.sub(r"^### 2\. [A-Z]{2}\d{2}「[^\n]*", f"### 2. {yid}「{C.ITEM_BY_ID[yid]['q']}」", t, count=1, flags=re.M), "R4")
        mut("見る数字に無い数字", lambda t: t.replace("相談の数（今は月2件）", "LINEの登録数 350人", 1), "R10")
        mut("次の診断の日が違う", lambda t: t.replace(f"- 次の診断の日：{r['next_date']}", "- 次の診断の日：2026-05-01"), "R7")
        mut("13週目が無い", lambda t: re.sub(r"\n### 第13週.*?(?=\n## ④)", "\n", t, flags=re.S), "R6")
        mut("引用元の表示", lambda t: t.replace("## ④", "おさるのXより（2026年3月8日）\n\n## ④"), "R13")
        mut("作ったおさるの言葉", lambda t: t.replace("## ④", "おさるは「毎日10本投稿すれば必ず売れます」と話しています。\n\n## ④"), "R15")
        wk2 = re.search(r"(### 第2週[^\n]*\n)", text)
        mut("1週に3個", lambda t: t.replace(wk2.group(1), wk2.group(1) + "- タスク No.1「" + C.TASKS[1]["title"] + "」\n- タスク No.2「" + C.TASKS[2]["title"] + "」\n- タスク No.5「" + C.TASKS[5]["title"] + "」\n", 1), "R6")
        mut("〔 〕の書きかけ", lambda t: t.replace("## ④", "〔ここに書く〕\n\n## ④"), "R1")
        mut("タスクの付かない No.", lambda t: t.replace("## ④", "次は No.17 です。\n\n## ④"), "R8")
        mut("2つ以上後ろの段のタスク", lambda t: t.replace(wk2.group(1), wk2.group(1) + "- タスク No.100「" + C.TASKS[100]["title"] + "」\n", 1), "R6")
        mut("講座の案内", lambda t: t.replace("## ④", "無料入会面談はこちらから。\n\n## ④"), "R14")
        mut("頼み方の書き換え", lambda t: re.sub(r"^(- 頼み方（タスク No\.\d+）：「)", r"\1もっと良く、", t, count=1, flags=re.M), "R9")
        mut("1週目に明日の朝一番が無い", lambda t: "\n".join(l for l in t.split("\n") if not l.startswith("- 明日の朝一番")), "R6")
        t_top2 = C.ITEM_BY_ID[top[1]]["tasks"][0]
        mut("TOP3 の進む先を13週から落とす", lambda t: re.sub(r"(### 第\d+週[^\n]*\n(?:(?!### )[^\n]*\n)*?)- タスク No\." + str(t_top2) + "「[^\n]*\n", r"\1", t, count=1), "R6")
        mut("大事な理由の書き換え", lambda t: re.sub(r"^(- この項目が大事な理由：)", r"\1とても", t, count=1, flags=re.M), "R16")
        rp = tmp / "ゼロ億診断" / "_返す文.md"
        rp.write_text(f"今週は{C.task_label(t1)}です。使う特典は{C.bonus_label(C.TASKS[t1]['bonus'][0])}です。相談の数は月2件のまま見ます。", encoding="utf-8")
        ok.append(("正しい返す文は止まらない", run(tmp, rp, reply=True, quiet=True)[0] == 0))
        rp.write_text(f"今週は No.{t1}「{C.TASKS[t1]['title'][:5]}」です。90日で月商100万円が見込めます。", encoding="utf-8")
        c, E3 = run(tmp, rp, reply=True, quiet=True)
        ok.append(("返す文のタスクの書き方と売上の予想 → R8・R11 で止まる", c == 1 and any(e.startswith("R8 ") for e in E3) and any(e.startswith("R11 ") for e in E3)))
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
    ap.add_argument("--file")
    ap.add_argument("--record")
    ap.add_argument("--reply", help="チャットで返す前の文のファイル（番号と名前・数字・予想・名乗り・引用元・セールス・おさるの言葉を見る）")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.reply:
        res = run(C.find_root(a.root), a.reply, a.record, reply=True)
        return res[0] if isinstance(res, tuple) else res
    res = run(C.find_root(a.root), a.file, a.record)
    return res[0] if isinstance(res, tuple) else res


if __name__ == "__main__":
    sys.exit(main())
