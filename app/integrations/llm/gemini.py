import logging

from google import genai
from google.genai import types

from app.integrations.llm.base import LLMError, LLMMessage, LLMTurn, ToolCall, ToolSpec

logger = logging.getLogger(__name__)


def clean_schema(schema: dict) -> dict:
    """Make a pydantic JSON schema friendly for Gemini: inline $refs, drop titles, collapse Optional[...]."""
    defs = schema.get("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].split("/")[-1]])
            if "anyOf" in node:
                options = [o for o in node["anyOf"] if o.get("type") != "null"]
                merged = {k: v for k, v in node.items() if k != "anyOf"}
                if len(options) == 1:
                    return walk({**options[0], **merged})
                return walk({**options[0], **merged}) if options else merged
            return {k: walk(v) for k, v in node.items() if k not in ("title", "$defs", "default")}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


def to_contents(messages: list[LLMMessage]) -> list[types.Content]:
    contents: list[types.Content] = []
    for m in messages:
        if m.role == "user":
            contents.append(types.Content(role="user", parts=[types.Part(text=m.text or "")]))
        elif m.role == "assistant":
            if isinstance(m.raw, types.Content):  # keeps thought signatures intact within a tool loop
                contents.append(m.raw)
            elif m.tool_calls:
                contents.append(types.Content(role="model", parts=[
                    types.Part(function_call=types.FunctionCall(name=c.name, args=c.args)) for c in m.tool_calls]))
            else:
                contents.append(types.Content(role="model", parts=[types.Part(text=m.text or "")]))
        elif m.role == "tool":
            part = types.Part.from_function_response(name=m.tool_name or "tool", response={"result": m.tool_result})
            if contents and contents[-1].role == "user" and contents[-1].parts and \
                    contents[-1].parts[0].function_response is not None:
                contents[-1].parts.append(part)  # parallel tool results share one user turn
            else:
                contents.append(types.Content(role="user", parts=[part]))
    return contents


def parse_response(resp) -> LLMTurn:
    candidates = getattr(resp, "candidates", None) or []
    if not candidates or candidates[0].content is None or not candidates[0].content.parts:
        reason = getattr(candidates[0], "finish_reason", None) if candidates else None
        raise LLMError(f"The AI model returned no answer{f' ({reason})' if reason else ''}. Please rephrase and try again.")
    content = candidates[0].content
    texts, calls = [], []
    for part in content.parts:
        if part.function_call:
            calls.append(ToolCall(name=part.function_call.name, args=dict(part.function_call.args or {}),
                                  id=getattr(part.function_call, "id", None)))
        elif part.text and not getattr(part, "thought", False):
            texts.append(part.text)
    return LLMTurn(text="".join(texts).strip() or None, tool_calls=calls, raw=content)


class GeminiClient:
    def __init__(self, api_key: str, model: str):
        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMTurn:
        declarations = [types.FunctionDeclaration(name=t.name, description=t.description,
                                                  parameters_json_schema=clean_schema(t.parameters)) for t in tools]
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0.2,
            tools=[types.Tool(function_declarations=declarations)] if declarations else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        try:
            resp = await self._client.aio.models.generate_content(
                model=self._model, contents=to_contents(messages), config=config)
        except Exception as exc:  # network, quota, auth... never leak details or keys
            logger.exception("Gemini request failed")
            raise LLMError("The AI service is temporarily unavailable. Please try again shortly.") from exc
        return parse_response(resp)
