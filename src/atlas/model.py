import os
from collections.abc import Callable

from openai import OpenAI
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

class ChatModel:
    def __init__(self, provider:str, model:str) -> None:
        self.provider = provider
        self.model = model

        if provider == "llama.cpp":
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
        self.client = OpenAI(
            base_url = base_url,
            api_key = api_key,
            timeout = 120.0,
        )

    def reply(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam],
    ) -> ChatCompletionMessage:
        request = self.client.chat.completions
        if tools:
            response = request.create(
                model=self.model, messages=messages, tools=tools
            )
        else:
            response = request.create(model=self.model, messages=messages)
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
            model=self.model, messages=messages, stream=True, **options,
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
