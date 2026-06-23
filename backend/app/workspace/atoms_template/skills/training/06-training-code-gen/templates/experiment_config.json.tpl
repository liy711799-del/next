{
  "_comment_naming": "experiment_id 命名规范: exp_l{layer}_{model_short}_{fe_short}，如 exp_l1_xgb_e1, exp_l2_lstm_e3。Phase 5/6/7/8 必须使用相同 ID。",
  "experiment_id": "exp_l{LAYER_ID}_{MODEL_ID}_{FE_ID}",
  "model_name": "{MODEL_NAME}",
  "model_params": {
    {MODEL_PARAMS_JSON}
  },
  "task_type": "{TASK_TYPE}",
  "layer_id": {LAYER_ID},
  "fe_strategy": "{FE_STRATEGY}",
  "fe_id": "{FE_ID}",

  "fe_inlined": true,
  "_comment_fe": "FE pipeline 代码已完整内嵌到 train.py 的 fe_pipeline() 函数中，运行时不依赖外部文件",

  "data_dir": "input/raw",
  "train_file": "train.csv",
  "val_file": "val.csv",
  "test_file": "test.csv",
  "target_column": "{TARGET_COL}",
  "seed": {RANDOM_SEED},

  "data_sha256": {
    "train": "{TRAIN_SHA256}",
    "val": "{VAL_SHA256}",
    "test": "{TEST_SHA256}"
  },
  "code_sha256": {
    "train_script": "{TRAIN_SCRIPT_SHA256}"
  },

  "metrics_to_track": [{METRICS_LIST}],
  "early_stopping": {
    "patience": 15,
    "delta": 0.001,
    "mode": "min",
    "monitor": "val_loss"
  },

  "save_dir": "./output",
  "_comment_save_dir": "相对于 train.py 所在目录，不引用外部路径",

  "self_containment_verified": true,
  "_comment_self_containment": "生成时已通过自包含检查：无外部 import、无占位符残留、无硬编码外部路径",

  "priority": "{P0/P1/P2/P3}",
  "role": "{BASELINE/MAIN/EXPLOR}",
  "notes": "{DESCRIPTION}",

  "dl_model": {
    "is_dl": false,
    "architecture_inlined": false,
    "architecture_type": null,
    "_comment": "仅当 is_dl=true 时，architecture_type 和模型类定义被内嵌到 train.py 中"
  }
}
