"""Provider-neutral LLM types. The agent only talks to this interface."""
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON Schema (object)


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    id: str | None = None


@dataclass
class LLMMessage:
    role: str  # user | assistant | tool
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)  # assistant -> tools
    tool_name: str | None = None  # tool results
    tool_result: dict | None = None
    raw: Any = None  # provider-native object, preserved within a turn (e.g. thought signatures)


@dataclass
class LLMTurn:
    text: str | None
    tool_calls: list[ToolCall]
    raw: Any = None


class LLMError(Exception):
    """Raised for any provider failure. Message is safe to show to users."""


class LLMClient(Protocol):
    async def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMTurn: ...


class EmbeddingClient(Protocol):
    dimension: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...
