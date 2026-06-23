Feature: 旅程D - 非管理员项目访问
  非租户管理员只能访问 joinedProjects 中的项目。

  Scenario: 未加入项目访问飞书状态返回 403
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回普通用户及 joinedProjects
    When 用户使用有效 IAM token 请求项目 999 的飞书同步状态
    Then 响应状态码为 403
