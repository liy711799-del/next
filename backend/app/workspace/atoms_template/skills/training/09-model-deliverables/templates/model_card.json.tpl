{
  "model_version": "v1",
  "model_type": "${model_type}",
  "task_type": "${task_type}",
  "created_at": "${created_at}",
  "data": {
    "source": "${data_source}",
    "sha256": "${data_sha256}",
    "n_samples": ${n_samples},
    "n_features": ${n_features},
    "split": {
      "train": ${n_train},
      "val": ${n_val},
      "test": ${n_test}
    }
  },
  "preprocessing": {
    "missing_values": "${missing_values_strategy}",
    "outliers": "${outliers_strategy}",
    "normalization": "${normalization_method}",
    "feature_pipeline": "feature_pipeline.pkl"
  },
  "model": {
    "architecture": "${architecture}",
    "hyperparameters": ${hyperparameters_json},
    "training_config": {
      "optimizer": "${optimizer}",
      "learning_rate": ${learning_rate},
      "batch_size": ${batch_size},
      "epochs": ${epochs},
      "loss_function": "${loss_function}",
      "early_stopping": ${early_stopping_patience}
    },
    "framework": "${framework}",
    "seed": ${seed}
  },
  "performance": {
    "validation": ${validation_metrics_json},
    "test": ${test_metrics_json},
    "baseline": ${baseline_metrics_json}
  },
  "experiment": {
    "exp_id": "${exp_id}",
    "fe_strategy": "${fe_strategy}",
    "total_experiments_run": ${total_experiments},
    "phases_completed": ["data_understanding", "deep_analysis", "feature_engineering", "model_selection", "experiment_planning", "training_code_gen", "evaluation_code_gen", "deliverables"]
  },
  "artifacts": {
    "model_weights": "model.${model_extension}",
    "feature_pipeline": "feature_pipeline.pkl",
    "config": "config.json",
    "scripts": {
      "train": "lab/scripts/exp_${exp_id}/train.py",
      "evaluate": "lab/scripts/exp_${exp_id}/evaluate.py",
      "shap_analysis": "lab/scripts/exp_${exp_id}/shap_analysis.py",
      "uncertainty_analysis": "lab/scripts/exp_${exp_id}/uncertainty_analysis.py"
    }
  },
  "reproducibility": {
    "seed": ${seed},
    "data_sha256": "${data_sha256}",
    "code_sha256": ${code_sha256_json},
    "python_version": "${python_version}",
    "reproduction_command": "${reproduction_command}"
  },
  "intended_use": {
    "primary_use_case": "${primary_use_case}",
    "out_of_scope_use": [
      "${out_of_scope_use_1}",
      "${out_of_scope_use_2}"
    ],
    "user_group": "${user_group}"
  },
  "ethical_considerations": {
    "bias_assessment": "${bias_assessment}",
    "fairness_metrics": ${fairness_metrics_json},
    "limitations": [
      "${limitation_1}",
      "${limitation_2}"
    ],
    "mitigation_strategies": [
      "${mitigation_strategy_1}",
      "${mitigation_strategy_2}"
    ]
  },
  "legacy_limitations": [
    "${limitation_1}",
    "${limitation_2}",
    "${limitation_3}"
  ]
}
