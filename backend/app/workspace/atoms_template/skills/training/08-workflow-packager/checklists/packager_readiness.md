# Workflow Packager 打包前检查清单

> 调 TriggerWorkflow 之前必须逐项确认。全部 ✓ 后才能提交。

## 1. 数据文件

- [ ] `workspace://input/train.csv` 存在且 size > 0
- [ ] `workspace://input/val.csv` 存在且 size > 0
- [ ] `workspace://input/test.csv` 存在且 size > 0
- [ ] 文件名无全角括号 / 不可见字符

## 2. Phase 6/7 代码

- [ ] 当前层所有实验的 `train.py` 已生成（`lab/scripts/exp_*/train.py`）
- [ ] 当前层所有实验的 `config.json` 已生成（`lab/scripts/exp_*/config.json`）
- [ ] 当前层所有实验的 `evaluate.py` 已生成（`lab/scripts/exp_*/evaluate.py`）
- [ ] train.py 入口函数为 `def run(config_path=None, output_dir=None)`
- [ ] train.py 支持 `--config` 和 `--output-dir` CLI 参数
- [ ] train.py 顶层只有 import/def/class/常量（无副作用）
- [ ] evaluate.py 支持 `--config` / `--model-path` / `--output-dir` CLI 参数

## 3. workflow.yaml

- [ ] 顶层只有 `name` / `version` / `tasks` 三段
- [ ] `tasks` 是 list（`- name: xxx`），不是 dict
- [ ] `version` 加了引号（如 `'1.0.0'`）
- [ ] 所有 `script` 字段带 `scripts/` 前缀
- [ ] 所有 `${tasks.X.outputs.Y}` 中的 X 都在 `depends_on` 中
- [ ] `map_over.values` 全部用 `package://scripts/...` URI
- [ ] `map_over.values` 中的文件确实在 `scripts/` 子树内
- [ ] outputs slot 名与 runner 脚本 return 的 key 名一致
- [ ] 行为修饰字段（retries / timeout）值合理

## 4. Runner 脚本

- [ ] `train_runner.py` 顶层只有 import/def/class/常量
- [ ] `decision_gate.py` 顶层只有 import/def/class/常量
- [ ] `evaluate_runner.py` 顶层只有 import/def/class/常量
- [ ] 所有 runner 用 `outputs.write_json()` / `outputs.write_text()`（属性访问）
- [ ] 所有 runner 没有 `outputs["write_json"]` / `outputs["logger"]`（已删）
- [ ] 所有 runner 用 `logging.getLogger(__name__)`（不用 outputs.logger）
- [ ] 所有 runner return 的 value 都用了 `str()`
- [ ] return dict 的 key 名匹配 yaml `outputs:` 声明

## 5. Package 目录

- [ ] `workflow.yaml` 在 package 根目录
- [ ] 所有脚本在 `scripts/` 子树内
- [ ] 实验配置在 `scripts/config/experiments/` 内
- [ ] 闸门配置在 `scripts/config/` 内
- [ ] Phase 6 脚本在 `scripts/shared/train_scripts/{exp_id}/` 内
- [ ] Phase 7 脚本在 `scripts/shared/eval_scripts/{exp_id}/` 内
- [ ] 没有与 `scripts/` 平级的数据/测试目录

## 6. 预检

- [ ] 预检 1：workspace 数据存在且非空 ✓
- [ ] 预检 2：package 形状自检通过（schema 7 条 + script 契约 + 白名单）✓
- [ ] 预检 3：decision_gate.py 本地 mock 试跑通过 ✓

## 7. Docker 镜像

- [ ] `atoms-train:latest` 镜像本地已存在（`docker images | grep atoms-train`）
- [ ] 镜像包含 train.py 所需全部依赖
- [ ] GPU 场景已正确配置 `container_config.gpu`

## 8. 实验计划一致性

- [ ] 当前层实验列表与 `experiment_plan.json` 一致
- [ ] 实验数量与计划一致
- [ ] 决策闸门配置与 `experiment_plan.json` 的 decision_gate 一致
- [ ] 主指标名和门槛值与计划一致
