Feature: 旅程C - 登录态 API
  账密登录后 access_token 与 /me 均可用于后续鉴权（SSE 前端另测）。

  Scenario: 账密登录后可访问 me
    Given Gateway 运行在 prod 模式
    And IAM 登录接口返回有效 token
    And IAM members detail 返回管理员用户
    When 用户使用租户 "tenant-1" 账密 "alice" "secret" 登录
    Then 响应状态码为 200
    And 响应包含 access_token
