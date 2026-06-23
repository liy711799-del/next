# ATOMS Next Skill 阵列（维护者索引）

## 阵列分阶段

| 阶段 | Skill（frontmatter `name`） | 目录 |
|------|----------------------------|------|
| 编排 | `research-playbook` | `research-playbook/` |
| 调研发散 | `scientific-brainstorming` | `scientific-brainstorming/` |
| 企业/行业预研 | `enterprise-industry-presearch` | `enterprise-industry-presearch/` |
| 工艺预研 | `industrial-process-presearch` | `industrial-process-presearch/` |
| 证据审查 | `scientific-critical-thinking` | `scientific-critical-thinking/` |
| 文献综述 | `literature-review` | `literature-review/` |
| 论文检索 | `paper-lookup` | `paper-lookup/` |
| 引用管理 | `citation-management` | `citation-management/` |
| 假设形成 | `hypothesis-generation` | `hypothesis-generation/` |
| 数据初探 | `exploratory-data-analysis` | `exploratory-data-analysis/` |
| 统计验证 | `statistical-analysis` | `statistical-analysis/` |
| 情景推演 | `what-if-oracle` | `what-if-oracle/` |
| 系统诊断 | `diagnosis` | `diagnosis/` |
| 工业数据分析 | `data-analysis` | `data-analysis/` |
| 连续制造数据 | `manufacturing-data-qa-analysis` | `manufacturing-data-qa-analysis/` |
| 连续制造工艺 | `process-understanding-extraction` | `process-understanding-extraction/` |
| 建模指南 | `guide-generation` | `guide-generation/` |
| 全要素建模 | `industrial-modeling` | `industrial-modeling/` |
| Schema 抽取 | `schema-extraction` | `schema-extraction/` |
| Workflow 注册 | `register-workflow` | `register-workflow/` |
| LaunchPad 工作流包 | `developing-launchpad-workflow-package` | `developing-launchpad-workflow-package/` |
| 图表视觉验收 | `chart-diagram-qa` | `chart-diagram-qa/` |
| 小模型训练 | `training` | `training/`（Tier-0 入口 `SKILL.md`；子 skill 在 `training/*/`） |

## 命名规范

- **标准：kebab-case（连字符 `-`）**。目录名与 frontmatter `name` 保持一致（如 `data-analysis/`、`name: data-analysis`）。
- `UseSkill(name)` 使用 frontmatter `name`，`@atoms/skills/<目录>/SKILL.md` 使用目录路径；二者应相同。
- `training/` 子 skill 同样遵循 kebab-case（如 `01-data-understanding/`、`auto-ml-orchestrator/`）。

## 加载机制（不改内核）

- Tier-0：`skill_index.py` 每轮注入顶层 `atoms/skills/*/SKILL.md` 的 `name` + `description` 索引
- `training/` 子 skill（`training/*/SKILL.md`）不进 Tier-0 索引，但 `UseSkill(name)` 可通过嵌套回退加载
- 模型按 Skill Protocol 自选 → `UseSkill(name)` 加载/回看 → `CreatePlan` → 执行中 `UseSkill(name, resource=…)`
- 跨 Skill 选择：`description` 适用/不适用边界 + 可选先 `UseSkill('research-playbook')`

## 外部 Skill 适配规范

### Frontmatter `description`（三段式，120–200 字）

```yaml
description: |
  【阶段·触发词】一句话能力。
  适用：…（2–3 条）。
  不适用：…（指向其他 Skill 的 name）。
```

### 工具映射

| 外部 | ATOMS |
|------|-------|
| `Write` / `Edit` | `WriteFile` / `SearchReplace` |
| `Read` | `ReadFile` / `ReadDocument`；`atoms/skills/` 用 `UseSkill` |
| `WebFetch` | `WebSearch` |
| `figures/` | `lab/diagrams/` 或 `products/reports/` |

### 必增章节

每个适配 Skill 的 `SKILL.md` 含：`使用边界`、`ATOMS 工具与路径映射`。

### 许可

- K-Dense scientific-agent-skills：MIT
- `what-if-oracle`：CC BY-NC-SA 4.0（见该目录 `LICENSE.txt`）

## P1 Backlog

`aeon`, `timesfm-forecasting`, `xlsx`, `simpy`, `scikit-learn`, `shap`, `scientific-visualization`, `pymatgen`, `hypogenic`
