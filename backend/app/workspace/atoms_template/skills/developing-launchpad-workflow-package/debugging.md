# Debugging a FAILED LaunchPad Job

> **何时读这个文件**：`GetJobStatus` 返回 `status == FAILED`，或 job 长时间 RUNNING 不动。
> SKILL.md §4 闭环说明这是 FAILED 分支必读。

---

## 1. 真错误日志在哪里：Prefect Logs API

**不要相信 `GetJobStatus` 返回里 `tasks[].status`** —— Prefect 当前版本即使 flow FAILED，子 task 也常显示 COMPLETED。**唯一可信的失败定位**是 Prefect logs API。

LaunchPad job 一对一映射 Prefect flow run。Agent 容器（claude-code-server / opencode）与 `matrix-prefect-server:4200` 同网，直接打 Prefect REST：

```bash
# Step A: 从 GetJobStatus 拿 prefect_flow_run_id
#   字段名就是 prefect_flow_run_id（trigger_workflow.py:239 / job_service.py:286）
#   或从同响应的 prefect_url 末段截取

# Step B: 拉 ERROR 级别日志（level>=40）—— 最小 body 已实测可用
curl -sS -X POST http://matrix-prefect-server:4200/api/logs/filter \
  -H 'Content-Type: application/json' \
  -d '{
    "logs": {
      "flow_run_id": {"any_": ["<PREFECT_FLOW_RUN_ID>"]},
      "level":       {"ge_": 40}
    }
  }'
```

返回是 list，每条 `{"timestamp","level","name","message","task_run_id","flow_run_id"}`。**真实异常（FileNotFoundError / KeyError / traceback）都在 `message` 字段**。

**网络验证**：`curl http://matrix-prefect-server:4200/api/admin/version` 应返回 Prefect 版本号。打不通说明不在正确容器内，先 `pwd` + `hostname` 确认。

## 2. Task 产物目录布局（直接 `ls` / `cat` 排查）

所有容器（agent / LaunchPad / prefect-worker）统一挂载 `/app/data`，路径完全一致。LaunchPad 错误日志报的 `/app/data/projects/<pid>/...` 路径，agent 容器内可直接 `ls`：

```
/app/data/projects/<project_id>/
├── workspace/                              # workspace:// 解析到这里
│   └── input/raw/...
└── prefect_workspace/<job_id>/
    ├── package.zip                         # 本次提交的 package 快照
    └── <task_name>/
        ├── inputs/                         # 该 task 拿到的真实 input（解析后）
        └── outputs/                        # 该 task run() 返回的产物 + output_dir 内文件
```

```bash
ls /app/data/projects/<pid>/workspace/input/raw/                          # 看用户数据有没有
ls /app/data/projects/<pid>/prefect_workspace/<job_id>/                   # 看哪些 task 跑了
ls /app/data/projects/<pid>/prefect_workspace/<job_id>/<task>/outputs/    # 看实际产物
cat /app/data/projects/<pid>/prefect_workspace/<job_id>/<task>/inputs/*   # 看 task 真正收到啥
```

**没有 stdout.log / stderr.log 文件**。print/logger 全部走 Prefect logs API（§1）。

## 3. 失败配方（已实测）

| 日志关键字 / 症状 | 根因 | 改哪里 |
|---|---|---|
| `FileNotFoundError: ...workspace/input/raw/xxx.csv` | `workspace://` 引用的文件没上传，或文件名带全角括号 / 空格 / 不可见字符 | 改 yaml 里的 `workspace://` 路径，或纠正 workspace 实际文件名 |
| `TypeError: 'TaskOutputs' object is not subscriptable` / `AttributeError: 'TaskOutputs' has no attribute 'xxx'` | dict 访问 `outputs["write_json"]` / `outputs["logger"]` 已删（2026-05-26 §4.5）→ 必须改属性访问 `outputs.write_json(...)` / `outputs.output_dir`；日志改 `import logging; log = logging.getLogger(__name__)`。AttributeError 通常是属性拼写错。`inputs[...]` 的 KeyError 是上游 task 没真正写出该 key | 全文替换 `outputs[...]` → 属性访问；inputs 检查上游 `return {...}` 与下游 `inputs:` 的 key 对齐 |
| `TypeError: expected str, got PosixPath` | script `return` 时没 `str(path)` | 所有 path value 都 `str()`（writing.md §3.3） |
| `AttributeError: 'list' object has no attribute ...` | 聚合多上游或 map_over reducer 收到 list 但代码按 dict/str 处理 | `if isinstance(v, list): ...` 分支 |
| Flow FAILED 但所有 task COMPLETED；error.message 含 `task 'X' FAILED` | Prefect 上报 quirk，真错在 X 的 task_run | 用 flow_run_id 拉 ERROR 日志（§1） |
| `${tasks.X.outputs.Y}` 没解析（script 收到字面量 `"${...}"`） | 写成了 `[${...}, ${...}]` list-of-refs | 拆成多 key（writing.md §2 偏差 #11） |
| package 内文件运行时找不到 | 文件不在 `scripts/` 子树（被打包白名单排除） | 挪到 `scripts/test_data/` 等（writing.md §5） |

## 4. 何时停手升级

- 同类错误连续修 ≥ 3 次仍未消除 → 停止盲改，重读 writing.md 或把日志贴给用户判断
- ERROR 日志里出现 LaunchPad / Prefect 框架自身栈（不是 user script 栈） → 不是 package 的问题，升级
- workspace 根本没生成 `<job_id>/` 目录 → 提交阶段失败（zip / 鉴权），用 `ListRecentJobs` 看 job 是否真的入库

## 5. 修完之后

回到 SKILL.md §4 闭环 step 1，重新 `TriggerWorkflow`。改完不试就提交 = 浪费一次 Prefect run。
