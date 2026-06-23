Feature: 飞书文档同步
  Gateway 提供飞书链接预览与同步 API。

  Scenario: 非法飞书链接预览返回 422
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回管理员用户
    When 用户使用有效 IAM token 预览飞书链接 "https://example.com/not-feishu"
    Then 响应状态码为 422

  Scenario: 卡死的 syncing 链接在读状态时自愈为 idle
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回普通用户及 joinedProjects
    And 项目 102 存在 sync_status 卡在 syncing 但文件已全部落盘的飞书链接
    When 用户使用有效 IAM token 请求项目 102 的飞书同步状态
    Then 响应状态码为 200
    And 响应飞书链接 sync_status 为 "idle"
