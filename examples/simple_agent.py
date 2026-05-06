"""
Single-file example: a minimal ReAct agent powered by OpenAI through LangChain
and orchestrated with LangGraph.

The agent has two toy tools (clock + calculator) so you can see tool routing
work end-to-end. Run it with:

    python examples/simple_agent.py

It expects OPENAI_API_KEY in the environment (or in a .env file at the repo root).
"""

from __future__ import annotations

import os
import warnings
from datetime import datetime

from dotenv import load_dotenv
from langchain_core._api.deprecation import LangChainPendingDeprecationWarning

# langchain_core re-arms a "default" filter for its pending-deprecation warnings
# at import time, so we have to install our ignore filter AFTER that runs but
# BEFORE langgraph's jsonplus.py constructs its module-level Reviver().
warnings.filterwarnings("ignore", category=LangChainPendingDeprecationWarning)

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver


load_dotenv()


@tool
def current_time() -> str:
    """Return the current local date and time as an ISO-8601 string."""
    return datetime.now().isoformat(timespec="seconds")


@tool
def calculator(expression: str) -> str:
    """Evaluate a basic arithmetic expression (e.g. '2 * (3 + 4)') and return the result."""
    allowed = set("0123456789+-*/(). ")
    if not expression or set(expression) - allowed:
        return "Error: only digits and + - * / ( ) . are allowed."
    try:
        return str(eval(expression, {"__builtins__": {}}, {}))
    except Exception as exc:  # noqa: BLE001
        return f"Error: {exc}"


SYSTEM_PROMPT = (
    "You are Consus, a concise voice assistant. "
    "Use the tools when they help you answer accurately. "
    "Reply in one or two short sentences suitable for being read aloud."
)


def build_agent():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set. Copy .env.example to .env and fill it in.")

    llm = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0.2,
        api_key=api_key,
    )
    return create_agent(
        llm,
        tools=[current_time, calculator],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=InMemorySaver(),
    )


def _print_step(node: str, msg) -> None:
    msg_type = getattr(msg, "type", msg.__class__.__name__)
    if msg_type == "ai":
        for tc in getattr(msg, "tool_calls", None) or []:
            print(f"  [{node}] → tool call: {tc['name']}({tc.get('args', {})})")
        content = (msg.content or "").strip()
        if content:
            print(f"  [{node}] AI: {content}")
    elif msg_type == "tool":
        name = getattr(msg, "name", "?")
        print(f"  [{node}] ← tool {name}: {msg.content}")
    else:
        print(f"  [{node}] {msg_type}: {getattr(msg, 'content', msg)}")


def ask(agent, question: str, *, thread_id: str, debug: bool = True) -> str:
    final_text = ""
    config = {"configurable": {"thread_id": thread_id}}
    for chunk in agent.stream(
        {"messages": [HumanMessage(content=question)]},
        config=config,
        stream_mode="updates",
    ):
        for node, update in chunk.items():
            if not isinstance(update, dict):
                continue
            for msg in update.get("messages", []) or []:
                if debug:
                    _print_step(node, msg)
                if getattr(msg, "type", "") == "ai" and not getattr(msg, "tool_calls", None):
                    final_text = msg.content or final_text
    return final_text


def main() -> None:
    agent = build_agent()
    debug = os.getenv("CONSUS_DEBUG", "1") not in {"0", "false", "False", ""}
    thread_id = os.getenv("CONSUS_THREAD_ID", "cli")
    print("Consus agent ready. Type your question, or 'exit' / 'quit' to leave.")
    print(f"(memory thread: {thread_id} — type 'reset' to start a fresh conversation)")
    if debug:
        print("(debug ON — set CONSUS_DEBUG=0 to silence reasoning trace)")
    while True:
        try:
            question = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit"}:
            break
        if question.lower() == "reset":
            thread_id = f"cli-{datetime.now().strftime('%H%M%S')}"
            print(f"(new thread: {thread_id})")
            continue
        try:
            answer = ask(agent, question, thread_id=thread_id, debug=debug)
            print(f"\n{answer}\n")
        except Exception as exc:  # noqa: BLE001
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
