Feature: 旅程A - 建项飞书 API 链
  新建项目流程中的飞书预览与加链 API。

  Scenario: 合法飞书链接预览成功
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回管理员用户
    And 飞书 prescan 返回可同步文件列表
    When 用户使用有效 IAM token 预览飞书链接 "https://x.feishu.cn/wiki/abc"
    Then 响应状态码为 200

  Scenario: 已加入项目可添加飞书链接
    Given Gateway 运行在 prod 模式
    And IAM members detail 返回普通用户及 joinedProjects
    And 飞书 prescan 返回可同步文件列表
    When 用户使用有效 IAM token 为项目 101 添加飞书链接 "https://x.feishu.cn/wiki/abc"
    Then 响应状态码为 200
    And 响应包含 link_id
