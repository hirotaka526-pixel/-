#!/usr/bin/env python3
"""make_image.py — 使う人の背景の画像を使い回して、文字だけをこのパソコンの中で載せる（AIに画像の中の文字を描かせない）。

    python3 scripts/make_image.py sizes
    python3 scripts/make_image.py make --use リッチメニュー小 --bg 背景.png --labels "セミナー|特典|相談" --out 出力/LINE導線/画像/メニュー①.png
    python3 scripts/make_image.py make --use リッチメッセージ --color "#F6EFE6" --text "日曜90分で\\n平日5日分の朝ごはん" --sub "作り置きセミナー" --out 出力/LINE導線/画像/見出し.png
    python3 scripts/make_image.py make --size 1200x630 --bg 背景.jpg --shade 35 --text "…" --out …
    python3 scripts/make_image.py --selftest

  --use       大きさの決まりの名前（sizes で一覧）。--size 幅x高さ でも指定できる
  --bg        背景の画像（使う人の物）。大きさが違う時は、真ん中を残して切り抜く。無い時は --color の1色
  --text/--sub  真ん中に載せる文字（\\n で改行）。字の大きさは、枠に収まる大きさに自動で合わせる
  --labels    リッチメニューのボタンの文字（| で区切る。大＝6つ／小＝3つ。--grid 2x3 で並びを変えられる）
  --font      字の形（無い時は、このパソコンにある日本語の字を探す）
  --shade     背景を暗くする度合い（0〜80。文字を読みやすくする）

作った後に、大きさ・ファイルの重さ・ボタンの範囲（リッチメニューの時）を表示する。
外のサービスには一切つながない。書くのは --out のファイルだけ。
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True

SIZES = {  # 名前: (幅, 高さ, 決まり, ボタンの並び)
    "リッチメニュー大": (2500, 1686, "LINEのリッチメニュー（大）。JPG・PNG、1MB以下", (2, 3)),
    "リッチメニュー小": (2500, 843, "LINEのリッチメニュー（小）。JPG・PNG、1MB以下", (1, 3)),
    "リッチメッセージ": (1040, 1040, "LINEのリッチメッセージ（押せる画像＝イメージマップ）の正方形", None),
    "LINEの画像": (1040, 1040, "LINEで送る画像（大きさは使う人が決める。初めは正方形）", None),
}
FONT_DIRS = ["/System/Library/Fonts", "/Library/Fonts", str(Path.home() / "Library/Fonts"),
             "C:/Windows/Fonts", "/usr/share/fonts", "/usr/local/share/fonts", str(Path.home() / ".fonts")]
FONT_NAMES = ["ヒラギノ角ゴシック W6.ttc", "ヒラギノ角ゴシック W7.ttc", "ヒラギノ角ゴシック W3.ttc",
              "YuGothB.ttc", "YuGothM.ttc", "meiryob.ttc", "meiryo.ttc", "msgothic.ttc",
              "NotoSansCJK-Bold.ttc", "NotoSansCJKjp-Bold.otf", "NotoSansJP-Bold.otf", "NotoSansCJK-Regular.ttc",
              "fonts-japanese-gothic.ttf", "ipagp.ttf", "ipag.ttf"]


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def find_font(given: str | None) -> Path | None:
    if given:
        p = Path(given).expanduser()
        return p if p.is_file() else None
    want = [nfc(n) for n in FONT_NAMES]
    hits: dict[str, Path] = {}
    for d in FONT_DIRS:
        base = Path(d)
        if not base.is_dir():
            continue
        try:
            for f in base.rglob("*"):
                if f.suffix.lower() in (".ttc", ".ttf", ".otf") and nfc(f.name) in want:
                    hits.setdefault(nfc(f.name), f)
        except OSError:
            continue
    for n in want:
        if n in hits:
            return hits[n]
    return None


def need_pil():
    try:
        from PIL import Image, ImageDraw, ImageFont  # noqa: F401
        return True
    except ImportError:
        print("Pillow（画像に文字を載せる部品）が入っていません。使う人に聞いてから「python3 -m pip install pillow」で入れます。")
        return False


def missing_glyphs(font, text: str) -> list[str]:
    """フォントに無い字（□になる字）を探す。"""
    ref = font.getmask("\U000E0FFF")
    ref_b = bytes(ref) if ref.size[0] else b""
    out = []
    for ch in sorted(set(text)):
        if ch.isspace():
            continue
        m = font.getmask(ch)
        if not m.size[0] or (bytes(m) == ref_b and m.size == ref.size):
            out.append(ch)
    return out


def cover(img, w: int, h: int):
    from PIL import Image  # noqa: PLC0415
    sw, sh = img.size
    scale = max(w / sw, h / sh)
    img = img.resize((max(w, round(sw * scale)), max(h, round(sh * scale))), Image.LANCZOS)
    x, y = (img.size[0] - w) // 2, (img.size[1] - h) // 2
    return img.crop((x, y, x + w, y + h))


NO_START = set("ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶーんン、。，．・：；！？」』）】〕")
BREAK_AFTER = set("をにのでがはとへもや、。・")


def split_two(s: str) -> list[str]:
    """1行を2行に分ける。分け目は、助詞の後・字の種類が変わる所を選び、行の頭に小さい字や「ー」「ん」を置かない。"""
    def kind(ch):
        o = ord(ch)
        return "h" if 0x3041 <= o <= 0x309F else "k" if 0x30A0 <= o <= 0x30FF else "c" if 0x4E00 <= o <= 0x9FFF else "o"
    best, best_score = None, None
    for i in range(2, len(s) - 1):
        a, b = s[:i], s[i:]
        if b[0] in NO_START or a[-1] in "「『（【〔" or (a[-1].isascii() and a[-1].isalnum() and b[0].isascii() and b[0].isalnum()):
            continue  # 数字や英字の途中では分けない
        score = abs(len(a) - len(b)) - (4 if a[-1] in BREAK_AFTER else 0) - (1 if kind(a[-1]) != kind(b[0]) else 0)
        if best_score is None or score < best_score:
            best, best_score = [a, b], score
    return best or [s]


def try_fit(draw, lines: list[str], font_path: Path, box_w: int, box_h: int, start: int, gap: float = 0.25):
    from PIL import ImageFont  # noqa: PLC0415
    size = start
    while size >= 12:
        font = ImageFont.truetype(str(font_path), size)
        hs = [draw.textbbox((0, 0), ln or "あ", font=font) for ln in lines]
        total = sum(b[3] - b[1] for b in hs) + int(size * gap) * (len(lines) - 1)
        widest = max(draw.textlength(ln, font=font) for ln in lines)
        if total <= box_h and widest <= box_w:
            return font, lines, total
        size = int(size * 0.94)
    return None


def fit(draw, text: str, font_path: Path, box_w: int, box_h: int, start: int):
    """字の大きさを決める。使う人が入れた改行はそのまま。字が小さくなりすぎる時だけ、一番長い行を2つに分ける（数字の途中・1字だけの行は作らない）。"""
    from PIL import ImageFont  # noqa: PLC0415
    lines = text.split("\n")
    best = try_fit(draw, lines, font_path, box_w, box_h, start)
    for _ in range(3):
        if best and best[0].size >= start * 0.6:
            break
        probe = ImageFont.truetype(str(font_path), 40)
        i = max(range(len(lines)), key=lambda k: draw.textlength(lines[k], font=probe))
        parts = split_two(lines[i]) if len(lines[i]) >= 6 else [lines[i]]
        if len(parts) == 1:
            break
        cand = lines[:i] + parts + lines[i + 1:]
        r = try_fit(draw, cand, font_path, box_w, box_h, start)
        if not r or (best and r[0].size < best[0].size * 1.1):
            break
        lines, best = cand, r
    if best:
        return best
    font = ImageFont.truetype(str(font_path), 12)
    return font, lines, box_h


def draw_block(draw, text: str, font_path: Path, box: tuple[int, int, int, int], color, stroke, start: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    font, lines, total = fit(draw, text, font_path, x1 - x0, y1 - y0, start)
    y = y0 + ((y1 - y0) - total) // 2
    sw = max(1, font.size // 18) if stroke else 0
    top, bottom, left, right = None, 0, x1, x0
    for ln in lines:
        b = draw.textbbox((0, 0), ln or "あ", font=font)
        w = draw.textlength(ln, font=font)
        x = x0 + ((x1 - x0) - w) / 2
        draw.text((x, y - b[1]), ln, font=font, fill=color, stroke_width=sw, stroke_fill=stroke)
        top = y if top is None else top
        left, right = min(left, int(x)), max(right, int(x + w))
        y += (b[3] - b[1]) + int(font.size * 0.25)
        bottom = y
    return left, top or y0, right, bottom


def hexcolor(s: str):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def make(a) -> int:
    if not need_pil():
        return 1
    from PIL import Image, ImageDraw  # noqa: PLC0415
    grid = None
    if a.use:
        if a.use not in SIZES:
            print(f"知らない名前です：{a.use}（sizes で一覧）")
            return 2
        w, h, rule, grid = SIZES[a.use]
    elif a.size:
        try:
            w, h = (int(x) for x in a.size.lower().split("x"))
        except ValueError:
            print("--size は 幅x高さ（例 1200x630）で書きます")
            return 2
        rule = "使う人が決めた大きさ"
    else:
        print("--use か --size を付けます")
        return 2
    if a.grid:
        r, c = (int(x) for x in a.grid.lower().split("x"))
        grid = (r, c)
    font_path = find_font(a.font)
    if not font_path:
        print("日本語の字の形（フォント）が見つかりません。--font で、使う人のパソコンにある日本語のフォントのファイルを渡してください。")
        return 1
    from PIL import ImageFont  # noqa: PLC0415
    all_text = (a.text or "") + (a.sub or "") + (a.labels or "")
    miss = missing_glyphs(ImageFont.truetype(str(font_path), 48), all_text.replace("\\n", "").replace("|", ""))
    if miss:
        print(f"このフォントに無い字があります：{'・'.join(miss)}（□になるので、字を変えるかフォントを変える）")
        return 1
    if a.bg:
        bg = Path(a.bg)
        if not bg.is_file():
            print(f"背景の画像がありません：{bg}")
            return 2
        img = cover(Image.open(bg).convert("RGB"), w, h)
    else:
        img = Image.new("RGB", (w, h), hexcolor(a.color or "#FFFFFF"))
    if a.shade:
        dark = Image.new("RGB", (w, h), (0, 0, 0))
        img = Image.blend(img, dark, max(0, min(80, a.shade)) / 100)
    draw = ImageDraw.Draw(img)
    color = hexcolor(a.text_color or ("#FFFFFF" if a.bg or a.shade else "#333333"))
    stroke = hexcolor(a.stroke) if a.stroke else None
    pad = round(min(w, h) * 0.08)
    boxes = []
    if a.labels:
        labels = [x.strip() for x in a.labels.split("|")]
        rows, cols = grid or (1, len(labels))
        if len(labels) != rows * cols:
            print(f"ボタンの文字が {len(labels)} 個です。並び {rows}x{cols} には {rows * cols} 個要ります")
            return 2
        cw, ch = w // cols, h // rows
        for i, lab in enumerate(labels):
            r, c = divmod(i, cols)
            cell = (c * cw, r * ch, (c + 1) * cw if c < cols - 1 else w, (r + 1) * ch if r < rows - 1 else h)
            inner = (cell[0] + round(cw * 0.12), cell[1] + round(ch * 0.2), cell[2] - round(cw * 0.12), cell[3] - round(ch * 0.2))
            bb = draw_block(draw, lab.replace("\\n", "\n"), font_path, inner, color, stroke, start=round(min(cw, ch) * 0.28))
            boxes.append((lab, cell, bb))
    if a.text:
        top_h = h if not a.sub else round(h * 0.68)
        bb = draw_block(draw, a.text.replace("\\n", "\n"), font_path, (pad, pad, w - pad, top_h - pad // 2), color, stroke, start=round(h * 0.22))
        boxes.append(("見出し", (0, 0, w, h), bb))
        if a.sub:
            bb2 = draw_block(draw, a.sub.replace("\\n", "\n"), font_path, (pad, top_h, w - pad, h - pad), color, stroke, start=round(h * 0.1))
            boxes.append(("小見出し", (0, 0, w, h), bb2))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() in (".jpg", ".jpeg"):
        img.save(out, quality=90)
    else:
        img.save(out)
    kb = out.stat().st_size / 1024
    print(f"作りました：{out}（{w}x{h}・{kb:.0f}KB・{rule}）")
    if a.use and a.use.startswith("リッチメニュー") and kb > 1024:
        print("  △ 1MBを超えています。--out の拡張子を .jpg にして作り直すと軽くなります")
    for lab, cell, bb in boxes:
        edge = bb[0] < cell[0] + 4 or bb[2] > cell[2] - 4 or bb[1] < cell[1] + 4 or bb[3] > cell[3] - 4
        print(f"  {'△' if edge else '○'} {lab}：範囲 x{cell[0]}〜{cell[2]}・y{cell[1]}〜{cell[3]}" + ("（文字が端に近い）" if edge else ""))
    print("  できた画像を開き、四辺と文字の欠け・はみ出しを目で見てください。")
    return 0


def selftest() -> int:
    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        print("△ Pillow が無いので、画像の試しはしません（画像を作る時だけ要ります）")
        print("問題なし")
        return 0
    ok = True
    font = find_font(None)
    print(f"  {'○' if font else '△'} 日本語のフォント：{font.name if font else '見つからない（--font で渡す）'}")
    if not font:
        print("問題なし")
        return 0
    from PIL import ImageFont  # noqa: PLC0415
    good = not missing_glyphs(ImageFont.truetype(str(font), 48), "朝ごはん作り置き")
    bad = missing_glyphs(ImageFont.truetype(str(font), 48), "\U000E0FFE")
    print(f"  {'○' if good and bad else '×'} 無い字（□になる字）を見つける")
    ok &= bool(good and bad)
    cases = {"セミナーに申し込む": ["セミナーに", "申し込む"], "登録特典を受け取る": ["登録特典を", "受け取る"], "個別相談に申し込む": ["個別相談に", "申し込む"]}
    good = all(split_two(k) == v for k, v in cases.items()) and all(len(x) >= 2 for x in split_two("朝ごはんがそろう")) \
        and split_two("日曜90分で") != ["日曜9", "0分で"]
    print(f"  {'○' if good else '×'} 2行に分ける時は、助詞の後で分け、1字だけの行を作らない")
    ok &= good
    with tempfile.TemporaryDirectory() as d:
        bg = Path(d) / "bg.png"
        Image.new("RGB", (800, 600), (200, 120, 60)).save(bg)
        out = Path(d) / "menu.png"
        ns = argparse.Namespace(use="リッチメニュー小", size=None, grid=None, font=None, bg=str(bg), color=None, shade=30,
                                text=None, sub=None, labels="セミナー|特典|相談", text_color=None, stroke=None, out=str(out))
        code = make(ns)
        img = Image.open(out)
        good = code == 0 and img.size == (2500, 843)
        print(f"  {'○' if good else '×'} 背景を切り抜いて、リッチメニュー小の大きさにする")
        ok &= good
        px = img.convert("L").load()
        lit = [sum(1 for x in range(c * 833 + 50, (c + 1) * 833 - 50, 4) for y in range(100, 743, 4) if px[x, y] > 200) for c in range(3)]
        good = all(n > 50 for n in lit)
        print(f"  {'○' if good else '×'} 3つのボタンの場所に、文字が載っている")
        ok &= good
        edges = [px[x, 0] for x in range(0, 2500, 25)] + [px[x, 842] for x in range(0, 2500, 25)]
        good = max(edges) < 200
        print(f"  {'○' if good else '×'} 上下の端に、文字がかかっていない")
        ok &= good
    print("問題なし" if ok else "× 問題あり")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", choices=["sizes", "make"])
    ap.add_argument("--use")
    ap.add_argument("--size")
    ap.add_argument("--grid")
    ap.add_argument("--bg")
    ap.add_argument("--color")
    ap.add_argument("--shade", type=int, default=0)
    ap.add_argument("--text")
    ap.add_argument("--sub")
    ap.add_argument("--labels")
    ap.add_argument("--text-color")
    ap.add_argument("--stroke")
    ap.add_argument("--font")
    ap.add_argument("--out")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.cmd == "sizes":
        print("| 名前 | 大きさ | 決まり |\n|---|---|---|")
        for k, (w, h, rule, _) in SIZES.items():
            print(f"| {k} | {w}x{h} | {rule} |")
        print("| （自由） | --size 幅x高さ | ページの見出しの画像など。使う人の今のページの画像と同じ大きさにする |")
        return 0
    if a.cmd == "make":
        if not a.out:
            print("--out（作るファイル）を付けます")
            return 2
        if not (a.text or a.labels):
            print("--text か --labels を付けます（文字を載せない画像は作らない）")
            return 2
        return make(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
