Feature: 项目列表性能优化
  非租户管理员拉项目列表时，应使用 members/detail.joinedProjects，避免 N+1 查询。

  Scenario: 非管理员项目列表使用 joinedProjects
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回普通用户及 joinedProjects
    When 用户使用有效 IAM token 获取项目列表
    Then 响应状态码为 200
    And 响应项目列表包含 "项目A"
    And IAM 未调用 projects/list
    And IAM 未调用 projects/members/list
