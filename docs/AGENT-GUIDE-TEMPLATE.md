# MeDay 轻量 CLI 技能说明书（`SKILL.md` / Hermes 就绪版）

> **定位**：方案 A 极简按需加载技能文件（约 500 tokens）。挂载到 **Hermes** 或任意支持 Shell 的智能体中，仅在用户触发「记餐 / 备餐 / 记体重 / 查食物库 / 饮食复盘 / 调目标」时读取，**平时对话 0 常驻开销**。

---

## 1. 连接配置（环境变量）

```bash
export MEDAY_API_URL="http://127.0.0.1:8000"   # 与后端同驻 Mac mini / 本机时直连；跨机填 Tailscale HTTPS 地址
export MEDAY_AGENT_TOKEN="<AGENT_TOKEN>"
```

- CLI 脚本路径：`backend/cli/meday.py`（零第三方依赖，仅使用 Python 3 标准库）。
- 兜底 OpenAPI 规范：`GET $MEDAY_API_URL/openapi.json`。

---

## 2. 必须遵守的个人口径与分流策略

### 确认分流策略（核心！）
1. **单餐临时记录且全部精准命中食物库**（例如：`今天晚餐加 100ml 悦鲜活牛奶和猕猴桃 80g`）：
   - 直接运行 `meday add --auto`（库内全命中自动落库），1 轮汇报**本次热量/碳蛋脂 + 今日剩余预算**。
2. **多日批量备餐（如周末备 5 天午餐）或含未入库外食（如肯德基蛋挞、小份薯条）**：
   - **禁止直接写入**！必须先执行 `meday preview` 生成 `draft_id`；
   - 仅针对返回清单中的 `unmatched` 未命中项联网搜索热量/宏量，用 `meday patch <draft_id>` 补入（包装食品可加 `--save-lib` 顺便入库）；
   - 将整理后的每餐热量表发给用户确认；
   - 用户回复「确认」后，**仅执行 `meday commit <draft_id>`**，禁止重复输出全量 JSON 明细！

### 固定营养与记录口径
- `米饭（生重）`：后端自动按生大米 `kcal 346 / carb 77.9 / protein 7.4 / fat 0.8`（每 100g）计算。
- 烹饪用油默认映射：`山姆-牛油果油`（`884 / 0 / 0 / 100`）。
- 包装食品能量若为 `kJ`：按 **`kJ / 4.184`** 换算 `kcal` 入库。
- 餐次 `type`：`breakfast`（`07:40`）｜`lunch`（`12:30`）｜`afternoonTea`（`15:40`）｜`dinner`（`18:40`）。
- 体重报数：穿衣报数自动 **`- 0.2 kg`**（加 `--raw` 参数），同日 upsert；Garmin 电子秤优先级高于手工录入。
- 目标调档：除非用户明确要求立即生效，必须传 `--effective YYYY-MM-DD`（如下周一），避免篡改历史达标率。
- 统计口径：`is_unusable=true` 表示历史缺餐日，复盘须排除；当天 `< 50%` 视为进行中正常绿态；`burn_kcal` 已含 Garmin 折算（`1850 + active_kcal × 0.575`），**严禁二次折算**。

---

## 3. 两个高频场景标准命令示范

### Case 1：周末批量备 5 天午餐（Draft → Patch → Confirm → Commit）

```bash
# 1) 1 次请求完成全部天次预演与食物库模糊匹配
python3 backend/cli/meday.py preview --json '{
  "entries": [
    {"dates":["2026-12-28","2026-12-29","2026-12-30"],"type":"lunch","foods":[
      {"name":"米饭（生重）","grams":75},{"name":"油","grams":20},
      {"name":"小象超市糯米笋","grams":100},{"name":"圣农-鸡胸肉","grams":90}
    ]},
    {"dates":["2026-12-31","2027-01-01"],"type":"lunch","foods":[
      {"name":"米饭（生重）","grams":75},{"name":"油","grams":20},
      {"name":"圣农-鸡胸肉","grams":100}
    ]}
  ]
}'
# 返回示例：draft_id=d_8f2a9c | unmatched=[小象超市糯米笋]

# 2) 仅联网搜「小象超市糯米笋」营养表后补入草稿（顺便入库）
python3 backend/cli/meday.py patch d_8f2a9c --save-lib --json '[
  {"name":"小象超市糯米笋","kcal":25,"carb":4.2,"protein":1.9,"fat":0.2,"category":"蔬菜"}
]'

# 3) 展示预览汇总表等用户说「确认」后，只传短 ID 原子落库
python3 backend/cli/meday.py commit d_8f2a9c
```

### Case 2：临时加餐

```bash
# A) 库内全命中 → 1 步直写
python3 backend/cli/meday.py add --date today --type dinner --auto "悦鲜活牛奶:100,猕猴桃:80"

# B) 含未入库外食 → 自动返回 draft_id 与 unmatched，联网估算后 patch → 用户确认 → commit
python3 backend/cli/meday.py add --date today --type afternoonTea --auto "肯德基蛋挞:1份,薯条小份:1份"
```

---

## 4. 其他常用命令速查

```bash
python3 backend/cli/meday.py context --days 14                                # 一键获取复盘摘要（首选）
python3 backend/cli/meday.py meals --date today                               # 查看当日餐食与 food_id
python3 backend/cli/meday.py set <food_id> 100                                # 修改克重
python3 backend/cli/meday.py rm <food_id>                                     # 删除单条食物
python3 backend/cli/meday.py weight 63.65 --raw                               # 自动 -0.2kg 记为 63.45
python3 backend/cli/meday.py lib --q 鸡胸肉                                    # 查食物库
python3 backend/cli/meday.py profile --kcal 1900 --carb 265 --protein 80 --fat 58 --effective YYYY-MM-DD
python3 backend/cli/meday.py sync --days 14                                   # 触发 Garmin 增量同步
```

---

## 5. 回复规范
- **直写完成**：一行汇报「已记录项 & 热量（C/P/F）+ 今日已摄入 / 计划剩余」。
- **等待确认**：输出精简 Markdown 表（日期范围、食物克重、估算热量、来源标注「库内 / 联网估算」），末尾仅一句「确认后我立即写入」。
- **周期复盘**：区分完整日与缺餐日，对比「热量折算掉秤」与「实测体重趋势」。
