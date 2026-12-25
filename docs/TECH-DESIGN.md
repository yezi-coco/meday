# MeDay技术架构与落地方案

> **文档版本**：v3.1（最终定稿 · 纯 iOS 展示端 + 方案 A 轻量 CLI + 两阶段部署版）  
> **配套 PRD**：[PRD.md](./PRD.md)  
> **后端栈**：Python 3.12 · FastAPI · SQLAlchemy 2.0 (Async) · Alembic · PostgreSQL 16 · 零重依赖 `meday` CLI  
> **客户端栈**：Swift 5.10 / SwiftUI · **独立 iOS 工程（`MeDay`，iOS 17+，零跨平台负担）**  
> **部署演进**：**Phase 1 前期 Windows Docker Desktop (WSL2)** → **Phase 4 后期 Mac mini (OrbStack) + Hermes**｜统一经 **Tailscale Serve** 提供私有 HTTPS

---

## 1. 系统总体架构

```mermaid
flowchart LR
    subgraph Clients["展示端（纯只读 + 轻运维）"]
        iOS["iOS App<br/>(APP_TOKEN)"]
    end

    subgraph AgentHost["AI 智能体宿主机（后期与后端同驻 Mac mini）"]
        Hermes["Hermes / 任意支持 Shell 的 Agent<br/>(按需加载 SKILL.md · 零常驻税)"]
        CLI["meday 轻量 CLI<br/>(紧凑文本输出 · Draft→Commit)"]
    end

    subgraph Host["自托管 Docker 宿主机<br/>前期: Windows (WSL2) / 后期: Mac mini (OrbStack)"]
        TS["Tailscale Serve<br/>私有 HTTPS (:443 → 127.0.0.1:8000)"]
        API["FastAPI Backend (127.0.0.1:8000)<br/>REST /api/v1 + OpenAPI + Draft 引擎"]
        Worker["APScheduler 定时任务<br/>(进程内 + PG Advisory Lock)"]
        PG[("PostgreSQL 16<br/>(仅 Docker 内网 5432)")]
        VolTokens[("Volume / 挂载: garmin_tokens")]
        VolBak[("每日备份: pg_backups")]
    end

    GarminCN["Garmin Connect CN<br/>(garmin.cn)"]

    iOS -- "Tailscale HTTPS /api/v1/*" --> TS
    TS --> API
    Hermes --> CLI
    CLI -- "本机直连 http://127.0.0.1:8000" --> API
    API <--> PG
    Worker <--> PG
    Worker <--> VolTokens
    Worker -- "garminconnect + curl_cffi" --> GarminCN
    PG -. "每日 pg_dump" .-> VolBak
```

### 关键架构决策
1. **放弃 13-Tool MCP，采用方案 A（`meday` CLI + `SKILL.md` + `Draft → Commit`）**：彻底消除常驻 JSON Schema Token 税与多轮重复写入 JSON 开销；后端不装 `mcp` 与任何大模型 SDK（`openai`/`anthropic`）。
2. **Tailscale Serve 替代公网 Caddy**：与用户现有应用 `MyTesla` 保持一致，免域名、免备案、免暴露 80/443；FastAPI 仅绑定宿主机 `127.0.0.1:8000`，由 `tailscale serve --bg 8000` 自动签发 TLS 证书并代理给 Tailnet 内设备。
3. **两阶段平滑迁徙**：`docker-compose.yml` 完全跨平台无宿主机强耦合，前期跑在 Windows Docker Desktop（WSL2），后期 Mac mini 到位后 15 分钟完成原样迁移。
4. **双 Token 权限模型**：
   - `APP_TOKEN`（iOS App）：`scope = read_sync`（全部 `GET` + `POST /api/v1/garmin/sync` + `GET /api/v1/workouts/{id}/detail`）。
   - `AGENT_TOKEN`（`meday` CLI / Hermes）：`scope = admin_rw`（完整读写与草稿提交权限）。

---

## 2. 后端工程结构（`backend/`）

```text
backend/
├── Dockerfile
├── docker-compose.yml           # 跨平台通用（Windows WSL2 & Mac mini OrbStack）
├── .env.example
├── pyproject.toml
├── alembic.ini
├── alembic/
│   └── versions/
├── app/
│   ├── main.py                  # FastAPI 入口、注册 lifespan 调度器与过期草稿清理
│   ├── config.py                # Pydantic BaseSettings（环境变量校验）
│   ├── db.py                    # AsyncEngine / AsyncSessionLocal
│   ├── auth.py                  # 双 Token Bearer / X-API-Key 鉴权依赖与 Scope 校验
│   ├── models/                  # SQLAlchemy 2.0 ORM 模型（10 张表）
│   │   ├── profile.py
│   │   ├── food.py
│   │   ├── meal.py
│   │   ├── draft.py             # meal_drafts 草稿暂存表
│   │   ├── metrics.py           # weights / daily_logs
│   │   └── workout.py           # workouts / garmin_sync_state
│   ├── schemas/                 # Pydantic v2 请求/响应 DTO
│   ├── services/                # 核心业务逻辑（REST 与 CLI 共享同一套）
│   │   ├── nutrition_calc.py    # 优先级营养计算、展示排序、热量换算
│   │   ├── target_service.py    # 目标按日生效、延后生效计划
│   │   ├── meal_service.py      # 餐食/食物 CRUD + 事务回写 DailyLog
│   │   ├── draft_service.py     # 批量模糊匹配、预演表生成、patch、原子 commit
│   │   ├── weight_service.py    # 体重 upsert（garmin > agent 权威性）
│   │   ├── stats_service.py     # is_unusable_day、当天<50%绿态、calibratedAvgBurn、看板聚合
│   │   ├── ai_context_service.py# GET /api/v1/ai/context 复盘聚合包
│   │   ├── garmin_service.py    # 封装原 garmin_bridge.py 逻辑 + 锁 + 退避冷却
│   │   └── library_service.py   # 食物库精确/别名/模糊匹配与 CRUD
│   └── routers/
│       ├── health.py            # GET /health（公开）
│       ├── dashboard.py         # GET /api/v1/dashboard（双端首页一次性聚合）
│       ├── drafts.py            # /api/v1/meals/preview, /drafts/{id}, /commit
│       ├── meals.py             # /api/v1/meals, /api/v1/foods
│       ├── weights.py           # /api/v1/weights
│       ├── days.py              # /api/v1/days
│       ├── library.py           # /api/v1/library
│       ├── profile.py           # /api/v1/profile
│       ├── workouts.py          # /api/v1/workouts, /detail
│       ├── garmin.py            # /api/v1/garmin/status, /sync
│       └── ai.py                # /api/v1/ai/context
├── cli/
│   ├── meday.py                    # 零重依赖轻量 CLI（仅 Python 标准库 urllib）
│   └── SKILL.md                 # Hermes / 智能体按需加载的极简技能说明（~500 tokens）
└── scripts/
    ├── migrate_from_mac.py      # Mac SwiftData + UserDefaults 一次性无损迁移
    ├── backup_pg.sh             # Linux/macOS 通用每日 pg_dump 压缩与 30 天轮转
    ├── backup_pg.ps1            # Windows 前期任务计划备份脚本
    └── garmin_reauth.py         # Token 过期时交互式重新登录脚本
```

### 核心 Python 依赖（`pyproject.toml`）
- Web 与校验：`fastapi>=0.115`、`uvicorn[standard]>=0.32`、`pydantic>=2.9`、`pydantic-settings>=2.6`
- 数据库与迁移：`sqlalchemy[asyncio]>=2.0.35`、`asyncpg>=0.30`、`alembic>=1.14`
- 调度与工具：`apscheduler>=3.10`、`httpx>=0.27`
- Garmin 同步：`garminconnect`、`curl_cffi`（保留国区 `garmin.cn` 死策略跳过补丁）
- **`cli/meday.py`**：纯 Python 标准库实现（`urllib` + `json` + `argparse`），直接拷贝到任何电脑即可秒跑，无需装 venv。

---

## 3. PostgreSQL 数据库设计（10 张表 · 可执行级 DDL）

> 时间口径约定：所有业务日期列（`DATE`）按用户默认时区 `Asia/Shanghai` 语义存储，时间戳使用 `TIMESTAMPTZ`。

```sql
-- 1. 用户基础档案（单用户默认 id=1）
CREATE TABLE user_profiles (
    id                 SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    daily_target_kcal  NUMERIC(7,2) NOT NULL DEFAULT 1900,
    carb_target_g      NUMERIC(6,2) NOT NULL DEFAULT 265,
    protein_target_g   NUMERIC(6,2) NOT NULL DEFAULT 80,
    fat_target_g       NUMERIC(6,2) NOT NULL DEFAULT 58,
    height_cm          NUMERIC(5,2) NOT NULL DEFAULT 176,
    target_weight_kg   NUMERIC(5,2) NOT NULL DEFAULT 60.0,
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 2. 分阶段生效目标
CREATE TABLE target_schedules (
    id                 BIGSERIAL PRIMARY KEY,
    effective_date     DATE         NOT NULL UNIQUE,
    daily_target_kcal  NUMERIC(7,2) NOT NULL,
    carb_target_g      NUMERIC(6,2) NOT NULL,
    protein_target_g   NUMERIC(6,2) NOT NULL,
    fat_target_g       NUMERIC(6,2) NOT NULL,
    note               TEXT         NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 3. 食物库（每 100g 基准）
CREATE TABLE food_library (
    id                 BIGSERIAL PRIMARY KEY,
    name               TEXT         NOT NULL UNIQUE,
    alias              TEXT         NOT NULL DEFAULT '',   -- 英文逗号分隔别名
    kcal               NUMERIC(7,2) NOT NULL DEFAULT 0,
    carb               NUMERIC(6,2) NOT NULL DEFAULT 0,
    protein            NUMERIC(6,2) NOT NULL DEFAULT 0,
    fat                NUMERIC(6,2) NOT NULL DEFAULT 0,
    serving            NUMERIC(6,2) NOT NULL DEFAULT 100,
    category           TEXT         NOT NULL DEFAULT '其他',
    note               TEXT         NOT NULL DEFAULT '',
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_food_library_category ON food_library(category);

-- 4. 餐次主表
CREATE TABLE meals (
    id                 BIGSERIAL PRIMARY KEY,
    meal_date          DATE         NOT NULL,
    meal_time          TIME         NOT NULL,
    meal_type          SMALLINT     NOT NULL CHECK (meal_type BETWEEN 0 AND 3), -- 0早 1午 2晚 3下午茶
    status             SMALLINT     NOT NULL DEFAULT 1,
    advice_badge       TEXT,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_meals_date_type ON meals(meal_date, meal_type);

-- 5. 食物明细表（级联删除）
CREATE TABLE meal_foods (
    id                 BIGSERIAL PRIMARY KEY,
    meal_id            BIGINT       NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
    sort_order         INT          NOT NULL DEFAULT 0,
    name               TEXT         NOT NULL,
    grams              NUMERIC(7,2) NOT NULL CHECK (grams >= 0),
    kcal               NUMERIC(8,2) NOT NULL,
    carb_kcal          NUMERIC(8,2) NOT NULL DEFAULT 0,
    protein_kcal       NUMERIC(8,2) NOT NULL DEFAULT 0,
    fat_kcal           NUMERIC(8,2) NOT NULL DEFAULT 0
);
CREATE INDEX idx_meal_foods_meal_id ON meal_foods(meal_id);

-- 6. 体重表（逐日一条，Garmin > Agent）
CREATE TABLE weights (
    weight_date        DATE         PRIMARY KEY,
    measured_time      TIME         NOT NULL DEFAULT '08:00',
    kg                 NUMERIC(5,2) NOT NULL CHECK (kg > 0 AND kg < 300),
    source             TEXT         NOT NULL DEFAULT 'agent' CHECK (source IN ('agent', 'garmin', 'migration')),
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 7. 每日汇总缓存表（未来日期绝不写入！）
CREATE TABLE daily_logs (
    log_date           DATE         PRIMARY KEY,
    intake_kcal        NUMERIC(8,2) NOT NULL DEFAULT 0,
    burn_kcal          NUMERIC(8,2) NOT NULL DEFAULT 0,     -- 已折算: 1850 + active_kcal * 0.575
    state              SMALLINT     NOT NULL DEFAULT -1,
    source             SMALLINT     NOT NULL DEFAULT 0,     -- 0手工/汇总 1Garmin
    steps              INT          NOT NULL DEFAULT 0,
    resting_hr         INT          NOT NULL DEFAULT 0,
    active_kcal        NUMERIC(8,2) NOT NULL DEFAULT 0,
    sleep_seconds      INT          NOT NULL DEFAULT 0,
    is_partial         BOOLEAN      NOT NULL DEFAULT FALSE, -- 仅今日可为 true
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 8. 训练记录表
CREATE TABLE workouts (
    id                 BIGSERIAL PRIMARY KEY,
    remote_id          BIGINT       UNIQUE,
    started_at         TIMESTAMPTZ  NOT NULL,
    title              TEXT         NOT NULL,
    workout_type       SMALLINT     NOT NULL DEFAULT 0,     -- 0跑 1力量 2骑 3游 4步 5其他
    distance_km        NUMERIC(7,3) NOT NULL DEFAULT 0,
    duration_seconds   INT          NOT NULL DEFAULT 0,
    moving_seconds     INT          NOT NULL DEFAULT 0,
    avg_pace_sec_km    INT          NOT NULL DEFAULT 0,
    kcal               NUMERIC(7,2) NOT NULL DEFAULT 0,
    avg_hr             INT          NOT NULL DEFAULT 0,
    max_hr             INT          NOT NULL DEFAULT 0,
    training_load      NUMERIC(6,2) NOT NULL DEFAULT 0,
    te_label           TEXT         NOT NULL DEFAULT '',
    detail_json        JSONB,
    detail_fetched_at  TIMESTAMPTZ,
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_workouts_started_at ON workouts(started_at DESC);

-- 9. Garmin 同步状态（单行表）
CREATE TABLE garmin_sync_state (
    id                  SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    user_name           TEXT         NOT NULL DEFAULT '',
    last_sync_at        TIMESTAMPTZ,
    last_attempt_at     TIMESTAMPTZ,
    last_error          TEXT,
    last_summary        TEXT,
    token_status        TEXT         NOT NULL DEFAULT 'unknown',
    yesterday_retry_day DATE,
    acwr_json           JSONB,
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 10. 批量餐食预演草稿表（Draft → Commit，30 分钟自动过期）
CREATE TABLE meal_drafts (
    id                 TEXT         PRIMARY KEY,            -- 短 ID，如 d_8f2a9c
    payload_json       JSONB        NOT NULL,               -- 多天餐次与已解析食物明细
    unmatched_json     JSONB        NOT NULL DEFAULT '[]'::jsonb, -- 未命中食物名清单
    all_matched        BOOLEAN      NOT NULL DEFAULT FALSE,
    expires_at         TIMESTAMPTZ  NOT NULL,
    committed_at       TIMESTAMPTZ,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_meal_drafts_expires_at ON meal_drafts(expires_at);
```

### `daily_logs` 事务回写与四态染色规则
- 任意修改 `meals` / `meal_foods` / `target_schedules` 或提交 `meal_drafts` 后，在同一 Async 事务内调用 `refresh_daily_intake(session, affected_dates)`，严格过滤 `d <= today_shanghai`。
- 服务端计算的 `heat_state` 统一遵循：**当天（`d == today`）且 `ratio < 0.50` 返回 `"good"`（绿色）**；仅历史日（`d < today`）且 `ratio < 0.50` 返回 `"missing"`（灰色）；其余按 `≤ 1.05` `"good"`、`(1.05, burn]` `"warn"`、其余 `"over"`。

---

## 4. API 接口契约规范（`/api/v1/*`）

### 4.1 统一响应封装与鉴权
- 鉴权请求头：`Authorization: Bearer <TOKEN>`（兼容 `X-API-Key` / `X-MeDay-Token`）。
- 统一成功：`{"ok": true, "data": { ... }}`；统一错误：`{"ok": false, "error": "...", "code": "..."}`。
- 常用错误码：`UNAUTHORIZED (401)`、`FORBIDDEN (403)`、`BAD_REQUEST (400)`、`NOT_FOUND (404)`、`DRAFT_EXPIRED (410)`、`DRAFT_ALREADY_COMMITTED (409)`、`SYNC_IN_PROGRESS (409)`、`GARMIN_TOKEN_EXPIRED (502)`。

### 4.2 完整路由表

| 分组 | 方法与路径 | 最小权限 | 说明 |
|---|---|:---:|---|
| 健康检查 | `GET /health` | 公开 | 服务状态、版本、数据库连通性与服务器时间 |
| **聚合看板** | `GET /api/v1/dashboard?date=&scope=week&period_start=&month=&weight_days=30` | `read_sync` | 双端首页一次性拉取（目标、四餐、近 7 日消耗、周/月图、月日历、体重均线、Garmin 状态） |
| **批量预演** | `POST /api/v1/meals/preview?commit_if_matched=false` | `admin_rw` | 批量套用口径 + 模糊匹配食物库 + 生成 `draft_id`；单餐且全命中时可直写 |
| **草稿补录** | `PATCH /api/v1/meals/drafts/{draft_id}` | `admin_rw` | 仅补充联网搜索到的未命中食物营养（支持 `save_to_library: true`） |
| **草稿提交** | `POST /api/v1/meals/drafts/{draft_id}/commit` | `admin_rw` | 凭 `draft_id` 单事务原子落库所有天次（零重复明细） |
| 餐食 | `GET /api/v1/meals?date=YYYY-MM-DD&type=` | `read_sync` | 查询指定日餐卡（食物已按主食→油→配菜排好序） |
| 餐食 | `POST /api/v1/meals` | `admin_rw` | 新增或追加单餐（默认 `mode="append"`） |
| 餐食 | `DELETE /api/v1/meals` | `admin_rw` | 删除整餐 |
| 食物 | `PATCH /api/v1/foods/{food_id}` / `DELETE /api/v1/foods/{food_id}` | `admin_rw` | 修改克重或删除单条食物并回写 `daily_logs` |
| 体重 | `GET /api/v1/weights?from=&to=` / `POST` / `DELETE` | 读/写 | 体重序列（含 7 日滑动均线）、同日 upsert |
| 日汇总 | `GET /api/v1/days?from=&to=` | `read_sync` | 每日摄入、消耗、目标、完整日标记、`heat_state` |
| 食物库 | `GET /api/v1/library?q=&category=` / `POST` / `DELETE /{id}` | 读/写 | 食物库查询与包装食品基准维护（后端与 `meday` CLI 使用） |
| 目标 | `GET /api/v1/profile` / `PATCH /api/v1/profile` | 读/写 | 当前目标、今日生效目标与 `target_schedules` |
| 训练 | `GET /api/v1/workouts?limit=30&offset=0` | `read_sync` | 训练列表 + 近 7 天汇总 + ACWR（非距离运动返回 `avg_hr`/`training_load`） |
| 训练 | `GET /api/v1/workouts/{id}/detail?force=false` | `read_sync` | 单次训练明细（30 天数据库缓存，含心率区间占比与每公里配速） |
| Garmin | `GET /api/v1/garmin/status` / `POST /api/v1/garmin/sync?days=14` | `read_sync` | 同步状态与防并发手动触发 |
| **AI 聚合** | `GET /api/v1/ai/context?days=14` | `read_sync` | 一次性返回目标 + N 天汇总/餐食 + 体重趋势 + 训练与 ACWR |

### 4.3 `Draft → Commit` 示例（Case 1：周末批量备 5 天午餐）

```json
// POST /api/v1/meals/preview
{
  "entries": [
    {
      "dates": ["2026-12-28", "2026-12-29", "2026-12-30"],
      "type": "lunch",
      "foods": [
        { "name": "米饭（生重）", "grams": 75 },
        { "name": "油", "grams": 20 },
        { "name": "小象超市糯米笋", "grams": 100 },
        { "name": "圣农-鸡胸肉", "grams": 90 }
      ]
    },
    {
      "dates": ["2026-12-31", "2027-01-01"],
      "type": "lunch",
      "foods": [
        { "name": "米饭（生重）", "grams": 75 },
        { "name": "油", "grams": 20 },
        { "name": "圣农-鸡胸肉", "grams": 100 }
      ]
    }
  ]
}
```
> 后端自动将 `米饭（生重）` 套用 `346/77.9/7.4/0.8`，`油` 默认映射至 `山姆-牛油果油`（`884/0/0/100`），模糊命中 `圣农-鸡胸肉`，并返回 `draft_id: "d_8f2a9c"`、`all_matched: false`、`unmatched: ["小象超市糯米笋"]`。智能体仅针对 `小象超市糯米笋` 联网检索后调用 `PATCH /api/v1/meals/drafts/d_8f2a9c`，用户确认后仅调用 `POST /api/v1/meals/drafts/d_8f2a9c/commit` 原子落库。

---

## 5. 轻量 `meday` CLI 与 Hermes Skill 集成（方案 A）

`cli/meday.py` 为单文件零依赖工具，通过环境变量读取配置（默认直连本机，毫秒级延迟）：
```bash
export MEDAY_API_URL="http://127.0.0.1:8000"   # 远端调试可改为 Tailscale HTTPS 地址
export MEDAY_AGENT_TOKEN="meday_agent_..."
```

### 核心命令集（面向 LLM 优化的紧凑文本输出）

| 命令 | 用途 | 对应接口 |
|---|---|---|
| `meday preview --json '<payload>'` | 批量预演、匹配食物库、返回紧凑表与 `draft_id` | `POST /api/v1/meals/preview` |
| `meday patch <draft_id> --json '<items>'` | 仅补入未命中项营养（可加 `--save-lib` 顺便入库） | `PATCH /api/v1/meals/drafts/{id}` |
| `meday commit <draft_id>` | 用户确认后原子落库（极短输出） | `POST /api/v1/meals/drafts/{id}/commit` |
| `meday add --date today --type dinner --auto "悦鲜活牛奶:100,猕猴桃:80"` | 临时加餐快捷入口（全命中直接落库，未命中自动转草稿） | `POST /api/v1/meals/preview?commit_if_matched=true` |
| `meday meals --date today` | 查看当日餐卡与 `food_id` | `GET /api/v1/meals` |
| `meday rm <food_id>` / `meday set <food_id> <grams>` | 删除或修改单条食物克重 | `DELETE` / `PATCH /api/v1/foods/{id}` |
| `meday weight <kg> [--raw] [--date YYYY-MM-DD]` | 记录体重（`--raw` 自动减 `0.2 kg`） | `POST /api/v1/weights` |
| `meday lib --q 鸡胸肉` / `meday lib-add --json '...'` | 搜索或录入食物库（支持 `--kj` 自动 ÷ `4.184`） | `GET` / `POST /api/v1/library` |
| `meday context --days 14` | 一键获取紧凑复盘报告 | `GET /api/v1/ai/context?days=14` |
| `meday profile [--kcal ... --effective ...]` | 读取或调档营养目标 | `GET` / `PATCH /api/v1/profile` |
| `meday sync [--days 14]` | 触发 Garmin 增量同步 | `POST /api/v1/garmin/sync` |

配套 [AGENT-GUIDE-TEMPLATE.md](./AGENT-GUIDE-TEMPLATE.md) 可直接作为 Hermes 的 `SKILL.md` 按需加载（平时对话 **0 tokens** 常驻开销）。

---

## 6. Garmin（`garmin.cn`）同步容器化方案

- 复用原 `backend/reference/garmin_bridge.py` 核心逻辑重构为 `app/services/garmin_service.py`，保留 `DEAD_CN_STRATEGIES` 跳过补丁。
- Token 目录挂载至容器 `/data/garmin_tokens`（`GARMINTOKENS=/data/garmin_tokens`）。家用宽带 IP 访问 `garmin.cn` SSO 比云机房 IP 更稳定、风控更少。
- **定时增量同步**（`Asia/Shanghai`）：每日 `07:30`、`13:00`、`22:00`，动态窗口 `clamp(3, 14, days_since_last + 2)`；每日 `00:05` 清理历史 `is_partial`。
- **互斥与缓存**：PostgreSQL Advisory Lock `pg_try_advisory_lock(88765001)` 防并发；失败退避 60 分钟；训练明细缓存 30 天。
- **Token 续签 SOP**：设置页红点提示 `token_expired` 时，在宿主机执行 `docker exec -it meday-api python scripts/garmin_reauth.py`。

---

## 7. 两阶段自托管部署方案（Windows → Mac mini）

### 7.1 跨平台通用 `docker-compose.yml`

```yaml
services:
  postgres:
    image: postgres:16-alpine
    container_name: meday-pg
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-meday}
      POSTGRES_USER: ${POSTGRES_USER:-meday}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?required}
      TZ: Asia/Shanghai
    volumes:
      - pg_data:/var/lib/postgresql/data
      - ./backups:/backups
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-meday}"]
      interval: 10s
      timeout: 5s
      retries: 5
    # 仅限 Docker 内网访问，不暴露 5432 到宿主机

  api:
    build: .
    container_name: meday-api
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    env_file: .env
    environment:
      TZ: Asia/Shanghai
      GARMINTOKENS: /data/garmin_tokens
    volumes:
      - ./garmin_tokens:/data/garmin_tokens
    command: >
      sh -c "alembic upgrade head &&
             uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"
    ports:
      - "127.0.0.1:8000:8000"   # 仅本机监听，由 Tailscale Serve 对外网提供私有 HTTPS

volumes:
  pg_data:
```

### 7.2 `.env.example`
```dotenv
DATABASE_URL=postgresql+asyncpg://meday:CHANGE_ME@postgres:5432/meday
POSTGRES_DB=meday
POSTGRES_USER=meday
POSTGRES_PASSWORD=CHANGE_ME
APP_TOKEN=meday_app_GENERATE_32BYTES_HEX
AGENT_TOKEN=meday_agent_GENERATE_32BYTES_HEX
GARMIN_IS_CN=1
GARMIN_SYNC_CRON_HOURS=7,13,22
```

### 7.3 前期部署：Windows Docker Desktop（WSL2）+ Tailscale
1. 安装 Docker Desktop（启用 WSL2 引擎）与 Tailscale（登录同一 Tailnet，保持与 `MyTesla` 一致）。
2. 在项目目录（如 `D:\MeDay\backend`）放置 `.env` 与 `garmin_tokens/`（从现有 Mac `~/.garminconnect` 拷贝），运行：
   ```powershell
   docker compose up -d --build
   tailscale serve --bg 8000
   ```
   执行 `tailscale serve status` 获取专属 HTTPS 地址（如 `https://win-pc.<tailnet>.ts.net`）。
3. 电源设置：开启「接通电源时永不休眠」；通过 Windows 任务计划程序每日凌晨 `04:00` 执行 `scripts/backup_pg.ps1` 导出压缩备份至 `./backups/`（并建议指向 OneDrive / iCloud 同步目录）。
4. 本机 / Mac 开发机使用 `cli/meday.py` 时，只需配置 `MEDAY_API_URL` 与 `MEDAY_AGENT_TOKEN`。

### 7.4 后期无损迁移 SOP：Windows → Mac mini（OrbStack）+ Hermes
预计停机时间 `< 10 分钟`，零数据丢失：
1. **Windows 导出备份**：
   ```powershell
   docker exec meday-pg pg_dump -U meday -Fc meday > meday_migrate.dump
   ```
   将 `meday_migrate.dump`、`.env`、`garmin_tokens/` 拷贝至 Mac mini `~/MeDay/backend/`。
2. **Mac mini 启动（推荐 OrbStack）**：
   - 系统设置关闭休眠、开启「断电后自动启动」、安装 Tailscale 与 OrbStack。
   ```bash
   cd ~/MeDay/backend
   docker compose up -d postgres
   docker exec -i meday-pg pg_restore -U meday -d meday --clean --if-exists < meday_migrate.dump
   docker compose up -d --build api
   tailscale serve --bg 8000
   ```
3. **验证与切换**：
   - 对比 `GET /api/v1/days` 与 `GET /api/v1/weights` 条数及总热量一致；
   - 在 Mac mini 安装 `cli/meday.py`（`MEDAY_API_URL=http://127.0.0.1:8000`）并将 `cli/SKILL.md` 挂载给 **Hermes**；
   - 在 iPhone App「设置 → 后端服务连接」将地址更新为 `https://macmini.<tailnet>.ts.net`（Token 不变，即刻连通）；
   - 配置宿主机 `crontab` 每日 `04:00` 跑 `backup_pg.sh` 并同步备份包至 iCloud Drive，最后停用 Windows 容器。

---

## 8. iOS 独立工程架构方案（`ios/`）

不再构建 macOS/iOS 共享 SPM 或维护双主题，直接创建纯净轻量的 **iOS 17+ 独立 Xcode 工程**（零 `#if os(macOS)` / `NSFont` 条件编译，构建更快、代码更干净）：

```text
ios/
├── MeDay.xcodeproj      # 单一 Target：MeDay（iOS 17+）
└── MeDay/
    ├── App/
    │   ├── MeDayApp.swift  # 入口、注册 Allo 字体、监听 scenePhase 与跨零点
    │   └── AppState.swift       # 4-Tab 选中态 & 跨 Tab 共享 viewedDate 协调器
    ├── Core/
    │   ├── APIClient.swift      # URLSession async/await + Bearer 鉴权 + 统一错误处理
    │   ├── AuthStore.swift      # Keychain 存取 Tailscale HTTPS URL & APP_TOKEN
    │   ├── SnapshotCache.swift  # SWR 磁盘 JSON 缓存（Caches/snapshots/）
    │   ├── DTOs.swift           # 与 FastAPI Pydantic Schema 一一对应的 Codable 模型
    │   └── SyncStore.swift      # @MainActor ObservableObject
    ├── DesignSystem/
    │   ├── CrispLightTheme.swift# #F2F2F7 画布 / #FFFFFF 20pt 卡片 / 四态高对比语义色
    │   ├── AppFont.swift        # UIFont 注册 Allo-*.otf + PingFang SC 级联 & 等宽数字
    │   ├── GlassChrome.swift    # 悬浮 Liquid Glass（iOS 26 .glassEffect() 回退 .ultraThinMaterial）
    │   ├── Formatters.swift     # 全局缓存 DateFormatter / NumberFormatter
    │   └── Components/          # MacroRatioBar (3.2pt) / MetricGrid / SemiArcGauge / MacroSegmentRing / BmiPinBar
    └── Features/
        ├── Today/               # Tab 1：半圆仪表盘 + 3 分餐小卡 + 早午茶晚独立餐卡
        ├── Trends/              # Tab 2：周/月全宽柱图 + Drag Scrub + 左右滑切月日历 + Half-Sheet + 体重/BMI
        ├── Training/            # Tab 3：训练列表（力量自适应指标）+ Push 训练详情（Z2–Z5 彩色图例）
        ├── Settings/            # Tab 4：居中顶栏分组设置（已连接状态 / 只读目标 / 缓存 / 版本）
        └── Onboarding/          # 首次连接引导 & 服务连接编辑 Sheet
```

### 关键实现细节
1. **字体与排版**：`assets/Fonts/Allo-*.otf` 直接打包进 iOS App Bundle，`CTFontManagerRegisterFontsForURL` 启动注册；半圆仪表盘 `%` 弱化排版使用独立 `Text` 基线对齐组合。
2. **SWR 离线秒开**：启动优先读取本地磁盘快照 `< 50ms` 渲染首帧，随后经 Tailscale 静默刷新并原子覆写缓存。
3. **图表按住滑动（Drag Scrub）**：Swift Charts `.chartOverlay` + `DragGesture(minimumDistance: 0)`，读数条固定于图表上方防手指遮挡，跨点触发 `UIImpactFeedbackGenerator(.light)`。
4. **旧版 macOS 工程处置**：现有 `Sources/HealthData/` 保持冻结，不作重构，仅在 Phase 2 作为 `migrate_from_mac.py` 的只读历史数据源；迁移核对完成后归档。

---

## 9. 历史数据无损迁移方案（`migrate_from_mac.py`）

从现有 Mac 一次性只读读取并导入 PostgreSQL（前期导入 Windows Docker）：
1. 读取 SQLite：`file:$HOME/Library/Application Support/default.store?mode=ro`（`unix_ts = ZDATE + 978307200`）。
2. 读取食物库：`defaults export com.yezi.HealthData -` + `plistlib` 解析 `healthdata.foodLibrary.v2`。
3. 事务导入（支持 `--dry-run`），自动输出源/目标条数与每日总热量核对报告，要求 `max_diff < 0.1 kcal`。

---

## 10. 分阶段实施路线图与验收（精简为 4 阶段）

| 阶段 | 核心交付物 | 预计工期 | 里程碑验收标准 |
|---|---|---:|---|
| **Phase 1：后端 + `meday` CLI + Windows 部署** | FastAPI + PostgreSQL 10 表/Alembic + REST `/api/v1/*` + **`Draft → Commit`** + **`cli/meday.py` & `SKILL.md`** + Garmin Worker + Windows Docker & `tailscale serve` | 4–5 天 | Tailscale HTTPS `/health` 200；`meday preview → patch → commit` 跑通周末 5 天备餐；`meday add --auto` 跑通库内直写；Garmin 同步成功 |
| **Phase 2：旧 Mac 历史数据无损迁移** | `migrate_from_mac.py` 只读导入 Windows PG + `backup_pg.ps1` 每日任务上线（完成后旧 Mac App 归档退役） | 0.5–1 天 | 对账误差 `< 0.1 kcal`，0 条丢失，压缩备份包正常生成 |
| **Phase 3：纯 iOS App 开发与真机上线** | 独立 `ios/` 工程（4-Tab FloatingTabBar 齿轮设置图标）、`SemiArcGauge`（当天 `< 50%` 绿态）、去冗余宏量横条与硬分割线、`3.2pt` `MacroRatioBar`、早午茶晚顺序与场景图标、`#F3F4F6` 周指标条、深灰黑日历月标题 + 左右滑切月、圆形 BMI 指针、自适应力量训练卡、Z2–Z5 彩色图例、单色元信息图标、统一居中设置顶栏（`已连接 · 18ms` / `1.0.0`）及全局 `.refreshable` | 5–7 天 | 与 [PRD.md](./PRD.md) 中 7 张最终高清原型 100% 一致；冷启动 SWR 秒开；外出通过 Tailscale 实时查看 |
| **Phase 4：Mac mini 到位迁移 & Hermes 接入** | 按 §7.4 从 Windows 迁至 Mac mini（OrbStack）；挂载 `meday` CLI + `SKILL.md` 给 Hermes；开启 iCloud 自动异地备份 | 0.5 天 | Hermes 手机语音/文字直连 `meday` CLI 稳定记餐，iPhone App 无感切换至 `macmini.<tailnet>.ts.net` |
