"""Redis缓存封装（含熔断机制，Redis不可用时自动降级）"""
import json
import logging
import time
from typing import Any, Optional

import redis
from redis.exceptions import RedisError

from .config import get_settings

logger = logging.getLogger(__name__)

# 熔断窗口：Redis连接失败后，在此期间内所有操作直接跳过，不再尝试连接
_CIRCUIT_BREAK_SECONDS = 60


class CacheClient:
    """Redis缓存客户端封装，支持JSON序列化与异常容错

    Redis不可用时自动熔断：首次连接失败后，60秒内所有get/set/delete
    直接返回None/False，避免每次操作都等待socket超时拖慢响应。
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client: Optional[redis.Redis] = None
        self._broken_until: float = 0.0  # 熔断到期时间戳；0表示未熔断

    def _is_broken(self) -> bool:
        """是否处于熔断状态"""
        if self._broken_until and time.monotonic() < self._broken_until:
            return True
        return False

    def _trip_breaker(self, exc: Exception) -> None:
        """触发熔断"""
        self._broken_until = time.monotonic() + _CIRCUIT_BREAK_SECONDS
        logger.warning(
            "Redis不可用，触发熔断 %ss内跳过缓存: %s", _CIRCUIT_BREAK_SECONDS, exc
        )

    @property
    def client(self) -> redis.Redis:
        """惰性初始化Redis客户端"""
        if self._client is None:
            self._client = redis.Redis.from_url(
                self._settings.redis_url,
                decode_responses=True,
                socket_timeout=0.5,
                socket_connect_timeout=0.5,
            )
        return self._client

    def get(self, key: str) -> Optional[Any]:
        """读取缓存，返回反序列化后的对象；失败返回None不影响主流程"""
        if self._is_broken():
            return None
        try:
            value = self.client.get(key)
            if value is None:
                return None
            return json.loads(value)
        except RedisError as exc:
            self._trip_breaker(exc)
            return None
        except json.JSONDecodeError as exc:
            logger.warning("缓存数据反序列化失败 key=%s: %s", key, exc)
            return None

    def set(self, key: str, value: Any, ttl: int) -> bool:
        """写入缓存，设置过期时间"""
        if self._is_broken():
            return False
        try:
            payload = json.dumps(value, ensure_ascii=False)
            return bool(self.client.setex(key, ttl, payload))
        except RedisError as exc:
            self._trip_breaker(exc)
            return False

    def delete(self, *keys: str) -> int:
        """删除缓存"""
        if self._is_broken():
            return 0
        try:
            return int(self.client.delete(*keys))
        except RedisError as exc:
            self._trip_breaker(exc)
            return 0

    def ping(self) -> bool:
        """检查连接是否可用"""
        if self._is_broken():
            return False
        try:
            return bool(self.client.ping())
        except RedisError as exc:
            self._trip_breaker(exc)
            return False


# 全局缓存实例
cache = CacheClient()
