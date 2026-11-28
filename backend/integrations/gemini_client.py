"""Talks to the Gemini API. The rest of MILO only uses GeminiChat.ask()."""

from typing import Callable, Optional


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
    ):
        self.api_key = api_key
        self.model = model
        self.system_prompt = system_prompt
        self._client = client  # a ready client can be injected (used by the tests)
        self.tools = tools
        self._chat = None      # the SDK chat object keeps the conversation history

    @property
    def available(self) -> bool:
        return self._client is not None or bool(self.api_key)

    def reset(self) -> None:
        """Forget the conversation so far."""
        self._chat = None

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
        return reply

    def _get_chat(self):
        if self._chat is None:
            if self._client is None:
                try:
                    from google import genai
                except ImportError as error:
                    raise AIError(
                        "the 'google-genai' package is not installed "
                        "(run: pip install google-genai)") from error
                self._client = genai.Client(api_key=self.api_key)

            chat_config = {"system_instruction": self.system_prompt}
            if self.tools:
                chat_config["tools"] = self.tools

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