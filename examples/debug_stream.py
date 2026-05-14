"""Imprime los eventos crudos que emite el supervisor en `astream`.

Uso:
    python examples/debug_stream.py "¿qué pokébola me conviene para charmander shiny?"

Sirve para diagnosticar qué namespace / mode / node llega cuando se usan
sub-agentes (subgraphs=True). Imprime cada evento con un encabezado claro.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from supervisor.agent import supervisor_agent


def _summarize_msg(msg) -> dict:
    return {
        "type": type(msg).__name__,
        "name": getattr(msg, "name", None),
        "tool_calls": [
            {"name": tc.get("name"), "args_keys": list((tc.get("args") or {}).keys())}
            for tc in (getattr(msg, "tool_calls", None) or [])
        ],
        "content_preview": (str(getattr(msg, "content", "")) or "")[:120],
    }


async def main(user_input: str) -> None:
    supervisor = await supervisor_agent(response_mode="markdown")
    config = {"configurable": {"thread_id": "debug"}, "recursion_limit": 20}

    print(f"\n=== INPUT: {user_input}\n")

    async for chunk in supervisor.astream(
        {"messages": [{"role": "user", "content": user_input}]},
        config,
        stream_mode=["updates", "messages"],
        subgraphs=True,
    ):
        # Con subgraphs=True + stream_mode list, chunk es (namespace, mode, data).
        # Sin subgraphs, sería (mode, data). Manejo defensivo:
        if len(chunk) == 3:
            namespace, mode, data = chunk
        else:
            namespace, (mode, data) = (), chunk

        print(f"--- ns={namespace!r} mode={mode}")

        if mode == "updates":
            for node, payload in (data or {}).items():
                msgs = payload.get("messages", []) if isinstance(payload, dict) else []
                print(f"  node={node!r} msgs={len(msgs)}")
                for m in msgs:
                    print(f"    {_summarize_msg(m)}")
        elif mode == "messages":
            msg, metadata = data
            md_node = (metadata or {}).get("langgraph_node")
            print(
                f"  msg_node={md_node!r} type={type(msg).__name__} "
                f"tool_calls={bool(getattr(msg, 'tool_calls', None))} "
                f"content_preview={(str(getattr(msg, 'content', '')) or '')[:80]!r}"
            )


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "¿qué pokébola me conviene para charmander shiny?"
    asyncio.run(main(query))
