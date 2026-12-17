#!/usr/bin/env python3
"""make_lstep_sheet.py — 確かめ済みの配信表から、Lステップの画面で手で入れるための「入力表」を作る。外にはつながない。

    python3 scripts/make_lstep_sheet.py settings <配信表.md> [<配信表.md> ...]   # Lステップの設定のひな形を作る（無い時だけ）
    python3 scripts/make_lstep_sheet.py plan <配信表.md> [<配信表.md> ...] [--name 2027-01-12_ステップ配信]
    python3 scripts/make_lstep_sheet.py --selftest

作る物（作業フォルダの 出力/LINE導線/Lステップ入力/{YYYY-MM-DD}_{範囲}/）
  入力表.md              … 1通ずつ：Lステップのどこに・いつ・どのテンプレートで・どの条件とアクションで入れるか＋貼る文
  先に作る物.md          … 入れる前に画面で作っておく物（シナリオ・リマインダ・タグ・友だち情報欄・回答フォーム）
  Lステップの外でやる所.md … Lステップでは送れない・作れない物（メール・SMS・ページ・オプチャ・当日の進行）と、その全文
  確認.md                … 止まった所（×）と気をつける所（△）

Lステップには、シナリオやテンプレートを外から作る口が無い（API連携は送る・タグを付ける等の操作だけ）ため、
このスクリプトは「人が画面で迷わず入れられる表」までを作る。書くのは 出力/LINE導線/Lステップ入力/ の下だけ。
終了コード 0 = × なし ／ 1 = × あり ／ 2 = 使い方の間違い
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # スキルのフォルダに __pycache__ を作らない
sys.path.insert(0, str(Path(__file__).resolve().parent))
import linelib as L  # noqa: E402

OUT_DIR = "出力/LINE導線/Lステップ入力"
SETTINGS = "_Lステップの設定.md"
ARROW = re.compile(r"\s*(?:→|->|⇒)\s*")
PH = re.compile(r"〔[^〔〕]+〕")
NONE = re.compile(r"^(なし|ー|-|—)?$")
TEMPLATE = {"文字": "テキスト", "ボタン": "ボタン・カルーセル（パネル1枚）", "カルーセル": "ボタン・カルーセル（パネル複数）",
            "画像": "画像", "イメージマップ": "リッチメッセージ（押せる画像）", "音声": "音声", "動画": "動画", "スタンプ": "スタンプ"}
OUTSIDE = {"メール": "メール（Lステップでは送れない）", "SMS": "SMS（Lステップでは送れない）", "ページ": "ページ（Lステップでは作れない）",
           "オプチャ": "オープンチャットへの投稿（人が投稿する）", "進行": "当日の進行（司会が読む）"}


# ---------------- 設定 ----------------
def settings_path(work: Path) -> Path:
    return work / OUT_DIR / SETTINGS


def read_settings(work: Path) -> dict:
    """_Lステップの設定.md を読む。## 基本・## 流れの対応・## タグの対応 の表。"""
    out = {"_found": False, "基本": {}, "流れ": {}, "タグ": {}}
    p = settings_path(work)
    if not p.is_file():
        return out
    out["_found"] = True
    sec = ""
    for line in L.nfc(p.read_text(encoding="utf-8", errors="replace")).splitlines():
        s = line.strip()
        if s.startswith("## "):
            sec = s[3:].strip()
            continue
        if not s.startswith("|") or re.match(r"^\|\s*-", s):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cells[0] in ("項目", "流れ", "配信表の言葉"):
            continue
        if sec.startswith("基本") and len(cells) >= 2:
            out["基本"][cells[0]] = cells[1]
        elif sec.startswith("流れ") and len(cells) >= 3:
            out["流れ"][cells[0]] = {"kind": cells[1], "name": cells[2]}
        elif sec.startswith("タグ") and len(cells) >= 2:
            out["タグ"][cells[0]] = cells[1]
    return out


def flow_kind(secs: list[dict]) -> str:
    """流れの中の「いつ」から、Lステップでの入れ物（シナリオ・リマインダ・一斉配信）を決める。"""
    kinds = set()
    for s in secs:
        m = L.HEAD.match(s["head"])
        if not m or m.group(4).strip() in OUTSIDE or m.group(4).strip() == "アクション":
            continue
        w = L.parse_when(m.group(3).strip())
        if w:
            kinds.add(w["kind"])
    if "rem" in kinds:
        return "リマインダ"
    if kinds == {"date"}:
        return "一斉配信"
    return "シナリオ"


def collect(sheets: list[Path]) -> tuple[dict, set]:
    flows: dict[str, list] = {}
    tags: set[str] = set()
    for p in sheets:
        for s in L.split_sections(p.read_text(encoding="utf-8", errors="replace")):
            m = L.HEAD.match(s["head"])
            if not m:
                continue
            flow = m.group(2).strip()
            if flow == "ページ":
                continue
            flows.setdefault(flow, []).append(s)
            for k in ("送らない人", "付けるラベル", "送る人"):
                for w in PH.findall(s["meta"].get(k, "")):
                    tags.add(w)
    return flows, tags


def settings_template(sheets: list[Path]) -> str:
    flows, tags = collect(sheets)
    rows = "\n".join(f"| {f} | {flow_kind(secs)} | 〔案：{f}〕 |" for f, secs in flows.items()) or "| 〔流れ〕 | シナリオ | 〔名前〕 |"
    trows = "\n".join(f"| {t} | 〔案：{t.strip('〔〕')}〕 |" for t in sorted(tags)) or "| 〔申込済み〕 | 〔案：申込済み〕 |"
    return f"""# Lステップの設定（line-lstep-import が読む）

名前は、Lステップの画面に出ている名前と1文字も違わないように書きます。〔 〕が残っている行を使う通は、入力表で × になります。

## 基本
| 項目 | 中身 |
|---|---|
| プラン | 〔スタート／スタンダード／プロ〕 |
| 参加日時を入れる友だち情報欄 | 〔例：セミナー参加日時〕 |
| メールの扱い | 〔送らない／外の道具で送る（道具の名前）〕 |
| SMSの扱い | 〔送らない／外の道具で送る（道具の名前）〕 |
| ページを作る道具 | 〔例：ペライチ・STUDIO・WordPress／まだ無い〕 |

## 流れの対応
種類は、シナリオ（登録した日から数える）・リマインダ（参加日時から数える）・一斉配信（日時を決めて全員に）のどれか。

| 流れ | 種類 | Lステップでの名前 |
|---|---|---|
{rows}

## タグの対応
配信表のラベル（送らない人・付けるラベル）を、Lステップのタグの名前にします。

| 配信表の言葉 | Lステップのタグ名 |
|---|---|
{trows}
"""


# ---------------- いつ → Lステップの送るタイミング ----------------
def timing(when: str, kind: str, name: str, field: str) -> tuple[str, str]:
    """(人が読むタイミング, 注意)。読めない時は ("", 理由)。"""
    w = L.nfkc(when).strip()
    nxt = w.startswith("次の流れの")
    w = re.sub(r"^次の流れの", "", w)
    where = f"{kind}「{name}」"
    if w in ("登録直後", "0日目 登録直後"):
        return f"{where}・開始直後（1つ目のステップ・すぐ送る）", ("次の流れのシナリオ。前の流れの最後のアクションで、このシナリオを開始する" if nxt else "")
    m = re.fullmatch(r"登録\s*(\d+)\s*(分|時間)後", w)
    if m:
        return f"{where}・開始から {m.group(1)}{m.group(2)}後（経過時間で指定）", ""
    m = re.fullmatch(r"(\d+)\s*日(?:後|目)\s*(\d{1,2})[:：](\d{2})", w)
    if m:
        return f"{where}・開始から {m.group(1)}日後の {int(m.group(2)):02d}:{m.group(3)}", ""
    if w in ("申込直後", "申し込み直後"):
        return (f"申込の回答フォームの「回答後のアクション」で、このテンプレートを送る（同じアクションで、{where}を"
                f"ゴール日時＝友だち情報欄「{field}」で開始する）"), ""
    m = re.fullmatch(r"参加日の(前日|当日|翌日|(\d+)日後|(\d+)日前)\s*(\d{1,2})[:：](\d{2})", w)
    if m:
        at = f"{int(m.group(4)):02d}:{m.group(5)}"
        word = m.group(1)
        if word == "前日":
            return f"{where}・ゴール日の1日前 {at}", ""
        if word == "当日":
            return f"{where}・ゴール日の当日 {at}", ""
        if m.group(3):
            return f"{where}・ゴール日の{m.group(3)}日前 {at}", ""
        d = 1 if word == "翌日" else int(m.group(2))
        return (f"{where}・ゴール日の{d}日後 {at}",
                "参加日より後の配信。リマインダで「後」が選べない時は、参加日の翌日に始まるシナリオを作り、ゴールの配信のアクションで開始する")
    m = re.fullmatch(r"開始\s*(\d+)\s*(時間|分)前", w)
    if m:
        return f"{where}・ゴール日時の {m.group(1)}{m.group(2)}前", ""
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s+(\d{1,2})[:：](\d{2})(?:\s*[（(\[［]?[月火水木金土日]曜?[）)\]］]?)?", w)
    if m:
        return f"一斉配信・予約 {m.group(1)} {int(m.group(2)):02d}:{m.group(3)}", "一斉配信は「予約」の画面で日時を入れる（すぐ送るにしない）"
    return "", f"「いつ」が読めない：{when}"


# ---------------- 吹き出し → テンプレート ----------------
def field_of(lines: list[str], key: str) -> str:
    for ln in lines:
        m = re.match(rf"^\s*{key}\s*[：:]\s*(.*)$", ln)
        if m:
            return m.group(1).strip()
    return ""


def buttons(lines: list[str]) -> list[tuple[str, str]]:
    out = []
    for ln in lines:
        m = re.match(r"^\s*ボタン\s*[0-9０-９]*\s*[：:]\s*(.+)$", ln)
        if m:
            parts = ARROW.split(m.group(1).strip(), maxsplit=1)
            out.append((parts[0].strip(), parts[1].strip() if len(parts) == 2 else "〔ボタンの行き先〕"))
    return out


def check_bubble(b: dict) -> list[str]:
    """LINEの決まり（テンプレートで入れられる長さ・数）。× の理由を返す。"""
    bad, lines, kind = [], b["text"].splitlines(), b["kind"].strip()
    if kind == "文字" and len(b["text"]) > 5000:
        bad.append(f"吹き出し{b['no']}：文字が5000字を超える（{len(b['text'])}字）")
    if kind == "ボタン":
        title, body, acts = field_of(lines, "題名"), field_of(lines, "本文"), buttons(lines)
        lim = 60 if title else 160
        if not body:
            bad.append(f"吹き出し{b['no']}：ボタンに本文が無い")
        if len(body) > lim:
            bad.append(f"吹き出し{b['no']}：ボタンの本文が{lim}字を超える（{len(body)}字）")
        if len(title) > 40:
            bad.append(f"吹き出し{b['no']}：ボタンの題名が40字を超える")
        if not 1 <= len(acts) <= 4:
            bad.append(f"吹き出し{b['no']}：ボタンは1〜4個（{len(acts)}個）")
        bad += [f"吹き出し{b['no']}：ボタンの言葉が20字を超える（{lab}）" for lab, _ in acts if len(lab) > 20]
    if kind == "カルーセル":
        cols = [ln for ln in lines if re.match(r"^\s*列\s*[0-9０-９]+\s*[：:]", ln)]
        if not 1 <= len(cols) <= 10:
            bad.append(f"吹き出し{b['no']}：カルーセルの列は1〜10（{len(cols)}列）")
    return bad


def places(text: str, field: str) -> str:
    """差し込みの言葉を、Lステップの画面で入れる印にする（印の所で、画面の「差し込み」から選ぶ）。"""
    return (text.replace("〔名前の差し込み〕", "《差し込み：LINEの名前》")
            .replace("〔参加日時の差し込み〕", f"《差し込み：{field}（月日と時刻）》")
            .replace("〔開始時刻の差し込み〕", f"《差し込み：{field}（時刻）》"))


def read_head(text: str) -> dict:
    out = {}
    m = re.match(r"^---\n(.*?)\n---", L.nfc(text), re.S)
    if m:
        for ln in m.group(1).splitlines():
            if ":" in ln:
                k, v = ln.split(":", 1)
                out[k.strip()] = v.strip()
    return out


def rel(p: Path, work: Path) -> str:
    try:
        return str(p.resolve().relative_to(work.resolve()))
    except ValueError:
        return p.name


# ---------------- 組み立て ----------------
def build(sheets: list[Path], work: Path) -> dict:
    st = read_settings(work)
    field = st["基本"].get("参加日時を入れる友だち情報欄", "")
    field = field if L.decided(field) else "参加日時の友だち情報欄"
    known = L.known_urls(work)
    res = {"items": [], "outside": [], "x": [], "warn": [], "prep": {"流れ": {}, "タグ": set(), "フォーム": False}, "sources": []}
    if not st["_found"]:
        res["x"].append(f"{OUT_DIR}/{SETTINGS} がありません（先に settings で作り、使う人に聞いて埋める）")
    for k, v in st["基本"].items():
        if not L.decided(v) and k in ("プラン", "参加日時を入れる友だち情報欄"):
            res["warn"].append(f"設定の「{k}」がまだ〔 〕のまま")
    flows, _ = collect(sheets)
    for p in sheets:
        text = p.read_text(encoding="utf-8", errors="replace")
        head, src = read_head(text), rel(p, work)
        try:
            import line_check as LC  # noqa: PLC0415
            lc = LC.check(p)["x"]
        except Exception as e:  # noqa: BLE001
            lc = None
            res["x"].append(f"{src}：line_check を動かせない（{e}）")
        res["sources"].append({"path": src, "状態": head.get("状態", "（無い）"), "line_check": lc})
        if lc:
            res["x"].append(f"{src}：line_check の × が {lc} 個（先に配信表を直す）")
        if head.get("状態") != "完成":
            res["x"].append(f"{src}：頭の 状態 が「完成」ではない（使う人に中身を見せてOKをもらう）")
        for s in L.split_sections(text):
            m = L.HEAD.match(s["head"])
            if not m:
                continue
            no, flow, when, media, code, name = (x.strip() for x in m.groups())
            meta, title = s["meta"], f"{no} {code} {name}"
            if media in OUTSIDE:
                res["outside"].append({"no": no, "src": src, "what": OUTSIDE[media], "title": title, "when": when,
                                       "flow": flow, "text": s["text"]})
                continue
            fs = st["流れ"].get(flow, {})
            kind = fs.get("kind") or flow_kind(flows.get(flow, []))
            lname = fs.get("name", "")
            if not L.decided(lname):
                res["x"].append(f"{src} の {no}：流れ「{flow}」の Lステップでの名前が決まっていない（設定の「流れの対応」）")
                lname = f"〔{flow}〕"
            res["prep"]["流れ"][lname] = kind
            item = {"no": no, "src": src, "title": title, "when": when, "flow": flow, "kind": kind, "name": lname,
                    "cond": [], "acts": [], "bubbles": [], "warn": []}
            for k, lab in (("送らない人", "除く"), ("送る人", "絞る")):
                v = meta.get(k, "")
                if NONE.match(v.strip()):
                    continue
                for w in PH.findall(v):
                    tag = st["タグ"].get(w, "")
                    if L.decided(tag):
                        res["prep"]["タグ"].add(tag)
                        item["cond"].append(f"タグ「{tag}」が付いている人を{lab}" if lab == "除く" else f"タグ「{tag}」の人だけに送る")
                    else:
                        res["x"].append(f"{src} の {no}：{w} の Lステップでのタグ名が決まっていない（設定の「タグの対応」）")
                if k == "送る人" and not PH.findall(v):
                    item["cond"].append(f"（送る人：{v}。{kind}に入っている人。これより絞る時は、使う人に聞いて条件を足す）")
            for k in ("付けるラベル", "次の動き"):
                v = meta.get(k, "")
                if NONE.match(v.strip()):
                    continue
                for w in PH.findall(v):
                    if L.decided(st["タグ"].get(w, "")):
                        res["prep"]["タグ"].add(st["タグ"][w])
                        v = v.replace(w, f"タグ「{st['タグ'][w]}」")
                item["acts"].append(("タグを付ける：" if k == "付けるラベル" else "") + v)
            if media == "アクション":
                tm, note = timing(when, kind, lname, field)
                item.update(what="アクションだけ（送る文は無い）", timing=tm or when)
                if note:
                    item["warn"].append(note)
                res["items"].append(item)
                continue
            if media != "LINE":
                res["x"].append(f"{src} の {no}：媒体「{media}」の入れ方が無い")
                continue
            tm, note = timing(when, kind, lname, field)
            if not tm:
                res["x"].append(f"{src} の {no}：{note}")
                continue
            if "回答フォーム" in tm:
                res["prep"]["フォーム"] = True
            item["timing"] = tm
            if note:
                item["warn"].append(note)
            if not 1 <= len(s["bubbles"]) <= 5:
                res["x"].append(f"{src} の {no}：吹き出しは1〜5個（{len(s['bubbles'])}個）")
            for b in s["bubbles"]:
                body = places(b["text"], field)
                for bad in check_bubble(b):
                    res["x"].append(f"{src} の {no}：{bad}")
                left = [w for w in PH.findall(body)]
                if left:
                    res["x"].append(f"{src} の {no}：吹き出し{b['no']}に〔 〕が残っている（{'・'.join(dict.fromkeys(left))}）")
                for u in re.findall(r"https?://[^\s）)」』>]+", body):
                    if u not in known:
                        res["x"].append(f"{src} の {no}：_導線の基本.md に無いURL（{u}）")
                tpl = TEMPLATE.get(b["kind"].strip(), "")
                if not tpl:
                    res["x"].append(f"{src} の {no}：吹き出し{b['no']}の種類が分からない（{b['kind']}）")
                hand = ""
                if b["kind"].strip() in ("画像", "イメージマップ", "音声", "動画"):
                    hand = "画像・音声・動画を先に上げてから入れる（画像は make_image.py で作れる）"
                if b["kind"].strip() == "スタンプ":
                    hand = "画面でスタンプを選ぶ"
                item["bubbles"].append({"no": b["no"], "kind": b["kind"].strip(), "tpl": tpl, "body": body, "hand": hand})
            if len(item["bubbles"]) > 1:
                item["warn"].append("吹き出しが複数。テンプレートを1つずつ作り、「パック」にまとめて1つのステップで送る（画面の名前が違う時は画面に合わせる）")
            if "《差し込み" in "".join(b["body"] for b in item["bubbles"]):
                item["warn"].append("《差し込み：…》の所は、文字のまま貼らず、テンプレートの画面の「差し込み（友だち情報）」から選んで入れる")
            res["items"].append(item)
    return res


# ---------------- 書き出す ----------------
def write_out(res: dict, work: Path, name: str) -> Path:
    out = work / OUT_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    st = read_settings(work)
    plan = st["基本"].get("プラン", "〔プラン〕")
    a = [f"# Lステップの入力表（{name}）\n",
         f"プラン：{plan}　／　元の配信表：" + "・".join(s["path"] for s in res["sources"]) + "\n",
         "上から順に、Lステップの画面で入れます。入れ終わったら、テスト用の友だち（自分のLINE）で届き方を見てから、配信を有効にします。\n"]
    for i, it in enumerate(res["items"], 1):
        a.append(f"\n---\n\n## {i}. {it['title']}\n")
        a.append("| 項目 | 入れる物 |\n|---|---|")
        a.append(f"| 入れる場所 | {it['kind']}「{it['name']}」 |")
        a.append(f"| 送るタイミング | {it.get('timing', it['when'])}（配信表：{it['when']}） |")
        if it.get("what"):
            a.append(f"| 中身 | {it['what']} |")
        if it["bubbles"]:
            a.append("| テンプレート | " + " → ".join(f"{b['no']}:{b['tpl']}" for b in it["bubbles"]) + " |")
        a.append("| 配信の条件 | " + ("／".join(it["cond"]) or "なし") + " |")
        a.append("| アクション | " + ("／".join(it["acts"]) or "なし") + " |")
        for w in it["warn"]:
            a.append(f"\n> 注意：{w}")
        for b in it["bubbles"]:
            a.append(f"\n**吹き出し{b['no']}（{b['kind']} → テンプレート：{b['tpl']}）**" + (f"　※{b['hand']}" if b["hand"] else ""))
            a.append("```\n" + b["body"] + "\n```")
    (out / "入力表.md").write_text("\n".join(a) + "\n", encoding="utf-8")

    p = ["# 先に作る物（入力表を入れる前に、Lステップの画面で）\n",
         "この順に作ると、入れる途中で「行き先が無い」「条件が選べない」で止まりません。\n",
         "- **タグ**（送らない人・付ける物に使う）"]
    p += [f"   - {t}" for t in sorted(res["prep"]["タグ"])] or ["   - （無し）"]
    field = st["基本"].get("参加日時を入れる友だち情報欄", "〔参加日時の友だち情報欄〕")
    if any(k == "リマインダ" for k in res["prep"]["流れ"].values()):
        p.append(f"- **友だち情報欄**「{field}」（日時の形。リマインダのゴール日時に使う）")
    else:
        p.append("- **友だち情報欄**（リマインダを使わないので、今回は無し）")
    p.append("- **シナリオ・リマインダ・一斉配信の入れ物**")
    p += [f"   - {k}「{n}」" for n, k in res["prep"]["流れ"].items()]
    if res["prep"]["フォーム"]:
        p.append(f"- **回答フォーム**（申込）：日時を選ぶ項目を、友だち情報欄「{field}」に保存する。回答後のアクションに、申込直後のテンプレートとリマインダの開始を入れる")
    p.append("- **リッチメニュー**：段階で切り替える時は、メニューごとに作り、切り替えるアクションを配信に付ける。"
             "スタートプランでLステップのリッチメニュー（タグで切り替え）が使えるかは、画面で確かめる。使えない時は、LINE公式アカウントのリッチメニュー1つで代わりにする")
    (out / "先に作る物.md").write_text("\n".join(p) + "\n", encoding="utf-8")

    o = ["# Lステップの外でやる所\n",
         "Lステップは公式LINEの配信だけを受け持ちます。メール・SMS・ページ（申込LP・視聴ページ・カウントダウン）は作れず、送れません。"
         "使う道具は `_Lステップの設定.md` の「メールの扱い」「SMSの扱い」「ページを作る道具」で決めます。\n"]
    for x in res["outside"]:
        o.append(f"\n## {x['title']}（{x['what']}）\n\n- いつ：{x['when']}　／　流れ：{x['flow']}　／　元：{x['src']}\n")
        o.append("```\n" + x["text"] + "\n```")
    if not res["outside"]:
        o.append("（今回は無し）")
    (out / "Lステップの外でやる所.md").write_text("\n".join(o) + "\n", encoding="utf-8")

    c = [f"# 確認（{name}）\n", f"- × 止まった所：{len(res['x'])}", f"- △ 気をつける所：{len(res['warn'])}\n"]
    c += [f"- × {x}" for x in res["x"]] + [f"- △ {w}" for w in res["warn"]]
    (out / "確認.md").write_text("\n".join(c) + "\n", encoding="utf-8")
    return out


def cmd_settings(sheets: list[Path]) -> int:
    work = L.find_work(sheets[0])
    p = settings_path(work)
    if p.is_file():
        print(f"もうあります（上書きしません）：{rel(p, work)}")
        return 0
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(settings_template(sheets), encoding="utf-8")
    print(f"作りました：{rel(p, work)}（〔 〕の所を使う人に聞いて埋める）")
    return 0


def cmd_plan(sheets: list[Path], name: str | None) -> int:
    work = L.find_work(sheets[0])
    res = build(sheets, work)
    if not name:
        import datetime as dt  # noqa: PLC0415
        name = f"{dt.date.today():%Y-%m-%d}_" + "・".join(dict.fromkeys(i["flow"] for i in res["items"]))[:30]
    out = write_out(res, work, name)
    print(f"書きました：{rel(out, work)}/（入力表・先に作る物・Lステップの外でやる所・確認）")
    print(f"  入れる通：{len(res['items'])}　外でやる物：{len(res['outside'])}")
    for x in res["x"]:
        print(f"  × {x}")
    for w in res["warn"]:
        print(f"  △ {w}")
    print("× なし" if not res["x"] else f"× が {len(res['x'])} 個（直してから、もう一度 plan）")
    return 1 if res["x"] else 0


SAMPLE_SHEET = """---
種類: LINE導線の配信表
流れ: オートウェビナー
範囲: リマインダー
状態: 完成
作成日: 2027-01-10
---
# 配信表

## 01｜リマインダー｜申込直後｜メール｜W01 申込直後（メール）
- 送る人：申し込んだ人
件名：お申し込みありがとうございます
〔名前の差し込み〕さん、ありがとうございます。

## 02｜リマインダー｜参加日の前日 07:01｜LINE｜W04 前日の朝
- 送る人：申し込んだ人
- 送らない人：〔購入者〕
### 吹き出し1（文字）
〔名前の差し込み〕さん、いよいよ明日です。【日時】〔参加日時の差し込み〕〜
### 吹き出し2（ボタン）
題名：前日のご案内
本文：参加の方法はこちら
ボタン：参加の方法 → https://example.test/watch
### 吹き出し3（画像）
画像：セミナーの見出しの画像

## 03｜リマインダー｜開始30分前｜LINE｜W08 開始30分前
### 吹き出し1（文字）
あと30分で始まります https://example.test/watch

## 04｜リマインダー｜参加日の翌日 07:01｜アクション｜M02 メニュー切替
- 次の動き：メニューを切り替える

## 05｜リマインダー｜参加日の当日 12:01｜LINE｜W06 当日の昼
### 吹き出し1（文字）
今夜です https://example.test/unknown 〔まだ決まっていない事〕
"""


def selftest() -> int:
    ok = True
    cases = [("登録直後", "シナリオ", "開始直後"), ("登録15分後", "シナリオ", "15分後"), ("2日後 07:01", "シナリオ", "2日後の 07:01"),
             ("参加日の前日 07:01", "リマインダ", "1日前 07:01"), ("参加日の当日 07:01", "リマインダ", "当日 07:01"),
             ("開始30分前", "リマインダ", "30分前"), ("申込直後", "リマインダ", "回答後のアクション"),
             ("2027-02-01 19:00（月）", "一斉配信", "予約 2027-02-01 19:00")]
    for w, k, exp in cases:
        t, _ = timing(w, k, "X", "参加日時")
        good = exp in t
        print(f"  {'○' if good else '×'} いつ「{w}」→ {t}")
        ok &= good
    t, why = timing("そのうち", "シナリオ", "X", "参加日時")
    print(f"  {'○' if not t and why else '×'} 読めない「いつ」で止まる")
    ok &= not t and bool(why)
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        base = work / "出力" / "LINE導線"
        sheet = base / "オートウェビナー" / "2027-01-10_リマインダー" / "配信表.md"
        sheet.parent.mkdir(parents=True)
        sheet.write_text(SAMPLE_SHEET, encoding="utf-8")
        (base / "_導線の基本.md").write_text("| 項目 | 中身 |\n|---|---|\n| 視聴ページのURL | https://example.test/watch |\n", encoding="utf-8")
        cmd_settings([sheet])
        txt = settings_path(work).read_text(encoding="utf-8")
        good = "| リマインダー | リマインダ | 〔案：リマインダー〕 |" in txt and "| 〔購入者〕 | 〔案：購入者〕 |" in txt
        print(f"  {'○' if good else '×'} 設定のひな形に、流れ（リマインダ）とタグの言葉が入る")
        ok &= good
        res = build([sheet], work)
        good = any("Lステップでの名前が決まっていない" in x for x in res["x"])
        print(f"  {'○' if good else '×'} 名前が〔 〕のままだと止まる")
        ok &= good
        txt = (txt.replace("〔案：リマインダー〕", "セミナーのリマインダ").replace("〔案：購入者〕", "講座購入者")
               .replace("〔例：セミナー参加日時〕", "セミナー参加日時").replace("〔スタート／スタンダード／プロ〕", "スタート"))
        settings_path(work).write_text(txt, encoding="utf-8")
        res = build([sheet], work)
        items = {i["no"]: i for i in res["items"]}
        good = set(items) == {"02", "03", "04", "05"} and [x["no"] for x in res["outside"]] == ["01"]
        print(f"  {'○' if good else '×'} LINEとアクションは入力表へ、メールは「Lステップの外」へ")
        ok &= good
        b1 = items["02"]["bubbles"][0]["body"]
        good = "《差し込み：LINEの名前》" in b1 and "《差し込み：セミナー参加日時（月日と時刻）》" in b1
        print(f"  {'○' if good else '×'} 差し込みを、画面で選ぶ印にする")
        ok &= good
        good = items["02"]["cond"][0] == "タグ「講座購入者」が付いている人を除く" and items["02"]["bubbles"][1]["tpl"].startswith("ボタン")
        print(f"  {'○' if good else '×'} 送らない人をタグの条件に、ボタンをテンプレートにする")
        ok &= good
        good = any("05" in x and "〔 〕が残っている" in x for x in res["x"]) and any("05" in x and "無いURL" in x for x in res["x"]) \
            and not any(" 02：" in x or " 03：" in x for x in res["x"])
        print(f"  {'○' if good else '×'} 〔 〕の残りと、知らないURLだけで止まる")
        ok &= good
        good = any("後」が選べない" in w for w in items["04"]["warn"])
        print(f"  {'○' if good else '×'} 参加日より後のリマインダに注意を付ける")
        ok &= good
        out = write_out(res, work, "2027-01-12_試し")
        good = all((out / f).is_file() for f in ("入力表.md", "先に作る物.md", "Lステップの外でやる所.md", "確認.md")) \
            and "講座購入者" in (out / "先に作る物.md").read_text(encoding="utf-8")
        print(f"  {'○' if good else '×'} 入力表・先に作る物・外でやる所・確認を書く")
        ok &= good
    print("問題なし" if ok else "× 問題あり")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", choices=["settings", "plan"])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--name")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.cmd or not a.files:
        ap.print_help()
        return 2
    sheets = [Path(f) for f in a.files]
    for p in sheets:
        if not p.is_file():
            print(f"ファイルがありません：{p}", file=sys.stderr)
            return 2
    return cmd_settings(sheets) if a.cmd == "settings" else cmd_plan(sheets, a.name)


if __name__ == "__main__":
    sys.exit(main())
