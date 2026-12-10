# AI Pi Agent

Remote AI agent project running on Raspberry Pi.

## Goals

- Mobile communication
- AI agent
- MCP servers
- Remote command execution
- Project automation
- System monitoring

## Layout

```text
agent/
  mcp_client.py     MCP client: launches MCP servers over stdio and calls tools
  llm_agent.py      Claude picks and calls MCP tools (optional, needs API key)
  formatting.py     Turns tool results into phone-friendly text
telegram_bot/
  bot.py            Telegram bot (/start, /ping, /status)
mcp_servers/
  system/server.py  System MCP server (read-only Pi health tools)
tests/
  check_system_mcp.py      Day 8: in-process check of the System MCP tools
  check_status_via_mcp.py  Day 9: /status logic over stdio, no Telegram
```

## How /status works

```text
Telegram /status -> telegram_bot/bot.py -> agent/mcp_client.py
  -> (stdio subprocess) mcp_servers/system/server.py -> get_pi_status()
```

## Running

Always run from the project root with the venv active:

```bash
cd ~/ai-agent
source .venv/bin/activate

python -m tests.check_system_mcp       # MCP tools work
python -m tests.check_status_via_mcp   # bot's MCP client works
python -m telegram_bot.bot             # start the bot
```

The bot reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_USER_ID` from `.env`
(never committed).

## AI chat (optional, off by default)

`agent/llm_agent.py` lets Claude (Haiku 5.5) read a free-text Telegram message,
pick System MCP tools to call, and answer. It is switched off unless
`ANTHROPIC_API_KEY` is set in `.env` (Anthropic API usage is billed separately
from Claude subscriptions). Without it, free-text messages get a short
"AI chat is switched off" reply and `/status` keeps working.

To try it later: add `ANTHROPIC_API_KEY=...` to `.env`, then run
`python -m tests.check_agent` and restart the bot.

## Phase 5: Filesystem and Git MCP servers (read-only)

```text
mcp_servers/common/security.py    approved-folder and secret-file rules
mcp_servers/filesystem/server.py  list_allowed_roots, list_directory, read_text_file, find_files
mcp_servers/git/server.py         git_status, git_log, git_diff, git_branches
tests/check_phase5_mcp.py         tools work + safety rules hold
```

Telegram commands: `/gitstatus [repo]`, `/gitlog [count]`, `/gitdiff`,
`/ls [folder]`, `/cat <file>`, `/find <pattern> [folder]`.

Safety rules:

- Only folders listed in `MCP_ALLOWED_ROOTS` in `.env` (separated by `:`) are
  reachable; the default is this project folder.
- Paths are fully resolved first, so `..` and symlinks cannot escape.
- `.env`, SSH/GPG folders and key files are never readable or listed by `find_files`.
- Git commands are read-only, run without a shell, with a timeout and with
  repository settings that could start other programs switched off.
