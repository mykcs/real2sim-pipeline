# AGENTS.md — 给所有 AI Agent 的仓库协作规则

本仓库（`real2sim-pipeline`）在根目录同时放了两套有意共存的东西。无论你是云端大脑（Cloud Brain）、本地执行 Agent（Codex / Claude Code），还是 AI Studio Build，都**必须**遵守以下边界：

## 1. 唯一权威源（Single Source of Truth：纯 Python Skill）
- **唯一云端入口**：`SKILL.md`（云端大脑先读这 1 个文件，参考资料按需加载；第 4 节契约由 `scripts/sync_skill_contract.py` 自动锁定，禁止手工乱改）。
- **核心权威实现**：`scripts/`（包含 `scripts/r2s_kit/`、`check_usd_physics_preflight.py`、`run_physics_gate.py`、`audit_asset_bundle.py`、`workflow_tools.py`、`render_delivery_card.py`、`sync_skill_contract.py`、`test_r2s_kit.py`）、`assets/`、`references/` 与 `evals/`。
- 只要改动了 `scripts/r2s_kit/` 或 `assets/*.template.json`，必须按顺序执行：
  ```bash
  python3 scripts/sync_skill_contract.py --write
  python3 scripts/sync_skill_contract.py --check
  python3 scripts/test_r2s_kit.py
  ```
- 红线要求：`SKILL.md` 围栏外正文 `<= 200` 行，全文 `<= 450` 行。

## 2. 伴生 Web 工作台（有意原位保留在根目录）
- 根目录以下 8 个前端/服务文件是**有意保留**的，专门用于 AI Studio Build 里的可视化开发与实时预览：
  `src/`、`server.ts`、`package.json`、`vite.config.ts`、`index.html`、`tsconfig.json`、`bun.lock`、`metadata.json`。
- **严禁删除，也严禁挪进子文件夹**：AI Studio Build 启动预览和 GitHub 同步硬性要求它们留在根目录。
- 这套网页界面只是伴生开发辅助工具，**不能替代** `scripts/r2s_kit/` 里的权威 Python 物理与导出契约。

## 3. 双向同步与隐私红线
- **严禁互相删文件**：从 AI Studio Build 往 GitHub 同步时，绝对不能删掉 `scripts/` 等 Python 核心目录；从本地 Git 推送时，除非仓库主人明确要求，也不要删掉上面这 8 个工作台文件。
- **公开仓库隐私红线**：严禁提交个人本机路径、设备名、私有仓库/组织名称、原始环拍视频、`.exr` 文件或任何密钥/Token。
