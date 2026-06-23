# Verifying Before Submit + After Completion

> **何时读这个文件**：
> - 调 `TriggerWorkflow` **之前**（提交前预检 §1）
> - `GetJobStatus` 返回 `status == COMPLETED` **之后**（成功后产物分析 §2）
> SKILL.md §4 闭环说明这两节是必走步骤。

---

## §1 提交前预检（3 步，全过才能提交）

**预检 1：workspace 数据齐全性**

所有 `workspace://` 引用的文件，先 `ls` 确认存在 + 非空。路径直接照抄 yaml 里 `workspace://` 的子路径（agent 容器和 LaunchPad 同前缀）：

```bash
# yaml: workspace://input/raw/订单.csv  →  跑：
ls -la /app/data/projects/<pid>/workspace/input/raw/订单.csv
# 必须存在且 size > 0；存在但 0 字节 = 假数据，必须报告用户
```

任何 `workspace://` 文件缺失 → 停手，告诉用户"缺数据 X，请上传到 workspace/Y"，**不要自己造数据**。

**预检 2：package 形状自检**

对照 writing.md §1（schema 7 条）+ §3（script 契约 5 条）+ §5（打包白名单）逐条过 yaml/script。任何一条不符就改完再走预检 3。

**预检 3：核心 script 本地试跑**

不依赖 LaunchPad，agent 容器内直接：

```bash
python <package>/scripts/<task>.py
```

用 `scripts/test_data/` 内置 fixture 或 mock 一个 `outputs={"output_dir": "/tmp/x"}` 调 `run()`。能跑通才能提交。

**3 步全过 → 调 `TriggerWorkflow`。否则改代码不要提交。**

---

## §2 成功后产物分析（4 步，全做才算交付）

`status == COMPLETED` 只代表"没抛异常"，**不代表业务结果对**（§2.7 功能完备原则）。只回"运行成功了"是不诚实的交付。

**Step 1：列产物 metadata**

对每个终态 task（无下游的 task）+ 用户最关心的 task：

```bash
JOB_DIR=/app/data/projects/<pid>/prefect_workspace/<job_id>
ls -lh $JOB_DIR/<task>/outputs/
du -sh $JOB_DIR/<task>/outputs/
find $JOB_DIR/<task>/outputs/ -type f | wc -l
```

**Step 2：抽样核心产物内容**

针对终态 task 的主产物：

```bash
# JSON：看 schema + 顶层 key + 条目数
python3 -c "import json; d=json.load(open('$JOB_DIR/<task>/outputs/entities.json')); print('keys:', list(d.keys())[:10] if isinstance(d, dict) else 'list'); print('count:', len(d))"

# CSV：列名 + 行数 + 头 3 行
head -1 $JOB_DIR/<task>/outputs/result.csv
wc -l $JOB_DIR/<task>/outputs/result.csv
head -4 $JOB_DIR/<task>/outputs/result.csv | tail -3
```

**Step 3：对照 workflow 设计预期**

回到 workflow.yaml 看每个 task 该输出什么 + 用户提交时的预期（多少行、聚合后多少 entity、关键字段名）。把"实际 vs 预期"明确写出来。任何对不上 = 不算成功，走 debugging.md 或改逻辑。

**Step 4：呈现给用户的总结格式**

```
✓ Workflow `<name>` COMPLETED in <duration>s
  Prefect UI: <prefect_url>
  💡 若 URL 以 http://localhost: 开头且你不在 atoms-next 服务所在机器，请将 localhost 替换为该机器 IP/域名。

产物（/app/data/projects/<pid>/prefect_workspace/<job_id>/）：
  • <task1>/outputs/  →  <文件名> (<size>, <行数/记录数>)
       预期 <X>，实际 <Y>  ✓/✗ <说明>
  • <task2>/outputs/  →  ...

数据质量自检：
  - <字段A>: <range/distribution>  ✓ 符合预期
  - <字段B>: <发现的异常或确认正常>

[若有 ✗ → 回到 SKILL.md §4 闭环继续迭代]
```

**默认不要把 entities.json 全文吐给用户**（可能很大）；只汇报 Step 1～3 的结构化结论 + 必要时贴 5～10 行样本。用户主动要全文再给。
