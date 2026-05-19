"""Simple in-memory rate limiter — per-IP and per-session controls."""

import time
from collections import defaultdict
from fastapi import Request, HTTPException

MAX_REQUESTS_PER_MINUTE = 10
MAX_MESSAGES_PER_SESSION = 40
CLEANUP_INTERVAL = 300


class RateLimiter:
    def __init__(self):
        self._ip_hits: dict[str, list[float]] = defaultdict(list)
        self._session_counts: dict[str, int] = defaultdict(int)
        self._last_cleanup = time.time()

    def _cleanup(self):
        now = time.time()
        if now - self._last_cleanup < CLEANUP_INTERVAL:
            return
        cutoff = now - 120
        dead_ips = [ip for ip, hits in self._ip_hits.items() if hits[-1] < cutoff]
        for ip in dead_ips:
            del self._ip_hits[ip]
        self._last_cleanup = now

    def _get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def check_ip_rate(self, request: Request):
        self._cleanup()
        ip = self._get_client_ip(request)
        now = time.time()
        window_start = now - 60
        hits = self._ip_hits[ip]
        self._ip_hits[ip] = [t for t in hits if t > window_start]
        if len(self._ip_hits[ip]) >= MAX_REQUESTS_PER_MINUTE:
            raise HTTPException(
                status_code=429,
                detail="请求过于频繁，请稍后再试（每分钟最多10次）"
            )
        self._ip_hits[ip].append(now)

    def check_session_limit(self, session_id: str):
        if self._session_counts[session_id] >= MAX_MESSAGES_PER_SESSION:
            raise HTTPException(
                status_code=429,
                detail="本次咨询已达到对话上限。如需更深入的评估，请联系全球渠道局获取专属服务。"
            )

    def increment_session(self, session_id: str):
        self._session_counts[session_id] += 1
