"""天气业务逻辑服务：对接高德开放平台天气API，含缓存与异常处理"""
import logging
import re
import time
from typing import Optional

import httpx

from .cache import cache
from .config import get_settings
from .exceptions import (
    CityNotFoundError,
    InvalidParamsError,
    UpstreamAPIError,
    UpstreamTimeoutError,
)

logger = logging.getLogger(__name__)

# adcode为6位数字
_ADCODE_PATTERN = re.compile(r"^\d{6}$")

# 进程级内存缓存：城市名 -> (adcode, 过期时间戳)
# adcode基本不变，缓存24小时；Redis不可用时作为兜底，避免并发查询重复调用district API
_ADCODE_MEM_TTL = 86400
_adcode_mem_cache: dict[str, tuple[str, float]] = {}


def _mem_get_adcode(city: str) -> Optional[str]:
    """从进程内存缓存读取adcode"""
    entry = _adcode_mem_cache.get(city)
    if entry and entry[1] > time.monotonic():
        return entry[0]
    if entry:
        _adcode_mem_cache.pop(city, None)
    return None


def _mem_set_adcode(city: str, adcode: str) -> None:
    """写入进程内存缓存"""
    _adcode_mem_cache[city] = (adcode, time.monotonic() + _ADCODE_MEM_TTL)


class WeatherService:
    """天气服务，封装高德天气API调用、adcode解析、缓存、异常处理"""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._http_client: Optional[httpx.AsyncClient] = None

    async def get_http_client(self) -> httpx.AsyncClient:
        """惰性创建复用的异步HTTP客户端"""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.settings.API_TIMEOUT),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=5),
            )
        return self._http_client

    async def close(self) -> None:
        """关闭HTTP客户端"""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()

    async def _request(self, path: str, params: dict) -> dict:
        """发起高德API请求，统一处理超时与错误码"""
        url = f"https://{self.settings.AMAP_API_HOST}{path}"
        params = {**params, "key": self.settings.AMAP_API_KEY}
        client = await self.get_http_client()
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.warning("高德API超时 url=%s: %s", url, exc)
            raise UpstreamTimeoutError() from exc
        except httpx.HTTPError as exc:
            logger.warning("高德API请求失败 url=%s: %s", url, exc)
            raise UpstreamAPIError(f"第三方服务请求失败: {exc}") from exc

        try:
            data = resp.json()
        except ValueError as exc:
            raise UpstreamAPIError("第三方服务返回非JSON数据") from exc

        # 高德API: status="1"成功, "0"失败; infocode="10000"正常
        status = str(data.get("status", ""))
        if status == "1":
            return data
        info = data.get("info") or "第三方服务调用失败"
        logger.warning("高德API返回失败 status=%s info=%s", status, info)
        # 常见错误: INVALID_USER_KEY 鉴权失败
        if "key" in info.lower() or "user" in info.lower():
            raise UpstreamAPIError(f"高德API鉴权失败: {info}")
        raise UpstreamAPIError(f"第三方服务错误: {info}")

    async def _resolve_adcode(self, city: str) -> str:
        """通过城市名称解析高德adcode（行政区编码）

        优先级：输入已是adcode > 进程内存缓存 > Redis缓存 > 高德district API。
        内存缓存兜底，避免now/forecast并发查询时重复调用district API。
        """
        city = city.strip()
        if _ADCODE_PATTERN.match(city):
            return city

        # 1. 进程内存缓存（并发查询时now与forecast可共享，无需重复调API）
        mem_cached = _mem_get_adcode(city)
        if mem_cached:
            return mem_cached

        # 2. Redis缓存
        cache_key = f"adcode:{city}"
        cached = cache.get(cache_key)
        if cached:
            _mem_set_adcode(city, cached)
            return cached

        # 3. 调用行政区查询API获取adcode
        data = await self._request(
            "/v3/config/district",
            {"keywords": city, "subdistrict": "0"},
        )
        districts = data.get("districts") or []
        if not districts:
            raise CityNotFoundError(city)
        adcode = districts[0].get("adcode")
        if not adcode:
            raise CityNotFoundError(city)
        # adcode基本不变，缓存24小时（Redis + 内存双写）
        cache.set(cache_key, adcode, 86400)
        _mem_set_adcode(city, adcode)
        return adcode

    async def _get_city_param(
        self, city: Optional[str], adcode: Optional[str]
    ) -> tuple[str, str]:
        """统一获取查询用的城市参数(adcode)与展示用城市名

        返回 (adcode, display_name)
        """
        if not city and not adcode:
            raise InvalidParamsError("city与adcode至少提供一个")
        if adcode:
            return adcode, city or adcode
        # 仅提供城市名，解析adcode
        resolved = await self._resolve_adcode(city)  # type: ignore[arg-type]
        return resolved, city  # type: ignore[return-value]

    async def get_now_weather(
        self, city: Optional[str] = None, adcode: Optional[str] = None
    ) -> dict:
        """查询实时天气，缓存10分钟

        直接返回高德API lives[0] 原始字段，不做映射。
        高德实况字段：province, city, adcode, weather, temperature,
                    winddirection, windpower, humidity, reporttime
        """
        adcode_param, display_name = await self._get_city_param(city, adcode)
        cache_key = f"weather:now:{adcode_param}"

        cached = cache.get(cache_key)
        if cached:
            logger.info("命中缓存 key=%s", cache_key)
            return cached

        data = await self._request(
            "/v3/weather/weatherInfo",
            {"city": adcode_param, "extensions": "base"},
        )
        lives = data.get("lives") or []
        if not lives:
            raise CityNotFoundError(display_name)
        now = lives[0]
        cache.set(cache_key, now, self.settings.CACHE_TTL_NOW)
        return now

    async def get_forecast(
        self, city: Optional[str] = None, adcode: Optional[str] = None
    ) -> list:
        """查询未来3天预报，缓存1小时

        直接返回高德API casts 原始字段列表，不做映射。
        高德预报字段：date, week, dayweather, nightweather, daytemp,
                    nighttemp, daywind, daypower, nightwind, nightpower
        """
        adcode_param, display_name = await self._get_city_param(city, adcode)
        cache_key = f"weather:forecast:{adcode_param}"

        cached = cache.get(cache_key)
        if cached:
            logger.info("命中缓存 key=%s", cache_key)
            return cached

        data = await self._request(
            "/v3/weather/weatherInfo",
            {"city": adcode_param, "extensions": "all"},
        )
        forecasts = data.get("forecasts") or []
        casts = forecasts[0].get("casts") if forecasts else []
        if not casts:
            raise CityNotFoundError(display_name)
        cache.set(cache_key, casts, self.settings.CACHE_TTL_FORECAST)
        return casts

    async def batch_get_now_weather(self, cities: list) -> list:
        """批量查询实时天气，对每个城市独立处理异常，单城市失败不影响整体"""
        results = []
        for city in cities:
            try:
                now = await self.get_now_weather(city=city)
                results.append(
                    {"city": city, "code": 0, "message": "success", "data": now}
                )
            except Exception as exc:  # noqa: BLE001 - 批量查询需隔离错误
                code = getattr(exc, "code", 1003)
                msg = getattr(exc, "message", str(exc))
                logger.warning("批量查询城市 %s 失败: %s", city, exc)
                results.append({"city": city, "code": code, "message": msg, "data": None})
        return results


# 全局服务实例
weather_service = WeatherService()
