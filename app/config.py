"""应用配置管理"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置，从环境变量或.env文件加载"""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=True
    )

    # 高德开放平台API（Web服务类型Key）
    AMAP_API_KEY: str = ""
    AMAP_API_HOST: str = "restapi.amap.com"

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str = ""

    # 缓存TTL(秒)
    CACHE_TTL_NOW: int = 600  # 实时天气缓存10分钟
    CACHE_TTL_FORECAST: int = 3600  # 天气预报缓存1小时

    # 第三方API超时
    API_TIMEOUT: float = 5.0

    # 批量查询最大数量
    MAX_BATCH_CITIES: int = 3

    @property
    def redis_url(self) -> str:
        """构造Redis连接URL"""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"


@lru_cache
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()
