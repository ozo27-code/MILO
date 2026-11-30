"""Gemini AI chat client with streaming tool execution, strict tool honesty, and backup key failover."""

from typing import Iterator, Optional

from ..core import config
from . import tools as tools_module
from .tools import DEFAULT_TOOLS


class AIError(Exception):
    """Raised when all configured Gemini API keys fail."""


def _extract_parts_from_response(response) -> list:
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None)
        if parts:
            return list(parts)
    return []


def _extract_text_from_parts(parts: list) -> str:
    texts: list[str] = []
    for part in parts:
        if getattr(part, "thought", False):
            continue
        txt = getattr(part, "text", None)
        if txt:
            texts.append(txt)
    return "".join(texts)


def _extract_function_calls(parts: list) -> list:
    calls: list = []
    for part in parts:
        fc = getattr(part, "function_call", None)
        if fc is not None:
            calls.append(fc)
    return calls


class GeminiChat:
    MAX_HISTORY_TURNS = 24
    MAX_TOOL_ROUNDS = 5

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        system_prompt: Optional[str] = None,
        tools: Optional[list] = None,
        memory=None,
        backup_api_key: Optional[str] = None,
        **kwargs,
    ):
        if api_key is not None and not isinstance(api_key, str):
            memory = api_key
            api_key = None

        self.model = (model or config.GEMINI_MODEL).strip()
        self.system_prompt = system_prompt
        self.tools = tools if tools is not None else DEFAULT_TOOLS
        self.memory = memory

        raw_keys = [
            (api_key or config.GEMINI_API_KEY or "").strip(),
            (backup_api_key or getattr(config, "GEMINI_BACKUP_API_KEY", "") or "").strip(),
            (getattr(config, "GEMINI_TTS_BACKUP_API_KEY", "") or "").strip(),
        ]
        self._api_keys: list[str] = []
        for k in raw_keys:
            if k and k not in self._api_keys:
                self._api_keys.append(k)

        self._clients: dict[str, object] = {}
        self._history: list[object] = []

    @property
    def available(self) -> bool:
        return len(self._api_keys) > 0

    @property
    def key_count(self) -> int:
        return len(self._api_keys)

    def reset(self) -> None:
        """Clear current chat history while keeping saved long-term memory facts."""
        self._history.clear()

    clear = reset

    def _tool_map(self) -> dict[str, object]:
        return {fn.__name__: fn for fn in (self.tools or []) if callable(fn)}

    def _execute_function_calls(self, types, function_calls: list):
        """Run requested Python tool functions, log their output, and return function_response parts."""
        tool_map = self._tool_map()
        response_parts = []
        for fc in function_calls:
            fn_name = getattr(fc, "name", "") or ""
            raw_args = getattr(fc, "args", None)
            fn_args = dict(raw_args) if raw_args else {}
            tool_fn = tool_map.get(fn_name)

            if tool_fn is None:
                result_text = f"ERROR: Tool '{fn_name}' is not available."
            else:
                try:
                    result_text = str(tool_fn(**fn_args))
                except Exception as error:
                    result_text = f"ERROR executing '{fn_name}': {error}"

            print(f"\n[TOOL] {fn_name} -> {result_text}")

            response_parts.append(
                types.Part.from_function_response(
                    name=fn_name,
                    response={"result": result_text},
                )
            )
        return types.Content(role="user", parts=response_parts)

    def _build_system_instruction(self) -> str:
        base_prompt = self.system_prompt or config.AI_SYSTEM_PROMPT
        strict_tool_rule = (
            "\n\nSTRICT TOOL EXECUTION RULE:\n"
            "- When the user asks to create/edit a Google Doc or Sheet, check the screen, search the web, "
            "or control Spotify/YouTube/Calendar/Gmail/Drive, you MUST actually call the corresponding tool function first.\n"
            "- NEVER claim or pretend you created a file or completed an action unless the tool actually executed "
            "and returned a result starting with 'SUCCESS:'.\n"
            "- If a tool returns 'ERROR:', tell the user honestly that it failed and briefly state the exact reason."
        )
        full_prompt = base_prompt + strict_tool_rule

        mem = self.memory if self.memory is not None else getattr(tools_module, "_memory_store", None)
        if mem is not None:
            get_facts = getattr(mem, "get_facts", None)
            if callable(get_facts):
                try:
                    facts = get_facts() or []
                    if facts:
                        facts_block = "\n".join(f"- {f}" for f in facts)
                        return f"{full_prompt}\n\nSAVED USER MEMORY FACTS:\n{facts_block}"
                except Exception:
                    pass
        return full_prompt

    def _build_gen_config(self, types):
        kwargs = {
            "system_instruction": self._build_system_instruction(),
            "tools": self.tools,
            "temperature": 0.7,
        }
        afc_cls = getattr(types, "AutomaticFunctionCallingConfig", None)
        if afc_cls is not None:
            kwargs["automatic_function_calling"] = afc_cls(disable=True)
        return types.GenerateContentConfig(**kwargs)

    def _get_client(self, genai_module, key: str):
        client = self._clients.get(key)
        if client is None:
            client = genai_module.Client(api_key=key)
            self._clients[key] = client
        return client

    def ask(self, prompt: str) -> str:
        """Send a user message to Gemini, executing tools and failing over to backup key if needed."""
        return "".join(self.ask_stream(prompt)).strip()

    def ask_stream(self, prompt: str) -> Iterator[str]:
        """Stream response chunks from Gemini, executing tool calls and failing over to backup key."""
        if not self.available:
            raise AIError("No GEMINI_API_KEY configured in .env.")

        try:
            from google import genai
            from google.genai import types
        except ImportError as error:
            raise AIError("Missing google-genai package. Run: pip install google-genai") from error

        user_turn = types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)],
        )
        gen_config = self._build_gen_config(types)
        last_error: Optional[Exception] = None

        for key in self._api_keys:
            yielded_any = False
            candidate_history = [*self._history, user_turn]
            collected_parts: list[str] = []

            try:
                client = self._get_client(genai, key)

                for _round in range(self.MAX_TOOL_ROUNDS):
                    round_parts: list = []
                    round_calls: list = []

                    stream = client.models.generate_content_stream(
                        model=self.model,
                        contents=candidate_history,
                        config=gen_config,
                    )
                    for chunk in stream:
                        parts = _extract_parts_from_response(chunk)
                        if not parts:
                            continue
                        round_parts.extend(parts)

                        piece = _extract_text_from_parts(parts)
                        if piece:
                            yielded_any = True
                            collected_parts.append(piece)
                            yield piece

                        calls = _extract_function_calls(parts)
                        if calls:
                            round_calls.extend(calls)

                    if round_calls:
                        candidate_history.append(types.Content(role="model", parts=round_parts))
                        fn_response_turn = self._execute_function_calls(types, round_calls)
                        candidate_history.append(fn_response_turn)
                        continue

                    break

                full_reply = "".join(collected_parts).strip()
                if not full_reply:
                    raise AIError("Gemini returned an empty response.")

                model_turn = types.Content(
                    role="model",
                    parts=[types.Part.from_text(text=full_reply)],
                )
                self._history = [*candidate_history, model_turn][-self.MAX_HISTORY_TURNS :]
                return
            except Exception as error:
                last_error = error
                if yielded_any:
                    raise AIError(str(error)) from error
                continue

        raise AIError(str(last_error))


GeminiClient = GeminiChat