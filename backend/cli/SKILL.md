# MeDay Skill（`meday` 轻量 CLI · 按需加载）

用于查询、记录与复盘用户的饮食、体重、营养目标与 Garmin 训练数据。

## 配置
- `MEDAY_API_URL`（默认 `http://127.0.0.1:8000`）
- `MEDAY_AGENT_TOKEN`（写入与读取）
- 命令入口：`python3 backend/cli/meday.py`

## 分流策略（必须遵守）
1. **单餐临时记录且全部命中食物库**：执行 `meday add --date today --type <type> --auto "食物:克重,..."` 直接落库，1 轮汇报结果与今日剩余预算。
2. **多日批量备餐 / 含未入库外食**：禁止直写。依次执行 `meday preview` → 仅对 `unmatched` 联网检索 → `meday patch <draft_id>`（包装食品可加 `--save-lib`）→ 输出确认表等用户说「确认」→ **仅执行 `meday commit <draft_id>`**。

## 固定口径
- `米饭（生重）`: 346 / 77.9 / 7.4 / 0.8（后端自动套用）
- `油`: 默认映射 `山姆-牛油果油` 884 / 0 / 0 / 100（后端自动套用）
- 包装能量 `kJ` → `kcal`: `kJ / 4.184`（`meday lib-add --kj ...` 自动换算）
- 餐次：`breakfast` / `lunch` / `afternoonTea` / `dinner`
- 体重报数：`meday weight <kg> --raw`（穿衣自动 `-0.2 kg`）
- 目标调档：默认带 `--effective YYYY-MM-DD`
- 统计口径：当天 `< 50%` 保持正常绿态；历史缺餐日 `is_unusable=true` 复盘需排除；`burn_kcal` 已含 Garmin 折算，勿二次折算。
