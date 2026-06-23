# Readiness Check — 环境就绪检查

## 前置检查清单

### 1. 数据检查

- [ ] 数据文件存在于 `input/raw/`
- [ ] 数据格式为 CSV 或可转换为 CSV
- [ ] X 列和 Y 列已明确指定
- [ ] 数据量 > 30 行（统计最低要求）

### 2. 环境检查

- [ ] Python 3.10+ 已安装
- [ ] 虚拟环境已激活
- [ ] **依赖验证由 Phase 0 自动执行**（平台已预装，无需 `pip install`）
- [ ] 如 Phase 0 验证失败，记录到 `lab/reports/dependencies.md` 并提示联系运维重建 Agent 镜像

### 3. 目录结构检查

```
lab/
├── data/          # 原始和处理后数据
├── scripts/       # 所有 Python 脚本
├── reports/       # 所有分析报告
├── experiments/   # 实验结果
├── configs/       # 配置文件
└── .orchestrator_state.json  # 编排状态
products/
├── reports/       # 最终报告
├── models/        # 模型版本
└── experiments/   # 实验汇总
```

### 4. 复现性检查

- [ ] 随机种子策略已定义（`set_seed()` 函数）
- [ ] 数据 SHA256 计算逻辑就绪
- [ ] 代码 SHA256 计算逻辑就绪
- [ ] 每个实验的 `config.json` 包含完整超参和种子

### 5. 任务类型确认

根据 Phase 1 的 `data_split_plan.md`（task_type 字段）与 `data_profile_report.md` 确认：
- [ ] 任务类型：classification / regression / time_series / clustering / anomaly_detection
- [ ] 如果是分类：二分类 or 多分类？类别是否平衡？
- [ ] 如果是回归：目标是否连续？是否有异常值？
- [ ] 如果是时序：频率？季节性？趋势？
- [ ] 如果是聚类：特征是否标准化？簇数是否有先验？
- [ ] 如果是异常检测：异常比例？有标签还是无标签？
