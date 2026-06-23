# Workflow 02: 轮询 Job 状态 + 收集产物 (Monitor & Collect)

> 轮询 GetJobStatus 直到 Job 进入终态（COMPLETED / FAILED / CANCELLED）。COMPLETED 时执行产物分析 4 步，FAILED 时读 Prefect ERROR 日志并进入调试。

## 前置依赖

- `job_id`（Workflow 01 调 TriggerWorkflow 返回）
- `prefect_url`（Workflow 01 调 TriggerWorkflow 返回）

## 执行步骤

### Step 1: 轮询 Job 状态

```
loop:
    status_result = GetJobStatus(job_id="<JOB_ID>")
    status = status_result["status"]

    if status in ["COMPLETED", "FAILED", "CANCELLED"]:
        break

    wait 30 seconds
```

**超时策略**：轮询总时长不超过 `max(timeout_seconds × 实验数 / map_pod_num, 3600)` 秒。超过此时长仍未进入终态 → 报告用户判断是否继续等待。

### Step 2: 分支处理

#### 分支 A: COMPLETED

进入 verifying.md §2 产物分析 4 步：

**Step 2A-1：列产物 metadata**

```bash
JOB_DIR=/app/data/projects/<pid>/prefect_workspace/<job_id>

# 看整体结构
ls -lh $JOB_DIR/

# 看 train_experiments 的产物
for shard in $JOB_DIR/train_experiments/inputs/*/; do
    idx=$(basename "$shard")
    echo "=== Train Shard $idx ==="
    ls -lh $JOB_DIR/train_experiments/outputs/ 2>/dev/null
    du -sh $JOB_DIR/train_experiments/outputs/ 2>/dev/null
done

# 看 decision_gate 的产物
echo "=== Decision Gate ==="
ls -lh $JOB_DIR/decision_gate/outputs/
cat $JOB_DIR/decision_gate/outputs/decision_result.json 2>/dev/null | python3 -m json.tool | head -40

# 看 evaluate_experiments 的产物
for shard in $JOB_DIR/evaluate_experiments/inputs/*/; do
    idx=$(basename "$shard")
    echo "=== Evaluate Shard $idx ==="
    ls -lh $JOB_DIR/evaluate_experiments/outputs/ 2>/dev/null
done
```

**Step 2A-2：抽样核心产物内容**

```bash
# 读 metrics.json
JOB_DIR=/app/data/projects/<pid>/prefect_workspace/<job_id>
python3 -c "
import json, glob, os

# train metrics
metrics_file = os.path.join('$JOB_DIR', 'train_experiments/outputs/metrics.json')
if os.path.exists(metrics_file):
    d = json.load(open(metrics_file))
    print(f'实验: {d.get(\"experiment_id\", \"?\")}')
    print(f'模型: {d.get(\"model_name\", \"?\")}')
    print(f'FE: {d.get(\"fe_strategy\", \"?\")}')
    print(f'验证指标: {json.dumps(d.get(\"val_metrics\", {}), indent=2)}')
    print(f'训练耗时: {d.get(\"train_time_sec\", \"?\")}s')
    print()

# decision result
dec_file = os.path.join('$JOB_DIR', 'decision_gate/outputs/decision_result.json')
if os.path.exists(dec_file):
    d = json.load(open(dec_file))
    print(f'决策状态: {d[\"status\"]}')
    print(f'通过: {d[\"passed_count\"]}/{d[\"total_experiments\"]}')
    print(f'最优实验: {d.get(\"best_experiment\", {})}')
    print(f'下一步: {d[\"action\"]}')
"
```

**Step 2A-3：对照预期**

```
预期: Layer {N} ({层名})
  - 实验数: {M} 个
  - 通过门槛: {primary_metric} > {threshold}
  - 预计耗时: {estimated_time}s

实际:
  - 完成实验: {N} 个
  - 通过实验: {P} 个
  - 最优实验: {exp_id} ({primary_metric} = {value})
  - 实际耗时: {actual_time}s

判定: ✓/✗ <说明>
```

**Step 2A-4：产物回写**

按 `verifying.md §2 Step 4` 的脚本，将 LaunchPad 产物复制到 `lab/experiments/` 标准路径。

#### 分支 B: FAILED

进入 `debugging.md`（developing-launchpad-workflow-package skill 中的调试指南）：

**Step 2B-1：读 Prefect ERROR 日志**

```bash
# 从 GetJobStatus 拿 prefect_flow_run_id
# 或从 prefect_url 末段截取

curl -sS -X POST http://matrix-prefect-server:4200/api/logs/filter \
  -H 'Content-Type: application/json' \
  -d '{
    "logs": {
      "flow_run_id": {"any_": ["<PREFECT_FLOW_RUN_ID>"]},
      "level": {"ge_": 40}
    }
  }'
```

返回中找真实异常（FileNotFoundError / KeyError / traceback 都在 `message` 字段）。

**Step 2B-2：定位失败 task**

```bash
# 查看 task 状态
# GetJobStatus 返回的 tasks[].status 不可信——即使 flow FAILED，子 task 也常显示 COMPLETED
# 必须看 ERROR 日志中的 task_run_id

curl -sS -X POST http://matrix-prefect-server:4200/api/task_runs/filter \
  -H 'Content-Type: application/json' \
  -d '{"task_runs": {"flow_run_id": {"any_": ["<PREFECT_FLOW_RUN_ID>"]}}}'
```

**Step 2B-3：修代码**

根据日志关键字匹配失败配方（`developing-launchpad-workflow-package/debugging.md §3`）：

| 日志关键字 | 改哪里 |
|---|---|
| `FileNotFoundError: ...workspace/...` | workspace 文件没上传 / 路径写错 |
| `TypeError: 'TaskOutputs' object is not subscriptable` | dict 访问 outputs["write_json"] → 改属性访问 |
| `TypeError: expected str, got PosixPath` | return 时没 str(path) |
| `AttributeError: 'list' object has no attribute` | reducer 收到 list 但按 dict 处理 |
| package 内文件找不到 | 文件不在 scripts/ 子树 |
| ImageNotFound | 训练镜像不存在 |

**Step 2B-4：同类错误连续 ≥ 3 次 → 停手升级**

停止盲改，把日志贴给用户判断。

**Step 2B-5：修完 → 回到 Workflow 01 重新打包提交**

改完不试就提交 = 浪费一次 Prefect run。

#### 分支 C: CANCELLED

用户中止，停手。报告已执行进度（已完成多少 shard）。

### Step 3: 记录结果

将轮询结果和产物分析写入 `lab/packaging/layer_{N}_execution_record.json`：

```json
{
  "layer_id": {N},
  "job_id": "<JOB_ID>",
  "prefect_url": "<PREFECT_URL>",
  "status": "COMPLETED | FAILED | CANCELLED",
  "submitted_at": "<ISO_TIMESTAMP>",
  "finished_at": "<ISO_TIMESTAMP>",
  "duration_sec": <DURATION>,
  "train_shards_completed": <N>,
  "decision_status": "pass | fail_retry | terminate",
  "passed_experiments": ["exp_e1_xgb", ...],
  "evaluate_shards_completed": <K>,
  "artifacts_collected": true,
  "next_action": "proceed_to_layer_{N+1} | retry_layer_{N} | terminate"
}
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 执行记录 | `lab/packaging/layer_{N}_execution_record.json` | lab |
| 回写产物（训练） | `lab/experiments/exp_*/metrics.json` | products |
| 回写产物（训练） | `lab/experiments/exp_*/best_model.*` | products |
| 回写产物（训练） | `lab/experiments/exp_*/train.log` | products |
| 回写产物（决策） | `lab/experiments/layer_{N}_decision.json` | products |
| 回写产物（评估） | `lab/experiments/exp_*/eval/test_metrics.json` | products |
| 回写产物（评估） | `lab/experiments/exp_*/eval/evaluate.log` | products |

## 闸门确认 (Gate Check)
- [ ] Job 已进入终态（COMPLETED / FAILED / CANCELLED），状态记录在 `lab/packaging/layer_{N}_execution_record.json`
- [ ] 若 COMPLETED：产物分析 4 步已完成（metadata 列出 → 抽样核心产物内容 → 对照预期判定 ✓/✗ → 产物回写到 `lab/experiments/` 标准路径）
- [ ] 回写产物齐全：`lab/experiments/exp_*/metrics.json` + `best_model.*` + `train.log`；`lab/experiments/layer_{N}_decision.json`；`lab/experiments/exp_*/eval/test_metrics.json` + `evaluate.log`
- [ ] 若 FAILED：Prefect ERROR 日志已读取，失败 task 已定位，修复方案已匹配（见 debugging.md 失败配方表），同类错误未连续 >= 3 次
- [ ] 若 CANCELLED：已执行进度已报告，已停止
- [ ] 可进入下一 Workflow
