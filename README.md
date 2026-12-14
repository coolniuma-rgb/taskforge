# SOTA-Loop: Antigravity + DeepSeek 双脑竞赛迭代框架

一个零第三方依赖（纯 Python 3.9+ 标准库 + Git）的竞赛自动化框架：
- **Antigravity（大脑 / 架构师 / 裁判）**：读题分析、制定路线图、拆解每轮 `plans/iter_XXX.json`、分析 `runs/iter_XXX/report.json` 并决定是否晋升 SOTA。
- **DeepSeek API（执行器 / 编码器）**：由 `orchestrator/runner.py` 调度，在隔离的 Git 分支 `exp/iter_XXX` 上按步骤改代码、内循环自愈报错并产出评测报告。
- **SOTA 版本管理**：由 `orchestrator/sota_manager.py` 负责合并最优分支到 `main`、自动打 `sota-vX` Git Tag，并更新 `state.json` 与 `EXPERIMENT_LOG.md`。

## 快速开始

1. 配置你的 DeepSeek API Key：
   ```bash
   cp .env.example .env
   # 编辑 .env，填入你的 DEEPSEEK_API_KEY
   ```

2. 运行一轮迭代（调 DeepSeek 执行任务单 + 自动评测）：
   ```bash
   python3 orchestrator/runner.py --plan plans/iter_001.json
   ```
   （不消耗 API 的流水线干跑测试：`python3 orchestrator/runner.py --plan plans/iter_001.json --dry-run`）

3. 查看评测报告 `runs/iter_001/report.json`，由 Antigravity 分析后决定：
   - **刷新 SOTA（合并并打版本 Tag）**：
     ```bash
     python3 orchestrator/sota_manager.py promote --iter iter_001 --summary "O(1) formula optimization"
     ```
   - **未达标（回滚到 main 并记录教训）**：
     ```bash
     python3 orchestrator/sota_manager.py discard --iter iter_001 --reason "Score regressed"
     ```
   - **查看当前 SOTA 状态**：
     ```bash
     python3 orchestrator/sota_manager.py status
     ```
