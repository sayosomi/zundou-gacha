import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import update_videos as update


def sample(video_id, title="エクササイズ 難易度★ 3", duration="PT2M5S", privacy="public", live="none"):
    return {
        "id": video_id,
        "snippet": {"title": title, "liveBroadcastContent": live},
        "contentDetails": {"duration": duration},
        "status": {"privacyStatus": privacy},
    }


class CatalogueTests(unittest.TestCase):
    def test_cli_regenerates_from_all_pages_and_controls_visibility(self):
        ids = [f"x{number:010}" for number in range(56)]
        omitted, short, unrelated, deleted, private, live, two_minutes_plus = ids[-7:]
        videos = {key: sample(key) for key in ids}
        videos[short] = sample(short, duration="PT2M")
        videos[unrelated] = sample(unrelated, title="お知らせ")
        del videos[deleted]
        videos[private] = sample(private, privacy="private")
        videos[live] = sample(live, live="live")
        videos[two_minutes_plus] = sample(two_minutes_plus, title="ストレッチ 新タイトル", duration="PT2M1S")
        api_paths = []

        def response(url, *, timeout):
            path = urlsplit(url)
            self.assertEqual((path.scheme, path.hostname, timeout), ("https", "www.googleapis.com", 30))
            resource = path.path.rsplit("/", 1)[1]
            data = parse_qs(path.query)
            self.assertEqual(data.pop("key"), ["placeholder-fixture-key"])
            api_paths.append(resource)
            if resource == "channels":
                self.assertEqual(data, {"part": ["contentDetails"], "forHandle": ["@zundo-ch"]})
                payload = {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "uploads-id"}}}]}
            elif resource == "playlistItems":
                self.assertEqual(data["playlistId"], ["uploads-id"])
                self.assertEqual(data["maxResults"], ["50"])
                second_page = data.get("pageToken") == ["second"]
                # YouTube page ordering is authoritative, even if videos.list returns a different order.
                page_ids = [ids[0], *ids[50:]] if second_page else ids[:50]
                payload = {"items": [{"contentDetails": {"videoId": key}} for key in page_ids]}
                if not second_page:
                    payload["nextPageToken"] = "second"
            elif resource == "videos":
                batch = data["id"][0].split(",")
                self.assertLessEqual(len(batch), 50)
                self.assertEqual(data["part"], ["snippet,contentDetails,status"])
                self.assertNotIn(omitted, batch)
                payload = {"items": [videos[key] for key in reversed(batch) if key in videos]}
            else:
                self.fail(f"unexpected endpoint: {resource}")
            return io.StringIO(json.dumps(payload))

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "videos.json"
            output.write_text('[{"youtubeId":"no-longer-public","title":"Old"}]', encoding="utf-8")
            denylist = root / "excluded-video-ids.txt"
            denylist.write_text(f"# comment\n\n{omitted} # selected by owner\n", encoding="utf-8")
            with (
                patch.object(update, "EXCLUSIONS", denylist),
                patch.object(update, "urlopen", side_effect=response),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(update.main(["--output", str(output)], {"YOUTUBE_API_KEY": "placeholder-fixture-key"}), 0)
            entries = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(api_paths, ["channels", "playlistItems", "playlistItems", "videos", "videos"])
        self.assertEqual([item["youtubeId"] for item in entries], ids[:-7] + [two_minutes_plus])
        self.assertEqual(entries[0], {
            "youtubeId": ids[0], "title": "エクササイズ 難易度★ 3", "difficulty": 3, "durationSec": 125,
        })
        self.assertEqual(entries[-1], {
            "youtubeId": two_minutes_plus, "title": "ストレッチ 新タイトル", "difficulty": None, "durationSec": 121,
        })

    def test_missing_key_and_api_http_error_do_not_publish_or_reveal_key(self):
        key = "never-echo-this-test-key"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "videos.json"
            output.write_text("old-catalogue", encoding="utf-8")
            with patch.object(update, "urlopen") as fetch, redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(update.main(["--output", str(output)], {}), 1)
                fetch.assert_not_called()
                self.assertIn("YOUTUBE_API_KEY is missing", stderr.getvalue())
            error = HTTPError(f"https://www.googleapis.com/?key={key}", 403, key, {}, None)
            with patch.object(update, "urlopen", side_effect=error), redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(update.main(["--output", str(output)], {"YOUTUBE_API_KEY": key}), 1)
                self.assertIn("HTTP 403", stderr.getvalue())
                self.assertNotIn(key, stderr.getvalue())
            self.assertEqual(output.read_text(encoding="utf-8"), "old-catalogue")

    def test_no_public_matches_does_not_publish_an_empty_catalogue(self):
        def no_matches(resource, **params):
            if resource == "channels":
                return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "uploads-id"}}}]}
            if resource == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": "abcdefghijk"}}]}
            return {"items": []}
        with self.assertRaisesRegex(update.CatalogueError, "empty catalogue"):
            update.build_catalogue(no_matches)

    def test_invalid_upstream_video_id_is_not_sent_to_catalogue(self):
        def get(resource, **params):
            if resource == "channels":
                return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "uploads-id"}}}]}
            if resource == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": "not-a-video-id"}}]}
            self.fail("invalid video IDs must not reach the metadata request")

        with self.assertRaisesRegex(update.CatalogueError, "invalid video ID"):
            update.build_catalogue(get)

    def test_invalid_denylist_reports_the_line(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "excluded-video-ids.txt"
            path.write_text("# comment\nhttps://youtube.com/watch?v=abcdefghijk\n", encoding="utf-8")
            with self.assertRaisesRegex(update.CatalogueError, "excluded-video-ids.txt:2:"):
                update.read_exclusions(path)

    def test_youtube_duration(self):
        for text, expected in {
            "PT1M": 60, "PT2M": 120, "PT2M1S": 121, "PT2H3M4S": 7384, "P1DT1S": 86401, "P0D": 0,
            "P": None, "3m": None, None: None,
        }.items():
            with self.subTest(value=text):
                self.assertEqual(update.duration_seconds(text), expected)


if __name__ == "__main__":
    unittest.main()
