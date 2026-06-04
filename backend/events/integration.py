import json
import logging
import asyncio
from typing import Callable, Any, Dict
from functools import wraps

logger = logging.getLogger(__name__)

class EventBus:
    """
    Central in-memory event bus for synchronous/asynchronous local hooks.
    """
    def __init__(self):
        self.subscribers: Dict[str, list] = {}

    def subscribe(self, event_type: str, callback: Callable):
        if event_type not in self.subscribers:
            self.subscribers[event_type] = []
        self.subscribers[event_type].append(callback)

    async def publish(self, event_type: str, data: Any):
        if event_type in self.subscribers:
            for callback in self.subscribers[event_type]:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(data)
                    else:
                        callback(data)
                except Exception as e:
                    logger.error(f"Error in event subscriber for {event_type}: {e}")

global_bus = EventBus()

def emit_event(event_type: str):
    """
    Decorator to wrap existing signal generation logic without modifying it directly.
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            result = await func(*args, **kwargs)
            # Fire and forget event
            asyncio.create_task(global_bus.publish(event_type, result))
            return result
        return wrapper
    return decorator
