# MeDay Windows Docker Desktop 部署检查清单（今晚操作指南）

## 1. 前置准备
- 安装并启动 **Docker Desktop**（开启 WSL2 引擎）。
- 安装并登录 **Tailscale**（与 `MyTesla` 使用同一 Tailnet）。
- 通过 `git clone` 将仓库拉取到 Windows（建议 `D:\MeDay\`，后端目录即 `D:\MeDay\backend\`）。
- 若要启用 Garmin 自动同步，把本机 Mac 的 `~/.garminconnect/` 目录内容拷贝到 `D:\MeDay\backend\garmin_tokens\`。

## 2. 生成 `.env` 配置
```powershell
cd D:\MeDay\backend
copy .env.example .env
# 生成两个随机 Token（分别填入 APP_TOKEN 与 AGENT_TOKEN）
python -c "import secrets; print('meday_app_' + secrets.token_hex(24))"
python -c "import secrets; print('meday_agent_' + secrets.token_hex(24))"
```
> 记得同步把 `POSTGRES_PASSWORD` 与 `DATABASE_URL` 中的 `CHANGE_ME_STRONG_PASSWORD` 改为同一个强密码。

## 3. 启动容器并开启 Tailscale 私有 HTTPS
```powershell
docker compose up -d --build
docker compose logs -f api     # 看到 alembic upgrade head 完成 + Uvicorn running on 0.0.0.0:8000 即可按 Ctrl+C
tailscale serve --bg 8000
tailscale serve status         # 记录专属 HTTPS 地址，如 https://win-pc.<tailnet>.ts.net
```

## 4. 逐项验收命令
```powershell
# 1) 健康检查（本机与 Tailscale 手机浏览器均可测）
curl http://127.0.0.1:8000/health

# 2) 配置 meday CLI 环境变量并跑一次闭环测试
$env:MEDAY_API_URL="http://127.0.0.1:8000"
$env:MEDAY_AGENT_TOKEN="你的_AGENT_TOKEN"

python cli/meday.py health
python cli/meday.py lib-add --json '{"name":"圣农-鸡胸肉","kcal":133,"carb":0,"protein":24,"fat":4,"category":"蛋白质"}'
python cli/meday.py preview --json '{"entries":[{"dates":["2026-12-28","2026-12-29"],"type":"lunch","foods":[{"name":"米饭（生重）","grams":75},{"name":"油","grams":20},{"name":"圣农-鸡胸肉","grams":90},{"name":"小象超市糯米笋","grams":100}]}]}'
# 补录未命中项 -> patch -> commit -> meals 查看

# 3) 可选：手动触发一次 Garmin 同步
python cli/meday.py sync --days 14
```

## 5. 历史数据无损导入（Phase 2）
先在旧 Mac 上只读导出迁移包：
```bash
python3 /Users/yezi/MeDay/backend/scripts/migrate_from_mac.py --dry-run
python3 /Users/yezi/MeDay/backend/scripts/migrate_from_mac.py --export-json ~/Desktop/meday_legacy.json
```
将 `meday_legacy.json` 拷贝至 Windows `D:\MeDay\backend\`，导入容器内 PostgreSQL（自动输出对账报告）：
```powershell
docker cp D:\MeDay\backend\meday_legacy.json meday-api:/tmp/meday_legacy.json
docker exec meday-api sh -c 'python scripts/migrate_from_mac.py --from-json /tmp/meday_legacy.json --database-url "$DATABASE_URL" --replace'
```
确认输出 `"ok": true` 且 `"max_daily_kcal_diff" < 0.1` 后，旧版 Mac App 即可归档退役。

## 6. 电源与每日备份
- Windows 设置 → 电源：接通电源时**永不休眠**。
- 打开「任务计划程序」创建每日 `04:00` 任务运行：
  `powershell.exe -ExecutionPolicy Bypass -File D:\MeDay\backend\scripts\backup_pg.ps1`
- 建议将 `backups` 目录同步至 OneDrive / iCloud 防止单盘损坏。
