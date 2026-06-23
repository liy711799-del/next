# Workflow Layer Package Template
# ===============================
# 按层打包的 workflow.yaml 模板。
#
# 替换变量:
#   {LAYER_ID}          - 层号（整数，如 1/2/3/4/5）
#   {LAYER_NAME_SNAKE}  - 层名 snake_case（如 signal_validation / preprocessing）
#   {EXPERIMENT_LIST}   - map_over.values 列表（package:// URI，每行一个 - 条目）
#   {MAP_POD_NUM}       - fan-out 并行上限（整数，建议 min(实验数, 5)）
#   {NANO_CPUS}         - 训练容器 CPU 核数 × 10^9（默认 8000000000 = 8核）
#   {MEM_LIMIT}         - 训练容器内存限制（默认 "16g"）
#   {GPU}               - GPU 数量（默认 "1"，无 GPU 设 "0"）
#   {RETRIES}           - 重试次数（默认 2）
#   {RETRY_DELAY}       - 重试间隔列表（默认 [30, 120]）
#   {TRAIN_TIMEOUT}     - 训练超时秒数（默认 7200）
#   {EVAL_TIMEOUT}      - 评估超时秒数（默认 3600）
#   {PRIMARY_METRIC}    - 主指标名（如 r2 / auc / accuracy）
#   {THRESHOLD}         - 通过门槛值（如 0.1 / 0.55）

name: layer_{LAYER_ID}_{LAYER_NAME_SNAKE}
version: '{LAYER_ID}.0.0'
tasks:

  # ──────────────────────────────────────────────────────────
  # Task 1: fan-out 训练
  # map_over 遍历实验配置列表，每个 shard 跑一个实验的训练
  # ──────────────────────────────────────────────────────────
  - name: train_experiments
    script: scripts/train_runner.py
    adapter: docker
    container_config:
      image: atoms-train:latest
      nano_cpus: {NANO_CPUS}
      mem_limit: "{MEM_LIMIT}"
      gpu: "{GPU}"
    map_over:
      field: experiment_config
      values:
{EXPERIMENT_LIST}
      map_pod_num: {MAP_POD_NUM}
    inputs:
      experiment_config: ${field}
      train_data: workspace://input/train.csv
      val_data: workspace://input/val.csv
      test_data: workspace://input/test.csv
    outputs:
      - metrics_json
      - model_checkpoint
      - feature_pipeline
      - train_log
    retries: {RETRIES}
    retry_delay_seconds: {RETRY_DELAY}
    timeout_seconds: {TRAIN_TIMEOUT}

  # ──────────────────────────────────────────────────────────
  # Task 2: reducer — 收集所有训练结果，执行决策闸门
  # 框架自动把 train_experiments 的 map_over 输出聚合成 list 注入
  # ──────────────────────────────────────────────────────────
  - name: decision_gate
    script: scripts/decision_gate.py
    adapter: local
    depends_on:
      - train_experiments
    inputs:
      train_metrics_list: ${tasks.train_experiments.outputs.metrics_json}
      gate_config: package://scripts/config/gate_layer_{LAYER_ID}.json
    params:
      layer_id: {LAYER_ID}
    outputs:
      - decision_result
      - passed_experiments_list

  # ──────────────────────────────────────────────────────────
  # Task 3: fan-out 评估（仅对通过决策闸门的实验）
  # ──────────────────────────────────────────────────────────
  - name: evaluate_experiments
    script: scripts/evaluate_runner.py
    adapter: local
    depends_on:
      - decision_gate
    map_over: ${tasks.decision_gate.outputs.passed_experiments_list}
    map_pod_num: {MAP_POD_NUM}
    inputs:
      experiment_config: ${field}
      model_checkpoint: ${tasks.train_experiments.outputs.model_checkpoint}
      feature_pipeline: ${tasks.train_experiments.outputs.feature_pipeline}
      test_data: workspace://input/test.csv
    outputs:
      - test_metrics
      - shap_plots
      - uncertainty_report
      - evaluate_log
    retries: 1
    retry_delay_seconds: [15]
    timeout_seconds: {EVAL_TIMEOUT}
