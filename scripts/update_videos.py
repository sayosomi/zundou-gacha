#!/usr/bin/env python3
"""ずんどうチャンネルの新しい運動動画を videos.json に追加する。

APIキー不要。yt-dlp でチャンネルの動画一覧（通常動画のみ、ショート除く）を取得する。
運動動画の判定: タイトルに「エクササイズ」「脂肪燃焼」「ストレッチ」のいずれかを含み、
再生時間が60秒を超えるもの。曲動画・お知らせはこの条件でほぼ除外される。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEOS = ROOT / "videos.json"
CHANNEL_VIDEOS = "https://www.youtube.com/@zundo-ch/videos"
KEYWORDS = ("エクササイズ", "脂肪燃焼", "ストレッチ")


def fetch_channel():
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "--flat-playlist", "--dump-json", "--no-warnings",
        CHANNEL_VIDEOS,
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    entries = []
    for line in out.stdout.splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    return entries


def main():
    videos = json.loads(VIDEOS.read_text(encoding="utf-8"))
    known = {v["youtubeId"] for v in videos}
    added = []
    for e in fetch_channel():
        vid = e.get("id")
        title = e.get("title") or ""
        duration = e.get("duration")
        if not vid or vid in known:
            continue
        if duration is None or duration <= 60:  # ショート等を除外
            continue
        if not any(k in title for k in KEYWORDS):
            continue
        m = re.search(r"難易度★\s*([1-5])", title)
        added.append({
            "youtubeId": vid,
            "title": title,
            "difficulty": int(m.group(1)) if m else None,
            "durationSec": int(duration),
        })
    if added:
        # 新しいものを先頭に
        videos = added + videos
        VIDEOS.write_text(
            json.dumps(videos, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(f"added {len(added)} video(s); total {len(videos)}")
    for v in added:
        print(" +", v["youtubeId"], v["title"])


if __name__ == "__main__":
    main()
