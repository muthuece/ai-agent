"""The AI agent: Claude decides which MCP tools to call.

Flow for one user message:

    user text
      -> Claude (with the MCP server's tool list)
      -> Claude asks for tool calls (tool_use)
      -> we run them on the MCP server (stdio) and send back tool_result
      -> repeat until Claude answers in plain text

We write this loop ourselves (instead of the SDK's beta tool runner) so that
later we can insert an approval step before any tool that changes the system.
"""

import json
import logging
import os
from typing import Any

import anthropic
from mcp import Client

from agent.mcp_client import SYSTEM_SERVER


logger = logging.getLogger("agent")

MODEL = os.getenv("AGENT_MODEL", "claude-haiku-5-5")

# Safety limit: stop after this many tool-calling rounds per message.
MAX_TOOL_ROUNDS = 5

SYSTEM_PROMPT = """You are the assistant for a Raspberry Pi 5 home server.
The user talks to you from their phone through Telegram.

You can read the Pi's health with the tools provided. They are read-only.
When a question is about the Pi (temperature, memory, disk, load, uptime,
whether it is healthy), call the relevant tool instead of guessing, then answer
from the tool result.

If the user asks for something no tool can do (for example restarting a
service, running a command, or changing files), say plainly that you cannot do
that yet. Never invent readings.

Keep replies short and easy to read on a phone: plain text, no Markdown
tables or headings, a few lines at most. Use units (°C, MB, GB, %)."""


class AgentError(RuntimeError):
    """Raised when the agent cannot produce an answer."""


def _anthropic_tools(mcp_tools: list[Any]) -> list[dict[str, Any]]:
    """Convert MCP tool definitions into Claude API tool definitions."""

    return [
        {
            "name": tool.name,
            "description": tool.description or "",
            "input_schema": tool.input_schema,
        }
        for tool in mcp_tools
    ]


def _tool_result_text(result: Any) -> str:
    """Serialise an MCP tool result as text for Claude."""

    if result.structured_content is not None:
        return json.dumps(result.structured_content)

    return " ".join(getattr(block, "text", "") for block in result.content)


async def ask_agent(user_text: str) -> str:
    """Answer one user message, calling MCP tools as Claude requests."""

    # Reads ANTHROPIC_API_KEY from the environment (.env).
    claude = anthropic.AsyncAnthropic()

    async with Client(SYSTEM_SERVER) as mcp:
        tools = _anthropic_tools((await mcp.list_tools()).tools)
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": user_text}
        ]

        for _ in range(MAX_TOOL_ROUNDS + 1):
            response = await claude.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=tools,
                # Short chat answers: low effort keeps it fast and cheap.
                output_config={"effort": "low"},
                messages=messages,
            )

            logger.info(
                "Claude stop_reason=%s in=%s out=%s",
                response.stop_reason,
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

            if response.stop_reason == "refusal":
                raise AgentError("Claude declined this request.")

            if response.stop_reason != "tool_use":
                text = "\n".join(
                    block.text
                    for block in response.content
                    if block.type == "text"
                ).strip()

                if not text:
                    raise AgentError(
                        f"No answer (stop_reason={response.stop_reason})."
                    )

                return text

            # Keep Claude's full reply (including any thinking blocks).
            messages.append({"role": "assistant", "content": response.content})

            # Run every requested tool and return all results in one message.
            tool_results = []

            for block in response.content:
                if block.type != "tool_use":
                    continue

                logger.info("Tool call: %s %s", block.name, block.input)

                try:
                    result = await mcp.call_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": _tool_result_text(result),
                        "is_error": bool(result.is_error),
                    })
                except Exception as error:
                    logger.exception("Tool %s failed", block.name)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": f"Tool failed: {error}",
                        "is_error": True,
                    })

            messages.append({"role": "user", "content": tool_results})

    raise AgentError("Too many tool calls; stopped.")
