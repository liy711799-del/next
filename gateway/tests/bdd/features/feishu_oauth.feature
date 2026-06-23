Feature: 飞书 OAuth 登录
  Gateway 代理 IAM 飞书授权 URL。

  Scenario: 获取飞书授权 URL
    Given IAM oauth login 返回 authorizeUrl
    When 请求飞书登录 tenantId "tenant-1" callbackUrl "http://localhost/login/callback"
    Then 响应状态码为 200
    And 响应包含 authorize_url

  Scenario: IAM 不可达返回 502
    Given IAM oauth 服务不可达
    When 请求飞书登录 tenantId "tenant-1" callbackUrl "http://localhost/login/callback"
    Then 响应状态码为 502
