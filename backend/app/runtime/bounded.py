"""Stop waiting for read operations while keeping a ceiling on unfinished work."""
from collections.abc import Callable
from concurrent.futures import Future
from contextvars import copy_context
from threading import BoundedSemaphore, Event, Thread
from time import monotonic
from typing import TypeVar

T = TypeVar("T")
SLOTS = BoundedSemaphore(8)


def read_until(call: Callable[[], T], deadline: float, cancel: Event | None) -> T:
    """Only for calls whose late results can be discarded without replay or cleanup."""
    def check():
        remaining = deadline - monotonic()
        if remaining <= 0 or (cancel and cancel.is_set()):
            raise TimeoutError("Operation stopped or timed out.")
        return remaining

    check()
    if not SLOTS.acquire(blocking=False):
        raise RuntimeError("Read workers are busy. Try again shortly.")
    done = Event()
    result = Future()
    context = copy_context()

    def worker():
        try:
            check()
            result.set_result(context.run(call))
        except BaseException as exc:
            result.set_exception(exc)
        finally:
            SLOTS.release()
            done.set()

    try:
        Thread(target=worker, name="WorkbenchRead", daemon=True).start()
    except BaseException:
        SLOTS.release()
        raise
    while not done.wait(min(0.1, check())):
        pass
    check()
    return result.result()
