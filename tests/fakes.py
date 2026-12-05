"""Deterministic stand-ins for Gemini and EmbeddingGemma. Everything else in the AI tests is real."""
import json
import re
import zlib

from app.integrations.llm.base import LLMError, LLMMessage, LLMTurn, ToolCall

STOP = {"the", "a", "an", "of", "to", "is", "are", "we", "our", "do", "how", "what", "in", "and", "for", "on", "it",
        "with", "that", "this", "be", "by", "or", "at", "as", "i", "you", "should", "can"}


class FakeEmbedder:
    """Hashed bag-of-words into 768 dims, L2-normalised: texts sharing words are close in cosine space."""
    dimension = 768

    def __init__(self, fail: Exception | None = None):
        self.fail, self.document_calls, self.query_calls = fail, 0, 0

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * 768
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            if tok not in STOP:
                v[zlib.crc32(tok.encode()) % 768] += 1.0
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / n for x in v]

    async def embed_documents(self, texts, titles=None):
        if self.fail:
            raise self.fail
        self.document_calls += 1
        return [self._vec(t) for t in texts]

    async def embed_query(self, text):
        if self.fail:
            raise self.fail
        self.query_calls += 1
        return self._vec(text)


class RuleLLM:
    """Picks a tool from keywords in the user's message, then answers from the tool's real result."""
    RULES = [
        ("low", "get_low_stock_medicines", {}),
        ("expire", "get_expiring_medicines", {"days": 30}),
        ("valuation", "get_inventory_valuation", {}),
        ("sales", "analyze_sales_performance", {}),
        ("slow", "get_slow_moving_medicines", {"days": 60}),
        ("restock", "generate_restock_recommendation", {"cover_days": 7}),
        ("pending", "get_pending_purchase_orders", {}),
        ("compare branch", "compare_branch_performance", {}),
        ("policy", "search_knowledge_base", {"query": "return policy"}),
    ]

    def __init__(self):
        self.calls: list[dict] = []

    async def generate(self, system, messages: list[LLMMessage], tools):
        self.calls.append({"system": system, "messages": list(messages), "tools": [t.name for t in tools]})
        last = messages[-1]
        if last.role == "tool":
            body = json.dumps(last.tool_result)
            return LLMTurn(text=f"Result from {last.tool_name}: {body[:1500]}", tool_calls=[])
        text = (last.text or "").lower()
        for key, tool, args in self.RULES:
            if key in text:
                return LLMTurn(text=None, tool_calls=[ToolCall(name=tool, args=dict(args))])
        return LLMTurn(text="I can help with inventory questions.", tool_calls=[])


class ScriptedLLM:
    def __init__(self, turns):
        self.turns, self.calls = list(turns), []

    async def generate(self, system, messages, tools):
        self.calls.append({"system": system, "messages": list(messages), "tools": [t.name for t in tools]})
        t = self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]
        if isinstance(t, Exception):
            raise t
        return t


class FailingLLM:
    async def generate(self, system, messages, tools):
        raise LLMError("The AI service is temporarily unavailable. Please try again shortly.")
