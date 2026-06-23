{
  "metadata": {
    "version": "3.0",
    "generated_at": "${generated_at}",
    "project_name": "${project_name}",
    "task_type": "${task_type}",
    "data_modality": "${data_modality}",
    "target_column": "${target_column}",
    "n_samples": ${n_samples},
    "n_raw_features": ${n_raw_features},
    "n_expected_features": [${p_min}, ${p_max}],
    "learnability_score": ${learnability_score},
    "random_seed": ${seed},
    "data_sha256": {
      "train": "${train_sha256}",
      "val": "${val_sha256}",
      "test": "${test_sha256}"
    },
    "skill_version": "experiment-planning-v3.0",
    "fe_report_ref": "products/reports/fe_report.md",
    "model_selection_report_ref": "products/reports/model_selection_report.md"
  },

  "experiment_strategy": {
    "type": "layered_sequential",
    "description": "分层递进实验策略：每层只改变一组变量，选出最优后固定，再进入下一层。逐步缩小搜索空间。",
    "total_layers": ${total_layers},
    "total_estimated_experiments": ${total_experiments},
    "layers": [
      {
        "layer_id": 1,
        "name": "信号可学性验证",
        "description": "${description}",
        "layer_type": "signal_validation",
        "fixed_configs": {},
        "sub_layers": [],
        "variables": [
          {
            "name": "model",
            "description": "${description}",
            "values": ["${model1}", "${model2}", "${model3}"],
            "rationale": "${rationale}"
          }
        ],
        "experiments": [
          {
            "exp_id": "exp_l1_${model_name}",
            "layer_id": 1,
            "model": "${model_name}",
            "fe_strategy": "${fe_strategy_id}",
            "role": "${baseline|main|exploratory}",
            "priority": "P1",
            "rationale": "${rationale}",
            "run_command": "python lab/scripts/exp_l1_${model_name}/train.py --config lab/scripts/exp_l1_${model_name}/config.json --seed ${seed}"
          }
        ],
        "decision_gate": {
          "pass_criteria": {
            "primary_metric": "${primary_metric}",
            "threshold": ${threshold},
            "condition": "any_experiment_above",
            "description": "${description}"
          },
          "fallback_action": {
            "trigger_condition": "all_experiments_below_threshold",
            "check_items": ["${check1}", "${check2}", "${check3}"],
            "retry_options": ["${retry1}", "${retry2}"],
            "fallback_to_layer": null,
            "terminate_condition": "2次重试后仍不通过 → 终止流水线"
          }
        }
      },
      {
        "layer_id": 2,
        "name": "预处理配置确定",
        "description": "${description}",
        "layer_type": "preprocessing",
        "fixed_configs": {
          "model": "layer_1_best_model",
          "target_form": "${target_form}",
          "input_window": ${input_window},
          "output_window": ${output_window},
          "feature_set": "${feature_set}"
        },
        "sub_layers": [
          {
            "sub_layer_id": "2a",
            "name": "${name}",
            "variable": "${variable_name}",
            "values": ["${val1}", "${val2}", "${val3}"],
            "fixed": "${fixed_config_description}",
            "decision_rule": "${decision_rule}"
          }
        ],
        "experiments": [],
        "decision_gate": {}
      }
    ]
  },

  "decision_gates": [
    {
      "layer_id": ${layer_id},
      "layer_name": "${layer_name}",
      "pass_criteria": {
        "primary_metric": "${primary_metric}",
        "threshold": ${threshold},
        "condition": "${condition}",
        "description": "${description}"
      },
      "fallback_action": {
        "trigger_condition": "${trigger}",
        "check_items": ["${check1}"],
        "retry_options": ["${retry1}"],
        "fallback_to_layer": ${layer_id_or_null},
        "terminate_condition": "${terminate_condition}"
      }
    }
  ],

  "hyperparameter_spaces": {
    "${model_name}": {
      "model_family": "${model_family}",
      "search_strategy": "${grid|random|bayesian}",
      "n_trials": ${n_trials},
      "space": {
        "${param_name}": {
          "type": "${int|float|categorical}",
          "min": ${min_value},
          "max": ${max_value},
          "log_scale": ${true|false},
          "candidates": ["${cat1}", "${cat2}"]
        }
      },
      "fixed_params": {
        "${param_name}": ${default_value}
      },
      "data_scale_adjustment": "${adjustment_description}"
    }
  },

  "evaluation_metrics": {
    "task_type": "${task_type}",
    "primary_metric": "${primary_metric}",
    "secondary_metrics": ["${metric1}", "${metric2}"],
    "metric_definitions": {
      "${metric_name}": {
        "description": "${description}",
        "range": "${range}",
        "best": ${best_value},
        "baseline": ${baseline_value_or_null}
      }
    },
    "baseline_metrics": {
      "${baseline_model_name}": {
        "${metric1}": ${value1},
        "${metric2}": ${value2}
      }
    }
  },

  "task_specific_configs": {
    "imbalance": {
      "triggered": ${true|false},
      "max_class_ratio": ${ratio},
      "min_class_samples": ${count},
      "recommended_actions": ["${action1}", "${action2}"]
    },
    "time_series": {
      "triggered": ${true|false},
      "frequency": "${frequency}",
      "recommended_actions": ["${action1}"]
    },
    "small_sample": {
      "triggered": ${true|false},
      "n_samples": ${n},
      "recommended_actions": ["${action1}"],
      "cross_validation": {
        "type": "k_fold",
        "n_splits": ${k},
        "stratified": ${true|false}
      },
      "search_space_reduction": {
        "max_trials": ${n},
        "max_depth_limit": ${n},
        "exclude_deep_learning": ${true|false}
      }
    },
    "interpretability": {
      "triggered": ${true|false},
      "level": "${high|medium|low}",
      "recommended_actions": ["${action1}"],
      "required_models": ["${model1}"],
      "excluded_models": ["${model1}"]
    },
    "latency": {
      "triggered": ${true|false},
      "max_inference_ms": ${ms},
      "recommended_actions": ["${action1}"],
      "benchmark_requirements": {
        "measure_inference_time": ${true|false},
        "sample_size": ${n},
        "max_model_size_mb": ${mb}
      }
    }
  },

  "infrastructure_plan": {
    "execution_priority": [
      {
        "priority": "P${n}",
        "layer_id": ${layer_id},
        "sub_layer_id": "${sub_layer_id_or_null}",
        "experiments": ["${exp_id1}", "${exp_id2}"],
        "parallel": ${true|false},
        "estimated_total_time": "${time_estimate}",
        "gpu_required": ${true|false},
        "depends_on_layer": ${layer_id_or_null},
        "min_resources": {"cpu_cores": ${cores}, "memory_gb": ${gb}},
        "reason": "${reason}"
      }
    ],
    "total_estimated_experiments": ${n},
    "total_estimated_time": {
      "sequential_layers": "${time}",
      "with_full_parallel": "${time}"
    },
    "gpu_requirements": {
      "layers_requiring_gpu": [${layer_ids}],
      "min_gpu_vram_gb": ${gb},
      "recommended_gpu": "${gpu_model}"
    },
    "cpu_requirements": {
      "layers_requiring_cpu_only": [${layer_ids}],
      "min_cpu_cores": ${cores},
      "recommended_cpu_cores": ${cores}
    }
  },

  "data_contract": {
    "input_spec": {
      "raw_data_dir": "input/raw/",
      "train_file": "train.csv",
      "val_file": "val.csv",
      "test_file": "test.csv",
      "feature_list_ref": "fe_report.md 中的特征列表"
    },
    "output_spec": {
      "experiments_dir": "lab/experiments/{exp_id}/",
      "files_per_experiment": ["best_model.pkl/.pth", "metrics.json", "train.log", "config.json", "feature_pipeline.pkl"],
      "eval_dir": "lab/experiments/{exp_id}/eval/",
      "eval_files": ["lab/experiments/{exp_id}/eval/test_metrics.json", "lab/experiments/{exp_id}/eval/uncertainty_results.json", "lab/experiments/{exp_id}/eval/figures/*.png"]
    },
    "feature_alignment": "所有实验组必须使用 fe_report.md 中定义的列名和顺序，FE 代码生成的列名必须与实验计划一致"
  }
}
