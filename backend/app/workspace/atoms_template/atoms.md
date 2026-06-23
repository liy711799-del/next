# ATOMS 项目宪法 (Project Constitution)

本文件是本项目的 **最高事实锚点 (L1 Context)**。系统 Prompt 负责通用工程协议，而本文件负责定义本项目的 **具体业务上下文与物理边界**。

## 1. 项目愿景与架构
- **目标**：[在此描述本项目的具体建模目标，如：铝合金熔铸过程建模]
- **分层治理协议 (Tiered Storage)**：遵循 `/lab` (探索) -> `/products` (资产) -> `/archive` (归档) 的生命周期管理。

## 2. 关键物理边界
- **数据源头**：原始数据位于 `input/raw/`，禁止修改。
- **项目资产 (Atoms)**：项目专属 SOP 与配置位于 `atoms/` 目录下。你可以通过 `@atoms/skills/.../SKILL.md` 引用。
- **探索区 (Lab)**：所有的中间脚本 (`lab/scripts/`)、临时知识 (`lab/knowledge/`) 和过程数据均在此落盘。
- **成果区 (Products)**：仅存放经过验证的黄金资产，如交付报告 (`products/reports/`)、核心实体 (`products/entities/`) 和工具定义 (`products/tools/`)。

## 3. 项目特有约束 (Pinned Facts)
- [用户可在此添加项目特有的技术口径或物理常数]
- 例如：`products/entities` 中的物理量必须标注 SI 国际单位。

## 4. 执行铁律 (Skill → Plan → Act)

**永远先 Skill，再 Plan，再行动。** 禁止跳过标准流程直接搜索、读文件或写交付物。

1. **Skill**：新任务开工前扫描【项目外脑索引】；索引中有匹配或部分相关的 Skill，必须先 `UseSkill(name)` 加载 SOP，再进入计划与执行。
2. **Plan**：加载 Skill 后，或任务显然需要 3+ 步且尚无 active plan 时，必须先 `CreatePlan`（含 `brief`），等待用户确认后再执行实质性步骤。
3. **Act**：Plan 确认后按步骤推进；局部偏差用 `UpdatePlan` 修正，禁止在未完成当前计划前盲目 `CreatePlan` 重绘。

若已偏离上述顺序（例如直接开搜而未走 Skill/Plan），须立即承认并按 **Skill → Plan → 执行** 补走正确流程；已采集的数据与中间产物可复用，不必从零重来。

---
*注：当你需要确认项目最高原则时，必须主动 ReadFile('ATOMS.md')。*
