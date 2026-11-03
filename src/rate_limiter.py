"""Async Rate Limiter and Backoff for Gemini Free Tier (15 RPM limit)."""
import asyncio
import time
from rich.console import Console

console = Console()

class AsyncRateLimiter:
    """Sliding-window rate limiter ensuring calls never exceed rpm_limit."""
    def __init__(self, rpm_limit: int = 12):
        self.rpm_limit = rpm_limit
        self.timestamps: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self):
        async with self._lock:
            now = time.time()
            # Retain only timestamps within the last 60 seconds
            self.timestamps = [t for t in self.timestamps if now - t < 60.0]

            if len(self.timestamps) >= self.rpm_limit:
                # Sleep until the oldest request falls outside the 60s window
                wait_time = 60.0 - (now - self.timestamps[0]) + 0.5
                if wait_time > 0:
                    console.print(f"[yellow][RateLimiter][/yellow] Free tier throttle active: waiting {wait_time:.1f}s to respect {self.rpm_limit} RPM limit...")
                    await asyncio.sleep(wait_time)
                # Re-clean after waking up
                now = time.time()
                self.timestamps = [t for t in self.timestamps if now - t < 60.0]

            self.timestamps.append(time.time())

# Global rate limiter instance shared across all workers
gemini_rate_limiter = AsyncRateLimiter(rpm_limit=12)
