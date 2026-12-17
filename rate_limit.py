"""每人滑動視窗速率限制。只存在記憶體，bot 重啟就歸零。"""

import math
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int = 3, window: float = 60, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)

    def try_acquire(self, user_id: str) -> tuple[bool, int]:
        """每張照片呼叫一次。通過回傳 (True, 0)；超過回傳 (False, 還要等幾秒)。被拒的不佔名額。"""
        now = self.clock()
        hits = self._hits[user_id]
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False, max(1, math.ceil(hits[0] + self.window - now))
        hits.append(now)
        return True, 0
