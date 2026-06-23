# Workflow 1: 环境准备与就绪检查

## 1. 目标
确保所有依赖库已安装、数据文件就绪、目录结构正确。

## 2. 详细步骤

### Step 1: 依赖验证（Phase 0）
1. 读取 `references/dependency_install_guide.md`
2. **禁止**执行 `pip install`；平台 Agent 镜像已预装全部 ML 依赖
3. 运行 import 验证脚本，确认组 A–F 全部 22 个包可正常 import
4. 收集各包版本，输出验证报告到 `lab/reports/dependencies.md`
5. 如验证失败，记录失败包名与错误信息，提示用户联系运维重建镜像，**不得**进入 Phase 1

### Step 2: 环境检查
1. 读取 `references/readiness_check.md`
2. 验证数据文件存在且可读
3. 验证目录结构正确（`lab/`, `products/`, `references/`）
4. 验证 Python 版本兼容性

### Step 3: 状态恢复检查
1. 检查 `lab/.orchestrator_state.json` 是否存在
2. 如存在：读取 `completed_phases`，从下一个未完成 Phase 继续
3. 如不存在：从头开始

## 3. 产出物
- `lab/reports/dependencies.md`（依赖验证报告）
- 环境就绪确认
- 编排状态文件初始化

## 闸门（确认后进入下一 Workflow）
在进入 `workflows/02-phase1-4-sequential.md` 前，必须确认本 workflow 产出无误。最少确认：
- **强制产出物是否齐全**：`lab/reports/dependencies.md` 已生成，依赖验证报告完整。
- 所有核心依赖库 import 验证通过。
- 目录结构正确：`lab/`、`products/`、`references/` 目录均已创建。
- `lab/.orchestrator_state.json` 已初始化，`completed_phases` 为空或已从断点恢复。
- Python 版本兼容性验证通过。
