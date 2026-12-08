"""Lightweight thread-safe pub/sub bus for Server-Sent Events (SSE) updates."""

import asyncio
import json
import threading
from typing import Any

_lock = threading.Lock()
_subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = []


def subscribe(loop: asyncio.AbstractEventLoop) -> asyncio.Queue[str]:
    """Register an asyncio queue to receive formatted SSE event frames."""
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=32)
    with _lock:
        _subscribers.append((loop, queue))
    return queue


def unsubscribe(queue: asyncio.Queue[str]) -> None:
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
            # Event loop already closed; subscriber will be cleaned up on disconnect.
            continue


def _put_nowait(queue: asyncio.Queue[str], frame: str) -> None:
    try:
        queue.put_nowait(frame)
    except asyncio.QueueFull:
        # Drop oldest frame to keep clients caught up on latest state.
        try:
            queue.get_nowait()
            queue.put_nowait(frame)
        except Exception:
            pass
