# ずんどうガチャ（GitHub Pages 版）

[**ずんどうch ずんだもんと運動!!**](https://youtube.com/@zundo-ch)の動画から、次に見る一本をランダムに選べるWebページです。

> このページは個人が制作した非公式のもので、ずんどうチャンネルやずんずんPJとは関係ありません。
> 運動したあとは、[ずんどうチャンネル](https://youtube.com/@zundo-ch)のチャンネル登録や、動画への高評価をお願いします。

## 使い方

- **絞り込む：** 難易度（★1〜5・表記なし）と再生時間で、抽選の対象を絞り込めます。
- **ガチャを引く：** 「ガチャを引く」を押すと、条件に合う動画を1本選んで再生します。候補が2本以上あるときは、「引きなおす」で表示中の動画を除いて再抽選します。
- **大きく表示する：** 「最大化」を押すと、スマートフォンの縦向きでは動画を90度回転して画面いっぱいに表示します。PCや横向きのスマートフォンでは、回転せずウィンドウいっぱいに表示します。
- **YouTubeで見る：** 「YouTubeアプリで開く」を押すと、このページでの再生が止まります。スマートフォンでは端末の設定に応じてYouTubeアプリが開き、PCでは新しいタブで視聴ページが開きます。テレビに映すときは、YouTube側のキャストボタンを使ってください。
- **お気に入りに保存する：** 動画の「お気に入り」を押すと保存でき、もう一度押すと解除できます。「お気に入りのみ」をオンにすると、保存した動画だけが抽選の対象になります。

お気に入りと前回の絞り込み設定は、このブラウザの `localStorage` に保存されます。このページでは運動の記録や視聴履歴、週ごとの回数は保存しません。

## ファイル構成

| ファイル | 内容 |
| --- | --- |
| `index.html` | ページ本体（HTML・CSS・JavaScript） |
| `videos.json` | 動画一覧（`youtubeId`、`title`、`difficulty`、`durationSec`） |
| `scripts/update_videos.py` | 未登録の動画を一覧に追加するスクリプト |
| `.github/workflows/update-videos.yml` | 毎週月曜 10:36（日本時間）に動画を確認し、追加があればコミットするワークフロー |
| `.github/workflows/pages.yml` | GitHub Pages に公開するワークフロー |

## 動画一覧の更新

GitHub Actions は毎週月曜に、[yt-dlp](https://github.com/yt-dlp/yt-dlp)でチャンネルの通常動画一覧を取得します。APIキーは不要です。タイトルに「エクササイズ」「脂肪燃焼」「ストレッチ」のいずれかを含み、再生時間が60秒を超える未登録の動画を `videos.json` に追加します。難易度はタイトルの「難易度★N」から、再生時間は yt-dlp の取得結果から読み取ります。

すぐに確認したいときは、リポジトリの **Actions** タブで **新動画の自動追加** を選び、**Run workflow** を押してください。

YouTube側の仕様変更で yt-dlp が動かなくなることがあります。その場合は、Actions の実行ログを確認してください。yt-dlp の更新で解決することがあります。

## ローカルで確認する

ブラウザで `file://` から直接開くと、動画一覧の `videos.json` を読み込めません。リポジトリのルートで次のコマンドを実行し、ブラウザで <http://localhost:8000/> を開いてください。

```sh
python3 -m http.server 8000
```

## GitHub Pages で公開する

1. リポジトリの **Settings > Pages** を開きます。
2. **Build and deployment > Source** で **GitHub Actions** を選びます。
3. `main` に変更を push すると公開用のワークフローが実行されます。標準の公開先は `https://<ユーザー名>.github.io/<リポジトリ名>/` です。

**Deploy from a branch**（`main` / `root`）でも公開できますが、このリポジトリでは公開対象を `index.html` と `videos.json` に絞れる GitHub Actions 方式を推奨します。

GitHub Free で GitHub Pages を使うには、公開リポジトリが必要です。非公開リポジトリから公開できるプランについては、[GitHub Pages の公式ドキュメント](https://docs.github.com/ja/pages/getting-started-with-github-pages/what-is-github-pages)を参照してください。

## ライセンス

このリポジトリのコードは [MIT License](LICENSE) で公開しています。このライセンスは、動画・サムネイル・タイトルなどには適用されません。それらの権利は、ずんどうチャンネルおよび各権利者に帰属します。
