# Spec: Routing Rules

规则管理与分流服务，负责域名/IP分流、自定义规则管理和DNS防污染。

## ADDED Requirements

### Requirement: Domain-based Routing

系统 SHALL 根据域名规则决定流量是直连还是走代理。

#### Scenario: Domestic domain direct connect
- **WHEN** 请求的域名在大陆域名列表中（如 .cn、百度、淘宝等）
- **THEN** 系统 SHALL 直接连接目标服务器，不走代理

#### Scenario: Foreign domain via proxy
- **WHEN** 请求的域名在GFWList或境外域名列表中
- **THEN** 系统 SHALL 通过代理节点转发请求

#### Scenario: Unknown domain default behavior
- **WHEN** 请求的域名不在任何规则列表中
- **THEN** 系统 SHALL 根据配置的默认策略处理（默认走代理）

### Requirement: IP-based Routing

系统 SHALL 支持基于国内IP地址段（CIDR）的路由规则。

#### Scenario: Domestic IP direct connect
- **WHEN** 目标IP属于国内IP段（中国CIDR列表）
- **THEN** 系统 SHALL 直接连接，不走代理

#### Scenario: Foreign IP via proxy
- **WHEN** 目标IP不属于国内IP段
- **THEN** 系统 SHALL 通过代理节点转发请求

### Requirement: Custom Rules

系统 SHALL 允许管理员添加自定义分流规则。

#### Scenario: Add custom proxy rule
- **WHEN** 管理员添加自定义规则指定某域名走代理
- **THEN** 该域名 SHALL 强制通过代理访问，覆盖默认规则

#### Scenario: Add custom direct rule
- **WHEN** 管理员添加自定义规则指定某域名直连
- **THEN** 该域名 SHALL 直接访问，不走代理

#### Scenario: Wildcard rule matching
- **WHEN** 自定义规则包含通配符（如 *.example.com）
- **THEN** 系统 SHALL 匹配所有符合通配符模式的域名

#### Scenario: Regex rule matching
- **WHEN** 自定义规则使用正则表达式
- **THEN** 系统 SHALL 按正则表达式匹配目标域名

### Requirement: Rule Hot Reload

系统 SHALL 支持规则热更新，修改规则后无需重启服务。

#### Scenario: Rule file modified
- **WHEN** 规则配置文件被修改保存
- **THEN** 系统 SHALL 自动检测变更并重新加载规则

#### Scenario: Rule reload without connection drop
- **WHEN** 规则热更新执行中
- **THEN** 现有连接 SHALL 不受影响继续正常工作

### Requirement: DNS Anti-pollution

系统 SHALL 对代理域名使用远端DNS解析，避免DNS污染。

#### Scenario: Proxy domain DNS resolution
- **WHEN** 需要代理的域名进行DNS解析
- **THEN** 系统 SHALL 通过代理节点或远端DNS服务器解析

#### Scenario: Domestic domain DNS resolution
- **WHEN** 国内域名进行DNS解析
- **THEN** 系统 SHALL 使用本地DNS服务器解析

#### Scenario: DNS cache
- **WHEN** DNS解析完成
- **THEN** 系统 SHALL 缓存解析结果以减少重复查询

### Requirement: Rule List Updates

系统 SHALL 支持定期更新规则列表（国内IP段、域名列表等）。

#### Scenario: Auto update rule lists
- **WHEN** 到达规则更新间隔（默认每周）
- **THEN** 系统 SHALL 从配置的源更新规则列表

#### Scenario: Rule update failure handling
- **WHEN** 规则更新失败
- **THEN** 系统 SHALL 继续使用现有规则并在日志中记录警告
