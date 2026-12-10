import asyncio
import logging
import os

import anthropic
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from agent.formatting import (
    fit_message,
    format_file,
    format_file_list,
    format_git_log,
    format_git_status,
    format_listing,
    format_pi_status,
    unwrap,
)
from agent.llm_agent import AgentError, ask_agent
from agent.mcp_client import MCPToolError, call_system_tool, call_tool


load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("TELEGRAM_ALLOWED_USER_ID", "0"))

# Give up on an MCP call that takes longer than this.
MCP_TIMEOUT_SECONDS = 20

# Give up on an AI answer (Claude + tool calls) that takes longer than this.
AGENT_TIMEOUT_SECONDS = 90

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
        "/status - Raspberry Pi health (via MCP)\n"
        "/gitstatus [repo] - branch and changed files\n"
        "/gitlog [count] - recent commits\n"
        "/gitdiff - summary of uncommitted changes\n"
        "/ls [folder] - list a folder\n"
        "/cat <file> - show a text file\n"
        "/find <pattern> [folder] - find files, e.g. /find *.py\n\n"
        "Paths are relative to the project folder.\n\n"
        "Or just ask, e.g. \"How hot is the Pi?\""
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


async def run_tool(
    update: Update,
    server: str,
    tool: str,
    arguments: dict,
    formatter,
) -> None:
    """Shared path for commands that call one MCP tool and format the result."""

    if not is_authorized(update):
        logger.warning(
            "Denied %s for user %s",
            tool,
            update.effective_user.id if update.effective_user else None,
        )
        await update.message.reply_text("Access denied.")
        return

    logger.info("Calling MCP %s.%s %s", server, tool, arguments)

    try:
        result = await asyncio.wait_for(
            call_tool(server, tool, arguments),
            timeout=MCP_TIMEOUT_SECONDS,
        )
    except MCPToolError as error:
        # Our own tools' messages (e.g. "outside the approved folders").
        await update.message.reply_text(fit_message(f"⚠️ {error}"))
        return
    except Exception:
        logger.exception("%s.%s failed", server, tool)
        await update.message.reply_text(f"{tool} failed. Check the bot log.")
        return

    await update.message.reply_text(formatter(unwrap(result)))


async def gitstatus(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    repo = context.args[0] if context.args else "."
    await run_tool(update, "git", "git_status", {"repo": repo}, format_git_status)


async def gitlog(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    limit = 10

    if context.args and context.args[0].isdigit():
        limit = int(context.args[0])

    await run_tool(update, "git", "git_log", {"limit": limit}, format_git_log)


def _format_diff(diff: dict) -> str:
    if not diff["stat"]:
        return "No uncommitted (unstaged) changes."

    return fit_message(f"Uncommitted changes:\n{diff['stat']}")


async def gitdiff(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await run_tool(update, "git", "git_diff", {}, _format_diff)


async def ls(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    path = context.args[0] if context.args else "."
    await run_tool(
        update, "filesystem", "list_directory", {"path": path}, format_listing
    )


async def cat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Usage: /cat <file>, e.g. /cat README.md")
        return

    await run_tool(
        update,
        "filesystem",
        "read_text_file",
        {"path": context.args[0], "max_bytes": 3500},
        format_file,
    )


async def find(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Usage: /find <pattern> [folder], e.g. /find *.py")
        return

    arguments = {"pattern": context.args[0]}

    if len(context.args) > 1:
        arguments["path"] = context.args[1]

    await run_tool(update, "filesystem", "find_files", arguments, format_file_list)


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Free-text messages go to the AI agent."""

    if not is_authorized(update):
        logger.warning(
            "Denied chat for user %s",
            update.effective_user.id if update.effective_user else None,
        )
        await update.message.reply_text("Access denied.")
        return

    if not os.getenv("ANTHROPIC_API_KEY"):
        await update.message.reply_text(
            "AI chat is switched off (no ANTHROPIC_API_KEY in .env).\n"
            "Use /status or /ping."
        )
        return

    text = update.message.text
    logger.info("Agent request: %r", text)

    await update.message.chat.send_action(ChatAction.TYPING)

    try:
        answer = await asyncio.wait_for(
            ask_agent(text),
            timeout=AGENT_TIMEOUT_SECONDS,
        )
    except anthropic.AuthenticationError:
        logger.exception("Anthropic authentication failed")
        answer = "AI is not configured: check ANTHROPIC_API_KEY in .env."
    except anthropic.RateLimitError:
        logger.exception("Anthropic rate limit")
        answer = "AI is busy (rate limited). Try again in a minute."
    except anthropic.APIConnectionError:
        logger.exception("Cannot reach Anthropic API")
        answer = "Cannot reach the AI service. Is the Pi online?"
    except AgentError as error:
        logger.warning("Agent error: %s", error)
        answer = f"Sorry, I couldn't answer that: {error}"
    except TimeoutError:
        logger.warning("Agent timed out")
        answer = "That took too long. Please try again."
    except Exception:
        logger.exception("Agent failed")
        answer = "Something went wrong. Check the bot log."

    await update.message.reply_text(answer)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")

    if not os.getenv("ANTHROPIC_API_KEY"):
        logger.info("ANTHROPIC_API_KEY not set: AI chat is switched off")

    application = ApplicationBuilder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("ping", ping))
    application.add_handler(CommandHandler("status", status))
    application.add_handler(CommandHandler("gitstatus", gitstatus))
    application.add_handler(CommandHandler("gitlog", gitlog))
    application.add_handler(CommandHandler("gitdiff", gitdiff))
    application.add_handler(CommandHandler("ls", ls))
    application.add_handler(CommandHandler("cat", cat))
    application.add_handler(CommandHandler("find", find))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, chat)
    )

    logger.info("Telegram bot started...")
    application.run_polling()


if __name__ == "__main__":
    main()
