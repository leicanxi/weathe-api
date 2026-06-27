# 天气查询服务 · Atmos

基于 **FastAPI + 高德开放平台天气 API** 的天气查询服务，含动态可视化的前端页面。

> "一眼感知天气，细看读懂数据" —— 背景传递情绪，卡片承载信息，微动效让数据"活"起来。

## 功能特性

- 实时天气查询（温度 / 湿度 / 风力 / 降水）
- 未来 3-4 天逐日天气预报
- 多城市批量查询（最多 3 个）
- Redis 缓存 + 进程内存缓存（双缓存，Redis 不可用时自动降级）
- 熔断机制（Redis 连接失败 60s 内跳过，不拖慢响应）
- 优雅错误处理（自定义错误码：1001 城市不存在 / 1002 超时 / 1003 第三方失败 / 1004 参数错误）
- 动态天气背景（晴 / 多云 / 阴 / 雨 / 雪 Canvas 实时绘制）
- 时间感知色调（清晨 / 白天 / 黄昏 / 入夜 / 深夜自动切换）
- 卡片微动效（温度计水银波动 / 湿度呼吸 / 风力旋转 / 降水雨滴）
- 玻璃拟态 + 鼠标悬停 lift 效果

## 项目结构

```
weather api/
├── app/                       # 后端（Python + FastAPI）
│   ├── __init__.py
│   ├── main.py                # 应用入口，路由与全局异常处理
│   ├── weather_service.py     # 业务逻辑（对接高德API + 缓存 + adcode解析）
│   ├── schemas.py             # Pydantic 数据模型
│   ├── cache.py               # Redis 缓存封装（含熔断）
│   ├── config.py              # 配置管理
│   └── exceptions.py          # 自定义异常与错误码
├── static/                    # 前端（纯 HTML/CSS/JS）
│   └── index.html             # 唯一前端文件
├── .env                       # 环境变量（需自行创建，参考 .env.example）
├── .env.example               # 环境变量示例
├── requirements.txt           # Python 依赖
└── README.md
```

## 环境要求

- Python 3.9+
- 高德开放平台 API Key（Web 服务类型）
- Redis（可选，不装也能用，会自动降级）

## 快速开始

### 1. 申请高德 API Key

1. 访问 [高德开放平台](https://lbs.amap.com/)，注册账号
2. 进入控制台 → 应用管理 → 创建新应用
3. 添加 Key，**服务平台选择「Web服务」**
4. 复制生成的 Key

### 2. 配置环境变量

复制 `.env.example` 为 `.env`，填入你的 Key：

```bash
cp .env.example .env
```

```env
AMAP_API_KEY=你的高德Web服务Key
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 启动服务

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 5. 访问页面

浏览器打开：http://127.0.0.1:8000/index.html

输入城市名（如"北京"、"上海"、"广州"）即可查询。

## API 接口文档

启动后访问 Swagger UI 查看完整文档：http://127.0.0.1:8000/docs

### 接口列表

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/weather/now` | 实时天气查询 |
| GET | `/weather/forecast` | 未来预报查询 |
| POST | `/weather/batch` | 批量查询（最多3城） |
| GET | `/index.html` | 前端页面 |
| GET | `/` | 健康检查 |

### 实时天气 `GET /weather/now`

**参数**

| 名称 | 类型 | 必填 | 描述 |
|------|------|------|------|
| city | string | 否 | 城市名，如 `北京` |
| adcode | string | 否 | 6位城市编码，如 `110000` |

> `city` 与 `adcode` 二选一，同时提供时优先 `city`。

**成功响应**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "province": "北京",
    "city": "北京市",
    "adcode": "110000",
    "weather": "多云",
    "temperature": "30",
    "winddirection": "西南",
    "windpower": "4",
    "humidity": "40",
    "reporttime": "2026-06-27 11:32:18"
  }
}
```

### 天气预报 `GET /weather/forecast`

**成功响应**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "forecast": [
      {
        "date": "2026-06-27",
        "week": "5",
        "dayweather": "多云",
        "nightweather": "晴",
        "daytemp": "29",
        "nighttemp": "22",
        "daywind": "东南",
        "daypower": "≤3",
        "nightwind": "东南",
        "nightpower": "≤3"
      }
    ]
  }
}
```

### 批量查询 `POST /weather/batch`

```json
// 请求
{ "cities": ["北京", "上海", "广州"] }

// 响应
{
  "code": 0,
  "message": "success",
  "data": [
    { "city": "北京", "code": 0, "message": "success", "data": { ... } },
    { "city": "广州", "code": 1003, "message": "...", "data": null }
  ]
}
```

### 错误响应

```json
{
  "code": 1001,
  "message": "城市不存在: xxx"
}
```

| 错误码 | HTTP状态 | 含义 |
|--------|---------|------|
| 1001 | 404 | 城市不存在 |
| 1002 | 504 | 第三方服务超时 |
| 1003 | 502 | 第三方服务失败 |
| 1004 | 400/422 | 参数校验失败 |

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `AMAP_API_KEY` | (空) | **必填**，高德 Web 服务 Key |
| `AMAP_API_HOST` | `restapi.amap.com` | 高德 API 主机 |
| `REDIS_HOST` | `localhost` | Redis 地址 |
| `REDIS_PORT` | `6379` | Redis 端口 |
| `REDIS_DB` | `0` | Redis 库号 |
| `REDIS_PASSWORD` | (空) | Redis 密码 |
| `CACHE_TTL_NOW` | `600` | 实时天气缓存时长（秒） |
| `CACHE_TTL_FORECAST` | `3600` | 预报缓存时长（秒） |
| `API_TIMEOUT` | `5.0` | 高德 API 请求超时（秒） |

## 缓存策略

| 数据 | 缓存层级 | TTL |
|------|---------|-----|
| 城市名 → adcode | 进程内存 + Redis | 24 小时 |
| 实时天气 | Redis | 10 分钟 |
| 天气预报 | Redis | 1 小时 |

**降级机制**：Redis 不可用时自动熔断（60s 内跳过所有缓存操作），降级为直连高德 API，进程内存缓存仍生效。

## 关于 Redis

Redis **非必需**：

- **不装**：服务完全可用，每次查询直连高德 API，单次响应约 1-2s
- **装了**：缓存命中时响应 <0.1s，节省高德 API 调用额度

如需启用 Redis，最简单的方式：

```bash
docker run -d -p 6379:6379 redis
```

## 技术栈

**后端**：Python 3.9+ / FastAPI / httpx / redis / pydantic

**前端**：原生 HTML / CSS / JavaScript / Canvas

**数据源**：[高德开放平台天气 API](https://lbs.amap.com/api/webservice/guide/api/weatherinfo)

## 开发模式

代码改动自动重启：

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## 部署建议

- 生产环境建议启用 Redis（减少高德 API 调用）
- 反向代理用 Nginx，启动命令加 `--workers 2`（按 CPU 核数调整）
- 高德免费额度：日均调用上限较高，配合缓存个人项目完全够用
