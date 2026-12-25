#!/usr/bin/env python3
"""Generate a fresh Japanese exercise-video catalogue via YouTube Data API v3."""

import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

API_BASE = "https://www.googleapis.com/youtube/v3"
# The channel's curated exercise playlist, not the automatic uploads list.
PLAYLIST_ID = "PLxYqNbPo2qCC8crguBmK0M2EKJIR0aopM"
PAGE_SIZE = 50
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
DURATION = re.compile(
    r"P(?:(?P<days>[0-9]+)D)?"
    r"(?:T(?:(?P<hours>[0-9]+)H)?(?:(?P<minutes>[0-9]+)M)?(?:(?P<seconds>[0-9]+)S)?)?"
)


CHAPTER = re.compile(r"(?:(?P<hours>[0-9]{1,2}):)?(?P<minutes>[0-9]{1,3}):(?P<seconds>[0-5][0-9])\s+(?P<label>.+)")
OPENING = re.compile(
    r"(?:オープニング(?:トーク|\s+注意点)?|イントロ|OP|Opening|挨拶|あいさつ|ご挨拶|ごあいさつ)"
    r"|.+\(\s*オープニング(?:トーク)?\s*\)", re.IGNORECASE
)
ENDING = re.compile(
    r"(?:エンディング(?:トーク)?|ED|Ending|おわり)|.+\(\s*エンディング(?:トーク)?\s*\)"
    r"|次回(?:ずんどう)?予告\s*[&~〜～]\s*エンディング(?:トーク)?"
    r"|エンディング(?:トーク)?\s*[&~〜～]\s*次回(?:ずんどう)?予告",
    re.IGNORECASE
)
CLEAR = re.compile(r"クリアー?")
INSTRUCTIONS = re.compile(r"チュートリアル|(?:ルール|操作|遊び方)(?:説明|解説)?|説明|解説|ご案内")
EXERCISE_START = re.compile(
    r"(?:「[^」]+」|『[^』]+』)\s*(?:が\s*)?(?:スタート|開始)"
    r"|(?:本編|運動|エクササイズ|ずんどう|曲|ダンス)(?:の)?\s*(?:スタート|開始)[!]?"
)

# A named song followed by a distinct start marker is allowed directly after
# the known opener, but unlike an explicit exercise start it is not searched
# for in the rest of the chapter list.
NAMED_START = re.compile(r".+\s+(?:スタート|開始)[!]?", re.IGNORECASE)
STORY_EXERCISE_START = re.compile(
    r"(?:(?:.+\s+)?メインテーマ|(?:運動|エクササイズ)(?:の)?)\s*(?:スタート|開始)[!]?"
)
NON_EXERCISE = re.compile(r"広告|CM|スポンサー|提供|予告|告知|宣伝|休憩|エンディング", re.IGNORECASE)
# Creator chapters can mislabel the actual exercise start; verified by hand.
# Also used when chapters reveal the start but no unambiguous ending: the
# weekly workflow reports such videos (see unknown_ending_videos) so a human
# can check the ending and add the verified segment here.
SEGMENT_OVERRIDES = {
    # 「シスターに懺悔を」: chapters say 0:26, but exercise starts at 0:00.
    "zRhnjNxwWe8": {"startSec": 0, "endSec": 287},
    # クロノトリガーメドレー: exercise 0:14-33:55, verified by hand.
    "mXlS1xNmggo": {"startSec": 14, "endSec": 2035},
    # 名探偵コナンのテーマ: exercise 1:03-4:12, verified by hand.
    "MZNrHra2WYc": {"startSec": 63, "endSec": 252},
    # テレパシ: exercise 0:34-2:53, verified by hand.
    "XC-k-XB-Tek": {"startSec": 34, "endSec": 173},
}


class CatalogueError(Exception):
    """An actionable error safe to print without exposing the API key."""


def youtube_get(api_key, resource, **params):
    url = f"{API_BASE}/{resource}?{urlencode({**params, 'key': api_key})}"
    try:
        with urlopen(url, timeout=30) as response:
            payload = json.load(response)
    except HTTPError as error:
        # Do not log request URLs or API response bodies; either could contain the key.
        hints = {
            400: "check the API key and request parameters",
            403: "check key restrictions, API activation and quota",
            429: "check the API quota or retry later",
        }
        hint = hints.get(error.code, "retry later or check the YouTube API status")
        raise CatalogueError(f"YouTube API {resource}: HTTP {error.code}; {hint}.") from None
    except (URLError, OSError, ValueError):
        raise CatalogueError(f"YouTube API {resource}: request failed or returned invalid JSON.") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise CatalogueError(f"YouTube API {resource}: unexpected response.")
    return payload


def duration_seconds(value):
    if not isinstance(value, str):
        return None
    result = DURATION.fullmatch(value)
    if not result or not any(result.groups()):
        return None
    return sum(
        int(result[name] or 0) * multiplier
        for name, multiplier in (("days", 86400), ("hours", 3600), ("minutes", 60), ("seconds", 1))
    )


def playlist_video_ids(get):
    ids = {}
    visited_tokens = set()
    page = {}
    while True:
        response = get("playlistItems", part="contentDetails", playlistId=PLAYLIST_ID, maxResults=PAGE_SIZE, **page)
        for item in response["items"]:
            video_id = item.get("contentDetails", {}).get("videoId")
            if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id):
                raise CatalogueError("YouTube exercise playlist returned an item with an invalid video ID.")
            ids[video_id] = None
        token = response.get("nextPageToken")
        if not token:
            return list(ids)
        if not isinstance(token, str) or token in visited_tokens:
            raise CatalogueError("YouTube exercise playlist returned an invalid pagination token.")
        visited_tokens.add(token)
        page = {"pageToken": token}


def exercise_segment(description, duration):
    """Use only unambiguous, creator-authored chapter boundaries."""
    if not isinstance(description, str):
        return None
    chapters = []
    opening_anchored = False
    for line in unicodedata.normalize("NFKC", description).splitlines():
        match = CHAPTER.fullmatch(line.strip())
        if not match:
            continue
        minutes = int(match["minutes"])
        if match["hours"] and minutes >= 60:
            return None
        seconds = int(match["hours"] or 0) * 3600 + minutes * 60 + int(match["seconds"])
        title = match["label"].strip()
        if seconds == 0 and not opening_anchored and OPENING.fullmatch(title):
            # A timestamped note may appear before the actual 0:00 chapter list.
            # Never restart an existing chapter list or discard another opener.
            if any(stamp <= 10 or OPENING.fullmatch(label) for stamp, label in chapters):
                return None
            chapters.clear()
        if seconds >= duration or (chapters and seconds <= chapters[-1][0]):
            return None
        opening_anchored |= bool(seconds <= 10 and OPENING.fullmatch(title))
        chapters.append((seconds, title))
    # The creator sometimes gives the song's intro a timestamp a few seconds in.
    if not chapters or chapters[0][0] > 10:
        return None
    if not OPENING.fullmatch(chapters[0][1]):
        # A story may have named scenes rather than an opening label. A single
        # explicit exercise/main-theme start can still establish the beginning
        # on an ordered chapter list anchored at 0:00. Never infer its ending.
        if chapters[0][0] != 0 or any(OPENING.fullmatch(title) for _, title in chapters[1:]):
            return None
        starts = [(stamp, title) for stamp, title in chapters if STORY_EXERCISE_START.fullmatch(title)]
        if len(starts) != 1 or starts[0][0] <= 0:
            return None
        start, _ = starts[0]
        if any(
            ENDING.fullmatch(title) or CLEAR.fullmatch(title) or NON_EXERCISE.search(title)
            for stamp, title in chapters if stamp <= start
        ):
            return None
        return {"startSec": start}
    if any(OPENING.fullmatch(title) for _, title in chapters[1:]):
        return None
    endings = [index for index, (_, title) in enumerate(chapters) if ENDING.fullmatch(title)]
    if not endings:
        # A bare clear marker is an ending only when the creator places it last
        # and there is no explicit outro. Do not match a song's parenthetical.
        clears = [index for index, (_, title) in enumerate(chapters) if CLEAR.fullmatch(title)]
        if clears == [len(chapters) - 1]:
            endings = clears
    if len(endings) != 1 or endings[0] < 2:
        # The beginning can be known even when the end is not. Do not use an
        # inferred song title alone, or search past unknown introductory sections.
        for offset, (stamp, title) in enumerate(chapters[1:]):
            if ENDING.fullmatch(title) or CLEAR.fullmatch(title) or NON_EXERCISE.search(title):
                return None
            if EXERCISE_START.fullmatch(title):
                return {"startSec": stamp}
            if INSTRUCTIONS.search(title):
                continue
            if offset == 0 and NAMED_START.fullmatch(title):
                return {"startSec": stamp}
            return None
        return None
    end_index = endings[0]
    # Enclosing creator-authored intro/outro identify the intervening chapters
    # as a block, even when the first is named only by its song. Keep all later
    # songs (and rest chapters); do not mistake multiple songs for ambiguity.
    middle = chapters[1:end_index]
    start, first = middle[0]
    if INSTRUCTIONS.search(first):
        # Don't infer that a tutorial or an explanation is the exercise itself.
        proven = next((stamp for stamp, title in middle if EXERCISE_START.fullmatch(title)), None)
        if proven is None:
            return None
        start = proven
    return {"startSec": start, "endSec": chapters[end_index][0]}



def build_catalogue(get):
    ids = playlist_video_ids(get)
    catalogue = []
    for offset in range(0, len(ids), PAGE_SIZE):
        batch = ids[offset : offset + PAGE_SIZE]
        response = get("videos", part="snippet,contentDetails,status", id=",".join(batch))
        videos = {video["id"]: video for video in response["items"]}
        for video_id in batch:
            video = videos.get(video_id)
            if not video or video.get("status", {}).get("privacyStatus") != "public":
                continue
            snippet = video.get("snippet", {})
            title = snippet.get("title")
            duration = duration_seconds(video.get("contentDetails", {}).get("duration"))
            if not isinstance(title, str) or not title.strip() or duration is None or duration <= 0:
                continue
            if snippet.get("liveBroadcastContent") in ("live", "upcoming"):
                continue
            difficulty = re.search(r"難易度★\s*([1-5])", title)
            entry = {
                "youtubeId": video_id,
                "title": title,
                "difficulty": int(difficulty.group(1)) if difficulty else None,
                "durationSec": duration,
            }
            segment = SEGMENT_OVERRIDES.get(video_id) or exercise_segment(snippet.get("description"), duration)
            if segment is not None:
                entry["exerciseSegment"] = segment
            catalogue.append(entry)
    if not catalogue:
        raise CatalogueError("No matching public videos were found; refusing to publish an empty catalogue.")
    return catalogue


def unknown_ending_videos(catalogue):
    """Videos whose exercise ending could not be determined from chapters.

    Covers both start-only segments and videos with no segment at all; in
    either case the page can only play through to the end of the video.
    """
    return [
        video for video in catalogue
        if "endSec" not in video.get("exerciseSegment", {})
    ]


def format_timestamp(seconds):
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def unknown_ending_report(videos):
    """Markdown report of unknown-ending videos, or "" when there are none."""
    if not videos:
        return ""
    lines = [
        f"エンディング不明の動画が {len(videos)} 本あります。"
        "概要欄の章立てからは運動区間の終わりが確定できなかったため、"
        "ページでは最後まで再生されます（運動時間の絞り込みも目安になります）。",
        "",
        "各動画で運動の開始・終了時刻を確認し、"
        "`scripts/update_videos.py` の `SEGMENT_OVERRIDES` に追加してください。"
        "追加後にこの Issue を閉じても、まだ不明な動画が残っていれば"
        "次回の週次更新で再び通知されます。不明な動画が無くなれば自動で閉じます。",
        "",
    ]
    for video in videos:
        segment = video.get("exerciseSegment", {})
        if "startSec" in segment:
            detail = f"開始 {format_timestamp(segment['startSec'])} は判明、終了不明"
        else:
            detail = "開始・終了とも不明"
        lines.append(
            f"- [{video['title']}](https://www.youtube.com/watch?v={video['youtubeId']})"
            f"（{detail}／動画全体 {format_timestamp(video['durationSec'])}）"
        )
    return "\n".join(lines) + "\n"


def report_unknown_endings(catalogue, environ, report_path=None):
    """Surface unknown-ending videos in the log, job summary and report file.

    Returns the list of such videos. The report file is always written when a
    path is given (empty when there are none) so the workflow can tell
    "resolved" apart from "not checked".
    """
    videos = unknown_ending_videos(catalogue)
    report = unknown_ending_report(videos)
    for video in videos:
        # GitHub Actions annotation syntax; harmless in a plain local log.
        print(
            f"::warning title=エンディング不明の動画::"
            f"{video['title']} (https://www.youtube.com/watch?v={video['youtubeId']})"
        )
    if videos:
        print(f"WARNING: {len(videos)} video(s) have an unknown exercise ending; "
              "see the job summary / issue for the list.")
    summary_path = environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if summary_path:
        try:
            with open(summary_path, "a", encoding="utf-8") as summary:
                if videos:
                    summary.write("## ⚠️ エンディング不明の動画\n\n" + report)
                else:
                    summary.write("エンディング不明の動画はありません。\n")
        except OSError:
            print("Could not write the GitHub job summary.", file=sys.stderr)
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")
    return videos


def write_catalogue(path, catalogue):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            tmp = Path(file.name)
            json.dump(catalogue, file, ensure_ascii=False, indent=2)
            file.write("\n")
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main(argv=None, environ=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="output videos.json (e.g. _site/videos.json)")
    parser.add_argument(
        "--unknown-report", type=Path,
        help="write a Markdown report of videos with an unknown exercise ending "
             "(empty file when there are none)",
    )
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    api_key = environ.get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        print("YOUTUBE_API_KEY is missing; configure the YouTube Data API v3 key before refreshing.", file=sys.stderr)
        return 1
    try:
        catalogue = build_catalogue(lambda resource, **params: youtube_get(api_key, resource, **params))
        write_catalogue(args.output, catalogue)
    except CatalogueError as error:
        print(error, file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError, OSError):
        print("Unable to build the catalogue: malformed YouTube data or output write failure.", file=sys.stderr)
        return 1
    segment_count = sum("exerciseSegment" in video for video in catalogue)
    print(f"Generated a fresh catalogue of {len(catalogue)} video(s); {segment_count} with a confirmed exercise segment.")
    # Never block publishing on the report: an unknown ending only means the
    # page plays that video to the end until a human adds an override.
    try:
        report_unknown_endings(catalogue, environ, args.unknown_report)
    except OSError:
        print("Could not write the unknown-ending report.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
