# Workflow 4: 数据切分策略 (Data Split Strategy)

## 目标

确定 train/val/test 的切分策略并固化切分契约。后续所有实验必须基于同一份切分，确保结果可比。

> **前置依赖**：`workflows/03-quality-assessment.md` 已完成，`products/reports/quality_report.md` 已确认。

## 输入

- 原始数据文件
- `products/reports/quality_report.md`（了解质量状况）
- `products/reports/schema_report.md`（了解任务类型和数据模态）

## 步骤

### Step 1: 切分策略选择（Split Strategy Selection）

根据任务类型和数据模态选择合适的切分策略：

**表格数据（有监督）**：
| 策略 | 适用场景 | 默认比例 |
|------|---------|---------|
| Random Split | 一般分类/回归 | 70/15/15 |
| Stratified Split | 分类任务（类别不平衡） | 70/15/15，按 Y 分层 |
| Group Split | 有分组约束（如患者多次记录） | 按 Group ID 分组 |

**时序数据**：
| 策略 | 适用场景 | 说明 |
|------|---------|------|
| Time-based Split | 时序预测 | 按时间顺序切分：早期 train、中期 val、近期 test |
| Rolling Window | 多步时序预测 | 滑动窗口切分 |
| Expanding Window | 在线学习场景 | 扩展窗口切分 |

**图像数据**：
| 策略 | 适用场景 | 说明 |
|------|---------|------|
| File-based Split | 按类别文件夹 | 每类内按 70/15/15 切分 |
| Stratified Split | 类别不平衡 | 按类别分层切分 |

**文本数据**：
| 策略 | 适用场景 | 说明 |
|------|---------|------|
| Random Split | 一般文本分类 | 按 70/15/15 随机切分 |
| Stratified Split | 类别不平衡文本分类 | 按 Y 分层 |
| Domain Split | 跨域文本数据 | 按领域/来源切分 |

**图数据**：
| 策略 | 适用场景 | 说明 |
|------|---------|------|
| Node Split | 节点分类/回归 | 按节点随机/分层切分 |
| Edge Split | 链接预测 | 按边随机切分 |
| Graph Split | 图分类 | 按图实例切分 |

**无监督任务（聚类/异常检测）**：
| 策略 | 适用场景 | 说明 |
|------|---------|------|
| Random Split | 一般无监督 | 80/20（无需 Y 分层） |

### Step 2: 切分参数确定

**随机种子固化**：
- 选择一个固定随机种子（默认 42）
- 必须在报告中显式记录，后续所有实验复用

**切分比例调整**：
- 小数据集（N < 1000）：考虑 80/10/10 或 80/20（不要验证集和测试集都太小）
- 中等数据集（1000 ≤ N < 50000）：70/15/15
- 大数据集（N ≥ 50000）：90/5/5 或 98/1/1

**小样本场景（N < 1000）**：
- 不执行 train/val/test 静态切分
- 改用 K-Fold Cross-Validation（K=5，分层抽样）
- 记录 fold 划分的随机种子
- 评估时报告 mean ± std across folds

**分层变量选择**：
- 分类任务：必须按 Y 分层
- 回归任务：可选按 Y 的分位数分层（将连续 Y 离散化为 5-10 个分位数桶后分层）

### Step 3: 切分后验证（Post-Split Validation）

对切分后的 train/val/test 各数据集进行验证：

**分布一致性检查**：
- 各数据集的 Y 分布是否一致（分类任务：KS 检验 / 回归任务：分布重叠度）
- 各数据集的关键特征分布是否一致
- 时序数据：检查 train 的时间范围是否早于 val，val 是否早于 test

**样本量检查**：
- 各数据集样本量是否在预期范围内
- 若某数据集样本量过小（< 50），标注风险

**数据完整性检查**：
- 切分后各数据集的总行数是否等于原始行数
- 是否有样本丢失

### Step 4: 切分数据保存

**强制产出**：
- 保存切分后的数据文件：
  - `products/data/train.csv`（或对应格式）
  - `products/data/val.csv`
  - `products/data/test.csv`
- 保存切分索引文件（可选，适用于图像/文本等非表格数据）：
  - `products/data/train_indices.txt`
  - `products/data/val_indices.txt`
  - `products/data/test_indices.txt`

### Step 5: 生成切分计划报告

将所有信息汇总填入 `products/reports/data_split_plan.md`（使用模板 `templates/data_split_plan.md.tpl`）。

**强制要求**：
- 切分策略、比例、随机种子必须显式记录
- 切分后验证结果必须列出
- 各数据集的保存路径必须明确
- 切分索引文件路径（若适用）必须明确

## 产出物

- `products/reports/data_split_plan.md`：数据切分策略报告（策略/比例/种子/验证结果/文件路径）
- `products/data/train.csv`：训练集
- `products/data/val.csv`：验证集
- `products/data/test.csv`：测试集
- `lab/scripts/data_split.py`：数据切分脚本（可独立运行，带随机种子）

## 闸门确认 (Gate Check)
- [ ] `products/reports/data_split_plan.md` 已生成，策略/比例/随机种子/验证结果/文件路径均已显式记录
- [ ] `products/data/train.csv`、`val.csv`、`test.csv` 已保存
- [ ] `lab/scripts/data_split.py` 已生成，可独立运行，带随机种子固化
- [ ] 切分后验证已完成（分布一致性/样本量/数据完整性检查）
- [ ] 时序数据（若适用）：train 时间 < val 时间 < test 时间已确认
- [ ] 可进入下一 Workflow
