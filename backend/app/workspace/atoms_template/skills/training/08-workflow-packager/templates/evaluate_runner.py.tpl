"""LaunchPad evaluate runner: 读取实验配置和训练产物，执行 Phase 7 生成的评估脚本。

D⁺ 契约 + 新 API（2026-05-26 起推荐）：
  inputs:  {
    "experiment_config": Path,   # package:// 解析后的实验配置 JSON 路径（来自 decision_gate 的 passed list）
    "model_checkpoint": Path,    # 训练产出的模型权重文件路径（与 shard 按 idx 对齐）
    "feature_pipeline": Path,    # 训练产出的特征 pipeline 信息（与 shard 按 idx 对齐）
    "test_data": Path,           # workspace:// 解析后的 test.csv 路径
  }
  params:  {}
  outputs: TaskOutputs object — outputs.write_json/write_text/get_output_path 属性访问
  return:  {
    "test_metrics": str_path,
    "shap_plots": str_path,
    "uncertainty_report": str_path,
    "evaluate_log": str_path,
  }
  logging: import logging; log = logging.getLogger(__name__) (自动转 Prefect UI)

适配说明：
  通过 subprocess.run() 调用 Phase 7 生成的 evaluate.py，隔离 import 冲突。
  运行时将 config.json 中的模型和数据路径覆盖为 LaunchPad resolve 后的真实路径。
"""
import json
import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

# 超时配置
EVAL_TIMEOUT_SEC = 3600  # 1 小时


def run(inputs, params, outputs):
    """
    主评估入口。

    参数：
        inputs:  {"experiment_config": Path, "model_checkpoint": Path, "feature_pipeline": Path, "test_data": Path}
        params:  {}
        outputs: TaskOutputs object

    返回：
        {"test_metrics": str, "shap_plots": str, "uncertainty_report": str, "evaluate_log": str}
    """
    # 1. 读取实验配置
    exp_config = json.loads(inputs["experiment_config"].read_text(encoding="utf-8"))
    exp_id = exp_config["experiment_id"]
    log.info("=== 开始评估 %s ===", exp_id)
    log.info("模型: %s | FE 策略: %s", exp_config.get("model_name", "?"), exp_config.get("fe_strategy", "?"))

    # 2. 准备输出目录
    save_dir = outputs.output_dir / "eval"
    save_dir.mkdir(parents=True, exist_ok=True)

    # 3. 写运行时 config（覆盖模型和数据路径）
    runtime_config = dict(exp_config)
    runtime_config["model_path"] = str(inputs["model_checkpoint"])
    runtime_config["test_data"] = str(inputs["test_data"])
    runtime_config["eval_output_dir"] = str(save_dir)

    # 特征 pipeline 路径（从 feature_pipeline pointer JSON 中提取）
    try:
        fp_info = json.loads(inputs["feature_pipeline"].read_text(encoding="utf-8"))
        pipeline_path = fp_info.get("path", "")
        if pipeline_path:
            runtime_config["pipeline_path"] = pipeline_path
    except (json.JSONDecodeError, FileNotFoundError) as e:
        log.warning("读取 feature_pipeline 信息失败: %s", e)

    config_path = save_dir / "config.json"
    config_path.write_text(json.dumps(runtime_config, indent=2), encoding="utf-8")
    log.info("运行时评估配置已写入: %s", config_path)

    # 4. 定位 Phase 7 生成的 evaluate.py
    #    路径约定: scripts/shared/eval_scripts/{exp_id}/evaluate.py
    evaluate_script = Path(__file__).parent / "shared" / "eval_scripts" / exp_id / "evaluate.py"
    if not evaluate_script.exists():
        raise FileNotFoundError(
            f"评估脚本不存在: {evaluate_script}\n"
            f"请确认 Phase 7 已将 evaluate.py 放入 scripts/shared/eval_scripts/{exp_id}/"
        )

    # 5. 执行评估（subprocess 隔离）
    log.info("启动评估子进程: %s", evaluate_script)
    result = subprocess.run(
        [
            sys.executable, str(evaluate_script),
            "--config", str(config_path),
            "--model-path", str(inputs["model_checkpoint"]),
            "--output-dir", str(save_dir),
        ],
        capture_output=True, text=True, timeout=EVAL_TIMEOUT_SEC
    )

    # 6. 处理评估输出
    stdout_text = result.stdout.strip() if result.stdout else ""
    stderr_text = result.stderr.strip() if result.stderr else ""

    if result.returncode != 0:
        log.error("评估失败 [%s] exit_code=%d:\nstdout: %s\nstderr: %s",
                  exp_id, result.returncode, stdout_text[-500:] if stdout_text else "(空)",
                  stderr_text[-500:] if stderr_text else "(空)")
        error_content = f"exit_code: {result.returncode}\n\nstdout:\n{stdout_text}\n\nstderr:\n{stderr_text}"
        outputs.write_text("error.log", error_content)
        raise RuntimeError(f"评估失败 [{exp_id}]: {stderr_text[:300] if stderr_text else stdout_text[:300]}")

    log.info("评估完成 [%s]", exp_id)
    if stdout_text:
        log.info("评估 stdout (最后 200 字): %s", stdout_text[-200:])

    # 7. 收集产物
    # 7.1 test_metrics.json
    metrics_path = save_dir / "test_metrics.json"
    if metrics_path.exists():
        try:
            test_metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            p_metrics = outputs.write_json("test_metrics.json", test_metrics)
            log.info("test_metrics.json 已写入 LaunchPad outputs")
        except json.JSONDecodeError as e:
            log.warning("test_metrics.json 解析失败: %s，写空对象", e)
            p_metrics = outputs.write_json("test_metrics.json", {})
    else:
        log.warning("test_metrics.json 未生成")
        p_metrics = outputs.write_json("test_metrics.json", {})

    # 7.2 SHAP 图表
    shap_dir = save_dir / "shap"
    shap_files = list(shap_dir.glob("*.png")) if shap_dir.exists() else []
    if shap_files:
        shap_data = {}
        for sf in shap_files:
            # 读取 PNG 文件，编码为 base64 或直接存路径引用
            shap_data[sf.name] = f"shap/{sf.name}"
            # 将 PNG 文件复制到 outputs
            shap_dest = outputs.output_dir / "eval" / "shap" / sf.name
            shap_dest.parent.mkdir(parents=True, exist_ok=True)
            shap_dest.write_bytes(sf.read_bytes())
        p_shap = outputs.write_json("shap_plots.json", shap_data)
        log.info("SHAP 图表已写入 (%d 个文件)", len(shap_files))
    else:
        p_shap = outputs.write_text("shap_plots.json", "{}")
        log.info("无 SHAP 图表产出")

    # 7.3 不确定性分析报告
    uncertainty_files = list((save_dir / "uncertainty").glob("*")) if (save_dir / "uncertainty").exists() else []
    if uncertainty_files:
        uncertainty_data = {f.name: f"uncertainty/{f.name}" for f in uncertainty_files}
        p_uncertainty = outputs.write_json("uncertainty_report.json", uncertainty_data)
        # 复制文件到 outputs
        for uf in uncertainty_files:
            dest = outputs.output_dir / "eval" / "uncertainty" / uf.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(uf.read_bytes())
        log.info("不确定性分析已写入 (%d 个文件)", len(uncertainty_files))
    else:
        p_uncertainty = outputs.write_text("uncertainty_report.json", "{}")
        log.info("无不确定性分析产出")

    # 7.4 评估日志
    eval_log_file = save_dir / "evaluate.log"
    if eval_log_file.exists():
        log_content = eval_log_file.read_text(encoding="utf-8")
    else:
        log_content = stdout_text if stdout_text else "(无日志输出)"
    p_log = outputs.write_text("evaluate.log", log_content)
    log.info("评估日志已写入 LaunchPad outputs")

    # 8. 返回产物路径
    return {
        "test_metrics": str(p_metrics),
        "shap_plots": str(p_shap),
        "uncertainty_report": str(p_uncertainty),
        "evaluate_log": str(p_log),
    }
