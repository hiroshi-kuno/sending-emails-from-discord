# sending-emails-from-discord

Discord の特定メッセージを、特定条件でメールに転送する自動化ツール。
用途は **個人利用の軽量ツール** であり、シンプルさ・低コスト・運用の楽さを優先する。

---

## プロジェクト概要

Discord 上で以下の条件を満たしたとき、そのメッセージを指定メールアドレスへ転送する。

- 特定ユーザーが
- 特定のリアクション絵文字を付けた

**例:** 自分が 📩 を付ける → Discord 投稿がメールに転送される

---

## システム構成

```
Discord Gateway
      │
      ▼
Discord Bot (Python / discord.py)  ← Raspberry Pi 上で常駐
      │
      ├─ Firestore          # 送信済みイベント管理（二重送信防止）
      │
      └─ Gmail API          # メール送信（OAuth2）
```

Bot は Discord Gateway のイベントを購読し、リアクションイベントをトリガーとして処理する。

---

## トリガー条件

以下の **3条件すべて** を満たした場合にメール送信する。

| 条件 | 内容 |
|---|---|
| ユーザー | 特定ユーザー（環境変数で指定） |
| 絵文字 | 特定のリアクション絵文字（環境変数で指定） |
| チャンネル | 許可されたチャンネル（環境変数で指定） |

---

## 技術スタック

| 要素 | 内容 |
|---|---|
| 言語 | Python 3 |
| Discord ライブラリ | discord.py |
| 実行マシン | Raspberry Pi |
| 二重送信防止 | Firestore |
| メール送信 | Gmail API（OAuth2） |
| プロセス管理 | systemd |

**Raspberry Pi を選んだ理由:** 常時起動・コストほぼゼロ・Bot 用途に十分な性能
**推定負荷:** CPU ≈ 0%、メモリ ≈ 200MB

---

## クラウドサービス（GCP に統一）

### Firestore

- **用途:** 送信済みイベントの記録（二重送信防止）
- **採用理由:** サーバレス・運用不要・Python SDK が安定・将来 Cloud Run 移行可能
- **GCP プロジェクト:** `newsroom-dev-447909`
- **データベース名:** `discord-notified`

### Gmail API

- **用途:** メール送信
- **採用理由:** GCP に統一・外部サービス不要・Python 標準的な認証フロー
- **認証方式:** OAuth2（リフレッシュトークン）
- **初回のみ** ブラウザ認証が必要。以降は自動更新。

---

## Firestore データ設計

**Collection:** `sent_events`

**Document ID:** `{guild_id}_{channel_id}_{message_id}_{user_id}_{emoji}`

**Document fields:**

| フィールド | 内容 |
|---|---|
| `status` | `sent` |
| `guild_id` | Discord サーバー ID |
| `channel_id` | チャンネル ID |
| `message_id` | メッセージ ID |
| `user_id` | リアクションしたユーザー ID |
| `emoji` | 使用した絵文字 |
| `email_to` | 送信先メールアドレス |
| `sent_at` | 送信日時 |

---

## 処理フロー

```
Discord 接続
    ↓
on_raw_reaction_add イベント受信
    ↓
条件チェック（user_id / emoji / channel_id）
    ↓ 一致
event_key 生成（guild_id + channel_id + message_id + user_id + emoji）
    ↓
Firestore 確認 → 送信済みならスキップ
    ↓ 未処理
Gmail API でメール送信
    ↓
Firestore に保存
```

---

## 対象チャンネル管理

| フェーズ | 管理方法 |
|---|---|
| 初期実装 | 環境変数でチャンネル ID を定義 |
| 将来的拡張 | Firestore の `channel_rules` コレクションで管理 |

---

## 運用

Raspberry Pi 上で systemd サービスとして常駐実行する。

```bash
systemctl start discord-mail-bot
```

---

## コスト

| 項目 | コスト |
|---|---|
| Raspberry Pi | 電気代のみ（約 20〜40 円/月） |
| Firestore | 無料枠内 |
| Gmail API | 無料 |

---

## 設計方針

- **小さく作る**
- **シンプルに保つ**
- **壊れにくくする**

過度なインフラ設計は行わない。

---

## 今後の拡張候補

- チャンネルごとの転送ルール
- 絵文字ごとの転送先変更
- Web UI
- Slack / Notion 連携
- Cloud Run 移行
