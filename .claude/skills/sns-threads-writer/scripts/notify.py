#!/usr/bin/env python3
"""notify.py — できあがったものを、いつも見ているチャットアプリへ届ける。

    python3 scripts/notify.py --channel discord  --title "台本ができました" --file 台本.md
    python3 scripts/notify.py --channel chatwork --title "できました" --message "本文"
    python3 scripts/notify.py --channel slack    --title "できました" --message "本文"
    python3 scripts/notify.py --dry-run --title "..." --message "..."

宛先の設定は、このフォルダの .env に書く（.env.example をコピーして使う）。
    DISCORD_WEBHOOK_URL
    CHATWORK_API_TOKEN と CHATWORK_ROOM_ID
    SLACK_WEBHOOK_URL

設計の前提
    - 追加のインストールが要らないように、標準の機能だけで書いてある
    - 設定が無い時は、黙って失敗せずに「何を設定すればいいか」を出す
    - 送信できなくても、成果物の置き場所は必ず伝える（呼び出し側で表示する）
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

CHANNELS = ("discord", "chatwork", "slack")

SETUP_HINT = {
    "discord": (
        "Discordの設定がありません。\n"
        "  1. 送りたいチャンネルの歯車マーク（チャンネルの編集）を開く\n"
        "  2. 「連携サービス」→「ウェブフックを作成」\n"
        "  3. 「ウェブフックURLをコピー」\n"
        "  4. .env の DISCORD_WEBHOOK_URL= の右側に貼り付ける"
    ),
    "chatwork": (
        "Chatworkの設定がありません。\n"
        "  1. 右上のアイコン →「サービス連携」→「API Token」を開く\n"
        "  2. 表示された文字列を .env の CHATWORK_API_TOKEN= に貼り付ける\n"
        "  3. 送りたいルームのURLの #!rid の後ろの数字を CHATWORK_ROOM_ID= に書く"
    ),
    "slack": (
        "Slackの設定がありません。\n"
        "  1. https://api.slack.com/apps で App を作る（From scratch）\n"
        "  2. 「Incoming Webhooks」を On にする\n"
        "  3. 「Add New Webhook to Workspace」で送信先を選ぶ\n"
        "  4. 出てきたURLを .env の SLACK_WEBHOOK_URL= に貼り付ける"
    ),
}


def load_env() -> dict:
    """.env を読む。無くても落ちない。"""
    env = dict(os.environ)
    for base in (Path.cwd(), Path(__file__).resolve().parent.parent):
        f = base / ".env"
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip().removeprefix("export ").strip()
            v = v.strip().strip('"').strip("'")
            if v and not env.get(k):
                env[k] = v
        break
    return env


def post_json(url: str, payload: dict) -> tuple[bool, str]:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def post_multipart(url: str, fields: dict, file_path: Path,
                   file_field: str, headers: dict | None = None) -> tuple[bool, str]:
    """ファイルを添えて送る。外部の部品を使わずに組み立てる。"""
    boundary = uuid.uuid4().hex
    body = bytearray()
    for k, v in fields.items():
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode()
        body += f"{v}\r\n".encode()
    ctype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    body += f"--{boundary}\r\n".encode()
    body += (f'Content-Disposition: form-data; name="{file_field}"; '
             f'filename="{file_path.name}"\r\n').encode()
    body += f"Content-Type: {ctype}\r\n\r\n".encode()
    body += file_path.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()

    h = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=bytes(body), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def build_text(title: str, message: str) -> str:
    parts = []
    if title:
        parts.append(f"■ {title}")
    if message:
        parts.append(message)
    return "\n\n".join(parts) if parts else "(本文なし)"


MAX_LEN = {"discord": 1900, "chatwork": 4000, "slack": 3000}


def clip(text: str, channel: str) -> str:
    limit = MAX_LEN.get(channel, 1900)
    if len(text) <= limit:
        return text
    return text[:limit - 40] + "\n\n…（続きは添付ファイルをご覧ください）"


def send_discord(env, title, message, file_path):
    url = env.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url:
        return None, SETUP_HINT["discord"]
    content = clip(build_text(title, message), "discord")
    if file_path:
        return post_multipart(url, {"payload_json": json.dumps({"content": content})},
                              file_path, "files[0]")
    return post_json(url, {"content": content})


def send_chatwork(env, title, message, file_path):
    token = env.get("CHATWORK_API_TOKEN", "").strip()
    room = env.get("CHATWORK_ROOM_ID", "").strip()
    if not token or not room:
        return None, SETUP_HINT["chatwork"]
    body = clip(build_text(title, message), "chatwork")
    headers = {"X-ChatWorkToken": token}
    if file_path:
        return post_multipart(f"https://api.chatwork.com/v2/rooms/{room}/files",
                              {"message": body}, file_path, "file", headers)
    data = urllib.parse.urlencode({"body": body}).encode("utf-8")
    req = urllib.request.Request(f"https://api.chatwork.com/v2/rooms/{room}/messages",
                                 data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def send_slack(env, title, message, file_path):
    url = env.get("SLACK_WEBHOOK_URL", "").strip()
    if not url:
        return None, SETUP_HINT["slack"]
    text = clip(build_text(title, message), "slack")
    if file_path:
        text += f"\n\n（ファイル: {file_path.name} — 手元に保存してあります）"
    return post_json(url, {"text": text})


SENDERS = {"discord": send_discord, "chatwork": send_chatwork, "slack": send_slack}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", choices=CHANNELS, default=None,
                    help="送り先。省略時は .env の NOTIFY_CHANNEL")
    ap.add_argument("--title", default="", help="見出し")
    ap.add_argument("--message", default="", help="本文")
    ap.add_argument("--message-file", type=Path, default=None, help="本文をファイルから読む")
    ap.add_argument("--file", type=Path, default=None, help="添えるファイル")
    ap.add_argument("--dry-run", action="store_true", help="送らずに内容だけ表示する")
    args = ap.parse_args()

    env = load_env()
    channel = args.channel or env.get("NOTIFY_CHANNEL", "discord").strip().lower()
    if channel not in CHANNELS:
        print(f"送り先が正しくありません: {channel}（{' / '.join(CHANNELS)} のどれか）",
              file=sys.stderr)
        return 2

    message = args.message
    if args.message_file:
        if not args.message_file.is_file():
            print(f"本文のファイルがありません: {args.message_file}", file=sys.stderr)
            return 2
        message = args.message_file.read_text(encoding="utf-8")

    file_path = None
    if args.file:
        file_path = args.file.expanduser().resolve()
        if not file_path.is_file():
            print(f"添えるファイルがありません: {file_path}", file=sys.stderr)
            return 2

    if args.dry_run:
        print("=" * 60)
        print(f" 送り先: {channel}（実際には送っていません）")
        print("=" * 60)
        print(clip(build_text(args.title, message), channel))
        if file_path:
            print(f"\n[添付] {file_path.name}（{file_path.stat().st_size:,} バイト）")
        print("=" * 60)
        return 0

    ok, info = SENDERS[channel](env, args.title, message, file_path)
    if ok is None:
        print("-" * 60)
        print(info)
        print("-" * 60)
        print("※ 送れませんでしたが、作ったものは手元に残っています。")
        return 1
    if ok:
        print(f"[広報部・ホタル] {channel} へ送りました。（{info}）")
        return 0
    print(f"[広報部・ホタル] {channel} へ送れませんでした。理由: {info}", file=sys.stderr)
    print("※ 作ったものは手元に残っています。設定は セットアップ.md をご覧ください。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
