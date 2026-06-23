"""LaunchPad train runner: 读取实验配置，执行 Phase 6 生成的训练脚本。

D⁺ 契约 + 新 API（2026-05-26 起推荐）：
  inputs:  {
    "experiment_config": Path,   # package:// 解析后的实验配置 JSON 路径
    "train_data": Path,          # workspace:// 解析后的 train.csv 路径
    "val_data": Path,            # workspace:// 解析后的 val.csv 路径
    "test_data": Path,           # workspace:// 解析后的 test.csv 路径
  }
  params:  {}
  outputs: TaskOutputs object — outputs.write_json/write_text/get_output_path 属性访问
  return:  {
    "metrics_json": str_path,
    "model_checkpoint": str_path,
    "feature_pipeline": str_path,
    "train_log": str_path,
  }
  logging: import logging; log = logging.getLogger(__name__) (自动转 Prefect UI)

适配说明：
  通过 subprocess.run() 调用 Phase 6 生成的 train.py，隔离 import 冲突。
  运行时将 config.json 中的数据路径覆盖为 LaunchPad resolve 后的真实路径。
"""
import json
import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

# 超时配置
TRAIN_TIMEOUT_SEC = 7200  # 2 小时


def run(inputs, params, outputs):
    """
    主训练入口。

    参数：
        inputs:  {"experiment_config": Path, "train_data": Path, "val_data": Path, "test_data": Path}
        params:  {}
        outputs: TaskOutputs object

    返回：
        {"metrics_json": str, "model_checkpoint": str, "feature_pipeline": str, "train_log": str}
    """
    # 1. 读取实验配置
    exp_config = json.loads(inputs["experiment_config"].read_text(encoding="utf-8"))
    exp_id = exp_config["experiment_id"]
    log.info("=== 开始实验 %s ===", exp_id)
    log.info("模型: %s | FE 策略: %s | 种子: %s | 角色: %s",
             exp_config.get("model_name", "?"),
             exp_config.get("fe_strategy", "?"),
             exp_config.get("seed", "?"),
             exp_config.get("role", "?"))

    # 2. 准备输出目录（用 LaunchPad 的 output_dir）
    save_dir = outputs.output_dir
    save_dir.mkdir(parents=True, exist_ok=True)

    # 3. 写运行时 config（覆盖数据路径为 LaunchPad resolve 后的真实路径）
    runtime_config = dict(exp_config)
    runtime_config["raw_data_dir"] = str(inputs["train_data"].parent)
    runtime_config["train_file"] = inputs["train_data"].name
    runtime_config["val_file"] = inputs["val_data"].name
    runtime_config["test_file"] = inputs["test_data"].name
    runtime_config["save_dir"] = str(save_dir)

    config_path = save_dir / "config.json"
    config_path.write_text(json.dumps(runtime_config, indent=2), encoding="utf-8")
    log.info("运行时配置已写入: %s", config_path)

    # 4. 定位 Phase 6 生成的 train.py
    #    路径约定: scripts/shared/train_scripts/{exp_id}/train.py
    train_script = Path(__file__).parent / "shared" / "train_scripts" / exp_id / "train.py"
    if not train_script.exists():
        raise FileNotFoundError(
            f"训练脚本不存在: {train_script}\n"
            f"请确认 Phase 6 已将 train.py 放入 scripts/shared/train_scripts/{exp_id}/"
        )

    # 5. 执行训练（subprocess 隔离）
    log.info("启动训练子进程: %s", train_script)
    result = subprocess.run(
        [sys.executable, str(train_script), "--config", str(config_path), "--output-dir", str(save_dir)],
        capture_output=True, text=True, timeout=TRAIN_TIMEOUT_SEC
    )

    # 6. 处理训练输出
    stdout_text = result.stdout.strip() if result.stdout else ""
    stderr_text = result.stderr.strip() if result.stderr else ""

    if result.returncode != 0:
        log.error("训练失败 [%s] exit_code=%d:\nstdout: %s\nstderr: %s",
                  exp_id, result.returncode, stdout_text[-500:] if stdout_text else "(空)",
                  stderr_text[-500:] if stderr_text else "(空)")
        # 写错误日志到 outputs
        error_content = f"exit_code: {result.returncode}\n\nstdout:\n{stdout_text}\n\nstderr:\n{stderr_text}"
        outputs.write_text("error.log", error_content)
        raise RuntimeError(f"训练失败 [{exp_id}]: {stderr_text[:300] if stderr_text else stdout_text[:300]}")

    # 训练成功
    elapsed_info = ""
    if stdout_text:
        log.info("训练子进程 stdout (最后 300 字): %s", stdout_text[-300:])
        # 尝试从 stdout 提取耗时
        for line in stdout_text.split("\n"):
            if "耗时" in line or "elapsed" in line.lower() or "seconds" in line.lower():
                elapsed_info = line

    log.info("训练完成 [%s] %s", exp_id, elapsed_info)

    # 7. 收集产物（优先从 metrics.json 的 artifact_paths 读取路径，不再用 glob 猜）
    # 7.1 metrics.json
    metrics_path = save_dir / "metrics.json"
    if not metrics_path.exists():
        raise FileNotFoundError(f"metrics.json 未生成: {metrics_path}")

    metrics_data = json.loads(metrics_path.read_text(encoding="utf-8"))
    p_metrics = outputs.write_json("metrics.json", metrics_data)
    log.info("metrics.json 已写入 LaunchPad outputs")

    # 从 metrics.json 的 artifact_paths 获取产物路径（标准化契约）
    artifact_paths = metrics_data.get("artifact_paths", {})

    # 7.2 模型文件（优先从 artifact_paths 获取，fallback 到 glob）
    checkpoint_ref = ""
    model_path_str = artifact_paths.get("model_checkpoint", "")
    model_file = Path(model_path_str) if model_path_str else None
    if model_file and model_file.exists():
        model_dest = save_dir / "model_checkpoint" / model_file.name
        model_dest.parent.mkdir(parents=True, exist_ok=True)
        model_dest.write_bytes(model_file.read_bytes())
        checkpoint_ref = str(model_dest)
        log.info("模型文件已复制 (from artifact_paths): %s (%.1f MB)", model_file.name, model_file.stat().st_size / 1024 / 1024)
    else:
        # fallback: glob 匹配（兼容旧版 train.py 没有 artifact_paths 的情况）
        model_files = list(save_dir.glob("best_model.*"))
        if model_files:
            model_file = model_files[0]
            model_dest = save_dir / "model_checkpoint" / model_file.name
            model_dest.parent.mkdir(parents=True, exist_ok=True)
            model_dest.write_bytes(model_file.read_bytes())
            checkpoint_ref = str(model_dest)
            log.info("模型文件已复制 (from glob): %s (%.1f MB)", model_file.name, model_file.stat().st_size / 1024 / 1024)
        else:
            log.warning("未找到模型文件（artifact_paths 和 glob 均无结果）")

    # 7.3 特征 pipeline（优先从 artifact_paths 获取，fallback 到 glob）
    pipeline_ref = ""
    pipeline_path_str = artifact_paths.get("feature_pipeline", "")
    pipeline_file = Path(pipeline_path_str) if pipeline_path_str else None
    if pipeline_file and pipeline_file.exists():
        pipeline_info = {"path": str(pipeline_file), "type": "joblib"}
        p_pipeline = outputs.write_json("feature_pipeline.pkl", pipeline_info)
        pipeline_ref = str(p_pipeline)
        log.info("特征 pipeline 已记录 (from artifact_paths): %s", pipeline_file.name)
    else:
        # fallback
        pipeline_files = list(save_dir.glob("feature_pipeline.pkl"))
        if pipeline_files:
            pipeline_file = pipeline_files[0]
            pipeline_info = {"path": str(pipeline_file), "type": "joblib"}
            p_pipeline = outputs.write_json("feature_pipeline.pkl", pipeline_info)
            pipeline_ref = str(p_pipeline)
            log.info("特征 pipeline 已记录 (from glob): %s", pipeline_file.name)

    # 7.4 训练日志
    log_file = save_dir / "train.log"
    if log_file.exists():
        log_content = log_file.read_text(encoding="utf-8")
    else:
        log_content = stdout_text if stdout_text else "(无日志输出)"
    p_log = outputs.write_text("train.log", log_content)
    log.info("训练日志已写入 LaunchPad outputs")

    # 8. 返回产物路径
    return {
        "metrics_json": str(p_metrics),
        "model_checkpoint": checkpoint_ref,
        "feature_pipeline": pipeline_ref,
        "train_log": str(p_log),
    }
