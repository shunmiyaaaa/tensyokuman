# 転職マン

毎朝5分、自分に合った企業を選ぶだけの転職活動。日本のIT職向けに、企業の公式応募ページへ進む前の求人選び、下書き、選考記録をまとめる非公開の開発版です。

![合成経歴と実際の公開求人を使ったホーム](docs/screens/home.png)

[実測・費用と制約](docs/report.md) · [求人取得元](docs/sources.md) · [AIとマッチ度](docs/ai.md) · [一般公開前の確認](docs/legal.md) · [API](CONTRACT.md)

## 手元で起動

Git、Docker Compose v2、POSIX シェル、OpenSSL が必要です。初回は依存関係と求人取得のためインターネット接続が必要です。

```sh
git clone -b develop https://github.com/shunmiyaaaa/tensyokuman.git
cd tensyokuman
./setup.sh
docker compose ps -a
docker compose logs -f worker
```

1. 初回に .env と .local/db-root に乱数で秘密情報を生成します。DB準備後に init がマイグレーションを実行し、終了コード0で停止します。APIと常駐ワーカーは同一イメージです。初回収集が終わったらログ表示を Ctrl+C で閉じてください。
2. [http://localhost:3000](http://localhost:3000) で「新規アカウントを作成」を選びます。開発用ログインではメール形式のIDと10〜128文字のパスワードを使います。メール送信・所有確認はありません。Origin 検証のため localhost と 127.0.0.1 を混在させないでください。
3. 「登録する」から氏名・連絡先等を除いた職務経歴書を読み込みます。PDF、Word（.docx）、UTF-8テキストは5MiB・6万文字までです。テキスト貼り付けも可能です。抽出内容と希望条件の優先度を確認して保存します。例として「勤務地は東京。Pythonを使いたい。インターンは除外。」を試せます。
4. ホームは最大12件です。仕分けたら「応募管理」で開き直せます。「求人を探す」では検索・並べ替え・条件外の確認が可能です。年収が未掲載の求人を含めたい場合、年収の優先度に「重視」などを選んでください。
5. 「詳細を見る」→「応募準備を始める」で志望動機や自己PRを生成し、経歴と比較し、編集して「すべて保存」を押します。送信機能はありません。公式ページで本人が応募した後に「応募済みにする」で記録します。同じ企業の別求人は重複登録を拒否します。選考日時は日本時間です。

停止は `docker compose down`、再起動は `docker compose up -d --no-build`、コード更新後は `./setup.sh`。DBは名前付きボリュームです。ボリューム、.env、.local/db-root をそれぞれ非公開で暗号化してバックアップしてください。既存ボリュームのパスワードは .env 書き換えだけでは更新されません。DATA_KEY を紛失すると暗号化データの復元と既存アカウントでのログインができません。

## 設定

設定変更後は `docker compose up -d --no-build --force-recreate api worker`。リポジトリには秘密情報を含めません。Compose の環境変数はホスト管理者から見えるため個人開発専用です。

| 変数 | 設定内容 |
| --- | --- |
| POSTGRES_PASSWORD / DATA_KEY | setup.sh が作成。前者はURL安全な16進文字列、後者は32バイトのURL-safe Base64。APIとワーカーに同じ鍵を指定 |
| DATABASE_URL | Composeが内部のPostgreSQLを指定。直接起動時は postgresql+psycopg:// または既定の開発用SQLite |
| APP_ORIGIN / LOCAL_AUTH | 既定 http://localhost:3000 と 1。ローカル以外ではTLS終端を設け、外部HTTPSの正確なオリジンと 0 を設定 |
| GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET | OAuthウェブアプリ用。両方設定すると有効 |
| OPENAI_API_KEY / OPENAI_MODEL | 任意。既定モデル gpt-4.1-mini。用途別 MODEL_ASSESSMENT などは[AI設定](docs/ai.md)に掲載 |
| INPUT_USD_M / OUTPUT_USD_M | 100万トークン当たりの入力・出力推定単価（USD）。モデルを変えたら見直す |
| SYNC_HOUR_JST / CATALOG_INTERVAL_HOURS | 毎日開始する時刻（0〜23時、既定5時）と取得元ごとの最短間隔（既定23時間、下限6時間）。次回時刻は実行時に決定 |
| AI_DAILY_TOP / HISTORY_DAYS | 同期1回で詳細評価する上位件数（既定1、0で停止）と経歴履歴の保持日数（既定180） |
| PREVIEW | 開発用合成アカウント専用。通常のDBでは設定しない |

### Googleログイン

Google Cloud の同意画面をテスト公開に限定し、対象テストユーザーだけを登録します。ウェブ用OAuthクライアントのリダイレクトURIを `http://localhost:3000/api/auth/callback`（他の環境は APP_ORIGIN + /api/auth/callback）に設定します。要求範囲は openid と email のみです。Googleの検証済みメールと sub を使い、同じメールの開発用アカウントに自動統合しません。Gmail、カレンダーの権限は要求しません。

### 管理画面とAI

「設定」のアカウントIDを確認し、ホスト管理者が次を実行します。1は本人のIDに置き換えます。付与後に画面を再読込します。

```sh
docker compose exec api python -m app.manage grant 1
# 解除する場合
docker compose exec api python -m app.manage revoke 1
```

管理者は「管理画面」で取得失敗、ジョブ、集計、監査履歴、運営設定を確認します。ユーザーIDごとのプランと月間呼出上限、プラン別の外部AI対象を変更できます。外部AIは **キー設定、管理者による許可、利用者の同意** がそろった場合だけ動作します。管理者が許可を解除すると新規呼出を停止します。既に送信済みの通信は取り消せません。本人が同意を撤回するとAIキャッシュを削除します。ローカル処理は引き続き利用できます。請求防止のためプロバイダー側でも専用プロジェクトの限度とアラートを設定してください。

### 収集と復旧

- 初回は Lever の3ボードを登録します。追加は提供元の許諾確認後、管理画面の識別子欄に jobs.lever.co/ の直後の企業スラッグだけを入力します。新方式の追加は[取得元資料](docs/sources.md)を参照してください。取得停止はボードごとに行えます。
- 管理画面で「求人を同期」を押すとDBに実行予約が入り、常駐ワーカーが15秒間隔で確認します。最短間隔は手動でも維持します。ワーカーを常駐させない環境では `docker compose run --rm --no-deps worker python -m app.worker --once`。DB初期化後に実行します。定期実行でGitHub Actionsは使いません。
- 失敗時に前回の求人を保持し、正常な一覧から2回連続で消えた求人を終了扱いにします。通常の一時エラーは再試行し、実行中断はリース切れ後に回収します。最大3回、次の定時実行を妨げる長い待機は取得元だけに適用します。失敗が続いたら対象ボードを停止し、規約・HTTP状態・スキーマの変更を調べます。再開後に予約してください。
- DB更新は先にバックアップし、書込みを停止して `docker compose run --rm --no-deps init` を実行します。Alembic の履歴は migrations/ にあります。復旧は同一鍵と検証済みバックアップを隔離DBに復元し、件数・復号・RLSを確認してから切替えます。鍵変更や破壊的な自動ロールバックは実装していません。

## 開発とテスト

Python 3.12、Node.js 24、Linuxを想定しています。開発用はComposeと別のDBです。SQLiteはRLSを備えていません。

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt pytest ruff pip-audit playwright
npm --prefix web ci
npm --prefix web run build
python -m pytest -q
ruff check app tests migrations
pip-audit -r requirements.txt
npm --prefix web audit
export LOCAL_AUTH=1 APP_ORIGIN=http://127.0.0.1:3131 DATABASE_URL=sqlite:///trial.db
python -m app.manage init
python -m app.worker --once
uvicorn app.main:app --port 3131 --no-access-log
```

別端末で `.venv/bin/python tests/journey.py` を実行すると、合成アカウントで登録から選考管理まで操作し、docs/screens の画像を更新します。試験専用DBを使用してください。CHROMIUM にブラウザの実行パスを指定できます。通常の pytest は外部通信なし・一時DBで動きます。使い捨てのCompose DBでの行分離検査は `docker compose run --rm -T --no-deps api python - < tests/postgres_check.py` です。

[運用費と未実装事項](docs/report.md) · [任意のAWSスケジュール例](infra/scheduler/README.md)
