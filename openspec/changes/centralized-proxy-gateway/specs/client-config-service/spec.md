# Spec: Client Config Service

客户端代理配置服务，负责代理地址发布、PAC文件生成和配置指引。

## ADDED Requirements

### Requirement: Proxy Address Publication

系统 SHALL 提供固定的内网代理地址供客户端配置使用。

#### Scenario: SOCKS5 address format
- **WHEN** 客户端需要配置SOCKS5代理
- **THEN** 系统 SHALL 提供格式为 `socks5://<网关IP>:1080` 的地址

#### Scenario: HTTP address format
- **WHEN** 客户端需要配置HTTP代理
- **THEN** 系统 SHALL 提供格式为 `http://<网关IP>:8080` 的地址

#### Scenario: Address documentation
- **WHEN** 管理员或用户查看配置信息
- **THEN** 系统 SHALL 在管理界面或文档中显示当前代理地址

### Requirement: PAC Auto Configuration

系统 SHALL 生成PAC文件供客户端自动获取代理配置。

#### Scenario: PAC file generation
- **WHEN** 系统启动或规则更新
- **THEN** 系统 SHALL 根据当前分流规则生成PAC文件

#### Scenario: PAC URL access
- **WHEN** 客户端通过HTTP访问PAC文件URL（如 `http://网关IP/pac`）
- **THEN** 系统 SHALL 返回有效的PAC文件内容

#### Scenario: PAC rule consistency
- **WHEN** PAC文件被请求
- **THEN** 其中的代理规则 SHALL 与系统当前分流规则保持一致

#### Scenario: PAC file MIME type
- **WHEN** 返回PAC文件
- **THEN** HTTP响应 SHALL 使用正确的Content-Type: `application/x-ns-proxy-autoconfig`

### Requirement: Configuration Guide Documentation

系统 SHALL 提供针对各平台的详细配置指南。

#### Scenario: Windows system proxy guide
- **WHEN** 用户需要配置Windows系统代理
- **THEN** 系统 SHALL 提供包含步骤截图的详细配置指南

#### Scenario: macOS system proxy guide
- **WHEN** 用户需要配置macOS系统代理
- **THEN** 系统 SHALL 提供包含步骤截图的详细配置指南

#### Scenario: Browser proxy plugin guide
- **WHEN** 用户需要配置浏览器代理插件（如SwitchyOmega）
- **THEN** 系统 SHALL 提供主流浏览器的插件配置指南

#### Scenario: Terminal proxy guide
- **WHEN** 用户需要在终端中配置代理环境变量
- **THEN** 系统 SHALL 提供设置 `http_proxy`、`https_proxy`、`all_proxy` 环境变量的指南

### Requirement: Proxy Status Endpoint

系统 SHALL 提供代理状态查询接口。

#### Scenario: Health check endpoint
- **WHEN** 客户端访问健康检查URL（如 `http://网关IP/health`）
- **THEN** 系统 SHALL 返回代理服务运行状态

#### Scenario: Status response format
- **WHEN** 状态查询成功
- **THEN** 系统 SHALL 返回JSON格式状态信息，包含服务是否正常、当前节点等
