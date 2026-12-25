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
    def test_segment_accepts_explicit_chapter_pairs_only(self):
        sample = '00:00 オープニング\n00:04 「ファミコン元気玉」スタート\n10:58 エンディングトーク'
        self.assertEqual(update.exercise_segment(sample, 690), {"startSec": 4, "endSec": 658})
        self.assertEqual(update.exercise_segment('０：００ OP\n０：０８ 運動開始\n１：０３：５０ ED', 3900), {
            "startSec": 8, "endSec": 3830,
        })
        for invalid in (
            None,
            "0:00 オープニング\n0:06 チュートリアルスタート\n3:00 エンディング",
            "0:00 オープニング\n0:06 本編\n3:00 エンディング\n4:00 ED",
            "0:12 オープニング\n0:15 本編\n3:00 エンディング",
            "0:00 オープニング\n0:06 曲スタート\n10:59 エンディング\n10:58 ED",
            "0:00 オープニング\n0:60 曲スタート\n10:58 ED",
            sample.replace('10:58', '12:00'),
            "動画は 0:00 オープニング\n0:07 運動開始\n3:00 エンディング",
        ):
            with self.subTest(invalid=invalid):
                self.assertIsNone(update.exercise_segment(invalid, 690))

    def test_segment_accepts_creator_authored_medley_boundaries(self):
        deltarune = (
            "00:02 A Town Called Hometown(オープニングトーク)\n"
            "00:31 The Legend\n02:27 beginning\n15:14 休憩\n"
            "17:17 Vs. Susie\n26:17 Fanfare(クリア)\n26:29 friendship(エンディングトーク)"
        )
        precure = (
            "00:00 オープニング\n00:49 「ハートにヒント！」スタート\n"
            "05:18 「なぜ？謎？！ANSWER」スタート\n09:14 エンディングトーク"
        )
        self.assertEqual(update.exercise_segment(deltarune, 1724), {"startSec": 31, "endSec": 1589})
        self.assertEqual(update.exercise_segment(precure, 640), {"startSec": 49, "endSec": 554})
        self.assertEqual(update.exercise_segment(
            "00:00 あいさつ\n00:10 ルール説明\n00:31 運動開始\n04:55 エンディング", 320
        ), {"startSec": 31, "endSec": 295})
        self.assertIsNone(update.exercise_segment("00:00 オープニング\n00:31 1曲目\n02:00 2曲目", 320))
        self.assertIsNone(update.exercise_segment("00:00 オープニング\n00:31 1曲目\n02:00 2曲目 (ED)", 320))

    def test_segment_recognizes_creator_chapter_label_variants(self):
        cases = (
            ("0:00 イントロ\n0:26 エクササイズスタート!\n4:47 おわり", 26, 287),
            ("0:00 オープニング    注意点\n0:38 「曲」スタート\n2:45 エンディングトーク", 38, 165),
            ("0:00 オープニング\n0:06 新しい動きの解説\n0:50 「曲」スタート\n3:43 次回ずんどう予告～エンディングトーク", 50, 223),
            ("0:00 挨拶\n0:08 曲Aスタート\n2:14 曲Bスタート\n4:22 クリアー", 8, 262),
            ("0:00 挨拶\n0:33 曲Aスタート\n4:22 クリアー\n4:30 エンディングトーク~次回予告", 33, 270),
            ("1:47 補足\n\n0:00 オープニング\n0:08 「曲」スタート\n3:16 次回予告＆エンディングトーク", 8, 196),
        )
        for description, start, end in cases:
            with self.subTest(description=description):
                self.assertEqual(update.exercise_segment(description, 600), {"startSec": start, "endSec": end})

    def test_segment_can_skip_only_the_opening(self):
        accepted = (
            ("0:00 オープニング\n0:06 曲スタート", 6),
            ("0:00 オープニング\n0:14 曲名 スタート\n2:53 エンディング曲 スタート", 14),
            ("0:00 挨拶\n0:34 「曲」スタート\n2:53 提供", 34),
            ("0:00 挨拶\n0:32 操作説明\n0:55 運動開始", 55),
        )
        for description, start in accepted:
            with self.subTest(description=description):
                self.assertEqual(update.exercise_segment(description, 600), {"startSec": start})
        for description in (
            "0:00 挨拶\n0:10 チュートリアル スタート",
            "0:00 挨拶\n0:10 広告 スタート\n0:24 運動開始",
            "0:00 挨拶\n0:34 物語の序章\n0:52 曲名 スタート",
            "0:00 挨拶\n0:00 曲名 スタート",
        ):
            with self.subTest(description=description):
                self.assertIsNone(update.exercise_segment(description, 600))

    def test_story_chapters_accept_only_a_unique_explicit_start(self):
        self.assertEqual(update.exercise_segment(
            "0:00 事件の始まり…\n0:24 集まる容疑者達\n1:03 名探偵コナン　メインテーマ　スタート\n4:12 調査完了",
            350,
        ), {"startSec": 63})
        self.assertEqual(update.exercise_segment("0:00 はじまり\n0:34 運動開始", 350), {"startSec": 34})
        for source in (
            "0:00 事件\n0:34 不明な場面 スタート",
            "0:00 事件\n0:34 メインテーマ スタート\n1:00 運動開始",
            "0:00 メインテーマ スタート\n1:00 調査完了",
            "0:01 事件\n0:34 メインテーマ スタート",
            "0:00 事件\n0:34 CM メインテーマ スタート",
            "0:00 事件\n0:34 メインテーマ スタート\n0:24 別の場面",
            "0:00 事件\n5:50 メインテーマ スタート",
        ):
            with self.subTest(source=source):
                self.assertIsNone(update.exercise_segment(source, 350))

    def test_segment_does_not_guess_unverified_boundaries(self):
        for description in (
            "0:00 事件の始まり\n1:03 主題曲 スタート\n4:12 調査完了",
            "0:00 挨拶\n0:08 曲Aスタート\n2:14 曲Bスタート",
            "0:00 挨拶\n0:08 曲Aスタート\n4:22 クリアー\n4:30 曲Bスタート",
            "0:00 挨拶\n0:08 曲Aスタート\n4:22 クリアー\n4:30 クリアー",
            "0:00 挨拶\n0:08 解説\n4:22 クリアー",
            "0:00 挨拶\n0:08 曲Aスタート\n0:00 イントロ\n0:26 曲Bスタート\n4:47 おわり",
            "1:47 補足\n0:00 イントロ\n0:26 曲Aスタート\n0:20 曲Bスタート\n4:47 おわり",
        ):
            with self.subTest(description=description):
                self.assertIsNone(update.exercise_segment(description, 600))

    def test_cli_uses_only_curated_playlist_and_preserves_short_exercises(self):
        ids = [f"x{number:010}" for number in range(56)]
        zero, short, unlabelled, deleted, private, live, upcoming = ids[-7:]
        videos = {key: sample(key) for key in ids}
        videos[zero] = sample(zero, duration="PT0S")
        videos[short] = sample(short, duration="PT1M30S")
        videos[short]["snippet"]["description"] = "0:00 オープニング\n0:04 運動開始\n1:12 ED\n機密ではないが公開不要な概要欄"
        videos[unlabelled] = sample(unlabelled, title="曲名だけの動画", duration="PT2M")
        del videos[deleted]
        videos[private] = sample(private, privacy="private")
        videos[live] = sample(live, live="live")
        videos[upcoming] = sample(upcoming, live="upcoming")
        api_paths = []

        def response(url, *, timeout):
            path = urlsplit(url)
            self.assertEqual((path.scheme, path.hostname, timeout), ("https", "www.googleapis.com", 30))
            resource = path.path.rsplit("/", 1)[1]
            data = parse_qs(path.query)
            self.assertEqual(data.pop("key"), ["placeholder-fixture-key"])
            api_paths.append(resource)
            if resource == "playlistItems":
                self.assertEqual(data["playlistId"], ["PLxYqNbPo2qCC8crguBmK0M2EKJIR0aopM"])
                self.assertEqual(data["part"], ["contentDetails"])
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
                payload = {"items": [
                    *[videos[key] for key in reversed(batch) if key in videos],
                    sample("unlisted999", title="リスト外 エクササイズ"),
                ]}
            else:
                self.fail(f"unexpected endpoint: {resource}")
            return io.StringIO(json.dumps(payload))

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "videos.json"
            output.write_text('[{"youtubeId":"no-longer-public","title":"Old"}]', encoding="utf-8")
            with (
                patch.object(update, "urlopen", side_effect=response),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(update.main(["--output", str(output)], {"YOUTUBE_API_KEY": "placeholder-fixture-key"}), 0)
            entries = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(api_paths, ["playlistItems", "playlistItems", "videos", "videos"])
        self.assertEqual([item["youtubeId"] for item in entries], ids[:-7] + [short, unlabelled])
        self.assertEqual(entries[0], {
            "youtubeId": ids[0], "title": "エクササイズ 難易度★ 3", "difficulty": 3, "durationSec": 125,
        })
        self.assertEqual(entries[-2]["durationSec"], 90)
        self.assertEqual(entries[-2]["exerciseSegment"], {"startSec": 4, "endSec": 72})
        self.assertNotIn("description", entries[-2])
        self.assertEqual(entries[-1], {
            "youtubeId": unlabelled, "title": "曲名だけの動画", "difficulty": None, "durationSec": 120,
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
            if resource == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": "abcdefghijk"}}]}
            return {"items": []}
        with self.assertRaisesRegex(update.CatalogueError, "empty catalogue"):
            update.build_catalogue(no_matches)

    def test_invalid_upstream_video_id_is_not_sent_to_catalogue(self):
        def get(resource, **params):
            if resource == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": "not-a-video-id"}}]}
            self.fail("invalid video IDs must not reach the metadata request")

        with self.assertRaisesRegex(update.CatalogueError, "invalid video ID"):
            update.build_catalogue(get)

    def test_repeated_pagination_token_fails_before_fetching_metadata(self):
        def get(resource, **params):
            self.assertEqual(resource, "playlistItems")
            return {
                "items": [{"contentDetails": {"videoId": "abcdefghijk"}}],
                "nextPageToken": "repeated",
            }

        with self.assertRaisesRegex(update.CatalogueError, "invalid pagination token"):
            update.build_catalogue(get)

    def test_segment_overrides_are_the_hand_verified_ones(self):
        self.assertEqual(update.SEGMENT_OVERRIDES, {
            "zRhnjNxwWe8": {"startSec": 0, "endSec": 287},
            "mXlS1xNmggo": {"startSec": 14, "endSec": 2035},
            "MZNrHra2WYc": {"startSec": 63, "endSec": 252},
            "XC-k-XB-Tek": {"startSec": 34, "endSec": 173},
        })

    def test_unknown_ending_report_lists_start_only_and_segmentless_videos(self):
        catalogue = [
            {"youtubeId": "known000001", "title": "確定", "durationSec": 300,
             "exerciseSegment": {"startSec": 10, "endSec": 250}},
            {"youtubeId": "startonly01", "title": "開始だけ", "durationSec": 350,
             "exerciseSegment": {"startSec": 63}},
            {"youtubeId": "nosegment01", "title": "区間なし", "durationSec": 3725},
        ]
        self.assertEqual(
            [video["youtubeId"] for video in update.unknown_ending_videos(catalogue)],
            ["startonly01", "nosegment01"],
        )
        report = update.unknown_ending_report(update.unknown_ending_videos(catalogue))
        self.assertIn("エンディング不明の動画が 2 本", report)
        self.assertIn("[開始だけ](https://www.youtube.com/watch?v=startonly01)"
                      "（開始 1:03 は判明、終了不明／動画全体 5:50）", report)
        self.assertIn("[区間なし](https://www.youtube.com/watch?v=nosegment01)"
                      "（開始・終了とも不明／動画全体 1:02:05）", report)
        self.assertIn("SEGMENT_OVERRIDES", report)
        self.assertEqual(update.unknown_ending_report([]), "")

    def test_report_unknown_endings_writes_summary_report_and_warnings(self):
        catalogue = [
            {"youtubeId": "startonly01", "title": "開始だけ", "durationSec": 350,
             "exerciseSegment": {"startSec": 63}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary, report = root / "summary.md", root / "report.md"
            with redirect_stdout(io.StringIO()) as stdout:
                videos = update.report_unknown_endings(
                    catalogue, {"GITHUB_STEP_SUMMARY": str(summary)}, report)
            self.assertEqual([video["youtubeId"] for video in videos], ["startonly01"])
            self.assertIn("::warning title=エンディング不明の動画::開始だけ", stdout.getvalue())
            self.assertIn("## ⚠️ エンディング不明の動画", summary.read_text(encoding="utf-8"))
            self.assertIn("開始だけ", report.read_text(encoding="utf-8"))
            # Resolved: the report file is emptied (so the workflow can close
            # the issue) and the summary says there are none.
            with redirect_stdout(io.StringIO()):
                self.assertEqual(update.report_unknown_endings(
                    [], {"GITHUB_STEP_SUMMARY": str(summary)}, report), [])
            self.assertEqual(report.read_text(encoding="utf-8"), "")
            self.assertIn("エンディング不明の動画はありません。",
                          summary.read_text(encoding="utf-8"))

    def test_youtube_duration(self):
        for text, expected in {
            "PT1M": 60, "PT2M": 120, "PT2M1S": 121, "PT2H3M4S": 7384, "P1DT1S": 86401, "P0D": 0,
            "P": None, "3m": None, None: None,
        }.items():
            with self.subTest(value=text):
                self.assertEqual(update.duration_seconds(text), expected)


if __name__ == "__main__":
    unittest.main()
