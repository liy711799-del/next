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
    os.makedirs("lab/experiments", exist_ok=True)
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
    """检查实验是否已完成"""
    metrics_path = os.path.join(exp_dir, "metrics.json")
    if os.path.exists(metrics_path):
        with open(metrics_path, "r") as f:
            metrics = json.load(f)
        expected_metrics = metrics.get("metrics_to_track", [])
        val_metrics = metrics.get("val_metrics", {})
        return all(m in val_metrics for m in expected_metrics)
    return False

def run_single_experiment(exp_id, config_path, script_path, force_rerun=False, logger=None):
    """执行单个实验"""
    save_dir = os.path.join("output", "experiments", exp_id)

    if not force_rerun and check_experiment_complete(save_dir):
        if logger: logger.info(f"[SKIP] {exp_id}: 实验已完成")
        return "skipped"

    if logger: logger.info(f"[RUN] {exp_id}: 开始执行")
    start_time = datetime.now()

    try:
        result = subprocess.run(
            [sys.executable, script_path, "--config", config_path, "--output-dir", save_dir],
            capture_output=True, text=True, timeout=3600
        )

        elapsed = (datetime.now() - start_time).total_seconds()

        if result.returncode == 0:
            if logger: logger.info(f"[DONE] {exp_id}: 完成，耗时 {elapsed:.1f}s")
            return "success"
        else:
            if logger: logger.error(f"[FAIL] {exp_id}: 失败，exit code={result.returncode}")
            if logger: logger.error(f"stderr: {result.stderr}")
            return "failed"

    except subprocess.TimeoutExpired:
        if logger: logger.error(f"[TIMEOUT] {exp_id}: 超时（>1h）")
        return "timeout"

def run_all_experiments(plan, resume=True, force_rerun=False, target_exp=None, logger=None):
    """按 execution_priority 顺序执行实验"""
    results = {}

    for priority_group in plan.get("infrastructure_plan", {}).get("execution_priority", []):
        priority = priority_group.get("priority", "")
        if logger: logger.info(f"=== {priority}: {priority_group.get('reason', '')} ===")

        for exp_id in priority_group.get("experiments", []):
            if target_exp and exp_id != target_exp:
                continue

            config_path = f"lab/experiments/{exp_id}/config.json"
            script_path = f"lab/scripts/{exp_id}/train.py"

            if not os.path.exists(script_path):
                if logger: logger.warning(f"[MISSING] {exp_id}: 训练脚本不存在")
                results[exp_id] = "missing"
                continue

            status = run_single_experiment(exp_id, config_path, script_path, force_rerun, logger)
            results[exp_id] = status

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
                            target_exp=args.exp, logger=logger)

    logger.info(f"全部实验完成: {results}")
