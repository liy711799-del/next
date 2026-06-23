{
  "experiment_id": "exp_{FE_ID}_{MODEL_ID}",
  "model_name": "{MODEL_NAME}",
  "model_params": {
    {MODEL_PARAMS_JSON}
  },
  "task_type": "{TASK_TYPE}",
  "fe_strategy": "{FE_STRATEGY}",
  "fe_id": "{FE_ID}",
  "fe_pipeline_path": "{FE_PIPELINE_PATH}",
  "data_dir": "{DATA_DIR}",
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
  "save_dir": "lab/experiments/exp_{FE_ID}_{MODEL_ID}",
  "priority": "{P0/P1/P2/P3}",
  "layer": 1,
  "role": "{BASELINE/MAIN/EXPLOR}",
  "notes": "{DESCRIPTION}"
}
