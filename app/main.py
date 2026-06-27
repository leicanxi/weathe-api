"""FastAPI应用入口，定义路由与全局异常处理"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError as PydanticValidationError

from .config import get_settings
from .exceptions import WeatherAPIError
from .schemas import (
    BatchWeatherRequest,
    BatchWeatherResponse,
    ErrorResponse,
    ForecastRequest,
    WeatherNowRequest,
    WeatherResponse,
)
from .weather_service import weather_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理：启动检查、关闭清理"""
    settings = get_settings()
    if not settings.AMAP_API_KEY:
        logger.warning("未配置 AMAP_API_KEY，服务将无法正常工作")
    # Redis连通性在首次缓存操作时惰性检测，失败自动降级
    logger.info("应用启动完成（Redis缓存失败时自动降级为直连）")
    yield
    await weather_service.close()
    logger.info("HTTP客户端已关闭，服务退出")


app = FastAPI(
    title="天气查询API服务",
    description="基于高德开放平台天气API的天气查询服务，支持实时天气、未来3天预报与批量查询",
    version="2.0.0",
    lifespan=lifespan,
)

# CORS中间件，允许前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件目录，提供前端页面
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ============ 全局异常处理 ============

@app.exception_handler(WeatherAPIError)
async def weather_api_error_handler(request: Request, exc: WeatherAPIError):
    """自定义业务异常 -> JSON响应"""
    status_map = {
        1001: 404,  # 城市不存在
        1002: 504,  # 第三方超时
        1003: 502,  # 第三方失败
        1004: 400,  # 参数错误
    }
    status = status_map.get(exc.code, 500)
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(code=exc.code, message=exc.message).model_dump(),
    )


@app.exception_handler(PydanticValidationError)
async def validation_error_handler(request: Request, exc: PydanticValidationError):
    """Pydantic模型校验失败 -> 统一1004错误码"""
    msgs = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []))
        msgs.append(f"{loc}: {err.get('msg', '校验失败')}")
    return JSONResponse(
        status_code=422,
        content=ErrorResponse(code=1004, message="; ".join(msgs)).model_dump(),
    )


# ============ 接口路由 ============

@app.get("/", tags=["健康检查"])
async def root():
    """健康检查接口"""
    return {"code": 0, "message": "success", "service": "weather-api", "version": "1.0.0"}


@app.get("/index.html", tags=["前端页面"])
async def index_page():
    """返回前端天气查询页面"""
    from fastapi.responses import FileResponse
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return JSONResponse(
        status_code=404,
        content={"code": 404, "message": "前端页面未找到，请检查static目录"},
    )


@app.get("/weather/now", response_model=WeatherResponse, tags=["实时天气"])
async def get_now_weather(
    city: str | None = None,
    adcode: str | None = None,
):
    """
    查询实时天气

    - 通过城市名称或高德adcode查询当前实时天气
    - city 与 adcode 二选一，同时提供时优先使用 city
    - 数据缓存10分钟
    """
    req = WeatherNowRequest(city=city, adcode=adcode)
    data = await weather_service.get_now_weather(city=req.city, adcode=req.adcode)
    return WeatherResponse(code=0, message="success", data=data)


@app.post("/weather/now", response_model=WeatherResponse, tags=["实时天气"])
async def post_now_weather(req: WeatherNowRequest):
    """查询实时天气(POST方式，便于复杂参数传递)"""
    data = await weather_service.get_now_weather(city=req.city, adcode=req.adcode)
    return WeatherResponse(code=0, message="success", data=data)


@app.get("/weather/forecast", response_model=WeatherResponse, tags=["天气预报"])
async def get_forecast(
    city: str | None = None,
    adcode: str | None = None,
):
    """
    查询未来3天天气预报

    - 通过城市名称或高德adcode查询未来3天的逐日预报
    - 包含最高/最低温、天气状况、风力等
    - 数据缓存1小时
    """
    req = ForecastRequest(city=city, adcode=adcode)
    daily = await weather_service.get_forecast(city=req.city, adcode=req.adcode)
    return WeatherResponse(code=0, message="success", data={"forecast": daily})


@app.post("/weather/batch", response_model=BatchWeatherResponse, tags=["批量查询"])
async def batch_get_weather(req: BatchWeatherRequest):
    """
    批量查询多个城市实时天气

    - 一次请求最多查询3个城市的实时天气
    - 单个城市查询失败不影响其他城市结果
    """
    results = await weather_service.batch_get_now_weather(req.cities)
    return BatchWeatherResponse(code=0, message="success", data=results)
