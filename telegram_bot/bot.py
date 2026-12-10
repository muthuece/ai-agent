import asyncio
import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
)

from agent.formatting import format_pi_status
from agent.mcp_client import call_system_tool


load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("TELEGRAM_ALLOWED_USER_ID", "0"))

# Give up on an MCP call that takes longer than this.
MCP_TIMEOUT_SECONDS = 20

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
# httpx logs every Telegram poll at INFO, which floods the log.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("telegram_bot")


def is_authorized(update: Update) -> bool:
    user = update.effective_user

    return user is not None and user.id == ALLOWED_USER_ID


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("Access denied.")
        return

    await update.message.reply_text(
        "Hello! Raspberry Pi 5 AI Agent is online.\n\n"
        "Commands:\n"
        "/ping - check the bot is alive\n"
        "/status - Raspberry Pi health (via MCP)"
    )


async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("Access denied.")
        return

    await update.message.reply_text("Pi is alive.")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        logger.warning(
            "Denied /status for user %s",
            update.effective_user.id if update.effective_user else None,
        )
        await update.message.reply_text("Access denied.")
        return

    logger.info("/status requested; calling MCP tool get_pi_status")

    try:
        result = await asyncio.wait_for(
            call_system_tool("get_pi_status"),
            timeout=MCP_TIMEOUT_SECONDS,
        )
    except Exception:
        logger.exception("get_pi_status failed")
        await update.message.reply_text(
            "Could not read the Pi status. Check the bot log."
        )
        return

    await update.message.reply_text(format_pi_status(result))


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")

    application = ApplicationBuilder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("ping", ping))
    application.add_handler(CommandHandler("status", status))

    logger.info("Telegram bot started...")
    application.run_polling()


if __name__ == "__main__":
    main()
