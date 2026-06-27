"""自定义业务异常与错误码"""
from fastapi import HTTPException


class WeatherAPIError(Exception):
    """天气服务业务异常基类，携带自定义错误码"""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


class CityNotFoundError(WeatherAPIError):
    """城市不存在"""

    def __init__(self, city: str = "") -> None:
        msg = f"城市不存在: {city}" if city else "城市不存在"
        super().__init__(code=1001, message=msg)


class UpstreamTimeoutError(WeatherAPIError):
    """第三方服务超时"""

    def __init__(self) -> None:
        super().__init__(code=1002, message="第三方天气服务请求超时，请稍后重试")


class UpstreamAPIError(WeatherAPIError):
    """第三方服务调用失败"""

    def __init__(self, detail: str = "第三方天气服务调用失败") -> None:
        super().__init__(code=1003, message=detail)


class InvalidParamsError(WeatherAPIError):
    """参数错误"""

    def __init__(self, detail: str = "请求参数错误") -> None:
        super().__init__(code=1004, message=detail)
