Feature: IAM 账密登录
  Gateway 在 prod 模式下代理 IAM 登录。

  Scenario: 正确租户和账密登录成功
    Given IAM 登录接口返回有效 token
    When 用户使用租户 "tenant-1" 账密 "alice" "secret" 登录
    Then 响应状态码为 200
    And 响应包含 access_token
    And 响应 user 包含 tenant_id "tenant-1"

  Scenario: 密码错误返回 401
    Given IAM 登录接口返回 401
    When 用户使用租户 "tenant-1" 账密 "alice" "wrong" 登录
    Then 响应状态码为 401

  Scenario: IAM 不可达返回 502
    Given IAM 服务不可达
    When 用户使用租户 "tenant-1" 账密 "alice" "secret" 登录
    Then 响应状态码为 502

  Scenario: 携带有效 token 访问 me
    Given IAM members detail 返回管理员用户
    When 用户使用有效 IAM token 访问 /api/auth/me
    Then 响应状态码为 200
    And 响应包含 tenant_id "tenant-1"
