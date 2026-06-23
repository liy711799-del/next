# ATOMS Agent 后端风险登记表

审计日期：2026-06-07  
范围：`backend/app/agentbase/`、`backend/app/context/`、`backend/app/llm/`、`backend/app/main.py`

状态图例：`CONFIRMED` = 静态+测试已确认 | `STATIC` = 仅静态 | `MITIGATED` = 已有防护

---

## P0 — 阻断项

| ID | 严重度 | 类别 | 位置 | 描述 | 复现/验证 | 状态 |
|----|--------|------|------|------|-----------|------|
| R-P0-001 | P0 | 正确性 | `assembler.py:93-98` + `runtime.py:1150` | Compact 写 `messages` 表 marker/summary，但 assembler 从 `turns/parts` 全量加载，marker 未裁剪历史 | `tests/audit/test_compact_assembler_alignment.py` | CONFIRMED |
| R-P0-002 | P0 | 性能/成本 | `runner.py:845-881` | 单轮内 `messages` 每 step append 完整 tool result，无 runner 级截断（`list_messages_effective` 截断不生效） | `tests/audit/test_runner_context_growth.py` | CONFIRMED |
| R-P0-003 | P0 | 可用性 | `runtime.py:1057-1062`, `registry.py:227` | Bash `timeout_s` 可选，未传则无限等待 | `tests/audit/test_bash_default_timeout.py` | CONFIRMED |
| R-P0-004 | P0 | 安全 | `runtime.py:376-394` | `_build_subprocess_env` 继承完整 `os.environ`，批准 Bash 可读取 API 密钥 | `tests/audit/test_bash_env_isolation.py` | CONFIRMED |
| R-P0-005 | P0 | 安全 | `dev_shim.py:53-60`, `main.py:160-174` | 开发模式任意登录；`_verify_project_access` 本地无 project 绑定 | 配置审查 | STATIC |
| R-P0-006 | P0 | 安全 | `runner.py:1454-1464` | LLM/系统异常 `str(e)` 原样写入 `control_notice` 与 `error_event` | 代码审查 | STATIC |
| R-P0-007 | P0 | 安全 | `main.py:150-157` | CORS `allow_origins=["*"]` | 配置审查 | STATIC |

---

## P1 — 加固项

| ID | 严重度 | 类别 | 位置 | 描述 | 复现/验证 | 状态 |
|----|--------|------|------|------|-----------|------|
| R-P1-001 | P1 | 性能 | `runtime.py:463-500` | Grep `rglob` + 全文件 `read_text`，无单文件大小上限；regex 无超时（ReDoS **~68s**） | `tests/audit/test_grep_redos_and_limits.py` | CONFIRMED |
| R-P1-002 | P1 | 可靠性 | `run_queue.py:176-177` | `_worker` `except Exception: pass` 静默吞掉 runner 失败 | `tests/audit/test_run_queue_error_surface.py` | CONFIRMED |
| R-P1-003 | P1 | 安全 | `assembler.py:112-116` | 用户/skill description/summary 无信任边界，直达 system prompt | `tests/audit/test_prompt_injection_regression.py` | CONFIRMED |
| R-P1-004 | P1 | 安全 | `skill_index.py`, `memory_index.py` | Skill description / memory 标题无长度过滤，可污染 system prompt | 代码审查 | STATIC |
| R-P1-005 | P1 | 安全 | `runtime.py:129-153` | Path jail 用 `resolve()` 跟随 symlink；平台相关（macOS 部分拦截） | `tests/audit/test_symlink_path_jail.py` | CONFIRMED |
| R-P1-006 | P1 | 性能 | `llm/client.py` | 无 API 重试（429/5xx/timeout） | 代码审查 | STATIC |
| R-P1-007 | P1 | 性能 | `runtime.py:1137+`, `namer.py`, AnalyzeImage | 同步 LLM 经 `to_thread`/daemon 阻塞线程池 | 代码审查 | STATIC |
| R-P1-008 | P1 | 正确性 | `settings.py:124-136` | `compact_target_tokens`、`budget_*_ratio` 未接入 assembler | 代码审查 | STATIC |

---

## P2 — 优化项

| ID | 严重度 | 类别 | 位置 | 描述 | 状态 |
|----|--------|------|------|------|------|
| R-P2-001 | P2 | 冗余 | `store.py:745` vs `assembler.py` | `messages` 与 `turns/parts` 双存储，`list_messages_effective` 与 assembler 职责重叠 | STATIC |
| R-P2-002 | P2 | 冗余 | `runner.py:37-56` | `threading.Lock` + `asyncio.Lock` 双锁并存 | STATIC |
| R-P2-003 | P2 | 性能 | `skill_index.py` | 模块级 `_CACHE` 无 LRU/上限 | STATIC |
| R-P2-004 | P2 | 配置 | `settings.py:99` | 默认 `llm_max_tokens=512` 易导致 tool args 截断 | STATIC |

---

## 已有防护（审计通过项）

| 检查项 | 位置 | 说明 |
|--------|------|------|
| Path `..` 穿越 | `resolve_path` | `relative_to(workspace_root)` 拦截 |
| Memory 路径 | `memory_index.py:38-66` | 扁平 `.md`，禁止 `..` |
| UseSkill resource | `runtime.py:1743-1750` | `path_traversal` 拦截 |
| SearchReplace 多文件 patch | `runtime.py:686-696` | `diff_targets_other_file` |
| HITL 变异工具 | `registry.py` | WriteFile/SearchReplace/Bash `parallel_safe=False` |
| GenerateImage 同路径 | `runner.py:89-110` | 并行批次同路径强制串行 |
| Approval 幂等 | `runtime.py:839-869` | `already_executed` 短路 |
| Tool 并行元数据 | `registry.py:505-511` | `assert_system_tools_have_parallel_metadata` |
| 超大 tool_result（messages 路径） | `store.py:890-917` | `list_messages_effective` 软截断 |

---

## 审计方法记录

- **Phase 1**：本表（静态走读 + 交叉引用测试）
- **Phase 2**：`backend/tests/audit/` 可复现测试（不 mock DB/工具路径）
- **Phase 3**：`backend/tests/audit/test_stress_probe.py` 压力探测
- **Phase 4**：[`agent-audit-report.md`](agent-audit-report.md)
