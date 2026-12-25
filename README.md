# MeDay

个人健康与饮食记录中台（**Docker 自托管后端 + 纯 iOS 展示端 + 轻量 `meday` CLI**）。

- **后端服务**：Python 3.12 · FastAPI · SQLAlchemy 2.0 (Async) · Alembic · PostgreSQL 16 · Garmin (`garmin.cn`) 定时同步
- **AI 接入层（方案 A）**：零重依赖 `meday` CLI + 按需加载 `SKILL.md` + `Draft → Commit` 两段式批量预演/提交协议（零常驻 Schema Token 税）
- **客户端**：独立 SwiftUI iOS App（`ios/MeDay.xcodeproj`，iOS 17+，Crisp Light + 悬浮 Liquid Glass，4-Tab：`今日 / 趋势 / 训练 / 设置`）
- **网络与部署**：**Tailscale Serve** 私有 HTTPS（前期 Windows Docker Desktop WSL2 → 后期迁移 Mac mini OrbStack + **Hermes**）

## 目录结构

```text
MeDay/
├── README.md
├── .gitignore
├── assets/
│   ├── AppIcon-1024.png            # 应用图标原图
│   └── Fonts/Allo-*.otf            # 数字/拉丁内置字体（9 个字重）
├── backend/
│   └── reference/
│       └── garmin_bridge.py        # 现有 garmin.cn 同步逻辑参考（Phase 1 重构入 app/services/）
├── ios/                            # 独立 iOS 工程目录（Phase 3 开发）
└── docs/
    ├── PRD.md                      # 产品需求文档（v3.1）
    ├── TECH-DESIGN.md              # 技术架构与落地方案（v3.1）
    ├── AGENT-GUIDE-TEMPLATE.md     # Hermes / 智能体按需加载 SKILL.md 模板
    └── mockups/                    # 7 张最终定稿 iOS 高清原型图
```

## 开发路线图（4 阶段）

| 阶段 | 核心内容 | 预计工期 |
|---|---|---:|
| **Phase 1** | Docker 后端（10 表 + `Draft → Commit` + Garmin 同步）+ `cli/meday.py` & `SKILL.md` + Windows Docker & Tailscale 部署 | 4–5 天 |
| **Phase 2** | 从旧版 Mac `default.store` & `healthdata.foodLibrary.v2` 无损迁入历史数据 + 每日备份任务 | 0.5–1 天 |
| **Phase 3** | 独立 iOS App（`ios/MeDay.xcodeproj`）开发与真机验收 | 5–7 天 |
| **Phase 4** | Mac mini 到位后从 Windows 无损迁移（OrbStack）+ 挂载 `meday` CLI 给 Hermes + iCloud 备份 | 0.5 天 |

## 核心文档

- 产品需求：[docs/PRD.md](./docs/PRD.md)
- 技术方案：[docs/TECH-DESIGN.md](./docs/TECH-DESIGN.md)
- 智能体接入说明：[docs/AGENT-GUIDE-TEMPLATE.md](./docs/AGENT-GUIDE-TEMPLATE.md)
