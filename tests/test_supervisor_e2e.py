"""End-to-end tests for the supervisor agent.

These tests exercise the full graph (supervisor + stockear sub-agent) against the
real OpenAI API but with the Stockear backend mocked. Each test costs a few
fractions of a cent and takes a few seconds.

Skipped automatically if OPENAI_API_KEY is not set.

Run them with:
    pytest tests/test_supervisor_e2e.py -v
"""
import os

import pytest
from langchain_core.messages import AIMessage

pytestmark = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set — e2e tests need real OpenAI access",
)


# ---------- helpers ----------

async def _run(supervisor, text: str, thread_id: str, recursion_limit: int = 50):
    """Run the supervisor with a generous recursion limit so e2e flakes don't trip it."""
    result = await supervisor.ainvoke(
        {"messages": [{"role": "user", "content": text}]},
        {"configurable": {"thread_id": thread_id}, "recursion_limit": recursion_limit},
    )
    return result.get("messages", []) if isinstance(result, dict) else []


def _tool_calls(messages) -> list[dict]:
    """Return [{name, args, from_node_name}, ...] across the whole conversation."""
    calls = []
    for msg in messages:
        for tc in getattr(msg, "tool_calls", None) or []:
            calls.append(
                {
                    "name": tc.get("name"),
                    "args": tc.get("args"),
                    "from": getattr(msg, "name", None),
                }
            )
    return calls


def _final_assistant_text(messages) -> str:
    """Last AIMessage with content and no pending tool_calls."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and msg.content and not msg.tool_calls:
            return msg.content
    return ""


# ---------- tests ----------

async def test_lists_stock_delegates_and_returns_products(supervisor):
    messages = await _run(
        supervisor,
        "listame todos los productos en mi stock",
        thread_id="test-list",
    )

    # Sub-agent tool calls don't bubble up to the supervisor's message list
    # under create_supervisor — we can only assert on the delegation hop here.
    call_names = [c["name"] for c in _tool_calls(messages)]
    assert "transfer_to_stockear" in call_names, (
        f"Expected delegation to stockear, got: {call_names}"
    )

    response = _final_assistant_text(messages).lower()
    assert response, "Expected non-empty assistant response"
    # At least one mocked product should appear in the response.
    assert any(name in response for name in ["café", "cafe", "agua", "servilletas"]), (
        f"Response should mention at least one product, got: {response}"
    )


async def test_adds_quantity_invokes_update(supervisor, update_mock):
    # Mocked stock has 5 cafés. The update tool sets an absolute quantity,
    # so "agregame 3" should resolve to quantity=8 (5 + 3).
    await _run(supervisor, "agregame 3 unidades de café", thread_id="test-add")

    assert update_mock.called, "update_product_stock should be called for an add operation"
    args = update_mock.call_args
    # Toolkit calls service.update_product_stock(product_id, {"quantity": N})
    stock_data = args.args[1] if len(args.args) > 1 else args.kwargs.get("stock_data")
    assert stock_data is not None, f"Could not extract stock_data from {args}"
    assert stock_data.get("quantity", 0) > 5, (
        f"Add should set quantity above the starting 5, got: {stock_data}"
    )


async def test_removes_quantity_invokes_update_with_lower_total(supervisor, update_mock):
    # Mocked stock has 5 cafés. The update tool sets an absolute quantity,
    # so "quitame 2" should resolve to quantity=3 (5 - 2).
    await _run(supervisor, "quitame 2 cafés", thread_id="test-remove")

    assert update_mock.called, "update_product_stock should be called for a remove operation"
    args = update_mock.call_args
    stock_data = args.args[1] if len(args.args) > 1 else args.kwargs.get("stock_data")
    assert stock_data is not None
    quantity = stock_data.get("quantity")
    assert isinstance(quantity, int) and 0 <= quantity < 5, (
        f"Remove should set quantity below the starting 5, got: {stock_data}"
    )


async def test_unrelated_query_does_not_invoke_stockear(supervisor):
    messages = await _run(supervisor, "hola, ¿qué tal tu día?", thread_id="test-hello")

    stockear_tools = {
        "list_stock_products",
        "add_quantity_to_product_stock",
        "remove_quantity_from_product_stock",
    }
    invoked = [c["name"] for c in _tool_calls(messages) if c["name"] in stockear_tools]
    assert not invoked, (
        f"Unrelated greeting should not invoke stockear tools, got: {invoked}"
    )

    response = _final_assistant_text(messages)
    assert response, "Expected a greeting response"


async def test_response_does_not_meta_summarize(supervisor):
    """Validates the prompt rule: forward the actual data, don't say 'I listed the products'."""
    messages = await _run(supervisor, "listame mi stock", thread_id="test-no-meta")
    response = _final_assistant_text(messages).lower()

    forbidden = [
        "he listado los productos",
        "acabo de listar",
        "actualicé el stock",
        "he actualizado tu inventario",
        "he consultado tu stock",
    ]
    found = [phrase for phrase in forbidden if phrase in response]
    assert not found, (
        f"Forbidden meta-summary phrases found: {found}\nResponse: {response}"
    )


async def test_voice_mode_strips_markdown(supervisor_voice):
    messages = await _run(supervisor_voice, "listame mi stock", thread_id="test-voice")
    response = _final_assistant_text(messages)

    forbidden = ["**", "##", "* ", "- ", "_"]
    found = [c for c in forbidden if c in response]
    assert not found, (
        f"Voice mode should not contain markdown chars, found: {found}\nResponse: {response}"
    )


async def test_memory_persists_across_turns(supervisor):
    """Same thread_id → second turn should know context from the first."""
    thread = "test-memory"

    await _run(supervisor, "listame mi stock", thread)
    second = await _run(supervisor, "¿cuántos cafés tenía?", thread)
    response = _final_assistant_text(second).lower()

    # The mocked stock has 5 cafés. Should appear (in some form) when asked about it.
    assert "5" in response or "cinco" in response, (
        f"Second turn should reference café count from prior turn, got: {response}"
    )
