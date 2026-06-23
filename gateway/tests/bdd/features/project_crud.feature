Feature: IAM 项目 CRUD
  Gateway 在 prod 模式下通过 IAM 管理项目。

  Scenario: prod 模式无 token 创建项目返回 401
    Given Gateway 运行在 prod 模式
    When 无 token 创建项目 "测试项目"
    Then 响应状态码为 401
