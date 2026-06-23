# 04-SystemTools 原子工具体系

## 1. 设计目标与边界
本文件定义 **ATOMS 建模系统**的 System Tools（原子工具）概念规范：
*   工具只提供确定性能力（I/O、搜索、执行、校验、提交作业、资产存取与审计），不承载业务推断。
*   推理/推演/求解属于另一个系统（AE‑DES），本处仅定义“建模产物如何被生产级交付出去”所需的工具原语。
*   NEXT 的工具体系应保持“小而稳”：工具集越小，语义越清楚，审计与恢复越可靠。

## 2. 第一性原则（Occam + First Principles）
### 2.1 奥卡姆剃刀：最小工具集
*   如无必要，勿增实体：能用现有工具组合完成的动作，不新增新工具。
*   禁止“巨型工具”（把多阶段 SOP 融合成一个工具），否则会造成不可审计与先验硬编码。
*   新工具必须证明它带来新的状态转移语义，而不是仅仅让 prompt 少写几句话。

### 2.2 第一性原理：单一事实源（Artifacts as Source of Truth）
*   System Tools 的输出必须是**可版本化的结构化资产**（E‑MCP artifacts），而不是“只存在于上下文里的文字结论”。
*   Skills 负责“判断做什么”，Tools 负责“把证据与产物落盘/注册/校验”。

### 2.3 正交性：工具职责不重叠
*   工具按“数据平面 / 资产平面 / 作业平面”三类划分，避免交叉。
*   工具不做语义推断，不内置行业模板或客户规则（知识应外化到 Skills/RAG）。

### 2.4 信任界面：审批是工具协议的一部分
*   写入、命令执行、重规划等高风险状态转移必须可审批、可拒绝、可审计。
*   用户拒绝审批后，系统事实是“该动作没有发生”；Agent 不得假定文件或环境已改变。
*   审批不是阻碍自治，而是工业场景下建立可托付感的用户界面。

## 3. 工具三层架构（最少且足够）
### 3.1 数据平面（Data Plane）
面向“读/写/搜索/执行脚本”的通用工具，向 Claude Code/Cursor 对齐。

### 3.2 资产平面（Artifact Plane）
面向“E‑MCP 资产的校验、版本、差异、清单”的 ATOMS 特有工具，保证可追溯与生产级交付。

### 3.3 作业平面（Job Plane）
面向 profiling / inversion / sample_build / train / eval 等离线重计算任务：工具只负责提交与观测，不负责决策策略。

## 4. 最小工具集合（建议）
> 说明：以下为“概念级 API 名称”，具体落地可以映射到 Cursor/Claude Code 的同类工具或 MCP 工具。

### 4.0 概念工具名 ↔ 常见实现映射（示意）
*   `fs_list/fs_read/fs_write` ↔ `LS/Read/Write`
*   `search_glob/search_grep` ↔ `Glob/Grep`
*   `exec_bash/exec_python` ↔ `Bash` / Python runner（或 Notebook/REPL）
*   `todo_write` ↔ `TodoWrite`

### 4.0.1 NEXT 当前小内核映射

当前 NEXT 后端以 `backend/app/agentbase/tools/registry.py` 中的固定系统工具集作为 Kernel 边界：

| 平面 | 当前工具 | 设计语义 |
|------|----------|----------|
| 上下文平面 | `CompactContext` | 对历史对话做 append-only compact，控制上下文长度 |
| 数据平面 | `ListDir` / `ReadFile` / `Grep` | 显式发现、采样读取、定位内容 |
| 感知平面 | `AnalyzeImage` / `WebSearch` | 对图像或外部实时资料做受控感知 |
| 执行平面 | `SearchReplace` / `WriteFile` / `Bash` | 提交可审批的文件变更或命令执行 |
| 任务平面 | `CreatePlan` / `UpdatePlan` / `CheckPlan` / `FinishPlan` | 维护 Mission Owner 的运行态导航 |
| 作业平面 | `TriggerWorkflow` | 将确定性 Workflow Package 提交到 LaunchPad 执行 |

这组工具不追求覆盖所有格式和平台，而是提供一套最小状态转移能力。PDF、Office、复杂数据处理等需求优先由 `Bash` 脚本、Skill SOP 或 Workflow Package 组合完成；只有当某类动作形成稳定、通用、可审计的新状态转移语义时，才考虑进入系统工具集。

### 4.1 数据平面（通用基座）
*   **文件与目录**
    *   `fs_list(path)`：列目录（必须显式 path）。
    *   `fs_read(path, offset?, limit?)`：读文件（支持大文件分片）。
    *   `fs_write(path, content)`：写文件（显式写入目标）。
*   **搜索与定位**
    *   `search_glob(glob, root?)`：按文件名模式匹配。
    *   `search_grep(pattern, root?, glob?)`：按内容检索（用于定位 schema/字段/关键逻辑）。
*   **执行**
    *   `exec_bash(cmd, timeout?, mode?)`：执行 shell（默认沙箱/超时/非交互）。
    *   `exec_python(code, timeout?, env?)`：受控 Python runner（EDA、治理脚本、轻量转换）。
*   **任务外骨骼**
    *   `todo_write(items)`：任务清单外化（防上下文腐烂）。
    *   `trace_log(event)`：关键决策点/证据/产物引用的结构化记录（为后续资产化与审计服务）。

### 4.2 资产平面（ATOMS 特有）
*   **校验（Schema/Contracts）**
    *   `emcp_validate(artifact_path_or_obj, schema_name)`：校验 E‑MCP 资产结构与 contracts（units/bounds/conservation 等）。
*   **资产存取与版本**
    *   `artifact_put(artifact_type, content_or_path, metadata)`：写入/注册资产版本（返回 `artifact_id@version`）。
    *   `artifact_get(artifact_id, version?)`：读取指定版本资产。
*   **差异与血缘**
    *   `artifact_diff(a, b)`：比较两个资产/两个版本（用于评审与回滚依据）。
    *   `artifact_manifest_build(snapshot_inputs)`：生成 `assets_manifest.json`（血缘、依赖、版本集合）。

### 4.3 作业平面（ATOMS 特有）
*   `job_submit(job_type, inputs, config)`：提交离线作业（profiling/inversion/sample_build/train/eval 等）。
*   `job_status(job_id)`：查询状态。
*   `job_logs(job_id)`：拉取日志片段。
*   `job_artifacts(job_id)`：列出与拉取产物引用（例如 `theta_default.json`、`eval_report.json`、`models/`）。

### 4.4 上下文管理工具（可选但常用）
> 这类工具用于“按需加载上下文”，可实现为系统工具或系统内置机制；关键要求是确定性与可审计。

*   `skill_load(skill_id)`：加载指定 Skill 的 `SKILL.md` 与其引用资源（遵循懒加载）。
*   `knowledge_search(query, scope)`：在分层知识库执行检索（RAG），返回带出处的证据片段。

## 5. Tool × Skills 的职责边界（防止“定制化陷阱”）
### 5.1 Skills 做什么
*   选择建模阶段与 SOP（见 `03-Skills体系与SOP映射.md`）。
*   决策：何时加载知识（RAG/客户文档）、何时提交作业、如何解释产物与失败原因。
*   生成：治理脚本、资产模板填充、训练配置草案、Checklist 自检结论。

### 5.2 Tools 做什么
*   把上面的决策落地成确定性动作：读/写/搜索/执行/校验/提交作业/注册资产/产出审计记录。
*   不做行业推断、不做实体/工具“自动发现”、不做 DAG 逻辑生成（这些属于 Skills）。

## 6. 工具调用的最小审计协议（概念）
每次工具调用都应产出统一的审计记录（用于血缘与回放）：
*   `tool_name` / `tool_version`
*   `inputs_ref`（输入文件/资产版本引用）
*   `outputs_ref`（输出文件/资产版本引用）
*   `duration_ms` / `exit_code`（或 `status`）
*   `error_type`（若失败）：`InputMissing/SchemaInvalid/PermissionDenied/Timeout/ExecutionError/ValidationFailed`
*   `log_ref`（可定位到完整日志与上下文摘要）

## 7. 安全基线（概念）
*   `exec_bash/exec_python` 默认沙箱 + 超时 + 非交互；敏感命令策略必须可配置。
*   高风险动作必须 Human-in-the-loop 确认（例如修改 git 历史、危险删除、越权访问等）。
*   禁止工具“猜路径/读默认目录”：必须通过 `fs_list/search_glob` 显式发现后再操作。
*   资产写入必须先 `emcp_validate`，再 `artifact_put`（或由 `artifact_put` 内置强制校验）。

## 8. 反模式（必须禁止）
*   **巨型建模工具**：把 S1–S9 多阶段揉成一个 Tool（不可审计、易硬编码先验）。
*   **半智能工具**：工具内部内置行业规则/客户规则/模板选择（知识下沉到代码）。
*   **隐式 I/O 工具**：工具偷偷读写默认路径或隐式依赖上一步临时文件（血缘断裂）。
*   **无校验直写资产**：跳过 contracts/schema 校验直接发布（导致下游不可组合/不可推演）。
*   **便利型工具膨胀**：为了减少一次脚本调用而新增专用工具，导致 Kernel 边界持续扩大。
*   **审批语义缺失**：工具执行后无法判断用户是否批准、是否落盘、是否产生副作用。

