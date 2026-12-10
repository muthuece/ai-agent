"""Day 10 check: ask the AI agent questions without Telegram.

Needs ANTHROPIC_API_KEY in .env. Each run makes a few small paid API calls.

Run from the project root:
    python -m tests.check_agent
    python -m tests.check_agent "Is the disk getting full?"
"""

import asyncio
import logging
import sys

from dotenv import load_dotenv

from agent.llm_agent import ask_agent


QUESTIONS = [
    "How hot is the Pi right now?",
    "Give me a quick health check of the Pi.",
    "Please restart the nginx service.",  # no tool can do this: should say so
]


async def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="  [%(name)s] %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    questions = sys.argv[1:] or QUESTIONS

    for question in questions:
        print(f"\nQ: {question}")
        answer = await ask_agent(question)
        print(f"A: {answer}")

    print("\nDay 10 check finished.")


if __name__ == "__main__":
    asyncio.run(main())
