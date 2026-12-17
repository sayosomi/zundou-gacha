#!/usr/bin/env python3
"""Generate a fresh Japanese exercise-video catalogue via YouTube Data API v3."""

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

API_BASE = "https://www.googleapis.com/youtube/v3"
CHANNEL_HANDLE = "@zundo-ch"
KEYWORDS = ("エクササイズ", "脂肪燃焼", "ストレッチ")
PAGE_SIZE = 50
MIN_EXCLUDED_DURATION_SECONDS = 120
EXCLUSIONS = Path(__file__).resolve().parents[1] / "excluded-video-ids.txt"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
DURATION = re.compile(
    r"P(?:(?P<days>[0-9]+)D)?"
    r"(?:T(?:(?P<hours>[0-9]+)H)?(?:(?P<minutes>[0-9]+)M)?(?:(?P<seconds>[0-9]+)S)?)?"
)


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


def upload_ids(get):
    channels = get("channels", part="contentDetails", forHandle=CHANNEL_HANDLE)["items"]
    if len(channels) != 1:
        raise CatalogueError(f"YouTube channel {CHANNEL_HANDLE} was not resolved uniquely.")
    try:
        uploads = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    except (KeyError, TypeError):
        raise CatalogueError(f"No uploads playlist returned for {CHANNEL_HANDLE}.") from None
    if not isinstance(uploads, str) or not uploads:
        raise CatalogueError(f"No uploads playlist returned for {CHANNEL_HANDLE}.")

    ids = {}
    visited_tokens = set()
    page = {}
    while True:
        response = get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=PAGE_SIZE, **page)
        for item in response["items"]:
            video_id = item.get("contentDetails", {}).get("videoId")
            if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id):
                raise CatalogueError("YouTube uploads playlist returned an item with an invalid video ID.")
            ids[video_id] = None
        token = response.get("nextPageToken")
        if not token:
            return list(ids)
        if not isinstance(token, str) or token in visited_tokens:
            raise CatalogueError("YouTube uploads playlist returned an invalid pagination token.")
        visited_tokens.add(token)
        page = {"pageToken": token}


def read_exclusions(path):
    ids = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        video_id = line.partition("#")[0].strip()
        if not video_id:
            continue
        if not VIDEO_ID.fullmatch(video_id):
            raise CatalogueError(f"{path.name}:{number}: expected a YouTube video ID, not a URL.")
        ids.add(video_id)
    return ids


def build_catalogue(get, excluded=()):
    ids = [video_id for video_id in upload_ids(get) if video_id not in excluded]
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
            if (
                not title
                or duration is None
                or duration <= MIN_EXCLUDED_DURATION_SECONDS
                or not any(keyword in title for keyword in KEYWORDS)
            ):
                continue
            if snippet.get("liveBroadcastContent") in ("live", "upcoming"):
                continue
            difficulty = re.search(r"難易度★\s*([1-5])", title)
            catalogue.append({
                "youtubeId": video_id,
                "title": title,
                "difficulty": int(difficulty.group(1)) if difficulty else None,
                "durationSec": duration,
            })
    if not catalogue:
        raise CatalogueError("No matching public videos were found; refusing to publish an empty catalogue.")
    return catalogue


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
    args = parser.parse_args(argv)
    api_key = (os.environ if environ is None else environ).get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        print("YOUTUBE_API_KEY is missing; configure the YouTube Data API v3 key before refreshing.", file=sys.stderr)
        return 1
    try:
        excluded = read_exclusions(EXCLUSIONS)
        catalogue = build_catalogue(lambda resource, **params: youtube_get(api_key, resource, **params), excluded)
        write_catalogue(args.output, catalogue)
    except CatalogueError as error:
        print(error, file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError, OSError):
        print("Unable to build the catalogue: malformed YouTube data or output write failure.", file=sys.stderr)
        return 1
    print(f"Generated a fresh catalogue of {len(catalogue)} video(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
