from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger("maruti.call_guard")

STILL_THERE = (
    "The caller has gone quiet. In one short sentence, ask if they are still there. Do not repeat earlier text."
)
TIME_WARNING = (
    "The call is close to its time limit. In one short sentence, tell the caller politely that you have about a "
    "minute left, and offer to finish what they need most."
)
TIME_UP = (
    "The call has reached its time limit. Briefly recap any booking ID made in this call, thank the caller, and say "
    "goodbye. Do not ask a question."
)
NO_RESPONSE = (
    "The caller has not responded. Say you will end the call for now, they can call back anytime, and goodbye."
)


class CallGuard:
    """Caps call length and ends calls left silent, so idle or endless calls don't keep spending model credits."""

    def __init__(
        self,
        session: Any,
        *,
        max_seconds: float = 600,
        warn_before: float = 60,
        max_silence_checks: int = 2,
    ) -> None:
        self.session = session
        self.max_seconds = max_seconds
        self.warn_before = min(warn_before, max_seconds)
        self.max_silence_checks = max_silence_checks
        self.silence_checks = 0
        self.ending = False
        self._timer: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self) -> None:
        self._timer = asyncio.create_task(self._run_timer())

    def close(self) -> None:
        for task in [self._timer, *self._tasks]:
            if task and not task.done():
                task.cancel()

    def on_user_state(self, new_state: str) -> None:
        if self.ending:
            return
        if new_state == "speaking":
            self.silence_checks = 0
        elif new_state == "away":
            self.silence_checks += 1
            if self.silence_checks >= self.max_silence_checks:
                self._spawn(self.end(NO_RESPONSE))
            else:
                self.session.generate_reply(instructions=STILL_THERE)

    async def end(self, instructions: str) -> None:
        if self.ending:
            return
        self.ending = True
        logger.info("ending call: %s", instructions[:40])
        try:
            await self.session.generate_reply(instructions=instructions, allow_interruptions=False)
        finally:
            self.session.shutdown(drain=True)

    async def _run_timer(self) -> None:
        await asyncio.sleep(self.max_seconds - self.warn_before)
        if self.ending:
            return
        self.session.generate_reply(instructions=TIME_WARNING)
        await asyncio.sleep(self.warn_before)
        await self.end(TIME_UP)

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
