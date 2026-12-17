# ずんどうガチャ（GitHub Pages版）

[ずんどうチャンネル](https://youtube.com/@zundo-ch) の運動動画をランダムに選ぶ、静的なWebページです。

> **ご注意**
> このページは、ずんどうチャンネルさんとは関係のない、一個人が勝手に作った非公式ページです。
> ずんずんPJとも関係ありません。
> 動画を楽しんだら、ぜひ[ずんどうチャンネル](https://youtube.com/@zundo-ch)の
> チャンネル登録と、動画への高評価をお願いします。

- 難易度（★1〜5・表記なし）と再生時間で絞り込み
- ガチャを引く／引きなおす（いま出ている動画は除く）。アニメーションなしで、押したらすぐ動画を表示
- その場で再生（YouTube埋め込み、全画面ボタンは無効）
- 「最大化」: スマホ縦向きでは90°回転して画面いっぱい、PC・横向きでは回転なしでウィンドウいっぱい
- 「YouTubeアプリで開く」: スマホではYouTubeアプリ、PCでは新しいタブで視聴ページを開く（ページ内の再生は止まる）
- お気に入り（お気に入りのみモードあり）と前回の絞り込み設定は、ブラウザの localStorage に保存

記録・履歴・週間カウンターはありません。個人データはどこにも送信されません。

## 構成

| ファイル | 内容 |
| --- | --- |
| `index.html` | ページ本体（HTML/CSS/JS 全部入り） |
| `videos.json` | 動画カタログ（youtubeId / title / difficulty / durationSec） |
| `scripts/update_videos.py` | 新動画を `videos.json` に追加するスクリプト |
| `.github/workflows/update-videos.yml` | 週1回（月曜10:36 JST）新動画を確認してコミット |
| `.github/workflows/pages.yml` | GitHub Pages へ公開 |

## 新動画の自動追加

GitHub Actions が毎週月曜に [yt-dlp](https://github.com/yt-dlp/yt-dlp)（APIキー不要）で
チャンネルの通常動画一覧を取得し、タイトルに「エクササイズ」「脂肪燃焼」「ストレッチ」を含み
60秒を超える未登録の動画を `videos.json` に追加してコミットします。
曲動画・お知らせ・ショート動画はこの条件で除外されます。
難易度はタイトルの「難易度★N」から、再生時間は yt-dlp の取得値を使います。

手動で今すぐ確認したいときは、リポジトリの Actions タブから
「新動画の自動追加」を選んで Run workflow を押してください。

注意: yt-dlp はYouTube側の変更で一時的に動かなくなることがあります。
その場合は Actions の実行ログを確認し、yt-dlp の更新で直ることが多いです。

## GitHubへのpush手順

このフォルダはローカルで `git init` と初回コミットまで済んだ状態です。
GitHubにリポジトリを作って push してください。

1. GitHubで新しいリポジトリを作る（名前は任意。例: `zundou-gacha`）。
   README等の初期ファイルは追加しない（空のリポジトリにする）。
2. このフォルダで以下を実行する（URLは自分のものに置き換え）。

   ```sh
   git remote add origin https://github.com/<ユーザー名>/<リポジトリ名>.git
   git branch -M main
   git push -u origin main
   ```

## GitHub Pages の有効化

1. リポジトリの **Settings > Pages** を開く。
2. **Build and deployment > Source** で **GitHub Actions** を選ぶ。
3. `main` ブランチへ push すると `.github/workflows/pages.yml` が走り、
   `https://<ユーザー名>.github.io/<リポジトリ名>/` で公開されます。

代わりに Source で **Deploy from a branch**（main / root）を選んでも公開できますが、
その場合はリポジトリ内のファイルがそのまま公開対象になります。
このリポジトリでは GitHub Actions 方式（`index.html` と `videos.json` だけを公開）を推奨します。

### プライベートリポジトリと無料プランについて

正直な注意です: **無料プラン（GitHub Free）では、プライベートリポジトリの
GitHub Pages は使えません**（Pages はパブリックリポジトリ向け。プライベートでの
Pages 公開は GitHub Pro / Team / Enterprise 等の有料プランが必要です）。

そのため、無料プランで公開したい場合はリポジトリをパブリックにする必要があります。
このリポジトリの中身は公開前提の静的ページと動画カタログだけで、個人データは含みません。
まずはプライベートで push して中身を確認し、公開するタイミングで
Settings > General > Danger Zone からパブリックに切り替える、という進め方で大丈夫です。

## ローカルで確認する

`videos.json` を fetch するため、`file://` で直接開くと読み込めません。
簡単なHTTPサーバー経由で開いてください。

```sh
python3 -m http.server 8000
# ブラウザで http://localhost:8000/ を開く
```

## ライセンス

このリポジトリのコードは [MIT License](LICENSE) です。

ただし、動画・サムネイル・タイトル等の権利は、ずんどうチャンネルさんおよび
各権利者に帰属します。MIT License が適用されるのは、このリポジトリの
コード部分だけです。
