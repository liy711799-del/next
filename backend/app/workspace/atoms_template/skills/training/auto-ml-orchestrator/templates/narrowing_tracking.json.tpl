{
  "narrowing_tracking": {
    "metadata": {
      "plan_ref": "products/experiments/experiment_plan.json",
      "generated_at": "${ISO_TIMESTAMP}",
      "total_layers_planned": "${from experiment_plan.json → experiment_strategy.total_layers}"
    },
    "layer_${N}": {
      "planned": {
        "source": "experiment_plan.json → experiment_strategy.layers[${N}].experiments",
        "space_description": "${from narrowing_path[${N}].space_description}",
        "expected_experiment_count": "${from layers[${N}].search_space.expected_experiment_count}",
        "experiment_ids": [
          "${从 experiment_plan.json 的当前层 experiments[].exp_id 动态读取，非写死}"
        ],
        "plan_ref_note": "实验列表来自 experiment_plan.json 的当前层定义，由 Phase 5 根据任务类型、数据规模、模型池筛选动态生成，非预设固定列表"
      },
      "actual": {
        "source": "layer_${N}_execution_record.json + layer_${N}_decision.json",
        "executed_experiment_count": "${实际完成的实验数，从 execution_record 读取}",
        "executed_experiment_ids": [
          "${从 lab/experiments/exp_*/metrics.json 中实际存在的 exp_id 列表}"
        ],
        "skipped_experiment_ids": [
          "${planned.experiment_ids - actual.executed_experiment_ids，动态计算差集}"
        ],
        "failed_experiment_ids": [
          "${从 execution_record 或 metrics.json 中标记为失败的 exp_id 列表}"
        ],
        "best_experiment_id": "${从 decision_result.json.best_experiment_id 读取}",
        "best_metric_value": {
          "name": "${从 decision_result.json 读取主指标名}",
          "value": "${从 decision_result.json 读取主指标值}"
        },
        "fixed_config_result": {
          "${variables_this_layer 中的变量名}": "${对应最优值}",
          "note": "键名由当前层 variables_this_layer 动态决定，值由真实执行结果决定。不预设任何具体模型名、策略名或变量值"
        },
        "executed_at": "${ISO_TIMESTAMP}"
      },
      "deviation": {
        "status": "${no_deviation | partial_deviation | full_deviation}",
        "skipped_count": "${skipped_experiment_ids.length}",
        "failed_count": "${failed_experiment_ids.length}",
        "skipped_experiments_detail": [
          {
            "exp_id": "${exp_id}",
            "role": "${从 plan 读取：baseline/main/exploratory}",
            "reason": "${从 execution_record 或 decision_result 中读取跳过原因}"
          }
        ],
        "skipped_reason_summary": "${综合所有跳过原因的文字总结，如 'FE策略 e4/e5 因 GPU 资源不足被跳过' 或 '无跳过'}",
        "impact_assessment": "${基于被跳过实验的角色和影响自动评估：如 '低 — 被跳过的是 exploratory 角色实验，最优实验在 main 角色中选出，不影响固化配置' 或 '高 — baseline 角色实验未执行，无法验证信号是否存在'}",
        "confidence_level": "${high | medium | low}",
        "confidence_rule": "high = 所有层 no_deviation; medium = partial_deviation 但不影响关键决策; low = full_deviation 或 baseline 实验缺失",
      "backfill_experiment_plan": true
    }
  },
  "global_summary": {
    "layers_completed": "${当前已完成的层数}",
    "total_layers_planned": "${from experiment_plan.json}",
    "overall_deviation_status": "${no_deviation | partial_deviation | full_deviation}",
    "deviation_layers": ["${存在偏差的层号列表}"],
    "overall_confidence": "${high | medium | low}",
    "final_config_preview": {
      "note": "每层的固化配置来自真实执行结果，键名由该层 variables_this_layer 决定，值由 metrics.json 决定",
      "${layer_N}": {"${var}": "${best_value}"},
      "remaining": "Layer ${N+1}~${total_layers} 尚未执行"
    }
  }
}
