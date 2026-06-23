# Workflow 04: 实验运行器生成 + 层间决策 (Experiment Runner + Decision Gate Generation)

> 生成实验运行器脚本（experiment_runner.py），支持按层执行训练、断点续跑、层间决策。每层执行完成后，读取实验结果与 decision_gate 对比，决定是否进入下一层或触发回退。不执行实验，只生成代码资产。

## 前置依赖

- `lab/scripts/exp_*/`（Workflow 01-03 生成的所有代码包目录）
- `lab/scripts/exp_*/config.json`（Workflow 02 生成的所有配置文件）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含 execution_priority、dependency_graph、run_commands）

## 执行步骤

### Step 1: 生成实验运行器

输出 `lab/scripts/experiment_runner.py`，包含以下功能：

```python
"""
实验运行器 (Experiment Runner)
==========================================
读取 experiment_plan.json，按 execution_priority 顺序执行实验。
支持断点续跑（--resume）和强制重跑（--force-rerun）。

用法:
  python experiment_runner.py --resume
  python experiment_runner.py --force-rerun
  python experiment_runner.py --plan path/to/experiment_plan.json
  python experiment_runner.py --exp exp_e2_xgb   # 只跑指定实验
"""

import os
import sys
import json
import subprocess
import logging
from datetime import datetime

def setup_logger():
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[
            logging.FileHandler("lab/experiments/runner.log"),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger(__name__)

def load_plan(plan_path="products/experiments/experiment_plan.json"):
    with open(plan_path, "r") as f:
        return json.load(f)

def check_experiment_complete(exp_dir):
    """检查实验是否已完成（训练）"""
    metrics_path = os.path.join(exp_dir, "metrics.json")
    if os.path.exists(metrics_path):
        with open(metrics_path, "r") as f:
            metrics = json.load(f)
        expected_metrics = metrics.get("metrics_to_track", [])
        val_metrics = metrics.get("val_metrics", {})
        return all(m in val_metrics for m in expected_metrics)
    return False

def run_single_experiment(exp_id, code_dir, force_rerun=False):
    """执行单个实验（训练）"""
    save_dir = f"lab/experiments/{exp_id}"
    
    if not force_rerun and check_experiment_complete(save_dir):
        logger.info(f"[SKIP] {exp_id}: 实验已完成")
        return "skipped"
    
    logger.info(f"[RUN] {exp_id}: 开始执行")
    start_time = datetime.now()
    
    try:
        # 运行训练
        train_script = os.path.join(code_dir, exp_id, "train.py")
        config = os.path.join(code_dir, exp_id, "config.json")
        
        result_train = subprocess.run(
            [sys.executable, train_script, "--config", config, "--output-dir", save_dir],
            capture_output=True, text=True, timeout=3600
        )
        
        elapsed = (datetime.now() - start_time).total_seconds()
        
        if result_train.returncode == 0:
            logger.info(f"[DONE] {exp_id}: 完成，耗时 {elapsed:.1f}s")
            return "success"
        else:
            logger.error(f"[FAIL] {exp_id}: 训练失败，exit code={result_train.returncode}")
            return "train_failed"
    
    except subprocess.TimeoutExpired:
        logger.error(f"[TIMEOUT] {exp_id}: 超时（>1h）")
        return "timeout"

def run_all_experiments(plan, resume=True, force_rerun=False, target_exp=None):
    """按 execution_priority 顺序执行实验"""
    results = {}
    code_dir = "lab/scripts"
    
    for priority_group in plan.get("infrastructure_plan", {}).get("execution_priority", []):
        priority = priority_group.get("priority", "")
        logger.info(f"=== {priority}: {priority_group.get('reason', '')} ===")
        
        for exp_id in priority_group.get("experiments", []):
            if target_exp and exp_id != target_exp:
                continue
            
            status = run_single_experiment(exp_id, code_dir, force_rerun)
            results[exp_id] = status
        
        # 优先级组完成后检查结果
        group_results = {k: v for k, v in results.items() if k in priority_group.get("experiments", [])}
        logger.info(f"{priority} 结果: {group_results}")
    
    return results

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="实验运行器")
    parser.add_argument("--resume", action="store_true", help="断点续跑（跳过已完成的实验）")
    parser.add_argument("--force-rerun", action="store_true", help="强制重跑所有实验")
    parser.add_argument("--exp", type=str, default=None, help="只执行指定实验")
    parser.add_argument("--plan", type=str, default="products/experiments/experiment_plan.json")
    args = parser.parse_args()
    
    logger = setup_logger()
    plan = load_plan(args.plan)
    
    logger.info(f"实验运行器启动: resume={args.resume}, force_rerun={args.force_rerun}")
    results = run_all_experiments(plan, resume=args.resume, force_rerun=args.force_rerun,
                            target_exp=args.exp)
    
    logger.info(f"全部实验完成: {results}")
```

### Step 2: 生成实验状态跟踪文件

输出 `lab/experiments/experiment_log.csv` 模板：

| exp_id | model_name | fe_strategy | priority | val_metric | test_metric | train_time_sec | eval_time_sec | status | started_at | finished_at |
|--------|-----------|-------------|----------|-----------|------------|---------------|--------------|--------|-----------|-------------|

### Step 2: 添加层间决策逻辑

在 experiment_runner.py 中添加层间决策函数：

```python
def evaluate_layer_decision(layer_id, experiment_plan, experiment_results):
    """
    评估当前层实验结果，决定是否进入下一层。
    
    返回:
        "pass" - 通过，进入下一层
        "fail_retry" - 不通过，重试当前层
        "fail_fallback" - 不通过，回退到上一层
        "terminate" - 终止流水线
    """
    layer = next(l for l in experiment_plan["experiment_strategy"]["layers"] if l["layer_id"] == layer_id)
    gate = layer["decision_gate"]
    pass_criteria = gate["pass_criteria"]
    primary_metric = pass_criteria["primary_metric"]
    threshold = pass_criteria["threshold"]
    condition = pass_criteria["condition"]
    
    if condition == "any_experiment_above":
        # 任意实验通过即可
        for result in experiment_results:
            if result.get(primary_metric, float("-inf")) > threshold:
                return "pass"
        # 全部不通过 → 触发回退
        fallback = gate["fallback_action"]
        retry_count = experiment_plan.get("retry_counts", {}).get(layer_id, 0)
        if retry_count >= 2:
            return "terminate"
        return "fail_retry"
    
    return "pass"
```

### Step 3: 生成训练代码清单报告

输出 `products/reports/training_code_manifest.md`，列出所有生成的代码包、配置文件、运行器。

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 实验运行器（含层间决策） | `lab/scripts/experiment_runner.py` | lab |
| 实验状态跟踪模板 | `lab/experiments/experiment_log.csv` | lab |
| 训练代码清单报告 | `products/reports/training_code_manifest.md` | products |

## 闸门（Skill 完成确认）

本 workflow 完成后，Skill 06 全部 workflows 执行完毕：

- [ ] Workflow 01 (按层生成训练脚本骨架 + FE 内嵌): 完成 ✓
- [ ] Workflow 02 (按层生成实验配置): 完成 ✓
- [ ] Workflow 04 (实验运行器 + 层间决策生成): 完成 ✓
- [ ] 当前层所有实验的代码包已生成（目录包结构正确，含 layer_id 前缀）
- [ ] 当前层所有实验的 config.json 已生成
- [ ] 实验运行器已生成，包含层间决策逻辑
- [ ] 实验运行器支持断点续跑（--resume）和强制重跑（--force-rerun）
- [ ] 实验运行器支持按层执行（--layer N）和层间决策评估（--evaluate-gate N）
- [ ] 训练代码清单报告已输出到 products/
- [ ] **确认：未执行任何训练代码、未产出任何模型权重**
- [ ] **确认：评估代码由 Phase 7（@evaluation-code-gen）负责，本 Skill 未生成 evaluate.py**
- [ ] 已核对 `checklists/readiness_check.md` 全部项目
