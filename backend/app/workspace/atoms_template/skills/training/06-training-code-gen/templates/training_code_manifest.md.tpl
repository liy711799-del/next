# 训练代码清单 (Training Code Manifest)

> 本报告列出 Skill 6 生成的所有训练代码、配置文件和运行器。所有代码作为资产输出，不执行训练。

**项目名称**: ${PROJECT_NAME}
**任务类型**: ${TASK_TYPE}
**生成日期**: ${DATE}
**负责人**: ${OWNER}

---

## 1. 训练脚本清单

共生成 ${N_SCRIPTS} 个训练脚本，每个实验组合一个。

| 实验编号 | FE 组 | 模型 | 模型角色 | 脚本路径 | 配置路径 |
|---------|-------|------|---------|---------|---------|
${training_scripts_rows}

## 2. 配置文件清单

共生成 ${N_CONFIGS} 个配置文件。

| 实验编号 | 配置路径 | 随机种子 | 数据 SHA256 | Early Stopping |
|---------|---------|---------|------------|---------------|
${config_files_rows}

## 3. 实验运行器

| 文件 | 路径 | 说明 |
|------|------|------|
| 实验运行器 | `lab/scripts/experiment_runner.py` | 批量执行、断点续跑 |
| 运行器日志 | `lab/experiments/runner.log` | 运行日志 |
| 状态跟踪 | `lab/experiments/experiment_log.csv` | 实验状态记录模板 |

## 4. 运行方式

### 4.1 单个实验

```bash
# 运行单个实验
python lab/scripts/exp_l1_e1_lr/train.py --config lab/scripts/exp_l1_e1_lr/config.json

# 运行单个实验并指定输出目录
python lab/scripts/exp_l1_e2_xgb/train.py --config lab/scripts/exp_l1_e2_xgb/config.json --output-dir lab/experiments/exp_l1_e2_xgb
```

### 4.2 批量执行

```bash
# 断点续跑（跳过已完成的实验）
python lab/scripts/experiment_runner.py --resume

# 强制重跑所有实验
python lab/scripts/experiment_runner.py --force-rerun

# 只跑 Layer 1
python lab/scripts/experiment_runner.py --resume --layer 1

# 只跑指定实验
python lab/scripts/experiment_runner.py --resume --exp exp_e2_xgb
```

### 4.3 输出文件

每个实验运行后输出到 `lab/experiments/exp_l{LAYER}_{FE}_{MODEL}/`：

| 文件 | 说明 |
|------|------|
| `metrics.json` | 验证集指标、训练耗时、checkpoint 路径 |
| `train.log` | 训练日志（每 epoch loss、early stopping 事件等） |
| `best_model.pkl`（ML）或 `best_checkpoint.pth`（DL） | 最佳模型权重 |
| `feature_pipeline.pkl`（可选） | 特征管道快照 |

## 5. 可复现信息

| 项目 | 值 |
|------|---|
| 随机种子 | ${RANDOM_SEED} |
| 数据 SHA256（train） | ${DATA_SHA256_TRAIN} |
| 数据 SHA256（val） | ${DATA_SHA256_VAL} |
| 数据 SHA256（test） | ${DATA_SHA256_TEST} |
| 代码 SHA256（运行器） | ${RUNNER_SHA256} |

## 6. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${DATE} | ${CONFIRMER} | 通过/需返工 | ${NOTES} |
