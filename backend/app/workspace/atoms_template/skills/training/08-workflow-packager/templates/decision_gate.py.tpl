"""LaunchPad decision gate: 收集本层所有训练结果，执行决策闸门。

D⁺ 契约 + 新 API（2026-05-26 起推荐）：
  inputs:  {
    "train_metrics_list": list[Path],   # 框架自动聚合: 所有 shard 产出的 metrics.json 路径列表
    "gate_config": Path,                # package:// 解析后的闸门配置 JSON 路径
  }
  params:  {"layer_id": int}
  outputs: TaskOutputs object — outputs.write_json/write_text 属性访问
  return:  {
    "decision_result": str_path,           # decision_result.json 路径
    "passed_experiments_list": str_path,   # passed_experiments_list.json 路径（供下游 map_over 使用）
  }
  logging: import logging; log = logging.getLogger(__name__) (自动转 Prefect UI)

决策逻辑：
  1. 收集所有实验的 metrics.json
  2. 读取闸门配置（从 experiment_plan.json 提取的 pass_criteria + fallback_action）
  3. 按 condition 判断哪些实验通过门槛
  4. 产出决策结果 + 通过实验的配置列表（供 evaluate_experiments map_over 使用）
"""
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)


def run(inputs, params, outputs):
    """
    决策闸门主入口。

    参数：
        inputs:  {"train_metrics_list": list[Path], "gate_config": Path}
        params:  {"layer_id": int}
        outputs: TaskOutputs object

    返回：
        {"decision_result": str, "passed_experiments_list": str}
    """
    layer_id = params.get("layer_id", 1)
    log.info("=== Layer %d 决策闸门 ===", layer_id)

    # 1. 收集所有实验的 metrics
    metrics_list = inputs["train_metrics_list"]
    if not isinstance(metrics_list, list):
        metrics_list = [metrics_list]

    log.info("收到 %d 个训练 shard 的产物", len(metrics_list))

    results = []
    for path in metrics_list:
        try:
            with open(path, encoding="utf-8") as f:
                metrics = json.load(f)
            results.append(metrics)
            val_metrics = metrics.get("val_metrics", {})
            log.info("  实验 %s | val_metrics: %s",
                     metrics.get("experiment_id", "?"),
                     {k: f"{v:.4f}" if isinstance(v, float) else v for k, v in val_metrics.items()})
        except (json.JSONDecodeError, FileNotFoundError) as e:
            log.error("读取 metrics 失败 [%s]: %s", path, e)
            # 记录失败但不中断——该实验视为未通过
            results.append({
                "experiment_id": f"unknown_{path}",
                "val_metrics": {},
                "error": str(e),
            })

    if not results:
        log.warning("没有收到任何实验结果")

    # 2. 读取闸门配置
    gate_config_path = inputs["gate_config"]
    if not gate_config_path.exists():
        raise FileNotFoundError(f"闸门配置不存在: {gate_config_path}")

    with open(gate_config_path, encoding="utf-8") as f:
        gate_config = json.load(f)

    pass_criteria = gate_config.get("pass_criteria", {})
    primary_metric = pass_criteria.get("primary_metric", "r2")
    threshold = pass_criteria.get("threshold", 0.1)
    condition = pass_criteria.get("condition", "any_above")
    # 兼容别名：any_experiment_above == any_above, best_experiment_above == best_above
    if condition == "any_experiment_above":
        condition = "any_above"
    elif condition == "best_experiment_above":
        condition = "best_above"

    log.info("决策闸门: metric=%s, threshold=%s, condition=%s", primary_metric, threshold, condition)

    # 3. 执行决策
    passed = []
    failed = []

    for r in results:
        val_metrics = r.get("val_metrics", {})
        metric_value = val_metrics.get(primary_metric, float("-inf"))

        if condition == "any_above":
            if metric_value > threshold:
                passed.append(r)
            else:
                failed.append(r)
        elif condition == "all_above":
            if metric_value > threshold:
                passed.append(r)
            else:
                failed.append(r)
        elif condition == "best_above":
            # 先收集所有，下面统一判断
            passed.append(r)  # 临时放入，后面筛选
        else:
            # 默认按 any_above 处理
            if metric_value > threshold:
                passed.append(r)
            else:
                failed.append(r)

    if condition == "best_above":
        if not results:
            passed = []
        else:
            best = max(results, key=lambda r: r.get("val_metrics", {}).get(primary_metric, float("-inf")))
            best_value = best.get("val_metrics", {}).get(primary_metric, float("-inf"))
            if best_value > threshold:
                passed = [best]
                failed = [r for r in results if r is not best]
            else:
                passed = []
                failed = results

    log.info("决策结果: passed=%d, failed=%d", len(passed), len(failed))

    # 4. 确定下一步动作
    action = _determine_action(passed, gate_config)
    # 状态由 action 决定：proceed_to_next_layer → pass，retry → fail_retry，terminate → terminate
    if action == "proceed_to_next_layer":
        status = "pass"
    elif action == "terminate":
        status = "terminate"
    else:
        status = "fail_retry"

    log.info("状态: %s, 动作: %s", status, action)

    # 5. 构建决策结果
    best_result = None
    if results:
        best_result = max(
            results, key=lambda r: r.get("val_metrics", {}).get(primary_metric, float("-inf"))
        )

    decision = {
        "layer_id": layer_id,
        "status": status,
        "total_experiments": len(results),
        "passed_count": len(passed),
        "failed_count": len(failed),
        "primary_metric": primary_metric,
        "threshold": threshold,
        "condition": condition,
        "passed_experiments": [
            {
                "experiment_id": r.get("experiment_id", "unknown"),
                "model_name": r.get("model_name", "unknown"),
                "fe_strategy": r.get("fe_strategy", "unknown"),
                "layer_id": r.get("layer_id"),
                "layer_variables": r.get("layer_variables", {}),
                primary_metric: r.get("val_metrics", {}).get(primary_metric, "N/A"),
            }
            for r in passed
        ],
        "failed_experiments": [
            {
                "experiment_id": r.get("experiment_id", "unknown"),
                "model_name": r.get("model_name", "unknown"),
                "layer_id": r.get("layer_id"),
                primary_metric: r.get("val_metrics", {}).get(primary_metric, "N/A"),
                "error": r.get("error"),
            }
            for r in failed
        ],
        "best_experiment": {
            "experiment_id": best_result.get("experiment_id", "unknown") if best_result else None,
            "model_name": best_result.get("model_name", "unknown") if best_result else None,
            "fe_strategy": best_result.get("fe_strategy", "unknown") if best_result else None,
            "layer_id": best_result.get("layer_id") if best_result else None,
            "layer_variables": best_result.get("layer_variables", {}) if best_result else {},
            primary_metric: best_result.get("val_metrics", {}).get(primary_metric, "N/A") if best_result else "N/A",
        } if best_result else None,
        "action": action,
    }

    # 6. 写决策结果产物
    p_decision = outputs.write_json("decision_result.json", decision)
    log.info("decision_result.json 已写入")

    # 7. 写通过实验的配置列表（供下游 evaluate_experiments map_over 使用）
    #    格式：experiment config 的 list，每个元素是一个完整的实验配置 dict
    passed_config_list = []
    for r in passed:
        exp_id = r.get("experiment_id")
        if not exp_id:
            continue
        # 从 package 内读取原始 config
        config_path = Path(__file__).parent / "config" / "experiments" / f"{exp_id}.json"
        if config_path.exists():
            passed_config_list.append(json.loads(config_path.read_text(encoding="utf-8")))
            log.info("已通过实验配置: %s", exp_id)
        else:
            # 如果找不到原始 config，用 metrics 中的信息构造最小配置
            passed_config_list.append({
                "experiment_id": exp_id,
                "model_name": r.get("model_name", "unknown"),
                "fe_strategy": r.get("fe_strategy", "unknown"),
            })
            log.warning("原始配置不存在: %s，使用最小配置", config_path)

    p_passed_list = outputs.write_json("passed_experiments_list.json", passed_config_list)
    log.info("passed_experiments_list.json 已写入 (%d 个实验)", len(passed_config_list))

    return {
        "decision_result": str(p_decision),
        "passed_experiments_list": str(p_passed_list),
    }


def _determine_action(passed, gate_config):
    """
    决定下一步动作。

    返回：
        "proceed_to_next_layer"        - 通过，进入下一层
        "retry_layer"                  - 不通过，重试当前层
        "fallback_to_layer_{N}"        - 回退到指定层
        "terminate"                    - 终止流水线
    """
    if passed:
        return "proceed_to_next_layer"

    fallback = gate_config.get("fallback_action", {})
    action = fallback.get("action", "terminate")

    if action == "retry":
        max_retries = fallback.get("max_retries", 2)
        current_retry = fallback.get("current_retry", 0)
        if current_retry >= max_retries:
            return "terminate"
        return f"retry_layer (attempt {current_retry + 1}/{max_retries})"

    if action == "fallback_to_layer":
        target = fallback.get("target_layer", 1)
        return f"fallback_to_layer_{target}"

    return "terminate"
