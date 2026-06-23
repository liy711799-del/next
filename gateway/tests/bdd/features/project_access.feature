Feature: 项目内 API 鉴权优化
  非租户管理员访问已加入项目时，应通过 members/detail.joinedProjects 鉴权，不调用 projects/members/list。

  Scenario: 非管理员访问已加入项目的飞书状态不调用 members/list
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回普通用户及 joinedProjects
    When 用户使用有效 IAM token 请求项目 101 的飞书同步状态
    Then 响应状态码为 200
    And IAM 未调用 projects/members/list
