{
  "version": "1.0",
  "generated_at": "{TIMESTAMP}",
  "source": "Phase 4 (model_selection) Workflow 05",
  "models": [
    {
      "model_id": "{MODEL_ID}",
      "model_name": "{MODEL_NAME}",
      "architecture_type": "{ARCH_TYPE}",
      "code_file": "lab/scripts/architecture_code_{MODEL_ID}.py",
      "input_spec": {
        "input_dim": {INPUT_DIM},
        "seq_len": {SEQ_LEN},
        "features_per_step": {FEATURES_PER_STEP},
        "num_classes": {NUM_CLASSES}
      },
      "architecture_spec": {
        "hidden_dims": {HIDDEN_DIMS},
        "num_layers": {NUM_LAYERS},
        "hidden_size": {HIDDEN_SIZE},
        "d_model": {D_MODEL},
        "n_heads": {N_HEADS},
        "d_ff": {D_FF},
        "activation": "{ACTIVATION}",
        "normalization": "{NORMALIZATION}",
        "dropout_rate": {DROPOUT_RATE},
        "bidirectional": {BIDIRECTIONAL},
        "has_attention": {HAS_ATTENTION},
        "residual_connections": {HAS_RESIDUAL}
      },
      "output_spec": {
        "output_dim": {OUTPUT_DIM},
        "task_type": "{TASK_TYPE}",
        "loss_function": "{LOSS_FUNCTION}",
        "output_activation": "{OUTPUT_ACTIVATION}"
      },
      "training_config_suggestion": {
        "optimizer": "{OPTIMIZER}",
        "learning_rate": {LEARNING_RATE},
        "batch_size": {BATCH_SIZE},
        "epochs": {EPOCHS},
        "early_stopping_patience": {ES_PATIENCE},
        "weight_decay": {WEIGHT_DECAY},
        "lr_scheduler": "{LR_SCHEDULER}",
        "gradient_clip": {GRADIENT_CLIP}
      },
      "complexity": {
        "total_parameters": {TOTAL_PARAMS},
        "estimated_memory_mb": {MEMORY_MB},
        "estimated_flops": {FLOPS}
      },
      "design_rationale": {
        "data_scale": "N={N_SAMPLES}",
        "scale_recommendation": "{ARCH_SCALE}",
        "signal_type": "{SIGNAL_TYPE}",
        "regularization_choice": "{REG_REASON}",
        "correlation_with_baseline": "{CORRELATION_INSIGHT}"
      }
    }
  ]
}
