# 🌸 シフトかんたん生成システム

Google OR-Tools を使って、病棟の月次シフトを自動生成するシステムです。  
ブラウザから操作できる Web UI と、コマンドライン（CLI）の両方に対応しています。

## セットアップ

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

必要に応じて `.env.example` をコピーして `.env` を作成し、API キーを設定してください。

```bash
cp .env.example .env
```

## Web UI で使う（推奨）

ブラウザから、ぽちぽちとボタンや入力フォームでシフトを設定・生成できます。

```bash
source .venv/bin/activate
streamlit run src/app.py
```

起動後、ブラウザで http://localhost:8501 を開いてください。

### 画面の使い方

**サイドバー（左パネル）**
- 対象の年・月を選択
- 日勤・当直の1日あたり必要人数を設定
- 月間の連続休暇の最低回数を設定

**スタッフ設定**
- スタッフ名・タイプ（常勤 / 非常勤 / パート）を入力
- 許可シフトをプルダウンで複数選択（休み / 日勤 / 当直 / 明け / 代休）
- 最大連続勤務日数・月最大当直回数を設定
- 「日にち指定」ON のスタッフは、リクエストで指定した日のみ当直に入ります
- 「＋ スタッフを追加」でスタッフの追加が可能

**シフトリクエスト**
- 特定のスタッフに特定の日のシフトを割り当てたい場合に追加
- スタッフ・日付（YYYY-MM-DD 形式）・シフト種別をプルダウンで選択
- 「＋ リクエストを追加」で複数登録可能

**シフト表を生成**
- 「シフト表を生成する」ボタンを押すと最大30秒で自動生成
- 結果はカラー付きテーブルで画面に表示
- 「CSVをダウンロード」ボタンで Excel 対応の CSV を保存

---

## コマンドラインで使う（上級者向け）

Web UI を使わず、直接コマンドで実行することもできます。

```bash
source .venv/bin/activate
python src/scheduler.py 2026 4
```

### シフトリクエストの指定方法

`--request` オプションで勤務希望を指定できます。書式は `スタッフID:日付:シフト種別` です。

```bash
# 完全な日付で指定
python src/scheduler.py 2026 4 --request G:2026-04-10:NIGHT

# 同じスタッフに複数日を指定
python src/scheduler.py 2026 4 \
  --request G:2026-04-10:NIGHT \
  --request G:2026-04-24:NIGHT

# 日のみ簡略指定（年月はコマンドから自動補完）
python src/scheduler.py 2026 4 --request G:10:NIGHT --request G:24:NIGHT
```

**シフト種別**：`DAY`（日勤）、`NIGHT`（当直）、`AFTER_NIGHT`（明け）、`OFF`（休み）、`SUB_OFF`（代休）

成功すると `outputs/` フォルダに `schedule_YYYY_MM_YYYYMMDD_HHMMSS.csv` が保存されます。

### 注意点

- `--request` は勤務を**確定させる制約**として扱われます
- 存在しないスタッフIDや対象月外の日付を指定するとエラーになります
- リクエストを増やしすぎると他の制約と両立できずシフトが組めないことがあります

---

## クラウドへデプロイする

[Streamlit Community Cloud](https://share.streamlit.io) を使えば、無料でこのアプリをインターネット上に公開できます。

### 手順

1. [share.streamlit.io](https://share.streamlit.io) にアクセスし、GitHub アカウントでログイン
2. **「Create app」** をクリック
3. 以下の通り設定する

   | 項目 | 値 |
   |---|---|
   | Repository | `sanpicule/shift-auto-generate-sample-repo` |
   | Branch | `main` |
   | Main file path | `src/app.py` |

4. **「Deploy!」** ボタンを押す

数分後に自動でビルドが完了し、公開 URL が発行されます。

### 注意

- `requirements.txt` に記載のパッケージは自動インストールされます
- `.env` に書いた API キーなどは、Streamlit Cloud の **Secrets 管理**（Settings → Secrets）に同様の形式で設定してください

