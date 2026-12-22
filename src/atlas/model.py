import os
from urllib.parse import urlsplit

import httpx2
from collections.abc import Callable

from openai import OpenAI, omit
from openai.types.chat import (
    ChatCompletionMessage,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

def required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Set {name} to use this provider.")
    return value

def validate_endpoint(base_url: str) -> None:
    parts = urlsplit(base_url)
    if not parts.hostname or parts.username is not None or parts.password is not None or parts.fragment:
        raise ValueError("Set a valid model URL without embedded credentials.")
    if parts.hostname in {"localhost", "127.0.0.1", "::1"}:
        if parts.scheme in {"http", "https"}:
            return
    if parts.scheme != "https":
        raise ValueError("Remote model endpoints require HTTPS.")
    if os.getenv("ATLAS_ALLOW_REMOTE_MODEL") != "1":
        raise ValueError(
            "Remote model access is disabled. Configure a local llama.cpp endpoint "
            "or set ATLAS_ALLOW_REMOTE_MODEL=1 for a trusted HTTPS endpoint."
        )


class ChatModel:
    @classmethod
    def from_env(cls):
        if any(name in os.environ for name in (
            "ATLAS_BASE_URL", "ATLAS_MODEL", "ATLAS_API_KEY", "ATLAS_PROVIDER",
        )):
            return cls(
                "compatible", required_env("ATLAS_MODEL"),
                base_url=os.getenv("ATLAS_BASE_URL") or "http://127.0.0.1:8080/v1",
                api_key=os.getenv("ATLAS_API_KEY") or None,
                provider_name=os.getenv("ATLAS_PROVIDER") or "OpenAI-compatible",
            )
        if os.getenv("AZURE_OPENAI_DEPLOYMENT"):
            return cls("azure", required_env("AZURE_OPENAI_DEPLOYMENT"))
        raise ValueError("Set ATLAS_BASE_URL and ATLAS_MODEL in your environment or .env.")

    def __init__(
        self, provider: str, model: str, *, base_url: str | None = None,
        api_key: str | None = None, provider_name: str | None = None,
    ) -> None:
        self.provider = provider
        self.model = model

        self.provider_name = provider_name or {
            "azure": "Azure OpenAI",
            "openai": "OpenAI",
            "compatible": "OpenAI-compatible",
        }.get(provider, provider)
        self.request_headers = {}
        if provider == "compatible":
            if not base_url:
                raise ValueError("Set ATLAS_BASE_URL to use this provider.")
            if api_key is None:
                api_key = "unused"
                self.request_headers["Authorization"] = omit
        elif provider == "llama.cpp":
            base_url = os.getenv(
                "LLAMA_CPP_BASE_URL", "http://127.0.0.1:8080/v1"
            )
            api_key = os.getenv("LLAMA_CPP_API_KEY", "local")
        elif provider == "openai":
            base_url = "https://api.openai.com/v1"
            api_key = required_env("OPENAI_API_KEY")
        elif provider == "azure":
            base_url = required_env("AZURE_OPENAI_BASE_URL")
            api_key = required_env("AZURE_OPENAI_API_KEY")
        else:
            raise ValueError(f"Unknown Provider {provider!r}.")
        validate_endpoint(base_url)
        self.client = OpenAI(
            base_url = base_url,
            api_key = api_key,
            timeout = 120.0,
            http_client=httpx2.Client(timeout=120.0, trust_env=False, follow_redirects=False),
        )

    def reply(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam],
    ) -> ChatCompletionMessage:
        request = self.client.chat.completions
        if tools:
            response = request.create(
                model=self.model, messages=messages, tools=tools, extra_headers=self.request_headers,
            )
        else:
            response = request.create(
                model=self.model, messages=messages, extra_headers=self.request_headers,
            )
        return response.choices[0].message


    def stream_reply(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam],
        on_text: Callable[[str], None],
    ) -> ChatCompletionMessage:
        options = {"tools": tools} if tools else {}
        content = []
        calls = {}

        with self.client.chat.completions.create(
            model=self.model, messages=messages, stream=True, extra_headers=self.request_headers, **options,
        ) as stream:
            for chunk in stream:
                for choice in chunk.choices:
                    if choice.index != 0:
                        continue
                    delta = choice.delta
                    if delta.content:
                        content.append(delta.content)
                        on_text(delta.content)
                    for part in delta.tool_calls or []:
                        call = calls.setdefault(part.index, {
                            "id": "", "type": "function",
                            "function": {"name": "", "arguments": ""},
                        })
                        if part.id:
                            call["id"] = part.id
                        if part.function:
                            call["function"]["name"] += part.function.name or ""
                            call["function"]["arguments"] += part.function.arguments or ""

        return ChatCompletionMessage.model_validate({
            "role": "assistant",
            "content": "".join(content) or None,
            "tool_calls": [calls[index] for index in sorted(calls)] or None,
        })
