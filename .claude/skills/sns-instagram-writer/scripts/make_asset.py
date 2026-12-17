#!/usr/bin/env python3
"""make_asset.py — 画像を作り、本文に紐づいているかを機械で確かめる。

工程②（背景・図を作る時）と、工程⑤の「画像が本文に紐づいているか」で使う。
    Instagram では、文字は画像を作るAIに描かせない。背景と図の形だけを作り、文字は手元（Canva など）で載せる。

    # 画像を作る（先に --dry-run で中身だけ確認できる）
    python3 scripts/make_asset.py image --out images/bg_feed.png --prompt prompt.md --size 3072x3840
    python3 scripts/make_asset.py image --out images/bg_story.png --prompt p.md --size 2160x3840 --ref a.jpg b.jpg

    # 本文と素材が食い違っていないかを見る（これが工程⑤の必須項目）
    python3 scripts/make_asset.py link 本文.md
    python3 scripts/make_asset.py link 本文.md --assets images --expected 2

終了コード
    0 : 問題なし
    1 : 食い違いあり（link）／ 生成に失敗（image）
    2 : 使い方の誤り

このスクリプトが守っていること
    - 画像を作る経路は1つだけ。うまくいかない時に別のサービスへ勝手に切り替えない
    - 合言葉（APIキー）は表示もログ記録もしない
    - 「作った」ではなく「本文に紐づいた」で完了を判定する
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

# ---------------------------------------------------------------- 設定

_model = "gpt-image-2"
_generations_url = "https://api.openai.com/v1/images/generations"
_edits_url = "https://api.openai.com/v1/images/edits"
_key_names = ("OPENAI_API_KEY", "OPENAI_IMAGE_API_KEY")

# Instagram でよく使う規格。ここ以外の大きさも指定できるが、まずはこの4つで足りる
# （出来た画像は、投稿する時に 1080×1350・1080×1920 などへ縮めてよい。比は変えない）
_presets = {
    "フィード・カルーセル（4:5）": "3072x3840",
    "プロフィールの並びに合わせる（3:4）": "2880x3840",
    "ストーリーズ・ハイライト（9:16）": "2160x3840",
    "正方形（1:1）": "2048x2048",
}

_image_ext = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_video_ext = {".mp4", ".mov", ".m4v"}
_media_ext = _image_ext | _video_ext


# ---------------------------------------------------------------- 合言葉

def load_key() -> str:
    """環境変数 → 手元の .env の順で探す。値は絶対に表示しない。"""
    for name in _key_names:
        v = os.environ.get(name, "").strip()
        if v:
            return v
    for base in (Path.cwd(), Path(__file__).resolve().parent.parent):
        env = base / ".env"
        if not env.is_file():
            continue
        for raw in env.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k.strip() in _key_names and v.strip().strip("'\""):
                return v.strip().strip("'\"")
    raise RuntimeError(
        "画像を作るための合言葉が見つかりません。\n"
        "  1. .env.example を .env にコピーする（cp .env.example .env）\n"
        "  2. OPENAI_API_KEY= の右側に、あなたの合言葉を書く\n"
        "  ※ 合言葉はパスワードと同じ扱いにしてください（人に見せない）"
    )


# ---------------------------------------------------------------- 大きさ

def check_size(value: str) -> str:
    m = re.fullmatch(r"(\d+)x(\d+)", value)
    if not m:
        raise argparse.ArgumentTypeError("大きさは 3072x3840 のような形で書いてください")
    w, h = map(int, m.groups())
    if w % 16 or h % 16:
        raise argparse.ArgumentTypeError("縦横とも16の倍数にしてください")
    if max(w, h) > 3840:
        raise argparse.ArgumentTypeError("長い方の辺は3840までです")
    if max(w, h) / min(w, h) > 3:
        raise argparse.ArgumentTypeError(
            "縦横の比が3を超えています。もっと細長くしたい時は、3:1で作ってから上下を切り落としてください")
    return value


# ---------------------------------------------------------------- 送信

def _multipart(fields: list[tuple[str, str]], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = bytearray()
    for name, value in fields:
        out += f"--{boundary}\r\n".encode()
        out += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        out += value.encode("utf-8") + b"\r\n"
    for name, path in files:
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        out += f"--{boundary}\r\n".encode()
        out += (f'Content-Disposition: form-data; name="{name}"; '
                f'filename="{path.name}"\r\n').encode()
        out += f"Content-Type: {ctype}\r\n\r\n".encode()
        out += path.read_bytes() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def _post(url: str, body: bytes, ctype: str, key: str, tries: int = 4) -> dict:
    wait = 4
    for attempt in range(1, tries + 1):
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", ctype)
        req.add_header("Authorization", f"Bearer {key}")
        try:
            with urllib.request.urlopen(req, timeout=600) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            # 一時的な混雑だけ待って入れ直す。権限・残高・書き方の誤りは繰り返さない
            if e.code in (408, 409, 429, 500, 502, 503, 504) and attempt < tries:
                time.sleep(wait)
                wait *= 2
                continue
            raise RuntimeError(f"画像を作れませんでした（{e.code}）: {detail}") from None
        except urllib.error.URLError as e:
            if attempt < tries:
                time.sleep(wait)
                wait *= 2
                continue
            raise RuntimeError(f"通信できませんでした: {e.reason}") from None
    raise RuntimeError("画像を作れませんでした")


# ---------------------------------------------------------------- image

def cmd_image(a) -> int:
    out = Path(a.out).expanduser()
    prompt_src = Path(a.prompt).expanduser() if a.prompt != "-" else None
    prompt = sys.stdin.read() if prompt_src is None else prompt_src.read_text(encoding="utf-8")
    prompt = prompt.strip()
    if not prompt:
        print("プロンプトが空です。何を描くかを書いてください。", file=sys.stderr)
        return 2

    refs = [Path(p).expanduser() for p in (a.ref or [])]
    missing = [str(p) for p in refs if not p.is_file()]
    if missing:
        print("参考画像が見つかりません: " + " / ".join(missing), file=sys.stderr)
        return 2
    if len(refs) > 3:
        print("参考画像は3枚までにしてください（4枚以上渡すと特徴が混ざって薄まります）", file=sys.stderr)
        return 2

    mode = "参考画像あり（似せて作る）" if refs else "新規に作る"
    print("=" * 62)
    print(" 画像を作ります")
    print("=" * 62)
    print(f"  出力先  : {out}")
    print(f"  大きさ  : {a.size}")
    print(f"  仕上がり: {a.quality}")
    print(f"  作り方  : {mode}")
    for p in refs:
        print(f"            参考: {p.name}")
    print(f"  指示    : {prompt[:120]}{'…' if len(prompt) > 120 else ''}")
    print("=" * 62)

    if a.dry_run:
        print(" 下見だけです。実際には作っていません（--dry-run）。")
        return 0

    try:
        key = load_key()
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1

    try:
        if refs:
            fields = [("model", _model), ("prompt", prompt),
                      ("size", a.size), ("quality", a.quality), ("n", "1")]
            files = [("image[]", p) for p in refs]
            body, ctype = _multipart(fields, files)
            data = _post(_edits_url, body, ctype, key)
        else:
            payload = {"model": _model, "prompt": prompt, "size": a.size,
                       "quality": a.quality, "n": 1}
            data = _post(_generations_url, json.dumps(payload).encode("utf-8"),
                         "application/json", key)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        print("\n※ 別のサービスに切り替えて作り直したりはしません。原因を直してからもう一度実行してください。",
              file=sys.stderr)
        return 1

    items = data.get("data") or []
    if not items or not items[0].get("b64_json"):
        print("画像が返ってきませんでした。もう一度実行してください。", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(items[0]["b64_json"]))
    size_kb = out.stat().st_size // 1024

    print(f"\n  できました: {out}（{size_kb} KB）")
    print("  ★このあと必ず画像を開いて、目で見てください。")
    print("    見るところ: 文字が一字一句合っているか（特に英語の綴り）/ 端が切れていないか /")
    print("    画面が分割されていないか / 本文の数字と合っているか")
    print("  ★文字が入っていたら使わない（文字は手元で載せる）。本文に紐づけるまでが仕事です:  ![何の画像か](画像への道すじ)")
    return 0


# ---------------------------------------------------------------- link

_img_ref = re.compile(r"!\[([^\]]*)\]\(\s*([^)\s]+)")
_any_ref = re.compile(r"(?<!!)\[([^\]]*)\]\(\s*([^)\s]+)")


def cmd_link(a) -> int:
    body = Path(a.body).expanduser()
    if not body.is_file():
        print(f"本文が見つかりません: {body}", file=sys.stderr)
        return 2
    text = body.read_text(encoding="utf-8")

    assets = Path(a.assets).expanduser() if a.assets else body.parent / "images"

    refs: list[tuple[str, str]] = []          # (alt, 道すじ)
    for m in _img_ref.finditer(text):
        refs.append((m.group(1).strip(), m.group(2)))
    for m in _any_ref.finditer(text):
        if Path(m.group(2)).suffix.lower() in _video_ext:
            refs.append((m.group(1).strip(), m.group(2)))

    on_disk = sorted(p for p in assets.rglob("*")
                     if p.is_file() and p.suffix.lower() in _media_ext
                     and "_rejected" not in p.parts) if assets.is_dir() else []

    resolved, broken, no_alt = set(), [], []
    for alt, src in refs:
        if re.match(r"^[a-z]+://", src):
            continue                                    # 外にある画像は対象外
        p = (body.parent / src).resolve()
        if p.is_file():
            resolved.add(p)
        else:
            broken.append(src)
        if not alt:
            no_alt.append(src)

    orphan = [p for p in on_disk if p.resolve() not in resolved]

    print("=" * 62)
    print(" 素材が本文に紐づいているか")
    print("=" * 62)
    print(f" 本文        : {body.name}")
    print(f" 素材の置き場: {assets if assets.is_dir() else str(assets) + '（ありません）'}")
    print(f" 本文からの参照: {len(refs)}件 ／ 置き場のファイル: {len(on_disk)}件\n")

    ng = False

    if broken:
        ng = True
        print(" ▼ 本文に書いてあるのに、ファイルが無いもの（表示されません）")
        for s in broken:
            print(f"     {s}")
        print("     直し方: 道すじの綴りを直すか、その画像を作る\n")

    if orphan:
        ng = True
        print(" ▼ 作ったのに、本文のどこからも呼ばれていないもの（投稿の時に忘れられます）")
        for p in orphan:
            try:
                shown = p.relative_to(body.parent)
            except ValueError:
                shown = p
            print(f"     {shown}")
        print("     直し方: 本文の該当箇所の直下に ![何の図か](道すじ) を1行置く\n")

    if no_alt:
        ng = True
        print(" ▼ 何の画像かの説明（角かっこの中）が空のもの")
        for s in no_alt:
            print(f"     {s}")
        print("     直し方: ![ ] の中に、日本語で中身を1行書く\n")

    if a.expected is not None and len(resolved) != a.expected:
        ng = True
        print(f" ▼ 予定していた枚数と違います（予定 {a.expected}枚 / 紐づいた {len(resolved)}枚）")
        print("     直し方: ②で決めた枚数に戻すか、増やした（減らした）理由を本文に残す\n")

    if not refs and not on_disk:
        print(" 素材がありません。")
        print(" 文字だけのストーリーズ（黒い背景に白い文字など）なら「付けない」も正しい判断です。")
        print(" カルーセルで背景や図を使うと決めたなら、②に戻ってください。\n")

    print("=" * 62)
    if ng:
        print(" 未通過。上を直して、もう一度このコマンドを実行してください。")
    else:
        print(f" 通過。{len(resolved)}件の素材が、すべて本文に紐づいています。")
        print(" ※ ここで見ているのは「紐づいているか」だけです。中身は自分の目で見てください。")
    print("=" * 62)
    return 1 if ng else 0


# ---------------------------------------------------------------- 入口

def main() -> int:
    ap = argparse.ArgumentParser(
        description="画像を作り、本文に紐づいているかを確かめる",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd")

    g = sub.add_parser("image", help="画像を1枚作る")
    g.add_argument("--out", required=True, help="出力するファイル")
    g.add_argument("--prompt", required=True, help="指示を書いたファイル（- で標準入力）")
    g.add_argument("--size", default="3072x3840", type=check_size,
                   help="大きさ。既定 3072x3840（4:5・フィード）")
    g.add_argument("--quality", default="high", choices=["high", "medium", "low"],
                   help="仕上がり。既定 high")
    g.add_argument("--ref", nargs="*", help="似せたい参考画像（3枚まで）")
    g.add_argument("--dry-run", action="store_true", help="作らずに、中身だけ表示する")

    k = sub.add_parser("link", help="素材が本文に紐づいているかを見る")
    k.add_argument("body", help="本文のファイル")
    k.add_argument("--assets", default=None, help="素材の置き場（既定: 本文と同じ場所の images）")
    k.add_argument("--expected", type=int, default=None, help="②で決めた枚数")

    a = ap.parse_args()
    if a.cmd == "image":
        return cmd_image(a)
    if a.cmd == "link":
        return cmd_link(a)

    ap.print_help()
    print("\nInstagram でよく使う大きさ:")
    for label, size in _presets.items():
        print(f"  {label:24s} --size {size}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
