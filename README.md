# ずんどうガチャ（GitHub Pages 版）

[**ずんどうch ずんだもんと運動!!**](https://youtube.com/@zundo-ch)の動画から、次に見る一本をランダムに選べるWebページです。

> このページは個人が制作した非公式のもので、ずんどうチャンネルやずんずんPJとは関係ありません。
> 運動したあとは、[ずんどうチャンネル](https://youtube.com/@zundo-ch)のチャンネル登録や、動画への高評価をお願いします。

## 使い方

- **絞り込む：** 難易度（★1〜5・表記なし）と再生時間で、抽選の対象を絞り込めます。再生時間はスライダーの両端のつまみで最短と最長を指定し、その範囲に入る動画が対象になります。「再生時間をリセット」で全範囲に戻せます。
- **ガチャを引く：** 「ガチャを引く」を押すと、条件に合う動画を1本選んで再生します。候補が2本以上あるときは、「引きなおす」で表示中の動画を除いて再抽選します。
- **大きく表示する：** 「最大化」を押すと、スマートフォンの縦向きでは動画を90度回転して画面いっぱいに表示します。PCや横向きのスマートフォンでは、回転せずウィンドウいっぱいに表示します。
- **YouTubeで見る：** 「YouTubeアプリで開く」を押すと、このページでの再生が止まります。スマートフォンでは端末の設定に応じてYouTubeアプリが開き、PCでは新しいタブで視聴ページが開きます。テレビに映すときは、YouTube側のキャストボタンを使ってください。
- **お気に入りに保存する：** 動画の「お気に入り」を押すと保存でき、もう一度押すと解除できます。「お気に入りのみ」をオンにすると、保存した動画だけが抽選の対象になります。

お気に入りとガチャの条件（難易度、再生時間の最短・最長、「お気に入りのみ」のオン・オフ）は、このブラウザの `localStorage` に保存されます。同じブラウザで開き直すと、前回の条件を引き継ぎます。このページでは運動の記録や視聴履歴、週ごとの回数は保存しません。

## 動画一覧の更新

GitHub Actions は毎週月曜 10:00（日本時間）に、公式の [YouTube Data API v3](https://developers.google.com/youtube/v3) でチャンネルのアップロード一覧を確認し、動画一覧を作り直します。そのまま同じワークフローで GitHub Pages に公開するため、コミットを待つ必要はありません。

対象は、タイトルに「エクササイズ」「脂肪燃焼」「ストレッチ」のいずれかを含む、再生時間が2分（120秒）を超える公開済みの動画です。2分ちょうどまでの動画は自動で除外します。難易度はタイトルの「難易度★N」から読み取ります。APIでは Shorts と通常動画を確実に区別できないため、条件を満たす Shorts が入る場合があります。外したい動画は `excluded-video-ids.txt` に動画IDを1行ずつ追加してください。

更新すると公開中の情報で一覧を置き換えるため、削除や非公開になった動画は次の正常な更新で外れます。生成した `videos.json` は Git にはコミットしません。取得に失敗した場合は、途中のデータや空の一覧で公開ページを上書きしません。失敗が続いたら Actions のログを確認し、最後の更新から30日以内に更新を復旧できない場合は、古い API データを残さないようサイトを一時的に非公開にしてください（[YouTube API Services の開発者ポリシー](https://developers.google.com/youtube/terms/developer-policies)）。

## GitHub Pages で公開する

1. Google Cloud のプロジェクトで **YouTube Data API v3** を有効にし、この API のみに制限した API キーを作ります。
2. GitHub の **Settings > Secrets and variables > Actions** で、リポジトリシークレット `YOUTUBE_API_KEY` にキーを登録します。キーは README やコミット、公開ページには入れません。
3. **Settings > Pages > Build and deployment > Source** で **GitHub Actions** を選びます。
4. `main` に push するか、**Actions > 動画一覧を更新して GitHub Pages に公開 > Run workflow** で `main` を選びます。**Deploy** が成功すると、環境 `github-pages` に公開先が表示されます。

GitHub Free で GitHub Pages を使うには公開リポジトリが必要です。現在の公開範囲を変える前に、[GitHub Pages の公式ドキュメント](https://docs.github.com/ja/pages/getting-started-with-github-pages/what-is-github-pages)を確認してください。

## ローカルで確認する

ローカルで実データを表示するには、環境変数 `YOUTUBE_API_KEY` を設定してから、リポジトリのルートで次を実行します。ブラウザでは <http://localhost:8000/> を開いてください。`file://` で直接開くと動画一覧を取得できません。

```sh
python3 scripts/update_videos.py --output _site/videos.json
cp index.html _site/
python3 -m http.server 8000 --directory _site
```

動画一覧の生成テストは API キー不要です。

```sh
python3 -B -m unittest discover -s scripts
```

## ライセンス

このリポジトリのコードは [MIT License](LICENSE) で公開しています。このライセンスは、動画・サムネイル・タイトルなどには適用されません。それらの権利は、ずんどうチャンネルおよび各権利者に帰属します。
