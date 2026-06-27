"""Pydantic数据模型，用于接口入参校验与响应序列化"""
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


# ============ 请求模型 ============

class WeatherNowRequest(BaseModel):
    """实时天气查询请求"""

    city: Optional[str] = Field(default=None, description="城市名称，如 北京")
    adcode: Optional[str] = Field(
        default=None, description="高德城市编码(adcode)，6位数字，如 110000"
    )

    @field_validator("adcode")
    @classmethod
    def validate_adcode(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v.isdigit() or len(v) != 6:
            raise ValueError("adcode应为6位数字")
        return v

    def query_key(self) -> str:
        """生成缓存键"""
        if self.city:
            return f"city:{self.city}"
        return f"adcode:{self.adcode}"


class ForecastRequest(BaseModel):
    """天气预报查询请求"""

    city: Optional[str] = Field(default=None, description="城市名称")
    adcode: Optional[str] = Field(default=None, description="高德城市编码(adcode)")

    @field_validator("adcode")
    @classmethod
    def validate_adcode(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v.isdigit() or len(v) != 6:
            raise ValueError("adcode应为6位数字")
        return v

    def query_key(self) -> str:
        if self.city:
            return f"city:{self.city}"
        return f"adcode:{self.adcode}"


class BatchWeatherRequest(BaseModel):
    """批量天气查询请求，最多3个城市"""

    cities: List[str] = Field(
        ..., min_length=1, description="城市名称列表，最多3个"
    )

    @field_validator("cities")
    @classmethod
    def validate_cities(cls, v: List[str]) -> List[str]:
        cleaned = [c.strip() for c in v if c and c.strip()]
        if not cleaned:
            raise ValueError("cities不能为空")
        if len(cleaned) > 3:
            raise ValueError("批量查询最多支持3个城市")
        return cleaned


# ============ 响应模型 ============

class NowWeather(BaseModel):
    """实时天气数据"""

    temp: str = Field(description="当前温度(℃)")
    feels_like: str = Field(description="体感温度(℃)")
    text: str = Field(description="天气状况描述")
    wind_dir: str = Field(description="风向")
    wind_scale: str = Field(description="风力等级")
    humidity: str = Field(description="相对湿度(%)")
    pressure: str = Field(description="大气压强(hPa)")
    vis: str = Field(description="能见度(km)")
    obs_time: str = Field(description="数据观测时间")


class ForecastDay(BaseModel):
    """单日预报数据"""

    fx_date: str = Field(description="预报日期")
    temp_max: str = Field(description="最高温度(℃)")
    temp_min: str = Field(description="最低温度(℃)")
    text_day: str = Field(description="白天天气描述")
    text_night: str = Field(description="夜间天气描述")
    wind_dir_day: str = Field(description="白天风向")
    wind_scale_day: str = Field(description="白天风力等级")
    humidity: str = Field(description="相对湿度(%)")
    precip: str = Field(description="降水量(mm)")


class WeatherResponse(BaseModel):
    """统一成功响应"""

    code: int = Field(default=0, description="业务码，0表示成功")
    message: str = Field(default="success")
    data: dict = Field(description="天气数据")


class BatchWeatherItem(BaseModel):
    """批量查询单项结果"""

    city: str
    code: int
    message: str
    data: Optional[dict] = None


class BatchWeatherResponse(BaseModel):
    """批量查询响应"""

    code: int = Field(default=0)
    message: str = Field(default="success")
    data: List[BatchWeatherItem]


class ErrorResponse(BaseModel):
    """错误响应"""

    code: int = Field(description="自定义错误码")
    message: str = Field(description="错误描述")
