"""LLM providers behind one small interface, so the chat layer doesn't care which is used.

    provider.generate(system, history, tools, allow_tools) -> Turn

`history` is provider-neutral:
    {"role": "user", "text": str}
    {"role": "assistant", "text": str, "tool_calls": [ToolCall], "raw": <native>, "provider": name,
     "model": the model that produced it}
    {"role": "tool", "results": [(ToolCall, dict)]}

An assistant turn keeps the provider's own response object in `raw`, and the same provider
replays it unchanged. Both APIs want their tool-call turns (with thought signatures / thinking
blocks) passed back as they came; rebuilding them from text would lose that.

Providers:
    gemini     google-genai SDK, model from GEMINI_MODEL (default below), falling back to
               GEMINI_FALLBACK_MODELS when it's overloaded
    anthropic  anthropic SDK, model from ANTHROPIC_MODEL (default below)
    fake       deterministic, no network: for tests and the Playwright run
"""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

GEMINI_DEFAULT_MODEL = "gemini-3.5-flash"   # newest Flash that answered on the free tier
ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"
BUSY_MESSAGE = "Advisor is busy, try again in a minute."


class LLMError(Exception):
    """The provider failed (bad key, bad request, network)."""


class LLMBusy(LLMError):
    """Rate limited or overloaded: worth retrying later."""


class LLMNotConfigured(LLMError):
    """No key for the selected provider."""


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON schema for the arguments (an object)


@dataclass
class ToolCall:
    name: str
    args: dict
    id: str | None = None


@dataclass
class Turn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None
    model: str | None = None  # the model that answered (may be a fallback)


class Provider(Protocol):
    name: str
    model: str

    def generate(self, system: str, history: list[dict], tools: list[ToolSpec],
                 allow_tools: bool = True) -> Turn: ...


def _result_dict(r) -> dict:
    return r if isinstance(r, dict) else {"result": r}


# --------------------------------------------------------------------------- Gemini
class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str = "", fallbacks: list[str] | tuple = ()):
        from google import genai  # imported lazily: only needed when chat is used
        self.model = model or GEMINI_DEFAULT_MODEL
        self.fallbacks = [m for m in dict.fromkeys(fallbacks) if m and m != self.model]
        self.client = genai.Client(api_key=api_key)

    def models_for(self, history: list[dict]) -> list[str]:
        """Models to try, in order. Once a question has a Gemini tool-call turn, its follow-up
        stays on the model that made it: the replayed turn carries that model's thought
        signatures, which another model may reject."""
        for h in history:
            if h["role"] == "assistant" and h.get("provider") == "gemini" and h.get("model"):
                return [h["model"]]
        return [self.model, *self.fallbacks]

    @staticmethod
    def contents(history: list[dict]) -> list:
        from google.genai import types
        out = []
        for h in history:
            if h["role"] == "user":
                out.append(types.Content(role="user", parts=[types.Part(text=h["text"])]))
            elif h["role"] == "assistant":
                if h.get("provider") == "gemini" and h.get("raw") is not None:
                    out.append(h["raw"])
                else:
                    out.append(types.Content(role="model",
                                             parts=[types.Part(text=h.get("text") or "")]))
            elif h["role"] == "tool":
                out.append(types.Content(role="user", parts=[
                    types.Part.from_function_response(name=c.name, response=_result_dict(r),
                                                      id=c.id)
                    for c, r in h["results"]]))
        return out

    def generate(self, system, history, tools, allow_tools=True) -> Turn:
        from google.genai import errors, types
        decls = [types.FunctionDeclaration(name=t.name, description=t.description,
                                           parameters_json_schema=t.parameters) for t in tools]
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=decls)] if decls else None,
            tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode="AUTO" if allow_tools else "NONE")) if decls else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.2,
        )
        contents = self.contents(history)
        models = self.models_for(history)
        for i, model in enumerate(models):
            try:
                resp = self.client.models.generate_content(model=model, contents=contents,
                                                           config=config)
                break
            except errors.APIError as e:
                if e.code in (429, 503):  # rate limited / overloaded: next model, else busy
                    if i + 1 < len(models):
                        continue
                    raise LLMBusy(BUSY_MESSAGE) from e
                raise LLMError(f"Gemini error {e.code}: {e.message}") from e
            except Exception as e:  # network
                raise LLMError(f"Gemini request failed: {e}") from e
        if not resp.candidates or resp.candidates[0].content is None:
            return Turn(text="", model=model)
        content = resp.candidates[0].content
        parts = content.parts or []
        text = "".join(p.text for p in parts if p.text and not getattr(p, "thought", False))
        calls = [ToolCall(p.function_call.name, dict(p.function_call.args or {}),
                          p.function_call.id) for p in parts if p.function_call]
        return Turn(text=text.strip(), tool_calls=calls, raw=content, model=model)


# --------------------------------------------------------------------------- Claude
class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str = ""):
        import anthropic
        self.model = model or ANTHROPIC_DEFAULT_MODEL
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=1, timeout=60.0)

    @staticmethod
    def messages(history: list[dict]) -> list[dict]:
        out = []
        for h in history:
            if h["role"] == "user":
                out.append({"role": "user", "content": h["text"]})
            elif h["role"] == "assistant":
                if h.get("provider") == "anthropic" and h.get("raw") is not None:
                    out.append({"role": "assistant", "content": h["raw"]})  # unchanged
                else:
                    out.append({"role": "assistant", "content": h.get("text") or "..."})
            elif h["role"] == "tool":
                # Every tool_use needs a tool_result, all in one user message.
                out.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": c.id,
                     "content": json.dumps(_result_dict(r), default=str),
                     "is_error": "error" in _result_dict(r)}
                    for c, r in h["results"]]})
        return out

    def generate(self, system, history, tools, allow_tools=True) -> Turn:
        import anthropic
        try:
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=4096,
                system=system,
                messages=self.messages(history),
                tools=[{"name": t.name, "description": t.description,
                        "input_schema": t.parameters} for t in tools],
                # Forced tool use isn't supported on current models; "none" makes the
                # second call answer in text.
                tool_choice={"type": "auto" if allow_tools else "none"},
                output_config={"effort": "low"},  # short chat answers over cached numbers
                # If a safety classifier declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.RateLimitError as e:
            raise LLMBusy(BUSY_MESSAGE) from e
        except anthropic.AuthenticationError as e:
            raise LLMError("the Claude API key was rejected") from e
        except anthropic.APIStatusError as e:
            if e.status_code in (503, 529):  # overloaded
                raise LLMBusy(BUSY_MESSAGE) from e
            raise LLMError(f"Claude error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError(f"Claude request failed: {e}") from e
        if resp.stop_reason == "refusal":
            return Turn(text="Sorry, I can't help with that one.")
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(b.name, dict(b.input or {}), b.id)
                 for b in resp.content if b.type == "tool_use"]
        return Turn(text=text.strip(), tool_calls=calls, raw=resp.content)


# --------------------------------------------------------------------------- fake
FAKE_ROUTES = [  # keyword in the question -> tool call
    (("trade",), "get_recommendations", {"section": "trades"}),
    (("ir", "injur", "stash"), "get_recommendations", {"section": "ir"}),
    (("waiver", "pick up", "pickup", "add", "drop", "stream"), "get_recommendations",
     {"section": "waivers"}),
    (("start", "sit", "lineup", "bench"), "get_recommendations", {"section": "start_sit"}),
    (("odds", "playoff", "title", "champ"), "get_playoff_odds", {}),
]


class FakeProvider:
    """Deterministic stand-in: picks a tool by keyword, then summarizes its result.
    Lets tests and the Playwright run exercise the whole chat path without a network."""

    name = "fake"
    model = "fake-advisor"

    def __init__(self):
        self.calls = 0

    def generate(self, system, history, tools, allow_tools=True) -> Turn:
        self.calls += 1
        last = history[-1]
        if last["role"] == "tool":
            return Turn(text="[fake advisor] " + " ".join(
                fake_summary(c.name, r) for c, r in last["results"]))
        q = last.get("text", "").lower()
        words = set(q.replace("?", " ").replace(",", " ").split())
        if allow_tools:
            for keys, tool, args in FAKE_ROUTES:
                if any((k in words) if len(k) <= 3 else (k in q) for k in keys):
                    return Turn(text="", tool_calls=[ToolCall(tool, dict(args), "fake-1")])
        return Turn(text="[fake advisor] Ask me about start/sit, waivers, IR stashes, "
                         "trades or playoff odds.")


def fake_summary(tool: str, r: dict) -> str:
    if "error" in r:
        return f"Error: {r['error']}"
    if tool == "get_playoff_odds":
        me = next((t for t in r.get("teams", []) if t.get("mine")), None)
        return (f"{me['team']}: playoffs {me['playoff']}, title {me['title']}."
                if me else "No odds.")
    if "start_sit" in r:
        swaps = r["start_sit"].get("swaps") or []
        return ("; ".join(f"Start {s['start']} over {s['bench']} ({s['gain']})"
                          for s in swaps) or "Your lineup is already the best one.") + "."
    if "waivers" in r:
        w = r["waivers"]
        return (f"Add {w[0]['add']}, {w[0]['room']} (title odds {w[0]['title_odds']})."
                if w else "No waiver adds help right now.")
    if "ir" in r:
        s = r["ir"].get("stashes") or []
        return f"Stash {s[0]['player']} ({s[0]['if_he_returns']})." if s else "No IR stash."
    if "trades" in r:
        t = r["trades"].get("two_team") or []
        return f"Trade idea: {t[0]['summary']}." if t else "No trade ideas."
    return "Done."


def get_provider(settings) -> Provider:
    kind = (settings.llm_provider or "gemini").lower()
    if kind == "fake":
        return FakeProvider()
    if kind == "gemini":
        if not settings.gemini_api_key:
            raise LLMNotConfigured("Chat isn't set up: add GEMINI_API_KEY to .env.")
        fallbacks = [m.strip() for m in settings.gemini_fallback_models.split(",")]
        return GeminiProvider(settings.gemini_api_key, settings.gemini_model, fallbacks)
    if kind == "anthropic":
        if not settings.anthropic_api_key:
            raise LLMNotConfigured("Chat isn't set up: add ANTHROPIC_API_KEY to .env.")
        return AnthropicProvider(settings.anthropic_api_key, settings.anthropic_model)
    raise LLMNotConfigured(f"unknown LLM_PROVIDER {settings.llm_provider!r}")
