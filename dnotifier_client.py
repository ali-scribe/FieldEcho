"""
dnotifier_client.py
-------------------
Shared factory for a connected DNotifier client.

Usage
-----
    from dnotifier_client import get_client, ClientInfo

    async def main():
        client, info = await get_client()
        print(info)
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv
from dnotifier import DNotifier, DNotifierPlanLimits

load_dotenv()


@dataclass
class ClientInfo:
    app_id: str
    user_id: str
    current_model: Optional[str]
    ai_enabled: bool
    max_ai_requests_per_month: int
    max_ai_words_per_month: int

    def __str__(self) -> str:
        return (
            f"DNotifier connected\n"
            f"  app_id  : {self.app_id}\n"
            f"  user_id : {self.user_id}\n"
            f"  model   : {self.current_model or '(unknown)'}\n"
            f"  ai      : {'enabled' if self.ai_enabled else 'DISABLED'}\n"
            f"  quota   : {self.max_ai_requests_per_month} req/mo  "
            f"{self.max_ai_words_per_month} words/mo"
        )


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{name}' is not set. "
            "Copy .env.example to .env and fill in your DNotifier credentials."
        )
    return value


class AIRequestError(RuntimeError):
    """The AI request failed (transport failure or an error returned by DNotifier)."""


def build_ai_input(content: str | list[dict]) -> dict:
    """DNotifier's documented chat shape, also used for file parts: {messages: [{role, content}]}."""
    return {"messages": [{"role": "user", "content": content}]}


def ai_options() -> dict:
    """
    Optional provider/model override from DNOTIFIER_PROVIDER and DNOTIFIER_MODEL.
    When unset, DNotifier uses the project default model.
    """
    opts: dict = {}
    provider = os.getenv("DNOTIFIER_PROVIDER", "").strip()
    model = os.getenv("DNOTIFIER_MODEL", "").strip()
    if provider:
        opts["provider"] = provider
    if model:
        opts["model"] = model
    return opts


def raise_if_ai_error(response: object, stage: str) -> None:
    """
    send_ai never raises: the SDK returns None on any transport/HTTP failure, and DNotifier
    reports model or subscription errors as a normal response with data.type == "error".
    Surface both as errors instead of treating them as an unreadable answer.
    """
    if response is None:
        raise AIRequestError(
            f"{stage}: DNotifier returned no response, so the request failed before a model answered "
            "(network problem, 60 second timeout, quota, or payload too large). "
            "The terminal running Streamlit prints the exact reason."
        )
    if isinstance(response, dict):
        data = response.get("data")
        if isinstance(data, dict) and data.get("type") == "error":
            raise AIRequestError(f"{stage}: DNotifier returned an error: {data.get('message') or 'no message'}")


async def get_client() -> tuple[DNotifier, ClientInfo]:
    """
    Load credentials from environment, authenticate, and return a connected
    DNotifier client together with plan/model metadata.

    Uses HTTP transport throughout — simpler for one-off AI calls and avoids
    the WebSocket chunking limit for large audio payloads.
    """
    app_id = _require_env("DNOTIFIER_APP_ID")
    secret = _require_env("DNOTIFIER_APP_SECRET")
    user_id = _require_env("DNOTIFIER_USER_ID")

    notifier = DNotifier(
        app_id=app_id,
        secret=secret,
        transport="http",
        user_id=user_id,
        logs=True,  # enable observability logs
    )

    await notifier.connect()

    limits: Optional[DNotifierPlanLimits] = notifier.get_plan_limits()

    info = ClientInfo(
        app_id=app_id,
        user_id=user_id,
        current_model=notifier.current_model,
        ai_enabled=limits.ai_enabled if limits else False,
        max_ai_requests_per_month=limits.max_ai_requests_per_month if limits else 0,
        max_ai_words_per_month=limits.max_ai_words_per_month if limits else 0,
    )

    return notifier, info


async def probe_ai(notifier: DNotifier, user_id: str) -> dict:
    """
    Send one minimal AI request to confirm the backend is responding and
    capture the raw response shape for debugging.
    """
    response = await notifier.send_ai(
        sender_id=user_id,
        input=build_ai_input("Reply with exactly: OK"),
        save_history=False,
        **ai_options(),
    )
    raise_if_ai_error(response, "AI probe")
    return response if isinstance(response, dict) else {"raw": response}


# ---------------------------------------------------------------------------
# CLI entry-point: python dnotifier_client.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import json

    async def _main() -> None:
        print("Connecting to DNotifier...")
        try:
            client, info = await get_client()
        except EnvironmentError as exc:
            print(f"\nConfiguration error: {exc}")
            return
        except Exception as exc:
            print(f"\nConnection failed: {exc}")
            return

        print(info)

        if not info.ai_enabled:
            print("\nWARNING: AI is not enabled for this DNotifier project.")
            print("Audio extraction will not work. Check your plan in the DNotifier dashboard.")
            return

        print("\nProbing AI backend with a minimal request...")
        try:
            response = await probe_ai(client, info.user_id)
            print("AI response:")
            print(json.dumps(response, indent=2, default=str))
        except Exception as exc:
            print(f"AI probe failed: {exc}")

    asyncio.run(_main())
