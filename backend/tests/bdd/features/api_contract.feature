# -*- coding: utf-8 -*-
# language: zh-CN

功能: 前端依赖 API 可用
  作为 next-legacy backend 与 adapter/gateway 对接的 API 契约。

  场景: 创建 Run 携带 X-Owner-Id 写入 owner
    假如 backend 已启动且项目目录已初始化
    当 带 X-Owner-Id 请求 POST runs
    那么 project.db 中 owner 被写入

  场景: prefect-files 返回工作流产物树
    假如 项目 prefect_workspace 有产物
    当 GET prefect-files/tree
    那么 返回非空树

  场景: files/download 可下载工作区文件
    假如 工作区存在测试文件
    当 GET files/download
    那么 响应为 attachment 且含文件内容
