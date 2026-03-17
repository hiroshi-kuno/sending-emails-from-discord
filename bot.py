import os
import base64
import logging
from email.mime.text import MIMEText
from datetime import datetime, timezone

import discord
from dotenv import load_dotenv
from google.cloud import firestore
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# 環境変数
DISCORD_BOT_TOKEN = os.environ["DISCORD_BOT_TOKEN"]
TRIGGER_USER_ID = int(os.environ["TRIGGER_USER_ID"])
TRIGGER_EMOJI = os.environ["TRIGGER_EMOJI"]
ALLOWED_CHANNEL_IDS = set(
    int(cid.strip())
    for cid in os.environ["ALLOWED_CHANNEL_IDS"].split(",")
    if cid.strip()
)
GCP_PROJECT_ID = os.environ["GCP_PROJECT_ID"]
FIRESTORE_DATABASE = os.environ["FIRESTORE_DATABASE"]
GMAIL_CLIENT_ID = os.environ["GMAIL_CLIENT_ID"]
GMAIL_CLIENT_SECRET = os.environ["GMAIL_CLIENT_SECRET"]
GMAIL_REFRESH_TOKEN = os.environ["GMAIL_REFRESH_TOKEN"]
EMAIL_FROM = os.environ["EMAIL_FROM"]
EMAIL_TO = os.environ["EMAIL_TO"]

# Firestore クライアント
db = firestore.Client(project=GCP_PROJECT_ID, database=FIRESTORE_DATABASE)


def build_gmail_service():
    creds = Credentials(
        token=None,
        refresh_token=GMAIL_REFRESH_TOKEN,
        client_id=GMAIL_CLIENT_ID,
        client_secret=GMAIL_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
    )
    return build("gmail", "v1", credentials=creds)


def send_email(subject: str, body: str) -> None:
    service = build_gmail_service()
    message = MIMEText(body, "plain", "utf-8")
    message["to"] = EMAIL_TO
    message["from"] = EMAIL_FROM
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    service.users().messages().send(userId="me", body={"raw": raw}).execute()


def is_already_sent(event_key: str) -> bool:
    doc = db.collection("sent_events").document(event_key).get()
    return doc.exists


def mark_as_sent(event_key: str, payload: discord.RawReactionActionEvent, email_to: str) -> None:
    db.collection("sent_events").document(event_key).set({
        "status": "sent",
        "guild_id": str(payload.guild_id),
        "channel_id": str(payload.channel_id),
        "message_id": str(payload.message_id),
        "user_id": str(payload.user_id),
        "emoji": str(payload.emoji),
        "email_to": email_to,
        "sent_at": datetime.now(timezone.utc),
    })


intents = discord.Intents.default()
intents.message_content = True
intents.reactions = True

client = discord.Client(intents=intents)


@client.event
async def on_ready():
    logger.info(f"Bot 起動: {client.user}")


@client.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    logger.debug(f"リアクション受信: user={payload.user_id} emoji={payload.emoji} channel={payload.channel_id}")

    # 条件チェック
    if payload.user_id != TRIGGER_USER_ID:
        return
    if str(payload.emoji) != TRIGGER_EMOJI:
        return
    if payload.channel_id not in ALLOWED_CHANNEL_IDS:
        return

    event_key = f"{payload.guild_id}_{payload.channel_id}_{payload.message_id}_{payload.user_id}_{payload.emoji}"

    # 二重送信チェック
    if is_already_sent(event_key):
        logger.info(f"送信済みのためスキップ: {event_key}")
        return

    try:
        # メッセージ取得
        channel = client.get_channel(payload.channel_id)
        message = await channel.fetch_message(payload.message_id)

        subject = f"[Discord] {channel.name} / {message.author.display_name}"

        embed_text = ""
        for embed in message.embeds:
            lines = []
            if embed.title:
                lines.append(f"【{embed.title}】")
            if embed.description:
                lines.append(embed.description)
            for field in embed.fields:
                lines.append(f"{field.name}: {field.value}")
            if embed.url:
                lines.append(f"URL: {embed.url}")
            if lines:
                embed_text += "\n" + "\n".join(lines)

        body = (
            f"チャンネル: #{channel.name}\n"
            f"投稿者: {message.author.display_name}\n"
            f"投稿日時: {message.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
            f"\n"
            f"{message.content}"
            f"{embed_text}"
        )

        # メール送信
        send_email(subject, body)
        logger.info(f"メール送信完了: {event_key}")

        # Firestore に記録
        mark_as_sent(event_key, payload, EMAIL_TO)

    except Exception as e:
        logger.error(f"処理失敗: {event_key} / {e}", exc_info=True)


client.run(DISCORD_BOT_TOKEN)
