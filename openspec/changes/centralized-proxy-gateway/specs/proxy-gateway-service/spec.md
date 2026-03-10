# Spec: Proxy Gateway Service

代理网关核心服务，负责订阅管理、代理协议监听、节点选择和访问控制。

## ADDED Requirements

### Requirement: Subscription Management

系统 SHALL 支持从指定 URL 获取代理订阅，并定期自动更新节点列表。

#### Scenario: Initial subscription fetch
- **WHEN** 系统首次启动或订阅URL被配置
- **THEN** 系统 SHALL 从订阅URL获取节点列表并解析存储

#### Scenario: Scheduled subscription update
- **WHEN** 到达配置的更新间隔时间（默认24小时）
- **THEN** 系统 SHALL 自动获取最新订阅并更新节点列表

#### Scenario: Subscription update failure
- **WHEN** 订阅更新失败（网络错误、URL无效等）
- **THEN** 系统 SHALL 继续使用现有节点列表，并在日志中记录警告

### Requirement: Proxy Protocol Support

系统 SHALL 同时支持 SOCKS5 和 HTTP 代理协议，监听局域网 IP 地址。

#### Scenario: SOCKS5 proxy listening
- **WHEN** 系统启动完成
- **THEN** 系统 SHALL 在配置的端口（默认1080）监听 SOCKS5 代理请求

#### Scenario: HTTP proxy listening
- **WHEN** 系统启动完成
- **THEN** 系统 SHALL 在配置的端口（默认8080）监听 HTTP 代理请求

#### Scenario: LAN client connection
- **WHEN** 局域网内设备连接到代理端口
- **THEN** 系统 SHALL 接受连接并转发代理请求

### Requirement: Node Selection Strategy

系统 SHALL 支持手动指定默认节点或自动选择最优节点。

#### Scenario: Manual node selection
- **WHEN** 管理员在配置中指定默认节点
- **THEN** 系统 SHALL 使用该节点作为默认代理出口

#### Scenario: Auto latency-based selection
- **WHEN** 配置为自动选择模式
- **THEN** 系统 SHALL 选择延迟最低的可用节点

#### Scenario: Automatic failover
- **WHEN** 当前节点不可用（连接失败、超时）
- **THEN** 系统 SHALL 自动切换到下一个可用节点

### Requirement: Connection Limits

系统 SHALL 支持配置最大并发连接数，防止资源耗尽。

#### Scenario: Enforce connection limit
- **WHEN** 并发连接数达到配置上限
- **THEN** 系统 SHALL 拒绝新连接并返回错误

#### Scenario: Connection released
- **WHEN** 现有连接关闭
- **THEN** 系统 SHALL 释放连接槽位允许新连接

### Requirement: Access Control

系统 SHALL 支持基于 IP 或 MAC 地址的访问控制。

#### Scenario: IP whitelist enforcement
- **WHEN** 配置了IP白名单
- **THEN** 系统 SHALL 仅允许白名单内IP的连接请求

#### Scenario: IP blacklist enforcement
- **WHEN** 配置了IP黑名单
- **THEN** 系统 SHALL 拒绝黑名单内IP的连接请求

#### Scenario: No access control
- **WHEN** 未配置任何访问控制规则
- **THEN** 系统 SHALL 允许所有局域网IP连接

### Requirement: Authentication

系统 MAY 支持用户名/密码认证（可选功能）。

#### Scenario: Authentication required
- **WHEN** 启用了认证功能
- **THEN** 系统 SHALL 要求客户端提供有效的用户名和密码

#### Scenario: Authentication failed
- **WHEN** 客户端提供的凭据无效
- **THEN** 系统 SHALL 拒绝连接并返回认证失败错误
