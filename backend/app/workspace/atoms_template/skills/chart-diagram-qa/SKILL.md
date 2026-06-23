---
name: chart-diagram-qa
description: |
  【图表·视觉验收】matplotlib/GenerateImage 落盘 lab/diagrams/ 后的 Chart QA 与 CJK 文字验收。适用：含中文标签的图表、信息图、PFD、截图 OCR。不适用：纯文本/代码文件（用 ReadFile）；结构化文档（用 ReadDocument）。
version: 1.0
---

# 图表与信息图视觉验收

## 流程

```
setup_cjk（预防） → matplotlib / GenerateImage（渲染） → lab/diagrams/*.png → AnalyzeImage（检测）
```

- **预防**：matplotlib 含中文时先 `setup_cjk()`（`lab/scripts/matplotlib_cjk.py`；代码模板见各 presearch `references/figure_code.md`）。
- **检测**：`AnalyzeImage`；`prompt` 必填且须具体，禁止 “describe this image”。

## 何时加载

- 刚用 Bash + matplotlib/seaborn 或 `GenerateImage` 落盘 `lab/diagrams/`
- 需验收中文标签、排查 □/乱码，或扫描 PDF 需 OCR

## 调用 AnalyzeImage

| 字段 | 要求 |
|------|------|
| `path` | workspace 相对路径，如 `lab/diagrams/{slug}_revenue_trend.png` |
| `prompt` | 必填；Chart QA 以 `"Chart QA: …"` 开头，列出 transcribe/verify 项并附 **Expected** 标签（标题/轴/图例/实体名） |

Chart QA / CJK 细则与示例句式见工具 schema 中 `AnalyzeImage` 的 `prompt` 参数说明（与 TOOL_PROTOCOL「精准指令」互补，此处不重复清单）。

## 验收后

| 结果 | 动作 |
|------|------|
| 全部可读 | 报告中引用 PNG，继续下游 |
| □ / 乱码 / 缺字 | matplotlib：查 `setup_cjk()` 后重跑；GenerateImage：改 prompt/构图重生成 |
| 布局截断 | 调 figsize、`bbox_inches='tight'` 或 GenerateImage size |
| 多张图 | 同一轮并行多个 `AnalyzeImage`（不同 `path`） |
