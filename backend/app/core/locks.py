"""Redis Connectivity Probe and Distributed Locking for TraceLens Workers.

Implements atomic Redis-backed distributed locking (SET key token NX PX ttl_ms)
and atomic Lua compare-and-delete release using pure asyncio RESP2 protocol,
avoiding external driver dependencies while remaining 100% compatible with Redis 7.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from typing import Optional, Tuple
from urllib.parse import urlparse

from app.core.config import Settings, get_settings

logger = logging.getLogger("tracelens.redis")

_RELEASE_LUA = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then "
    "return redis.call('del', KEYS[1]) "
    "else return 0 end"
)


class RedisUnavailableError(Exception):
    """Raised when Redis coordination store is unreachable."""


class AsyncRedisClient:
    """Minimal, production-safe async RESP2 client for Redis health & distributed locks."""

    def __init__(self, redis_url: Optional[str] = None) -> None:
        settings = get_settings()
        self.redis_url = redis_url or settings.redis_url
        parsed = urlparse(self.redis_url)
        self.host = parsed.hostname or "localhost"
        self.port = parsed.port or 6379
        self.password = parsed.password

    @staticmethod
    def _encode_command(*args: str) -> bytes:
        parts = [f"*{len(args)}\r\n".encode("utf-8")]
        for arg in args:
            b = arg.encode("utf-8")
            parts.append(f"${len(b)}\r\n".encode("utf-8") + b + b"\r\n")
        return b"".join(parts)

    async def _send(self, *args: str, timeout: float = 2.0) -> str:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=timeout,
            )
        except Exception as exc:
            raise RedisUnavailableError(f"Redis connection failed ({type(exc).__name__})") from exc

        try:
            if self.password:
                writer.write(self._encode_command("AUTH", self.password))
                await writer.drain()
                auth_resp = await asyncio.wait_for(reader.readline(), timeout=timeout)
                if auth_resp.startswith(b"-"):
                    raise RedisUnavailableError("Redis AUTH failed")

            writer.write(self._encode_command(*args))
            await writer.drain()
            line = await asyncio.wait_for(reader.readline(), timeout=timeout)
            if line.startswith(b"-"):
                raise RedisUnavailableError(line.decode("utf-8", errors="replace").strip())
            if line.startswith(b"$"):
                length = int(line[1:].strip())
                if length == -1:
                    return ""
                payload = await asyncio.wait_for(reader.readexactly(length + 2), timeout=timeout)
                return payload[:-2].decode("utf-8", errors="replace")
            return line.decode("utf-8", errors="replace").strip()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def ping(self) -> Tuple[bool, float, str]:
        """Execute Redis PING command and measure latency."""
        start = time.perf_counter()
        try:
            resp = await self._send("PING", timeout=1.5)
            latency = round((time.perf_counter() - start) * 1000.0, 2)
            if "PONG" in resp:
                return True, latency, "Connected"
            return False, latency, f"Unexpected response: {resp}"
        except RedisUnavailableError as exc:
            latency = round((time.perf_counter() - start) * 1000.0, 2)
            return False, latency, str(exc)

    async def acquire_lock(self, key: str, ttl_ms: int = 30_000) -> Optional[str]:
        """Atomically acquire a distributed lock using SET key token NX PX ttl_ms.

        Returns the unique lock token on success, or None if already held.
        Raises RedisUnavailableError if Redis cannot be reached.
        """
        token = secrets.token_hex(16)
        resp = await self._send("SET", key, token, "NX", "PX", str(ttl_ms))
        if resp.startswith("+OK"):
            return token
        return None

    async def release_lock(self, key: str, token: str) -> bool:
        """Atomically release a lock only if the caller still owns `token`."""
        resp = await self._send("EVAL", _RELEASE_LUA, "1", key, token)
        return resp.startswith(":1")


async def check_redis_health(settings: Optional[Settings] = None) -> Tuple[bool, float, str]:
    """Check Redis health for /readyz."""
    cfg = settings or get_settings()
    client = AsyncRedisClient(cfg.redis_url)
    return await client.ping()
