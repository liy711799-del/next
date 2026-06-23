Feature: 旅程B - 飞书增量同步 API
  已有项目远端新增文件时，增量 sync 应检测到 diff 并落盘。

  Scenario: 远端新增文件时增量 sync 返回 has_diff
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回普通用户及 joinedProjects
    And IAM 飞书 token 接口可用
    And 项目 101 已有飞书链接且本地已同步 2 个文件
    And 飞书远端列表新增 1 个文件
    When 用户使用有效 IAM token 对项目 101 触发飞书增量同步 force false
    Then 响应状态码为 200
    And 响应 has_diff 为 true
    And 响应 new_files 数量大于 0
