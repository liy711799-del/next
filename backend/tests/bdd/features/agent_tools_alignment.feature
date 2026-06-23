# -*- coding: utf-8 -*-
# language: zh-CN

功能: 工具链统一（agent-tools 对齐）
  作为 next-legacy backend 接入 Atoms-next agent-tools 包的行为契约。

  背景:
    - TriggerWorkflow 经 _workflow_adapter 提交 LaunchPad 作业
    - ReadDocument 使用 agent_tools.core.parse_document
    - backend 只允许 import agent_tools.core.*

  场景: TriggerWorkflow 经 agent-tools 提交作业
    假如 LaunchPad 已被 mock
    当 调用 TriggerWorkflow
    那么 应走 _workflow_adapter 且返回 job_id

  场景: ReadDocument 用 parse_document 解析
    假如 存在一个测试 docx 文档
    当 调用 ReadDocument
    那么 返回解析文本且不依赖 markitdown

  场景: backend 不直接 import agent_tools.trigger_workflow
    当 扫描 backend app 源码 import
    那么 只允许 agent_tools.core.* 子包
