"""Lightweight thread-safe pub/sub bus for Server-Sent Events (SSE) updates."""

import asyncio
import json
import threading
from typing import Any

_lock = threading.Lock()
_subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str | None]]] = []


def subscribe(loop: asyncio.AbstractEventLoop) -> asyncio.Queue[str | None]:
    """Register an asyncio queue to receive formatted SSE event frames (None signals shutdown)."""
    queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=32)
    with _lock:
        _subscribers.append((loop, queue))
    return queue


def unsubscribe(queue: asyncio.Queue[str | None]) -> None:
    """Remove a previously registered SSE subscriber queue."""
    with _lock:
        _subscribers[:] = [(lp, q) for lp, q in _subscribers if q is not queue]


def publish(event_type: str, data: dict[str, Any] | None = None) -> None:
    """Broadcast an SSE event to all connected local clients without blocking callers."""
    payload = json.dumps(data or {}, ensure_ascii=False)
    frame = f"event: {event_type}\ndata: {payload}\n\n"
    with _lock:
        targets = list(_subscribers)
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(_put_nowait, queue, frame)
        except RuntimeError:
            continue


def shutdown() -> None:
    """Signal all active SSE streams to close immediately during app shutdown."""
    with _lock:
        targets = list(_subscribers)
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(_put_nowait, queue, None)
        except RuntimeError:
            continue


def _put_nowait(queue: asyncio.Queue[str | None], frame: str | None) -> None:
    try:
        queue.put_nowait(frame)
    except asyncio.QueueFull:
        try:
            queue.get_nowait()
            queue.put_nowait(frame)
        except Exception:
            pass
