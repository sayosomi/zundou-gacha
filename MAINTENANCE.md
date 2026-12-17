# ずんどうガチャの保守・公開手順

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

## 公開せずにAPIキーを確認する

このワークフローを **Actions** から手動実行し、`main` 以外の作業ブランチを選ぶと、YouTube APIからの取得のみを確認します。ファイルはランナーの一時領域だけに生成し、Pagesへの公開やコミットは行いません。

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
