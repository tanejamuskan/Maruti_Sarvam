import asyncio

from maruti.call_guard import NO_RESPONSE, STILL_THERE, TIME_UP, TIME_WARNING, CallGuard


class FakeSession:
    def __init__(self):
        self.replies: list[str] = []
        self.shutdowns = 0

    def generate_reply(self, *, instructions, allow_interruptions=True):
        self.replies.append(instructions)
        fut = asyncio.get_running_loop().create_future()
        fut.set_result(None)
        return fut

    def shutdown(self, drain=False):
        self.shutdowns += 1


async def test_silence_checks_then_ends():
    session = FakeSession()
    guard = CallGuard(session, max_seconds=60)
    guard.on_user_state("away")
    assert session.replies == [STILL_THERE]
    guard.on_user_state("speaking")
    guard.on_user_state("away")
    assert session.shutdowns == 0
    guard.on_user_state("away")
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert session.replies[-1] == NO_RESPONSE
    assert session.shutdowns == 1
    guard.on_user_state("away")
    assert session.shutdowns == 1


async def test_time_limit_warns_then_ends():
    session = FakeSession()
    guard = CallGuard(session, max_seconds=0.05, warn_before=0.02)
    guard.start()
    await asyncio.sleep(0.1)
    assert session.replies == [TIME_WARNING, TIME_UP]
    assert session.shutdowns == 1
    guard.close()


async def test_close_cancels_timer():
    session = FakeSession()
    guard = CallGuard(session, max_seconds=0.05, warn_before=0.02)
    guard.start()
    guard.close()
    await asyncio.sleep(0.1)
    assert session.replies == []
