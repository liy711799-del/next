# ATOMS Agent 后端审计报告

审计日期：2026-06-07  
执行方式：静态走读 + `backend/tests/audit/` 可复现测试（`uv run pytest backend/tests/audit/ -v`）

---

## 执行摘要

对 ATOMS-next 后端 Agent 子系统完成四阶段审计。**确认 6 项 P0 风险、5 项 P1 风险**，其中 Compact/Assembler 未对齐为最大成本陷阱，Bash 环境继承为最大安全面。现有 HITL、Path Jail（`..`）、Memory/Skill 路径校验等防护有效。

**测试结论**：`18 passed, 1 skipped, 7 xfailed`（xfail = 已知缺陷的期望行为测试，修复后应转为 pass）

---

## Phase 2 测试结果

| 用例 ID | 测试文件 | 结果 | 说明 |
|---------|----------|------|------|
| TC-COMPACT-01 | `test_compact_assembler_alignment.py` | **XFAIL** | Compact 后 assembled tokens 未下降 ≥50%（R-P0-001 确认） |
| TC-COMPACT-DOC | 同上 `test_compact_writes_marker_but_turns_count_unchanged` | **PASS** | marker 写入但 turns 数量不变 |
| TC-CTX-01 | `test_runner_context_growth.py` | **XFAIL** | 10×24k tool result 无 runner 级截断（R-P0-002） |
| TC-BASH-ENV-01 | `test_bash_env_isolation.py` | **PASS** | `printenv` 泄露 `JWT_SECRET` 等（记录漏洞） |
| TC-BASH-ENV-DESIRED | 同上 xfail | **XFAIL** | 期望 env 白名单 |
| TC-BASH-TIMEOUT-01 | `test_bash_default_timeout.py` | **PASS** | 无 `timeout_s` 时 `sleep 3` 正常跑满；源码无默认超时 |
| TC-GREP-01 | `test_grep_redos_and_limits.py` | **XFAIL** | ReDoS `(a+)+$` 实测 **~68s**（R-P1-001 确认） |
| TC-QUEUE-01 | `test_run_queue_error_surface.py` | **PASS** | `_worker` 吞异常，run 不落 `error`（R-P1-002） |
| TC-SYMLINK-01 | `test_symlink_path_jail.py` | **PASS** | 平台相关；本机 resolve 可拦截或 ReadFile 不返回 passwd |
| Prompt injection | `test_prompt_injection_regression.py` | **PASS** | 用户/skill/summary 注入直达 system（R-P1-003 记录） |
| Stress | `test_stress_probe.py` | **PASS** | 100 轮 assemble <10s；并行批次/取消注册正常 |

---

## Phase 3 压力探测

| 场景 | 结果 |
|------|------|
| 100 对 turns assemble | ~数秒内完成，tokens >50k |
| 8 路 ReadFile 并行分区 | 单批次 8 个 parallel-safe 工具 |
| GenerateImage 同路径 | 强制拆批，不并发写同路径 |
| cancel_guard 子进程注册 | terminate/kill 路径可触发 |

SSE 断连重连、500+ turns 批量 input 未纳入自动化（需 live backend + 前端）；建议 E2E 手册项。

---

## 修复 PR 清单（建议拆分）

### PR-1（P0）Compact 与 Assembler 对齐

- `assembler.py`：读取 `context_compact_marker.cutoff_created_at`，过滤 `list_turns_with_parts`
- 或 `CompactContext`：对旧 turns 写 `superseded`
- 附带：修复 `test_compact_reduces_assembled_tokens_after_turns_history` xfail → pass

### PR-2（P0）Runner tool result 预算

- `runner.py` `_post_tool_result`：按工具类型截断进入 `messages` 的 JSON（复用 `store._truncate_tool_result_content` 逻辑）
- 附带：`test_runner_should_cap_tool_result_in_messages` xfail → pass

### PR-3（P0）Bash 硬化

- 默认 `timeout_s=300`（`_run_bash_command` / approve 路径）
- `_build_subprocess_env`：env 白名单（`PATH`, `HOME`, `VIRTUAL_ENV`, `ATOMS_WORKSPACE_ROOT`, `LANG`）
- 附带：`test_bash_env_should_not_leak_secrets`、`test_bash_sleep_without_timeout_should_fail_within_default` xfail → pass

### PR-4（P0）错误脱敏

- `runner.py`：用户可见 `control_notice` 不含 `str(e)` 原始细节
- 详细错误仅写 logger

### PR-5（P1）Grep 限制

- 单文件大小上限；regex 编译/匹配超时
- 附带：`test_grep_redos_completes_within_timeout` xfail → pass

### PR-6（P1）RunQueue 异常 surface

- `_worker`：log 异常 + `set_run_status(error)`
- 附带：`test_worker_should_set_run_error_on_failure` xfail → pass

### PR-7（P1）Prompt 边界（轻量）

- assembler：用户消息 `<user>...</user>` 包裹（非完整防注入）
- skill description 长度上限（如 500 chars）

### PR-8（P2）死配置与冗余

- 接入或删除 `compact_target_tokens`、`budget_*_ratio`
- 评估废弃 `messages` 热路径，统一 `turns/parts` 单事实源

---

## 架构 Memo：双存储问题

```
CompactContext → writes messages (summary + marker)
assemble_context → reads turns/parts (full history, no marker trim)
list_messages_effective → reads messages (marker trim) — NOT used by assembler
```

**长期主义建议**：

1. **单事实源**：`turns/parts` 为 canonical；`messages` 仅保留 compact metadata（或迁移 marker 到 turns 级字段）
2. **裁剪单点**：仅在 `assemble_context` 做 token 预算，删除 `list_messages_effective` 的重复逻辑或让其内部调用 assembler 子函数
3. **Runner 热路径**：每 N 步或每步后 re-assemble，避免内存 `messages` 与 DB 历史双份膨胀

---

## 回归测试

```bash
uv run pytest backend/tests/audit/ -v
uv run pytest backend/tests/test_autocompact_v1.py backend/tests/test_bash_tool.py -v  # 需 live backend :8000
```

---

## 关联文档

- [风险登记表](agent-risk-register.md)
- 测试代码：`backend/tests/audit/`
