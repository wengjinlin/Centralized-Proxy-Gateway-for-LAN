# Spec: Monitoring Service

监控与管理服务，负责流量监控、连接状态、日志记录、告警通知和远程管理。

## ADDED Requirements

### Requirement: Traffic Monitoring

系统 SHALL 实时显示各客户端IP的流量统计。

#### Scenario: Real-time traffic display
- **WHEN** 管理员查看流量监控界面
- **THEN** 系统 SHALL 显示各客户端IP的上行/下行流量

#### Scenario: Traffic aggregation by period
- **WHEN** 管理员请求按时间周期汇总流量
- **THEN** 系统 SHALL 提供按天/周/月汇总的流量统计数据

#### Scenario: Top traffic clients
- **WHEN** 管理员查看流量排行
- **THEN** 系统 SHALL 显示流量使用量最高的客户端列表

### Requirement: Connection Status

系统 SHALL 显示当前活跃连接的详细信息。

#### Scenario: Active connections list
- **WHEN** 管理员查看连接状态
- **THEN** 系统 SHALL 显示当前所有活跃连接的列表

#### Scenario: Connection details
- **WHEN** 管理员查看连接详情
- **THEN** 系统 SHALL 显示源IP、目标域名/IP、代理节点、连接时长等信息

#### Scenario: Connection count display
- **WHEN** 管理员查看仪表盘
- **THEN** 系统 SHALL 显示当前总连接数和剩余可用连接槽

### Requirement: Logging

系统 SHALL 记录代理访问日志，支持不同日志级别。

#### Scenario: Log levels
- **WHEN** 配置日志级别（ERROR/WARN/INFO/DEBUG）
- **THEN** 系统 SHALL 仅记录该级别及以上严重程度的日志

#### Scenario: Connection log
- **WHEN** 客户端建立或断开代理连接
- **THEN** 系统 SHALL 在INFO级别记录连接事件

#### Scenario: Error logging
- **WHEN** 代理请求失败或发生异常
- **THEN** 系统 SHALL 在ERROR级别记录错误详情

#### Scenario: Log rotation
- **WHEN** 日志文件达到配置的大小上限
- **THEN** 系统 SHALL 自动轮转日志文件，保留历史日志

### Requirement: Alert Notifications

系统 SHALL 在异常情况下发送告警通知。

#### Scenario: Service down alert
- **WHEN** 代理服务异常停止或崩溃
- **THEN** 系统 SHALL 发送告警通知给管理员

#### Scenario: Node unavailable alert
- **WHEN** 所有代理节点不可用
- **THEN** 系统 SHALL 发送告警通知给管理员

#### Scenario: Traffic limit alert
- **WHEN** 某客户端流量超过配置的配额
- **THEN** 系统 SHALL 发送告警通知给管理员

#### Scenario: Notification channels
- **WHEN** 发送告警
- **THEN** 系统 SHALL 支持通过配置的渠道发送（邮件/Webhook/即时消息）

### Requirement: Remote Management API

系统 SHALL 提供远程管理API供管理员操作。

#### Scenario: Update subscription via API
- **WHEN** 管理员调用订阅更新API
- **THEN** 系统 SHALL 立即触发订阅更新

#### Scenario: Restart service via API
- **WHEN** 管理员调用服务重启API
- **THEN** 系统 SHALL 重启代理服务

#### Scenario: Modify config via API
- **WHEN** 管理员调用配置修改API
- **THEN** 系统 SHALL 更新配置并应用变更

#### Scenario: API authentication
- **WHEN** 调用管理API
- **THEN** 系统 SHALL 验证请求中的认证凭据（API Key或Token）

### Requirement: Web Management Interface

系统 MAY 提供Web管理界面（可选功能）。

#### Scenario: Dashboard access
- **WHEN** 管理员通过浏览器访问管理界面
- **THEN** 系统 SHALL 显示包含服务状态、流量、连接数的仪表盘

#### Scenario: Config editing
- **WHEN** 管理员在Web界面修改配置
- **THEN** 系统 SHALL 保存配置并应用变更

#### Scenario: Web interface security
- **WHEN** 访问Web管理界面
- **THEN** 系统 SHALL 要求身份认证并仅允许内网访问
