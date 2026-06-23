Feature: 鉴权模式开关
  APP_ENV 控制是否强制 JWT 鉴权。

  Scenario: dev 模式无 token 可访问受保护接口
    Given Gateway 运行在 dev 模式
    When 无 token 访问 /api/auth/me
    Then 响应状态码为 200

  Scenario: prod 模式无 token 返回 401
    Given Gateway 运行在 prod 模式
    When 无 token 访问 /api/auth/me
    Then 响应状态码为 401

  Scenario: prod 模式有效 token 返回 200
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回管理员用户
    When 用户使用有效 IAM token 访问 /api/auth/me
    Then 响应状态码为 200
