import json
from dataclasses import dataclass
from typing import Callable

from atlas.prompt import build_system_prompt


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    properties: dict
    required: tuple[str, ...]
    handler: Callable

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name, "description": self.description,
                "parameters": {
                    "type": "object", "properties": self.properties,
                    "required": list(self.required), "additionalProperties": False,
                },
            },
        }

    def invoke(self, arguments):
        args = json.loads(arguments)
        if not isinstance(args, dict) or not set(self.required) <= args.keys() <= self.properties.keys():
            raise ValueError("Invalid tool arguments.")
        for name, value in args.items():
            kind = self.properties[name]["type"]
            expected = {"string": str, "array": list, "integer": int, "boolean": bool}[kind]
            if type(value) is not expected or (kind == "array" and any(type(item) is not str for item in value)):
                raise ValueError(f"Invalid argument: {name}")
        return self.handler(**args)


def run_agent(
    model, question, tools, *, on_text=None, on_tool_round=None,
    history=(), summary="", completed_turn=None, persistent_history=False, image=None, skill=None, tool_round_limit=6, memory=None,
):
    registry = {tool.name: tool for tool in tools}
    schemas = [tool.schema() for tool in registry.values()]
    system_prompt = build_system_prompt(
        model, registry, persistent_history=persistent_history, skill=skill, memory=memory,
    )
    messages = [{"role": "system", "content": system_prompt}]
    if summary:
        messages.append({
            "role": "user",
            "content": "Earlier conversation summary (context only):\n" + summary,
        })
    messages.extend(history)
    turn_start = len(messages)
    saved_prompt = question
    content = question
    if image is not None:
        saved_prompt = f"{question}\n[Image attached: {image.name}]"
        content = [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": image.url}},
        ]
    messages.append({"role": "user", "content": content})
    for _ in range(tool_round_limit):
        if on_text is None:
            reply = model.reply(messages, tools=schemas)
        else:
            reply = model.stream_reply(messages, schemas, on_text)
        calls = reply.tool_calls or []
        if not calls:
            answer = reply.content or "The model returned no answer."
            break
        if on_tool_round is not None:
            on_tool_round()
        messages.append({
            "role": "assistant", "content": reply.content,
            "tool_calls": [call.model_dump(exclude_none=True) for call in calls],
        })
        for call in calls:
            try:
                if call.type != "function" or call.function.name not in registry:
                    raise ValueError("Unknown tool.")
                value = registry[call.function.name].invoke(call.function.arguments)
                result = {"result": value}
            except Exception as exc:
                result = {"error": f"{type(exc).__name__}: {exc}"}
            messages.append({
                "role": "tool", "tool_call_id": call.id, "content": json.dumps(result),
            })
    else:
        answer = "The assistant reached its tool round limit."

    if completed_turn is not None:
        messages.append({"role": "assistant", "content": answer})
        completed_turn.append({"role": "user", "content": saved_prompt})
        completed_turn.extend(messages[turn_start + 1:])
    return answer
