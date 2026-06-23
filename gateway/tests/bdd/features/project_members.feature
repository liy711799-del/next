Feature: 项目成员管理
  Gateway 代理 IAM 成员搜索与增删。

  Scenario: 搜索租户成员
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回管理员用户
    And IAM members list 返回候选人
    When 用户使用有效 IAM token 搜索租户 "tenant-1" 成员 keyword "ali"
    Then 响应状态码为 200
    And 响应 items 非空

  Scenario: 未登录搜索成员返回 401
    Given Gateway 运行在 prod 模式
    When 无 token 搜索租户 "tenant-1" 成员
    Then 响应状态码为 401
