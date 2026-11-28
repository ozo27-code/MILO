"""Talks to the Gemini API with low-latency streaming and persistent memory."""

from typing import Callable, Iterator, Optional


class AIError(Exception):
    """Raised when the AI could not answer. The message is safe to show to the user."""


class GeminiChat:
    def __init__(
        self,
        api_key: str,
        model: str,
        system_prompt: str,
        client=None,
        tools: Optional[list[Callable]] = None,
        memory=None,
    ):
        self.api_key = api_key
        self.model = model
        self.system_prompt = system_prompt
        self._client = client
        self.tools = tools
        self.memory = memory
        self._chat = None

    @property
    def available(self) -> bool:
        return self._client is not None or bool(self.api_key)

    def reset(self) -> None:
        """Forget the current chat buffer while preserving permanent user facts."""
        self._chat = None
        if self.memory is not None:
            self.memory.clear_history()

    def ask(self, text: str) -> str:
        if not self.available:
            raise AIError("no API key (add GEMINI_API_KEY to your .env file)")
        try:
            response = self._get_chat().send_message(text)
        except AIError:
            raise
        except Exception as error:
            raise AIError(self._explain(error)) from error

        reply = (response.text or "").strip()
        if not reply:
            raise AIError("the AI returned an empty answer (it may have been blocked)")
        if self.memory is not None:
            self.memory.append_turn(text, reply)
        return reply

    def ask_stream(self, text: str) -> Iterator[str]:
        """Stream text chunks as Gemini generates them and persist the completed turn."""
        if not self.available:
            raise AIError("no API key (add GEMINI_API_KEY to your .env file)")
        try:
            stream = self._get_chat().send_message_stream(text)
            chunks: list[str] = []
            for chunk in stream:
                piece = getattr(chunk, "text", None)
                if piece:
                    chunks.append(piece)
                    yield piece
            full_reply = "".join(chunks).strip()
            if not full_reply:
                raise AIError("the AI returned an empty answer (it may have been blocked)")
            if self.memory is not None:
                self.memory.append_turn(text, full_reply)
        except AIError:
            raise
        except Exception as error:
            raise AIError(self._explain(error)) from error

    def _effective_system_prompt(self) -> str:
        if self.memory is None:
            return self.system_prompt
        context_block = self.memory.build_context_block()
        if not context_block:
            return self.system_prompt
        return f"{self.system_prompt}\n\n{context_block}"

    def _get_chat(self):
        if self._chat is None:
            is_real_client = self._client is None
            if is_real_client:
                try:
                    from google import genai
                except ImportError as error:
                    raise AIError(
                        "the 'google-genai' package is not installed "
                        "(run: pip install google-genai)") from error
                self._client = genai.Client(api_key=self.api_key)

            chat_config: dict = {"system_instruction": self._effective_system_prompt()}
            if self.tools:
                chat_config["tools"] = self.tools

            if is_real_client and "2.5" in self.model:
                fast_config = {**chat_config, "thinking_config": {"thinking_budget": 0}}
                try:
                    self._chat = self._client.chats.create(
                        model=self.model, config=fast_config)
                    return self._chat
                except Exception:
                    pass

            self._chat = self._client.chats.create(
                model=self.model, config=chat_config)
        return self._chat

    def _explain(self, error: Exception) -> str:
        message = str(error)
        upper = message.upper()
        if "429" in message or "RESOURCE_EXHAUSTED" in upper:
            return "rate limit reached. Wait a minute and try again (free tier limits are low)."
        if "404" in message or "NOT_FOUND" in upper:
            return (f"model '{self.model}' was not found. "
                    "Run: python -m backend.integrations.list_models")
        if ("API KEY" in upper or "API_KEY" in upper or "401" in message
                or "403" in message or "PERMISSION_DENIED" in upper):
            return "the API key was rejected. Check GEMINI_API_KEY in your .env file."
        return message[:200] or error.__class__.__name__