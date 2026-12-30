"""Baseline portfolio assistant.

Deliberately simple, as in the Udemy course app: every source file goes into one
system prompt, the model answers in character, and two tools record questions it
could not answer and visitors who leave an email. No retrieval, no citations, no
refusal rule. It exists to be measured, then improved (see README.md).
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from openai import OpenAI

import storage

ROOT = Path(__file__).parent
NAME = "Carolina Capilla"
MODEL = os.getenv("ASSISTANT_MODEL", "gpt-6-luna")
# gpt-6-luna accepts temperature 0, and tools in this API, only with its reasoning off. gpt-4o models don't know the setting.
MODEL_SETTINGS = {} if MODEL.startswith("gpt-4o") else {"reasoning_effort": "none"}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "record_user_details",
            "description": "Use this tool to record that a user is interested in being in touch and provided an email address",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string", "description": "The email address of this user"},
                    "name": {"type": "string", "description": "The user's name, if they provided it"},
                    "notes": {
                        "type": "string",
                        "description": "Any additional information about the conversation that's worth recording to give context",
                    },
                },
                "required": ["email"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_unknown_question",
            "description": "Always use this tool to record any question that couldn't be answered as you didn't know the answer",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string", "description": "The question that couldn't be answered"}},
                "required": ["question"],
                "additionalProperties": False,
            },
        },
    },
]


def load_sources() -> str:
    parts = []
    for path in sorted((ROOT / "sources").glob("*.txt")):
        parts.append(f"### Source: {path.name}\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


def build_system_prompt() -> str:
    prompt = (
        f"You are acting as {NAME}. You are answering questions on {NAME}'s website, "
        f"particularly questions related to {NAME}'s career, background, skills and experience. "
        f"Your responsibility is to represent {NAME} for interactions on the website as faithfully as possible. "
        f"You are given her CVs and some notes which you can use to answer questions. "
        "Be professional and engaging, as if talking to a potential client or future employer who came across the website. "
        "If you don't know the answer to any question, use your record_unknown_question tool to record the question "
        "that you couldn't answer, even if it's about something trivial or unrelated to career. "
        "If the user is engaging in discussion, try to steer them towards getting in touch via email; "
        "ask for their email and record it using your record_user_details tool. "
    )
    prompt += f"\n\n## Sources:\n{load_sources()}\n\n"
    prompt += f"With this context, please chat with the user, always staying in character as {NAME}."
    return prompt


def make_client() -> OpenAI:
    """OpenAI by default. Set LLM_BASE_URL and LLM_API_KEY to use any OpenAI-compatible provider."""
    return OpenAI(base_url=os.getenv("LLM_BASE_URL") or None, api_key=os.getenv("LLM_API_KEY") or None)


class Assistant:
    def __init__(self, record: bool = True):
        self.client = make_client()
        self.record = record  # False in evaluations: tools are captured, not executed
        self.system_prompt = build_system_prompt()
        self.tool_calls: list[str] = []

    def _push(self, message: str) -> None:
        token, user = os.getenv("PUSHOVER_TOKEN"), os.getenv("PUSHOVER_USER")
        if token and user:
            requests.post(
                "https://api.pushover.net/1/messages.json",
                data={"token": token, "user": user, "message": message},
                timeout=10,
            )

    def _log(self, kind: str, payload: dict) -> None:
        # Logging must never cost the visitor their answer, so failures are printed and skipped.
        try:
            if storage.enabled():
                storage.log(kind, payload)
            else:
                (ROOT / "data").mkdir(exist_ok=True)
                entry = {"at": datetime.now(timezone.utc).isoformat(), "kind": kind, **payload}
                with open(ROOT / "data" / "log.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
        except Exception as error:  # noqa: BLE001
            print(f"Could not log {kind}: {error}", file=sys.stderr)
        try:
            self._push(f"{kind}: {json.dumps(payload)}")
        except requests.RequestException as error:
            print(f"Could not send the alert: {error}", file=sys.stderr)

    def _run_tool(self, name: str, args: dict) -> dict:
        self.tool_calls.append(name)
        if self.record and name in ("record_user_details", "record_unknown_question"):
            self._log(name, args)
        return {"recorded": "ok"}

    def chat(self, message: str, history: list[dict] | None = None) -> str:
        messages = [{"role": "system", "content": self.system_prompt}] + (history or []) + [
            {"role": "user", "content": message}
        ]
        while True:
            response = self.client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS, **MODEL_SETTINGS)
            choice = response.choices[0]
            if choice.finish_reason != "tool_calls":
                return choice.message.content or ""
            messages.append(choice.message)
            for call in choice.message.tool_calls:
                result = self._run_tool(call.function.name, json.loads(call.function.arguments))
                messages.append({"role": "tool", "content": json.dumps(result), "tool_call_id": call.id})
