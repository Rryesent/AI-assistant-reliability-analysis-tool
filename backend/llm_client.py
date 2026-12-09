from dataclasses import dataclass
from typing import Protocol

from openai import APIError, APITimeoutError, OpenAI

from .config import Settings


class ModelUnavailable(Exception):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: str


class ModelClient(Protocol):
    def select(self, messages: list[dict], tools: list[dict]) -> list[ToolCall]: ...


class OpenAIChat:
    def __init__(self, settings: Settings, client: OpenAI | None = None):
        self.settings = settings
        self.client = client
        if client is None and settings.llm_api_key:
            self.client = OpenAI(
                api_key=settings.llm_api_key.get_secret_value(),
                base_url=str(settings.llm_base_url),
                timeout=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )

    def close(self) -> None:
        if self.client is not None:
            self.client.close()

    def select(self, messages: list[dict], tools: list[dict]) -> list[ToolCall]:
        if self.client is None:
            raise ModelUnavailable("missing_api_key", "Configure the language model API key on the backend.")
        options = {}
        if self.settings.llm_base_url.host == "api.deepseek.com":
            options["extra_body"] = {"thinking": {"type": "disabled"}}
        try:
            answer = self.client.chat.completions.create(
                model=self.settings.llm_model, messages=messages, tools=tools,
                tool_choice="auto", max_tokens=1400, **options,
            )
        except APITimeoutError as exc:
            raise ModelUnavailable("model_timeout", "The language model request timed out.") from exc
        except APIError as exc:
            raise ModelUnavailable("model_unavailable", "The language model service is unavailable.") from exc
        except (ValueError, TypeError) as exc:
            raise ModelUnavailable("invalid_model_response", "The language model returned an unusable response.") from exc
        try:
            choice = answer.choices[0]
            if choice.finish_reason not in ("stop", "tool_calls"):
                raise ValueError
            calls = []
            for call in choice.message.tool_calls or []:
                if call.type != "function":
                    raise ValueError
                calls.append(ToolCall(call.function.name, call.function.arguments))
            return calls
        except (AttributeError, IndexError, TypeError, ValueError) as exc:
            raise ModelUnavailable("invalid_model_response", "The language model returned an unusable response.") from exc
