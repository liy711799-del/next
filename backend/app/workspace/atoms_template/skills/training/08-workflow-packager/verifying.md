# Verifying Before Submit + After Completion

> **何时读这个文件**：
> - 调 `TriggerWorkflow` **之前**（提交前预检 §1）
> - `GetJobStatus` 返回 `status == COMPLETED` **之后**（成功后产物分析 §2）
> SKILL.md §4 闭环说明这两节是必走步骤。

---

## §1 提交前预检（3 步，全过才能提交）

**预检 1：workspace 数据 + package 代码齐全性**

所有 `workspace://` 引用的文件，先 `ls` 确认存在 + 非空。路径直接照抄 yaml 里 `workspace://` 的子路径（agent 容器和 LaunchPad 同前缀）：

```bash
# yaml: workspace://input/train.csv  →  跑：
ls -la /app/data/projects/<pid>/workspace/input/train.csv
# 必须存在且 size > 0；存在但 0 字节 = 假数据，必须报告用户

ls -la /app/data/projects/<pid>/workspace/input/val.csv
ls -la /app/data/projects/<pid>/workspace/input/test.csv
```

任何 `workspace://` 文件缺失 → 停手，告诉用户"缺数据 X，请上传到 workspace/Y"，**不要自己造数据**。

同时确认 package 内的代码文件存在：
```bash
# 确认当前层所有实验的 train.py 和 config.json 已生成
ls lab/scripts/exp_l{N}_*/train.py
ls lab/scripts/exp_l{N}_*/config.json
# 确认 evaluate.py 已生成
ls lab/scripts/exp_l{N}_*/evaluate.py
```

**预检 2：package 形状自检**

对照 writing.md §1（schema 7 条）+ §4（script 契约）+ §5（打包白名单）逐条过 workflow.yaml / runner 脚本。任何一条不符就改完再走预检 3。

重点检查项：
- [ ] workflow.yaml 顶层只有 `name` / `version` / `tasks`
- [ ] `tasks` 是 list（`- name: xxx`），不是 dict
- [ ] `version` 加了引号（`'1.0.0'`，不是 `1.0`）
- [ ] 所有 `script` 字段带 `scripts/` 前缀
- [ ] 所有 `${tasks.X.outputs.Y}` 中的 X 都在 `depends_on` 中
- [ ] `map_over.values` 中的 `package://` URI 指向 `scripts/` 子树内的文件
- [ ] runner 脚本顶层只有 import/def/class/常量
- [ ] runner 脚本用 `outputs.write_json()` / `outputs.write_text()`（属性访问）
- [ ] runner 脚本 return 的 value 都用了 `str()`

**预检 3：核心 runner 脚本本地试跑**

不依赖 LaunchPad，agent 容器内直接 mock 参数试跑 decision_gate.py（最轻量的脚本）：

```bash
# 创建 mock 输入
mkdir -p /tmp/packager_test/inputs /tmp/packager_test/outputs

# mock metrics list（模拟 2 个训练 shard 的产物）
echo '{"experiment_id":"exp_l1_e1_xgb","val_metrics":{"r2":0.15}}' > /tmp/packager_test/inputs/metrics_1.json
echo '{"experiment_id":"exp_l1_e2_xgb","val_metrics":{"r2":0.05}}' > /tmp/packager_test/inputs/metrics_2.json

# mock gate config
echo '{"pass_criteria":{"primary_metric":"r2","threshold":0.1,"condition":"any_above"},"fallback_action":{"action":"retry","max_retries":2}}' > /tmp/packager_test/inputs/gate.json

# 试跑 decision_gate
python3 -c "
import json, sys
sys.path.insert(0, 'layer_{N}/scripts')

class MockOutputs:
    def __init__(self):
        import tempfile, pathlib
        self.output_dir = pathlib.Path(tempfile.mkdtemp())
    def write_json(self, name, obj, write_meta=True):
        p = self.output_dir / name
        p.write_text(json.dumps(obj, indent=2))
        return p
    def write_text(self, name, content, write_meta=True):
        p = self.output_dir / name
        p.write_text(content)
        return p

from decision_gate import run
inputs = {
    'train_metrics_list': ['/tmp/packager_test/inputs/metrics_1.json', '/tmp/packager_test/inputs/metrics_2.json'],
    'gate_config': '/tmp/packager_test/inputs/gate.json'
}
params = {'layer_id': 1}
result = run(inputs, params, MockOutputs())
print('试跑成功:', result)
"
```

能跑通才能提交。报错就改代码。

**3 步全过 → 调 `TriggerWorkflow`。否则改代码不要提交。**

---

## §2 成功后产物分析（4 步，全做才算交付）

`status == COMPLETED` 只代表"没抛异常"，**不代表业务结果对**。只回"运行成功了"是不诚实的交付。

**Step 1：列产物 metadata**

对每个 task（train_experiments / decision_gate / evaluate_experiments）：

```bash
JOB_DIR=/app/data/projects/<pid>/prefect_workspace/<job_id>

# train_experiments: 每个 shard 的产物
for shard in $JOB_DIR/train_experiments/inputs/*/; do
    idx=$(basename "$shard")
    echo "=== Shard $idx ==="
    ls -lh $JOB_DIR/train_experiments/outputs/ 2>/dev/null | head -20
    du -sh $JOB_DIR/train_experiments/outputs/ 2>/dev/null
done

# decision_gate
ls -lh $JOB_DIR/decision_gate/outputs/
cat $JOB_DIR/decision_gate/outputs/decision_result.json 2>/dev/null | python3 -m json.tool | head -30

# evaluate_experiments
for shard in $JOB_DIR/evaluate_experiments/inputs/*/; do
    idx=$(basename "$shard")
    echo "=== Evaluate Shard $idx ==="
    ls -lh $JOB_DIR/evaluate_experiments/outputs/ 2>/dev/null | head -20
done
```

**Step 2：抽样核心产物内容**

针对 train_experiments 的主产物（metrics.json）：

```bash
# 读 metrics.json 看关键指标
python3 -c "
import json, glob
for f in sorted(glob.glob('$JOB_DIR/train_experiments/outputs/metrics.json')):
    d = json.load(open(f))
    print(f'{d.get(\"experiment_id\",\"?\")}: val_metrics={d.get(\"val_metrics\",{})}')
"

# 看 decision_result.json 的决策结果
python3 -c "
import json
d = json.load(open('$JOB_DIR/decision_gate/outputs/decision_result.json'))
print(f'status: {d[\"status\"]}')
print(f'passed: {d[\"passed_count\"]}/{d[\"total_experiments\"]}')
print(f'action: {d[\"action\"]}')
if d.get('best_experiment'):
    print(f'best: {d[\"best_experiment\"][\"experiment_id\"]}')
"
```

**Step 3：对照 workflow 设计预期**

回到 experiment_plan.json 看当前层该有多少实验、通过门槛是什么。把"实际 vs 预期"明确写出来：

```
预期: Layer {N} 有 {M} 个实验，通过门槛 {metric} > {threshold}
实际: {K} 个实验完成，{P} 个通过，最优实验 {exp_id} 的 {metric} = {value}
判定: ✓/✗ <说明>
```

任何对不上 = 不算成功，走 debugging.md 或改逻辑。

**Step 4：产物回写**

将 LaunchPad 产物目录的内容复制回 `lab/experiments/` 标准路径：

```bash
JOB_DIR=/app/data/projects/<pid>/prefect_workspace/<job_id>
OUT_DIR=lab/experiments

# 训练产物回写
for shard_input in $JOB_DIR/train_experiments/inputs/*/; do
    idx=$(basename "$shard_input")
    # 从 metrics.json 读 experiment_id
    metrics_file="$JOB_DIR/train_experiments/outputs/metrics.json"
    if [ -f "$metrics_file" ]; then
        exp_id=$(python3 -c "import json; print(json.load(open('$metrics_file')).get('experiment_id','unknown'))")
        mkdir -p "$OUT_DIR/$exp_id"
        cp "$JOB_DIR/train_experiments/outputs/metrics.json" "$OUT_DIR/$exp_id/" 2>/dev/null || true
        cp -r "$JOB_DIR/train_experiments/outputs/model_checkpoint/" "$OUT_DIR/$exp_id/" 2>/dev/null || true
        cp "$JOB_DIR/train_experiments/outputs/train.log" "$OUT_DIR/$exp_id/" 2>/dev/null || true
        cp "$JOB_DIR/train_experiments/outputs/feature_pipeline.pkl" "$OUT_DIR/$exp_id/" 2>/dev/null || true
        echo "✓ $exp_id 产物已回写"
    fi
done

# 决策结果
mkdir -p "$OUT_DIR"
cp "$JOB_DIR/decision_gate/outputs/decision_result.json" "$OUT_DIR/layer_${N}_decision.json" 2>/dev/null || true

# 评估产物回写
for shard_input in $JOB_DIR/evaluate_experiments/inputs/*/; do
    idx=$(basename "$shard_input")
    eval_out="$JOB_DIR/evaluate_experiments/outputs"
    if [ -d "$eval_out" ]; then
        # 读 experiment_config pointer 拿 exp_id
        exp_id=$(python3 -c "
import json
ptr = json.load(open('$shard_input/experiment_config.pointer.json'))
import os
config_path = ptr.get('path', '')
if config_path:
    cfg = json.load(open(config_path))
    print(cfg.get('experiment_id', 'unknown'))
else:
    print('unknown')
")
        mkdir -p "$OUT_DIR/$exp_id/eval"
        cp "$eval_out/test_metrics.json" "$OUT_DIR/$exp_id/eval/" 2>/dev/null || true
        cp "$eval_out/evaluate.log" "$OUT_DIR/$exp_id/eval/" 2>/dev/null || true
        cp "$eval_out/shap_plots.json" "$OUT_DIR/$exp_id/eval/" 2>/dev/null || true
        echo "✓ $exp_id 评估产物已回写"
    fi
done
```

**呈现给用户的总结格式**：

```
✓ Workflow `layer_{N}_{name}` COMPLETED in <duration>s
  Prefect UI: <prefect_url>
  💡 若 URL 以 http://localhost: 开头且你不在 atoms-next 服务所在机器，请将 localhost 替换为该机器 IP/域名。

产物（/app/data/projects/<pid>/prefect_workspace/<job_id>/）：
  • train_experiments/outputs/  →  <N> 个 shard 完成
       预期 <M> 个实验，实际 <N> 个  ✓/✗ <说明>
  • decision_gate/outputs/  →  decision_result.json
       status: pass/fail, passed: <P>/<M>  ✓/✗ <说明>
  • evaluate_experiments/outputs/  →  <K> 个 shard 完成
       预期 <P> 个通过实验，实际 <K> 个  ✓/✗ <说明>

决策结果：
  • 状态: pass / fail_retry / terminate
  • 通过实验: [exp_l1_e1_xgb, exp_l1_e2_rf]
  • 最优实验: exp_l1_e1_xgb (r2=0.23)
  • 下一步: 继续 Layer {N+1} / 重试 Layer {N} / 终止

[若有 ✗ → 回到 SKILL.md §4 闭环继续迭代]
```

**默认不要把 metrics.json 全文吐给用户**（可能很大）；只汇报 Step 1～3 的结构化结论 + 必要时贴关键指标。用户主动要全文再给。
