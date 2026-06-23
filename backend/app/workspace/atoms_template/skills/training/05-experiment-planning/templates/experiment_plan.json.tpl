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

  "narrowing_path": [
    {
      "layer": 1,
      "name": "信号可学性验证",
      "space_description": "${L1_models(3个代表，按任务类型+数据规模从模型池筛选)}×所有FE策略(${N_fe})×默认超参",
      "expected_experiments": ${n_l1},
      "percentage_of_total": "100%",
      "selection_note": "具体模型由 task_type、data_modality、n_samples 决定。分类任务从分类模型池选，回归任务从回归模型池选；N<1K 排除全部 DL 模型"
    },
    {
      "layer": 2,
      "name": "FE 策略确定",
      "space_description": "${L1_best_model(来自Layer1真实结果)}×所有FE策略(${N_fe})×默认超参",
      "expected_experiments": ${n_l2},
      "percentage_of_total": "${pct_l2}%",
      "selection_note": "model 固定为 Layer 1 验证集最优模型，来自执行结果而非预设"
    },
    {
      "layer": 3,
      "name": "模型架构与窗口确定",
      "space_description": "${L1_best_model}×${L2_best_fe(来自Layer2真实结果)}×架构(${N_arch})×窗口(${N_window})×默认超参",
      "expected_experiments": ${n_l3},
      "percentage_of_total": "${pct_l3}%",
      "selection_note": "FE 固定为 Layer 2 验证集最优策略，来自执行结果而非预设"
    },
    {
      "layer": 4,
      "name": "损失函数与训练策略确定",
      "space_description": "${L1_best_model}×${L2_best_fe}×${L3_best_arch_window(来自Layer3真实结果)}×损失函数(${N_loss})×默认超参",
      "expected_experiments": ${n_l4},
      "percentage_of_total": "${pct_l4}%",
      "selection_note": "架构+窗口固定为 Layer 3 最优组合，来自执行结果而非预设"
    },
    {
      "layer": 5,
      "name": "超参精调",
      "space_description": "${L1_best_model}×${L2_best_fe}×${L3_best_arch_window}×${L4_best_loss(来自Layer4真实结果)}×超参搜索(${n_trials}组Random Search)",
      "expected_experiments": ${n_l5},
      "percentage_of_total": "${pct_l5}%",
      "selection_note": "损失函数固定为 Layer 4 最优，超参搜索空间引用 hyperparameter_spaces 字段"
    }
  ],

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
        "search_space": {
          "description": "全量模型 × 全量 FE 策略，使用默认超参快速验证信号是否存在",
          "variables_this_layer": ["model", "fe_strategy"],
          "fixed_from_previous": {},
          "model_candidates": [
            "dummy_classifier",
            "dummy_regressor",
            "logistic_regression",
            "ridge_regression",
            "lasso_regression",
            "linear_svm",
            "knn",
            "decision_tree",
            "random_forest",
            "extra_trees",
            "gradient_boosting",
            "xgboost",
            "lightgbm",
            "catboost",
            "hist_gradient_boosting",
            "adaboost",
            "mlp",
            "linear_regression",
            "polynomial_regression"
          ],
          "fe_candidates": ["e1", "e2", "e3", "e4", "e5"],
          "hyperparam_mode": "default_only",
          "expected_experiment_count": ${n_experiments_l1},
          "reduction_from_previous": null,
          "size_metrics": {
            "before_this_layer": ${before_count_l1},
            "after_this_layer": ${after_count_l1},
            "variables_changing": 2,
            "variables_fixed": 0
          },
          "model_pool": {
            "full": [
              "dummy_classifier", "dummy_regressor", "linear_regression", "logistic_regression",
              "ridge_regression", "lasso_regression", "elastic_net", "linear_svm", "sgd_classifier",
              "decision_tree", "random_forest", "extra_trees", "gradient_boosting", "adaboost",
              "hist_gradient_boosting", "xgboost", "lightgbm", "catboost", "knn", "naive_bayes",
              "polynomial_regression", "kernel_ridge", "svm_rbf",
              "mlp", "dnn", "lstm", "gru", "bilstm", "bigru",
              "tcn", "cnn_1d", "transformer", "transformer_encoder", "patch_tst", "i_transformer",
              "n_beats", "time_mixer", "deep_ar"
            ],
            "selection_rules": {
              "by_task_type": {
                "classification": {
                  "include": ["dummy_classifier", "logistic_regression", "linear_svm", "sgd_classifier", "decision_tree", "random_forest", "xgboost", "lightgbm", "catboost", "knn", "naive_bayes", "mlp", "dnn"],
                  "exclude": ["dummy_regressor", "linear_regression", "ridge_regression", "lasso_regression", "elastic_net", "polynomial_regression", "kernel_ridge"]
                },
                "regression": {
                  "include": ["dummy_regressor", "linear_regression", "ridge_regression", "lasso_regression", "elastic_net", "polynomial_regression", "kernel_ridge", "decision_tree", "random_forest", "xgboost", "lightgbm", "catboost", "knn", "mlp", "dnn"],
                  "exclude": ["dummy_classifier", "logistic_regression", "linear_svm", "sgd_classifier", "naive_bayes"]
                }
              },
              "by_data_scale": {
                "N_lt_1K": {
                  "exclude": ["mlp", "dnn", "lstm", "gru", "bilstm", "bigru", "tcn", "cnn_1d", "transformer", "transformer_encoder", "patch_tst", "i_transformer", "n_beats", "time_mixer", "deep_ar"],
                  "reason": "N<1K 时深度学习模型极易过拟合"
                },
                "N_1K_to_50K": {
                  "include_dl": ["mlp", "dnn"],
                  "exclude_dl": ["lstm", "gru", "bilstm", "bigru", "tcn", "cnn_1d", "transformer", "transformer_encoder", "patch_tst", "i_transformer", "n_beats", "time_mixer", "deep_ar"],
                  "reason": "1K-50K 仅支持轻量 DL（MLP/DNN），复杂 DL 仍容易过拟合"
                },
                "N_gt_50K": {
                  "include_dl": "全部 DL 模型",
                  "reason": "N>50K 深度学习开始发挥优势"
                }
              },
              "by_modality": {
                "time_series": {
                  "priority_add": ["lstm", "gru", "bilstm", "tcn", "i_transformer", "patch_tst", "n_beats", "time_mixer", "deep_ar"]
                },
                "tabular": {
                  "priority": ["xgboost", "lightgbm", "catboost", "random_forest", "mlp"]
                },
                "text": {
                  "priority_add": ["transformer", "cnn_1d"]
                }
              },
              "final_selection_note": "Layer 1 从筛选后的池中选出 3 个代表（基线 1 个 + 主力 1 个 + 探索 1 个）；Layer 2 起使用 Layer 1 实验结果中最优的 1 个模型"
            }
          },
          "narrowing_description": "从 ${N_models}个模型×${N_fe}个FE策略×默认超参(${before_count_l1}组) → 固定最优模型后 → 1个模型×${N_fe}个FE策略(${after_count_l1}组)"
        },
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
            "exp_id": "exp_l1_${model_name}_${fe_strategy}",
            "layer_id": 1,
            "model": "${model_name}",
            "fe_strategy": "${fe_strategy_id}",
            "role": "${baseline|main|exploratory}",
            "priority": "P1",
            "rationale": "${rationale}",
            "run_command": "python lab/scripts/exp_l1_${model_name}_${fe_strategy}/train.py --config lab/scripts/exp_l1_${model_name}_${fe_strategy}/config.json --seed ${seed}"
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
        "name": "FE 策略确定",
        "description": "固定 Layer 1 最优模型，搜索所有特征工程策略，找出最优 FE 组合",
        "layer_type": "fe_optimization",
        "search_space": {
          "description": "固定最优模型，搜索所有 FE 策略（e1~e5），使用默认超参",
          "variables_this_layer": ["fe_strategy"],
          "fixed_from_previous": {
            "model": {
              "value": "${layer_1_best_model}",
              "source": "layer_1_result.best_experiment.model",
              "description": "Layer 1 实验中验证集最优的模型"
            }
          },
          "fe_candidates": ["e1", "e2", "e3", "e4", "e5"],
          "hyperparam_mode": "default_only",
          "expected_experiment_count": 5,
          "reduction_from_previous": "搜索空间从全量模型×全量FE缩小到单模型×全量FE",
          "size_metrics": {
            "before_this_layer": ${before_count_l2},
            "after_this_layer": ${after_count_l2},
            "variables_changing": 1,
            "variables_fixed": 1
          },
          "narrowing_description": "从 全量模型×全量FE×默认超参(${before_count_l2}组) → 固定最优模型后 → 1个模型×全量FE策略(${after_count_l2}组)"
        },
        "fixed_configs": {
          "model": "${layer_1_best_model}",
          "target_form": "${target_form}",
          "input_window": ${input_window},
          "output_window": ${output_window},
          "feature_set": "${feature_set}"
        },
        "sub_layers": [],
        "experiments": [],
        "decision_gate": {}
      },
      {
        "layer_id": 3,
        "name": "模型架构与窗口确定",
        "description": "固定最优模型和FE策略，搜索网络架构、输入/输出窗口大小",
        "layer_type": "architecture_optimization",
        "search_space": {
          "description": "固定最优模型+FE，搜索架构（层数/隐藏维度）、输入/输出窗口",
          "variables_this_layer": ["architecture", "input_window", "output_window"],
          "fixed_from_previous": {
            "model": {
              "value": "${layer_1_best_model}",
              "source": "layer_1_result.best_experiment.model"
            },
            "fe_strategy": {
              "value": "${layer_2_best_fe}",
              "source": "layer_2_result.best_experiment.fe_strategy"
            }
          },
          "architecture_candidates": ["1层/32", "2层/64", "3层/64", "2层/128"],
          "window_candidates": {"input": [20, 60, 120], "output": [5, 10, 30]},
          "hyperparam_mode": "default_only",
          "expected_experiment_count": 12,
          "reduction_from_previous": "搜索空间缩小到架构×窗口组合",
          "size_metrics": {
            "before_this_layer": ${before_count_l3},
            "after_this_layer": ${after_count_l3},
            "variables_changing": 3,
            "variables_fixed": 2
          },
          "narrowing_description": "从 1个模型×${N_fe}个FE×默认超参(${before_count_l3}组) → 固定最优FE后 → 1个模型×1个FE×架构×窗口(${after_count_l3}组)"
        },
        "fixed_configs": {},
        "sub_layers": [],
        "experiments": [],
        "decision_gate": {}
      },
      {
        "layer_id": 4,
        "name": "损失函数与训练策略确定",
        "description": "固定模型+FE+架构+窗口，搜索最优损失函数和训练策略",
        "layer_type": "training_optimization",
        "search_space": {
          "description": "固定全部上游配置，搜索损失函数（MSE/MAE/Huber/复合）、优化器、学习率调度",
          "variables_this_layer": ["loss_function", "optimizer", "lr_scheduler"],
          "fixed_from_previous": {
            "model": {
              "value": "${layer_1_best_model}",
              "source": "layer_1_result.best_experiment.model"
            },
            "fe_strategy": {
              "value": "${layer_2_best_fe}",
              "source": "layer_2_result.best_experiment.fe_strategy"
            },
            "architecture": {
              "value": "${layer_3_best_arch}",
              "source": "layer_3_result.best_experiment.architecture"
            },
            "input_window": {
              "value": "${layer_3_best_input_window}",
              "source": "layer_3_result.best_experiment.input_window"
            },
            "output_window": {
              "value": "${layer_3_best_output_window}",
              "source": "layer_3_result.best_experiment.output_window"
            }
          },
          "loss_candidates": ["mse", "mae", "huber", "composite_trend", "composite_direction"],
          "optimizer_candidates": ["adam", "adamw", "sgd_momentum"],
          "hyperparam_mode": "default_only",
          "expected_experiment_count": 15,
          "reduction_from_previous": "搜索空间缩小到损失×优化器组合",
          "size_metrics": {
            "before_this_layer": ${before_count_l4},
            "after_this_layer": ${after_count_l4},
            "variables_changing": 3,
            "variables_fixed": 5
          },
          "narrowing_description": "从 1个模型×1个FE×架构×窗口×默认超参(${before_count_l4}组) → 固定架构+窗口后 → 1个模型×1个FE×1个架构×1个窗口×损失函数(${after_count_l4}组)"
        },
        "fixed_configs": {},
        "sub_layers": [],
        "experiments": [],
        "decision_gate": {}
      },
      {
        "layer_id": 5,
        "name": "超参精调",
        "description": "固定全部配置，仅搜索细粒度超参（学习率、dropout、batch_size等），15组随机搜索",
        "layer_type": "hyperparameter_finetuning",
        "search_space": {
          "description": "固定全部配置，仅搜索细粒度超参（学习率、dropout、batch_size、weight_decay等）",
          "variables_this_layer": ["hyperparams"],
          "fixed_from_previous": {
            "model": {
              "value": "${layer_1_best_model}",
              "source": "layer_1_result.best_experiment.model"
            },
            "fe_strategy": {
              "value": "${layer_2_best_fe}",
              "source": "layer_2_result.best_experiment.fe_strategy"
            },
            "architecture": {
              "value": "${layer_3_best_arch}",
              "source": "layer_3_result.best_experiment.architecture"
            },
            "input_window": {
              "value": "${layer_3_best_input_window}",
              "source": "layer_3_result.best_experiment.input_window"
            },
            "output_window": {
              "value": "${layer_3_best_output_window}",
              "source": "layer_3_result.best_experiment.output_window"
            },
            "loss_function": {
              "value": "${layer_4_best_loss}",
              "source": "layer_4_result.best_experiment.loss"
            }
          },
          "hyperparam_mode": "search",
          "hyperparam_search_space_ref": "$.hyperparameter_spaces.${model_name}",
          "expected_experiment_count": 15,
          "reduction_from_previous": "搜索空间缩小到仅超参精调（15组Random Search）",
          "size_metrics": {
            "before_this_layer": ${before_count_l5},
            "after_this_layer": 1,
            "variables_changing": 1,
            "variables_fixed": 6
          },
          "narrowing_description": "从 1个模型×1个FE×1个架构×1个窗口×1个损失×超参搜索(15组) → 选出最优超参后 → 唯一最终配置(1组)"
        },
        "fixed_configs": {},
        "sub_layers": [],
        "experiments": [],
        "decision_gate": {
          "pass_criteria": {
            "primary_metric": "${primary_metric}",
            "threshold": ${threshold},
            "condition": "best_experiment_above",
            "description": "选出最优超参组合，直接输出最终配置"
          },
          "fallback_action": {
            "trigger_condition": null,
            "check_items": [],
            "retry_options": [],
            "fallback_to_layer": null,
            "terminate_condition": "本层为最终层，无回退"
          }
        }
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
      "eval_files": ["test_metrics.json", "uncertainty_results.json"]
    },
    "feature_alignment": "所有实验组必须使用 fe_report.md 中定义的列名和顺序，FE 代码生成的列名必须与实验计划一致"
  }
}
