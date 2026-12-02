"""Gemini AI chat client with streaming tool execution, strict tool honesty, and backup key failover."""

from datetime import datetime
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


def _part_has_function_call(part) -> bool:
    return getattr(part, "function_call", None) is not None


def _part_has_function_response(part) -> bool:
    return getattr(part, "function_response", None) is not None


def _function_response_name(part) -> Optional[str]:
    fr = getattr(part, "function_response", None)
    return getattr(fr, "name", None) if fr is not None else None


def _sanitize_history(types, history: list) -> list:
    """Ensure every function_response turn immediately follows a model turn with matching function_call."""
    cleaned: list = []
    pending_call_names: set[str] = set()

    for turn in history:
        role = getattr(turn, "role", None)
        parts = list(getattr(turn, "parts", None) or [])
        if not parts:
            continue

        has_calls = any(_part_has_function_call(p) for p in parts)
        has_resps = any(_part_has_function_response(p) for p in parts)

        if has_resps and not has_calls:
            valid_parts = []
            for p in parts:
                if _part_has_function_response(p):
                    name = _function_response_name(p)
                    if name and name in pending_call_names:
                        valid_parts.append(p)
                        pending_call_names.discard(name)
                else:
                    valid_parts.append(p)
            if valid_parts:
                cleaned.append(types.Content(role="user", parts=valid_parts))
            pending_call_names.clear()
            continue

        if has_calls:
            # Keep only function_call parts (and any thought_signature attached to them)
            call_parts = [p for p in parts if _part_has_function_call(p)]
            call_names = {
                getattr(getattr(p, "function_call", None), "name", None)
                for p in call_parts
            }
            call_names.discard(None)
            if call_parts:
                cleaned.append(types.Content(role="model", parts=call_parts))
                pending_call_names = call_names
            continue

        # Standard text turn: strip empty or thought-only parts
        text_parts = [
            p for p in parts
            if not getattr(p, "thought", False) and getattr(p, "text", None)
        ]
        if text_parts:
            pending_call_names.clear()
            # Merge consecutive turns of the same role to prevent role alternation errors
            if cleaned and getattr(cleaned[-1], "role", None) == role:
                prev_parts = list(getattr(cleaned[-1], "parts", None) or [])
                cleaned[-1] = types.Content(role=role, parts=[*prev_parts, *text_parts])
            else:
                cleaned.append(types.Content(role=role or "user", parts=text_parts))

    # If the last turn in history is an unanswered function_call, drop it!
    while cleaned and any(_part_has_function_call(p) for p in (getattr(cleaned[-1], "parts", None) or [])):
        cleaned.pop()

    return cleaned


def _trim_history_safely(types, history: list, max_turns: int) -> list:
    """Trim history to max_turns without splitting a function_call from its function_response."""
    sanitized = _sanitize_history(types, history)
    if len(sanitized) <= max_turns:
        return sanitized

    trimmed = sanitized[-max_turns:]
    while trimmed:
        first_parts = list(getattr(trimmed[0], "parts", None) or [])
        if any(_part_has_function_response(p) for p in first_parts):
            trimmed.pop(0)
        else:
            break

    return _sanitize_history(types, trimmed)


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
        now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
        time_rule = f"\n\nCURRENT REAL-WORLD DATE & TIME: {now_str}.\n- Always treat this date as today (do NOT assume it is 2025). Use web search when asked about recent or upcoming releases."
        base_prompt = base_prompt + time_rule
        strict_tool_rule = (
            "\n\nSTRICT TOOL EXECUTION RULE:\n"
            "- When the user asks to create/edit a Google Doc or Sheet, check the screen, search the web, "
            "or control Spotify/YouTube/Calendar/Gmail/Drive, you MUST actually call the corresponding tool function first.\n"
            "- NEVER claim or pretend you created a file or completed an action unless the tool actually executed "
            "and returned a result starting with 'SUCCESS:'.\n"
            "- If a tool returns 'ERROR:', tell the user honestly that it failed and briefly state the exact reason."
        )
        speech_rule = (
            "\n\nVOICE & PRONUNCIATION RULE:\n"
            "- Speak naturally in Egyptian Arabic mixed with normal English words and tech/gaming terms as appropriate. "
            "- Avoid markdown symbols, asterisks, bullet points, or raw URLs because your replies are read aloud."
        )
        full_prompt = base_prompt + strict_tool_rule + speech_rule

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

        self._history = _trim_history_safely(types, self._history, self.MAX_HISTORY_TURNS)
        user_turn = types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)],
        )
        gen_config = self._build_gen_config(types)
        last_error: Optional[Exception] = None

        for key in self._api_keys:
            yielded_any = False
            candidate_history = _sanitize_history(types, [*self._history, user_turn])
            collected_parts: list[str] = []

            try:
                client = self._get_client(genai, key)

                for _round in range(self.MAX_TOOL_ROUNDS):
                    round_call_parts: list = []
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

                        piece = _extract_text_from_parts(parts)
                        if piece:
                            yielded_any = True
                            collected_parts.append(piece)
                            yield piece

                        for p in parts:
                            if _part_has_function_call(p):
                                round_call_parts.append(p)
                                round_calls.append(p.function_call)

                    if round_calls:
                        candidate_history.append(types.Content(role="model", parts=round_call_parts))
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
                # Store clean (user -> model) turns only so stale function_call parts never corrupt future turns
                clean_prev = [
                    t for t in self._history
                    if not any(_part_has_function_call(p) or _part_has_function_response(p) for p in (getattr(t, "parts", None) or []))
                ]
                self._history = _trim_history_safely(
                    types,
                    [*clean_prev, user_turn, model_turn],
                    self.MAX_HISTORY_TURNS,
                )
                return
            except Exception as error:
                last_error = error
                err_str = str(error)
                if "400" in err_str and "function call" in err_str.lower() and self._history:
                    self._history.clear()
                    candidate_history = [user_turn]
                    try:
                        client = self._get_client(genai, key)
                        retry_parts: list[str] = []
                        for _r in range(self.MAX_TOOL_ROUNDS):
                            r_call_parts: list = []
                            r_calls: list = []
                            for chunk in client.models.generate_content_stream(
                                model=self.model,
                                contents=candidate_history,
                                config=gen_config,
                            ):
                                parts = _extract_parts_from_response(chunk)
                                if not parts:
                                    continue
                                piece = _extract_text_from_parts(parts)
                                if piece:
                                    yielded_any = True
                                    retry_parts.append(piece)
                                    yield piece
                                for p in parts:
                                    if _part_has_function_call(p):
                                        r_call_parts.append(p)
                                        r_calls.append(p.function_call)
                            if r_calls:
                                candidate_history.append(types.Content(role="model", parts=r_call_parts))
                                candidate_history.append(self._execute_function_calls(types, r_calls))
                                continue
                            break
                        final_retry = "".join(retry_parts).strip()
                        if final_retry:
                            self._history = [
                                user_turn,
                                types.Content(role="model", parts=[types.Part.from_text(text=final_retry)]),
                            ]
                            return
                    except Exception as retry_err:
                        last_error = retry_err
                if yielded_any:
                    raise AIError(str(error)) from error
                continue

        raise AIError(str(last_error))


GeminiClient = GeminiChat




