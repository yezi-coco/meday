# MeDay 产品需求文档（PRD）

> **文档版本**：v3.1（最终定稿 · 纯 iOS 展示端 + 方案 A 轻量 CLI + 两阶段自托管版）  
> **更新日期**：2026-12-25  
> **设计体系**：iOS 采用 **Crisp Light + 悬浮 Liquid Glass**（`#F2F2F7` + 纯白 `20pt` 卡片 + `Allo` 字体）  
> **产品形态**：自托管 Docker 后端（**前期 Windows Docker → 后期 Mac mini + Hermes**，统一经 **Tailscale** 内网 HTTPS 接入）+ **独立 iOS 纯展示端** + **方案 A（`meday` 轻量 CLI + `SKILL.md` + `Draft → Commit`）**

---

## 1. 产品概述与架构升级目标

### 1.1 背景与痛点
原 **HealthDataMac** 为单机版 macOS 应用，存在以下结构性限制：
1. **数据孤岛**：核心业务数据锁在 Mac 本地 SwiftData（`default.store`）与 `UserDefaults`（`healthdata.foodLibrary.v2`）中，无法跨 iPhone / Mac 实时查看。
2. **智能体耦合高、入口受限**：本地 REST 接口（`127.0.0.1:18765`）仅在 Mac App 运行时监听，外出用手机与 AI 智能体对话时无法直接记录饮食或查询复盘数据。
3. **内置 AI 维护成本高**：App 内集成了 `OpenAIClient` / `AICoach` / `DietParseService` / `ChatFlowEngine` / `UsageTracker` 等一整套调用大模型的模块，与用户偏好的「直接与外部成熟 AI 智能体对话」习惯重叠。
4. **Garmin 同步受限于本机环境**：依赖本机 Python `garmin-mcp` 环境，Mac 关机或不在身边时数据滞后。

### 1.2 升级目标
将系统重构为 **「私有自托管单一数据源 + 纯 iOS 展示客户端 + 极轻量 `meday` CLI 零耦合接入层」**：
- **后端服务（Docker 部署，前期 Windows → 后期迁移 Mac mini）**：统一托管所有数据、业务统计口径、Garmin（`garmin.cn`）自动/手动同步，对外提供标准 **REST API + OpenAPI 3.1**、**`Draft → Commit` 批量预演/暂存接口** 与 **AI 复盘聚合接口**。**服务端本身不调用任何大模型 API。**
- **私有网络互联（Tailscale）**：沿用与 MyTesla 相同的 Tailscale 组网方式，通过 `tailscale serve` 提供私有 HTTPS 端点（`https://<host>.<tailnet>.ts.net`），零公网端口暴露、免备案、免自管证书。
- **iOS App（唯一客户端）**：定位为**纯粹的数据展示层 + 极轻运维操作**（下拉刷新、触发同步、配置服务地址与 Token、清除缓存），按定稿的 4-Tab 清爽高对比设计独立开发。**原 macOS App 不再改造维护，仅作为历史数据迁移源，迁移核对完成后归档退役。**
- **外部 AI 智能体（方案 A · 零耦合 & 省 Token）**：放弃高常驻税的重型协议，采用 **`meday` 轻量 CLI + 按需加载的极简 `SKILL.md`**，配合后端 **`Draft → Commit` 两段式协议**，完美覆盖「周末多天批量备餐确认」与「外出随手记餐」两大场景（后期搭配 Mac mini 上的 **Hermes** 网关实现手机语音/文字直连 CLI）。

---

## 2. 目标用户与核心使用闭环

### 2.1 目标用户
- **单一核心用户（个人自托管）**：使用 Garmin Forerunner 965（国区 `garmin.cn`）记录训练与日常消耗，习惯以生重/克重精细追踪减脂与维持期饮食，日常同时使用 iPhone 与 Mac 查看进度，并习惯在周末集中备餐、工作日临时加餐。

### 2.2 四大核心使用闭环

```mermaid
sequenceDiagram
    autonumber
    actor User as 用户
    participant Agent as AI 智能体 / Hermes
    participant CLI as meday 轻量 CLI
    participant Backend as Docker 后端（Windows / Mac mini）
    participant Garmin as Garmin Connect CN
    participant iOS as iOS App（Tailscale）

    Note over User,iOS: 闭环 A1 · 周末批量备餐 / 含未入库外食（Draft → Commit）
    User->>Agent: "下周5天午餐：每餐生米75g、油20g；3天糯米笋100g+鸡胸90g；2天鸡胸100g"
    Agent->>CLI: meday preview（1 次批量请求）
    CLI->>Backend: POST /api/v1/meals/preview
    Backend-->>CLI: 返回 draft_id、已命中汇总表、unmatched=["小象超市糯米笋"]
    Agent->>Agent: 仅对未命中项联网搜索营养表
    Agent->>CLI: meday patch <draft_id> 补入估算
    CLI-->>Agent: 输出精简确认表
    Agent-->>User: 展示每餐热量汇总，等待确认
    User->>Agent: "确认"
    Agent->>CLI: meday commit <draft_id>（无需重发 20 条明细！）
    CLI->>Backend: POST /api/v1/meals/drafts/{id}/commit
    Backend->>Backend: 单事务原子写入多天餐食 + 仅 <= 今日回写 DailyLog
    iOS->>Backend: 下拉刷新 / 激活（Tailscale HTTPS）

    Note over User,iOS: 闭环 A2 · 临时加餐（库内精准全命中 → 直写）
    User->>Agent: "今天晚餐加 100ml 悦鲜活牛奶和猕猴桃 80g"
    Agent->>CLI: meday add --auto-commit
    CLI->>Backend: POST /api/v1/meals/preview?commit_if_matched=true
    Backend-->>CLI: all_matched=true → 直接落库并返回最新今日预算
    Agent-->>User: 回报本次热量与今日剩余预算（1 轮完成）

    Note over User,iOS: 闭环 B · 周期减脂复盘与目标调整
    User->>Agent: "帮我复盘近 14 天减脂进度"
    Agent->>CLI: meday context --days 14
    CLI->>Backend: GET /api/v1/ai/context?days=14
    Backend-->>CLI: 紧凑摘要（摄入/消耗/盈亏/体重/训练/目标）
    Agent-->>User: 输出复盘结论与调档建议
    User->>Agent: "同意，下周一调至 1900 kcal"
    Agent->>CLI: meday profile --kcal 1900 --effective YYYY-MM-DD

    Note over Backend,Garmin: 闭环 C · 运动与每日消耗自动同步
    Backend->>Garmin: 定时增量拉取（07:30 / 13:00 / 22:00）
    Garmin-->>Backend: 每日汇总 / 训练列表 / 体重 / ACWR
    Backend->>Backend: 折算消耗（1850 + active × 0.575）并幂等落库
    iOS->>Backend: 打开「训练详情」按需拉取明细（30 天缓存）
```

---

## 3. 功能范围与三端职责边界

### 3.1 三端职责矩阵

| 模块 / 能力 | Docker 后端中台 | iOS App（纯展示端） | 外部智能体（`meday` CLI） |
|---|:---:|:---:|:---:|
| 餐食 / 食物明细 **读取** | ✅ API 输出 | ✅ 展示 | ✅ `meday meals` / REST |
| 餐食 / 食物明细 **增删改** | ✅ API + 口径回写 | ❌ 不提供 | ✅ 全权负责 |
| 批量预演与草稿暂存（`Draft → Commit`） | ✅ `meal_drafts` 表 | — | ✅ `meday preview/patch/commit` |
| 食物库 **浏览 / 搜索** | ✅ API 输出 | ❌ 不展示（后端保留） | ✅ 自动模糊匹配 / `meday lib` |
| 食物库 **新增 / 更新** | ✅ API | ❌ 不提供 | ✅ 营养表换算录入 |
| 体重记录 **展示 / 趋势** | ✅ API 输出 | ✅ 曲线 + BMI | ✅ 读取复盘 |
| 体重记录 **写入 / 删除** | ✅ API（同日 upsert） | ❌ 不提供 | ✅ 报数-0.2kg写入 |
| 营养目标 **生效计算与展示** | ✅ API（按日生效） | ✅ 只读展示 | ✅ 调档（支持延后） |
| 统计指标（完整日/折算消耗/四态色） | ✅ **单一数据源计算** | ✅ 直接渲染 | ✅ 共享同源口径 |
| Garmin 同步（定时/手动/明细缓存） | ✅ Python 原生运行 | ✅ 仅触发按钮 | ✅ 可选 `meday sync` |
| AI 复盘上下文一键聚合 | ✅ `/ai/context` | — | ✅ `meday context` |
| 离线缓存与秒开 | — | ✅ SWR 本地快照 | — |
| 服务地址 / Token 配置与测试 | ✅ `/health` + 鉴权 | ✅ 引导 + 设置页 | 环境变量配置 |
| 内置大模型调用 / 聊天抽屉 | ❌ **严禁内置** | ❌ **不实现** | 外部独立承担 |

### 3.2 旧版 macOS App 处置策略
- 现有 Mac 端工程（`Sources/HealthData/`）**不进行重构或接入云端 API**，直接冻结现状，仅作为 Phase 2 历史数据迁出（只读读取 `default.store` 与 `healthdata.foodLibrary.v2`）的数据源。
- 迁移对账无误后，旧版 Mac App 与本地 `127.0.0.1:18765` 服务即可归档退役，日常查看全部转移至 iPhone。
- 原 Mac 端内置的 AI 聊天/解析模块（`OpenAIClient`、`AICoach`、`DietParseService`、`ChatFlowEngine`、`UsageTracker` 等）**不带入新后端或 iOS 工程**；仅食物库匹配与基础营养计算规则精简重构至后端 Python 服务层。

---

## 4. 核心业务规则与数据口径（Single Source of Truth）

所有规则统一收敛至 **Docker 后端服务层**实现，macOS、iOS 与 `meday` CLI 共享同一套计算输出，杜绝跨端统计漂移。

| 规则类别 | 规则定义与计算口径 |
|---|---|
| **餐次枚举与默认时间** | `breakfast`（0 / `07:40` 早餐）、`lunch`（1 / `12:30` 午餐）、`afternoonTea`（3 / `15:40` 下午茶）、`dinner`（2 / `18:40` 晚餐）。展示按时间顺序：**早餐 → 午餐 → 下午茶 → 晚餐**。`POST /api/v1/meals` 默认 `mode: "append"`。 |
| **食物展示排序** | 统一按稳定优先级排序：**0 = 主食/碳水**（米饭、生米、燕麦、吐司、红薯、土豆、玉米、碱水面、面条、意面、米线、年糕、贝果、馒头、包子、三明治、沙拉卷、麦当劳）→ **1 = 油**（含“油”）→ **2 = 其余配菜**；同优先级保持录入顺序。 |
| **食物营养优先级** | `显式整条绝对值 (total_*)` > `显式每 100g 基准 (kcal/carb/protein/fat)` > `食物库精确/别名/模糊匹配` > `未命中进入 unmatched`（由智能体联网搜索后 `patch` 补入）。换算公式：`carb_kcal = carb_g × 4`，`protein_kcal = protein_g × 4`，`fat_kcal = fat_g × 9`。 |
| **饮食录入确认分流规则** | ① **库内全命中且为单餐临时记录**（如 `100ml 悦鲜活牛奶 + 80g 猕猴桃`）：支持 `commit_if_matched=true` **直接落库并汇报**；② **含未入库/需联网估算外食**（如 `肯德基蛋挞 1 个、小份薯条`）或 **多日批量备餐**：走 `meday preview → 联网补估(meday patch) → 人工确认 → meday commit` 落库。 |
| **用户常用记录口径** | ① `米饭（生重）` 按生大米基准（`kcal 346 / carb 77.9 / protein 7.4 / fat 0.8` 每 100g）显式传参以保留名称；② 烹调油默认 `山姆-牛油果油`（`884 / 0 / 0 / 100`）；③ 包装食品营养表能量按 `kJ / 4.184` 换算 kcal 后先入库再记餐；④ 体重报数按 `穿衣报数 - 0.2 kg`（默认 `08:00`）。 |
| **未来预排餐隔离** | 日期 `> 今日` 的餐食仅写入 `meals` / `meal_foods`，**不写入 `daily_logs`**，不计入营养日历与周/月盈亏统计，但在「今日」切换至未来日期（最多 +7 天）时正常展示。 |
| **完整日判定（`is_unusable_day`）** | 已过完的自然日（`< 今日`）必须**同时包含早、午、晚三餐**才算完整日（下午茶不计入）；缺任一餐即标记 `is_unusable_day = true`，置灰并排除出达标率、日均摄入、日均消耗与盈亏统计。今天与未来不判缺。 |
| **Garmin 消耗折算与 `is_partial`** | `burn_kcal = 1850 + active_kcal × 0.575`，后端入库时一次性折算，前端**严禁二次折算**。当天（`== 今日`）标记 `is_partial = true`，跨天后自动清理历史残留 `is_partial`。 |
| **近 7 日折算日均消耗** | 唯一口径：取 `[今日-6, 今日-1]` 窗口内、`intake_kcal > 0`、`burn_kcal > 0`、`is_partial = false` 且非 `is_unusable_day` 的完整日求均值。日历、周概览与目标环共用此值。 |
| **目标分阶段生效** | 支持基础目标 + `target_schedules`（按 `effective_date` 升序生效）。历史日期按当日生效目标判定达标，今日环按今日生效目标渲染。 |
| **四态染色统一规则** | 设 `ratio = intake / target`：① **历史缺餐日（`< 今日`）且 `ratio < 0.50`** → **灰**（疑缺数据）；② **当天进行中 `< 50%` 保持绿色**（避免早上刚吃完早餐显异常）；③ `ratio ≤ 1.05` → **绿**（达标）；④ `ratio > 1.05` 且 `burn > 0` 且 `intake ≤ burn` → **黄**（超计划未超消耗）；⑤ 其余 → **红**（超消耗）。 |
| **体重权威性与均线** | 逐日一条（同日 upsert）。Garmin 电子秤同步数据覆盖同日手工记录（`source = garmin` > `agent`）。曲线采用 7 日滑动平均（O(N) 双指针）+ 实测晨重虚线。 |
| **训练负荷与 ACWR** | 急性 = 近 7 天训练负荷和；慢性 = 28 天总负荷 ÷ 4；覆盖天数 `< 14` 时返回「样本不足」。恢复分：`clamp(35, 95, 100 + bodyBatteryDelta × 2)`。 |

---

## 5. iOS 视觉设计体系与交互规范

### 5.1 视觉规范（Crisp Light + 悬浮 Liquid Glass）
- **画布与卡片**：iOS 原生分组浅灰底 `#F2F2F7` + 纯白 `#FFFFFF` `20pt` 连续圆角卡片（`0 3px 10px rgba(0,0,0,0.035)` 轻影）+ `#F3F4F6` `14pt` 内嵌指标条 + `#E5E5EA` 细分割线。
- **Liquid Glass 克制使用**：仅用于悬浮顶栏圆形按钮与底部 4-Tab `FloatingTabBar`（iOS 26+ 走原生 `.glassEffect()`，iOS 17–25 回退 `.ultraThinMaterial`）。
- **高对比语义色**：苹果蓝 `#007AFF`（交互/选中/计划线/心率）、健康绿 `#34C759` / 深绿文字 `#16A34A`（达标/正向/碳水/体重均线）、琥珀金 `#F59E0B` / `#D97706`（超计划未超消耗/脂肪）、警示红 `#FF3B30` / `#DC2626`（超消耗警示/蛋白质），辅助色青 `#14B8A6` / 靛 `#4F46E5` / 橙 `#FF9500` / 紫 `#AF52DE`。
- **排版与保留项**：内置 `Allo` 数字/拉丁字体（`assets/Fonts/Allo-*.otf`）+ `PingFang SC` 中文级联与等宽数字；**完整保留 3 个分餐分段宏量圆环**与**每餐 `3.2pt` 三色比例横条（`MacroRatioBar`）**。

### 5.2 核心交互与组件设计摘要

| 维度 | iOS App（v3.1 最终定稿） |
|---|---|
| **全局导航** | 底部浮动 4-Tab 胶囊 TabBar：**`今日` / `趋势` / `训练` / `设置`**（经典机械齿轮图标，彻底区别于太阳图标） |
| **顶栏统一性** | **4 个 Tab 统一居中 `18px` 标题**（仅「今日」左侧保留日历按钮，「训练详情」左侧保留 `<` 返回）；**取消所有右上角刷新/同步按钮** |
| **页面职责拆分** | Tab 1「`今日`」专注今日目标 + 独立餐卡；Tab 2「`趋势`」专注周/月概览 + 日历 + 体重（不展示食物库） |
| **今日目标表达** | **上方开放式 `240°` 半圆热量仪表盘**（四态渐变弧 + 同色边指针 + 灰点剩余轨 + 居中大字百分比弱化 `%` 号 + `● 1,638 / 1,900 kcal` 胶囊），**下方 3 个等宽 `#F3F4F6` 宏量小卡**（去冗余小横条，白底轨道分餐分段圆环） |
| **餐食明细卡** | 按 **早餐 → 午餐 → 下午茶 → 晚餐** 排序；时段化圆形图标（日出/正午烈日/茶杯/弯月星辰），**无餐次时间戳**；**`3.2pt` 纤细三色比例横条作视觉隔断（去除硬灰分割线）** + 精确克重占比；餐食副标展示 `已记 3 餐`；空下午茶仅显示 `尚未记录` |
| **周/月柱状图 & 体重曲线** | 周三指标统一放入 **`#F3F4F6` 三列等宽卡片条**；图表上方右对齐参考线图例 + **全宽对称 7 柱**（柱顶白描边光晕防虚线穿字）；**Drag Scrub 滑动吸附 + 顶部固定读数 + 轻震动**；体重保留实测虚线 + 7 日均线实线，BMI 游标为**白色圆点 + 绿边指针** |
| **营养日历** | 细线留白网格，**月标题 `12月` 用深灰黑 `#1C1C1E`**（避免与超标红语义冲突）；实心蓝圆高亮今日 + 底部彩色短条表示四态；**左右滑动直接切月**；点击弹单日 Half-Sheet（一键跨 Tab 跳回「今日」看餐食） |
| **食物库** | **iOS 端不展示**（后端 `/api/v1/library` 与 `meday` CLI 完整保留，用于匹配与营养基准维护） |
| **训练卡片与详情** | **非距离训练自适应指标**（力量训练隐藏无效 `—`，展示时长/均心率/负荷/消耗）；详情页双栏并排卡（**Z2–Z5 图例色点与区间条严格一致**）+ 单色线框元信息图标 + 心率/配速分析栈（无 RPE 空卡） |
| **设置页** | **居中 `18px` 统一顶栏** + 分组白卡 + `30pt` 彩色圆角图标方块；连接状态显示 **`已连接 · 18ms`**，版本号精简为 **`1.0.0`** |
| **刷新机制** | **全页面统一原生下拉刷新（`.refreshable`）** + 回前台 / 跨天自动回到今天并静默更新 |

---

## 6. iOS App 详细页面设计与高清原型（v3.0 定稿）

以下 7 张高清 Retina 原型均为已全部采纳 UI 审视优化后的最终定稿，与目标 SwiftUI 实现 1:1 对齐。

### 6.1 Tab 1「今日」：半圆热量仪表盘 + 3 宏量小卡 + 独立餐卡

![iOS Tab 1 今日：今日目标与餐食明细](./mockups/ios-01-today.png)

- **顶栏**：居中标题 `今日`，左侧 40pt 玻璃日历按钮（打开日期选择 Sheet），统一支持下拉刷新。
- **卡片 1 · 今日目标**：上方开放式 `240°` 半圆热量仪表盘（进度弧 + 白心同色边指针 + 灰点剩余轨；大字 `86` 配弱化小号 `%`，胶囊 `● 1,638 / 1,900 kcal`）；下方 3 个等宽 `#F3F4F6` 子卡，仅保留克重百分比与舒展的分餐分段圆环（无冗余小横条）。
  - **半圆环染色逻辑**：**当天进行中 `< 50%` 保持绿色**；`≤ 105%` 计划为**绿色渐变**；`> 105%` 且 `≤ 近 7 日折算日均消耗` 为**琥珀黄渐变**（满格显示真实百分比如 `108%`）；`> 近 7 日折算日均消耗` 为**警示红渐变**；仅历史缺餐日（`< 今日` 且 `< 50%`）显示灰色。指针边框与胶囊圆点同步变色。
- **独立餐卡流（`今日餐食` · 右侧 `已记 3 餐`）**：严格按 **早餐 → 午餐 → 下午茶 → 晚餐** 时间顺序展示；时段化圆形图标、无餐次时间戳；`3.2pt` 三色比例横条直接作为视觉隔断（无重复硬分割线）；空下午茶仅简洁显示 `尚未记录`。

### 6.2 Tab 2「趋势」：周/月概览 + 左右滑切月日历 + 体重双曲线

![iOS Tab 2 趋势：周概览、日历与体重趋势](./mockups/ios-02-trends.png)

- **顶栏**：极简居中 `趋势`（无右上角日历与刷新按钮）。
- **卡片 1 · 周概览 / 月概览**：竖色条 Hero KPI + **`#F3F4F6` 三列等宽卡片条**（`周盈亏` / `周内掉秤` / `完整日`）+ 图表右上角参考线图例 + **全宽对称 7 柱**（柱顶数字带白色描边光晕）。
- **卡片 2 · 营养日历**：**`12月` 采用深灰黑 `#1C1C1E`**（不与超标红混淆），**左右滑动直接切月**；实心 `#007AFF` 圆标高亮今日，日格底部彩色短条标记四态。
- **卡片 3 · 体重趋势 & BMI**：实测晨重虚线 + 7 日移动平均实线绿雾面积图；底部 4 分区 BMI 条配**白色圆点 + 绿色描边指针**（`20.5 · 正常`）。

### 6.3 Tab 3「训练」：本周训练 + 消耗柱图 + 自适应训练卡片

![iOS Tab 3 训练分析列表页](./mockups/ios-03-training.png)

- **顶栏**：极简居中 `训练`（下拉刷新）。
- **本周训练卡 & 各类训练消耗卡**：双竖色条 Hero KPI + `MetricGrid4Col` + 最近 8 次消耗柱图。
- **最近训练卡片流**：跑步类展示 `距离 / 时长 / 配速 / 消耗`；**力量训练等非距离运动自适应展示 `时长 / 均心率 / 负荷 / 消耗`**，避免出现空 `—` 占位。

### 6.4「训练详情」二级页（Push）

![iOS 训练详情页](./mockups/ios-04-training-detail.png)

- **悬浮导航**：左上玻璃 `<` 返回按钮 + 居中 `训练详情`（支持下拉刷新）。
- **头部汇总卡**：突出 `8.12 km` + 起止时间/时长 + 类型胶囊 + **单色线框元信息图标**（定位图标 + 手表图标，把色彩留给数据）。
- **双栏并排核心卡**：左侧「训练负荷」（`138 有氧负荷` + `78 恢复分` 圆环）；右侧「平均配速」（`5'57" /km` + 五段心率区间色条 + **颜色严格对应的 Z2–Z5 图例圆点**）。
- **`分析` 分段图表栈**：`| 心率`（多区间着色面积曲线）→ `| 每公里配速`（最快公里蓝高亮）。

### 6.5 Tab 4「设置」：原生分组列表

![iOS Tab 4 设置页](./mockups/ios-05-settings.png)

- **统一居中 `18px` 顶栏 `设置`**，与前 3 个 Tab 切换零跳动。
- **分组 1 · 服务与同步**：`后端服务连接`（`已连接 · 18ms` 绿徽章 + `›`）、`Garmin 云端同步`（`立即同步` 蓝胶囊）、`Token 权限`（只读 + 触发同步）。
- **分组 2 · 当前营养目标**：每日热量目标、宏量营养目标、身高/目标体重、待生效计划。
- **分组 3 · 缓存与关于**：离线快照缓存占用 + 一键 `清除`、客户端版本（`1.0.0`）。

### 6.6 关键交互态（2 屏）

![iOS 关键交互态：单日 Half-Sheet 与 Drag Scrub](./mockups/ios-06-overlays.png)

- **A · 单日明细 Half-Sheet（跨 Tab 联动）**：从「趋势」日历点击有效日格弹出，含摄入环、三宏量条、自动规则建议及 **`跳转「今日」查看当日餐食 →`**。
- **B · 图表按住滑动（Drag Scrub）**：全宽对称 7 柱 + 上方参考线图例，读数胶囊固定于图表上方防手指遮挡，跨点触发轻震动反馈。

### 6.7 全局异常与边界状态规范

| 状态 | 展示与处理策略 |
|---|---|
| **首次启动 / 未配置** | 弹出「首次连接引导 Sheet」，填写 Tailscale HTTPS 地址（`https://<host>.<tailnet>.ts.net`）与 `APP_TOKEN`，测试 `/health` 通过后写入 Keychain。 |
| **Token 失效（401）** | 顶栏轻提示横幅 + 引导打开「服务连接编辑 Sheet」，保留已有离线快照只读浏览。 |
| **离线 / 未连 Tailscale** | 启动优先渲染本地 SWR 快照秒开；刷新失败短暂 Toast 提示检查 Tailscale 连接。 |
| **空数据** | 新库或未同步佳明时，餐卡显示柔虚线空态，图表居中提示 `暂无数据`。 |
| **Garmin Token 过期** | 返回 `token_expired`，设置页红点高亮提示需在宿主机执行 `garmin_reauth.py`，不影响饮食与体重展示。 |

---

## 7. iOS 页面跳转逻辑与全局状态流转

### 7.1 全局跳转全景图

![iOS 全局页面信息架构与跳转逻辑全景图](./mockups/ios-07-navigation-flow.png)

### 7.2 路由拓扑与状态机（Mermaid）

```mermaid
flowchart TD
    Launch["App 启动 / 回前台"] --> CheckCfg{"Keychain 存在地址与 Token?"}
    CheckCfg -- "否" --> Onboard["首次连接引导 Sheet"]
    Onboard -- "测试通过并保存" --> TabHost["4-Tab FloatingTabBar 主框架"]
    CheckCfg -- "是（先加载 SWR 快照）" --> TabHost

    TabHost --> T1["Tab 1 · 今日"]
    TabHost --> T2["Tab 2 · 趋势"]
    TabHost --> T3["Tab 3 · 训练"]
    TabHost --> T4["Tab 4 · 设置"]

    T1 -- "点日历图标 / 日期胶囊" --> S1["日期选择 Sheet"]
    T2 -- "左右滑动切月 / 点有效日格" --> S2["单日营养明细 Half-Sheet"]
    S2 -- "点 跳转「今日」查看当日餐食" --> T1

    T3 -- "点任一训练卡" --> P1["训练详情页 (Push)"]

    T4 -- "点 后端服务连接" --> S3["服务连接编辑 Sheet"]
    T4 -- "点 立即同步" --> Sync["POST /api/v1/garmin/sync"]
    S3 -- "保存并校验 200" --> TabHost
```

### 7.3 跳转矩阵表

| 源页面 / 组件 | 触发操作 | 目标页面 / 行为 | 转场方式 | 传递参数 / 状态联动 |
|---|---|---|---|---|
| App 启动 | 未配置地址或 Token | 首次连接引导 | Modal Sheet | 保存后触发首屏全量拉取 |
| 任意 Tab | 点击底部 TabBar | 切换一级页面 | 瞬切 + 滑块动画 | 4 个 Tab 各自独立 `NavigationStack`；**再次点击当前 Tab 平滑滚回顶部** |
| 今日 · 顶栏/目标卡 | 点击日历图标或 `‹ / ›` | 日期选择器 / 切日 | Sheet / 原地切换 | 更新共享 `viewedDate`（支持过去 60 天 ~ 未来 7 天预排餐） |
| 趋势 · 营养日历 | 左右滑动日历 | 切换上/下月份 | 横向分页手势 | 仅请求目标月份汇总数据 |
| 趋势 · 营养日历 | 点击有效日格 | 单日营养明细 | Half-Sheet | 展示当日宏量与建议；点击底部主按钮后关闭 Sheet、**自动切换至 Tab 1「今日」并同步 `viewedDate`** |
| 训练 · 最近训练卡 | 点击某次训练 | 训练详情页 | Push（隐藏 TabBar） | 传入 `workout.id`；无明细缓存时按需请求后端拉取 |
| 设置 · 立即同步 | 点击胶囊按钮 | 云端 Garmin 同步 | 异步请求 | 成功后刷新训练列表与趋势消耗 |
| 设置 · 后端服务连接 | 点击该行 | 服务连接编辑 | Sheet | 校验 `/health` + 鉴权后更新 Keychain 并重载数据 |
| 全局任意页 | 下拉刷新 / 跨零点 / 回前台 | 自动同步最新数据 | `.refreshable` / 状态自检 | 监听 `dayTick` 静默更新最新数据 |

---

## 8. 外部 AI 智能体解耦接入设计（方案 A）

放弃常驻 Schema 开销巨大的多工具 MCP Server，采用 **「`meday` 轻量 CLI + 按需加载 `SKILL.md` + 后端 `Draft → Commit`」** 作为唯一主力接入层，Token 消耗降低 **70%+**，且与 Hermes（Mac mini）及任意支持 Shell 的智能体原生契合。

1. **后端 `Draft → Commit` 两段式批量协议（省 Token 核心）**：
   - `POST /api/v1/meals/preview`：1 次提交多天多餐食物描述 → 后端完成个人口径套用、食物库模糊匹配、精确计算 → 返回 `draft_id`（30 分钟有效）、紧凑汇总表及 `unmatched` 未命中清单。
   - **智能分流**：单餐临时记录且 `all_matched = true` 时（传入 `commit_if_matched=true`），直接落库 1 轮搞定；含未入库外食或批量多日备餐时，智能体仅对 `unmatched` 联网检索 → `PATCH /api/v1/meals/drafts/{id}` 补入估算 → 输出确认表 → 用户确认后仅调 `POST /api/v1/meals/drafts/{id}/commit`（无需重复输出 20 条 JSON）。
2. **`meday` 轻量 CLI + 极简 `SKILL.md`**：
   - 零常驻上下文税，仅在记餐/复盘时加载约 500 tokens 的 [AGENT-GUIDE-TEMPLATE.md](./AGENT-GUIDE-TEMPLATE.md)。
   - 返回面向大模型优化的紧凑文本表，而非冗余原始 JSON。
   - 本机直连 `http://127.0.0.1:8000`，毫秒级响应；配合后期 Mac mini 上的 **Hermes** 网关（Telegram / 飞书等），手机外出语音记餐同样直接走 CLI。
3. **标准 REST API + OpenAPI 3.1 兜底**：
   - 自动暴露 `/openapi.json` 与 `/docs`，任何脚本或无 Shell 环境均可直接调用同一套接口。

---

## 9. 非功能性需求与验收标准

| 维度 | 目标指标与验收标准 |
|---|---|
| **首屏加载速度** | 有离线快照时冷启动 `< 300ms`（SWR）；Tailscale 正常网络下 `/dashboard` P95 `< 300ms`。 |
| **安全性** | **Tailscale 私有网隔离 + 自动 HTTPS**（公网零开放端口）；**双 Token 权限隔离**（`APP_TOKEN` 只读 + 触发同步；`AGENT_TOKEN` 完整读写）；PostgreSQL 仅监听 Docker 内网。 |
| **Token 经济性** | Case 1（5 天批量备餐）整轮交互总消耗较 13-Tool MCP 下降 `≥ 70%`，且确认落库阶段零重复明细输出。 |
| **数据一致性** | 所有餐食/目标/草稿提交在同一数据库事务内回写 `daily_logs`（仅 `<= 今日`）；同日体重幂等 upsert；Garmin 同步带互斥锁。 |
| **两阶段迁移与备份** | 每日 `pg_dump` 压缩备份保留 30 天（后期同步至 iCloud Drive）；**Windows Docker → Mac mini (OrbStack)** 迁移通过单一 `pg_dump` + `.env` + `garmin_tokens` 完成，核对 0 丢失、热量误差 `< 0.1 kcal`。 |
| **视觉回归验收** | iOS 端与 7 张定稿高清原型 100% 一致；当天 `< 50%` 保持绿色；所有数值口径、食物顺序、四态判定与后端 100% 对齐。 |
