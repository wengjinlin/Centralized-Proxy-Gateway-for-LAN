# Design: Centralized Proxy Gateway

## Context

局域网内多台设备需要共享一个代理订阅访问境外网络。当前痛点包括：
- 订阅地址不允许多设备同时使用
- 每台设备需单独配置和维护代理客户端
- 分流规则各设备独立配置，维护成本高

本项目构建一个部署在Linux服务器上的集中式代理网关，其他设备只需一次配置即可永久使用。

**约束条件：**
- 仅限局域网内使用，不暴露到公网
- 代理订阅URL由用户提供
- 目标平台：Linux服务器（网关）+ Windows/macOS客户端

## Goals / Non-Goals

**Goals:**
- 实现SOCKS5和HTTP代理协议监听，供局域网设备连接
- 实现智能分流：国内流量直连，境外流量走代理
- 提供PAC文件自动配置支持
- 支持订阅自动更新和节点自动切换
- 提供基础的流量监控和管理功能

**Non-Goals:**
- 不支持跨子网或远程访问
- 不提供代理订阅服务本身
- 不修改客户端设备操作系统底层
- 不实现复杂的负载均衡（后续可扩展）

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Proxy Gateway Server                          │
├─────────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌────────────┐ │
│  │   Proxy     │  │   Routing   │  │   Client    │  │ Monitoring │ │
│  │   Gateway   │  │   Rules     │  │   Config    │  │  Service   │ │
│  │   Service   │  │   Service   │  │   Service   │  │            │ │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └─────┬──────┘ │
│         │                │                │                │        │
│  ┌──────┴────────────────┴────────────────┴────────────────┴──────┐ │
│  │                      Core Engine (Async I/O)                    │ │
│  └─────────────────────────────────────────────────────────────────┘ │
│         │                                                            │
│  ┌──────┴──────┐                                                     │
│  │   Config    │                                                     │
│  │   Manager   │                                                     │
│  └─────────────┘                                                     │
└─────────────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────┐
│  Proxy Nodes    │
│  (via Sub URL)  │
└─────────────────┘
```

## Decisions

### D1: Programming Language - Python 3.11+

**Choice:** Python 3.11+ with asyncio

**Rationale:**
- 开发效率高，生态丰富
- asyncio 提供良好的异步I/O支持，适合代理转发场景
- 便于集成第三方库（DNS解析、HTTP服务等）
- 部署简单，无需编译

**Alternatives Considered:**
- Go: 性能更好，但开发周期更长，团队不熟悉
- Rust: 性能最佳，但学习曲线陡峭，不适合快速迭代

### D2: Proxy Core - Integration vs Implementation

**Choice:** 集成现有代理核心（Clash/sing-box）作为后端

**Rationale:**
- 避免重复造轮子，代理协议实现复杂
- Clash/sing-box 已成熟稳定，支持多种协议
- 本系统专注于网关管理和分流规则

**Implementation:**
- 通过 subprocess 或 API 与代理核心通信
- 本系统实现SOCKS5/HTTP前端，转发到代理核心
- 或直接使用代理核心的mixed端口

**Alternatives Considered:**
- 纯Python实现代理协议：工作量大，维护成本高
- 使用tornado/twisted：功能有限，不支持新协议

### D3: Rule Storage - File-based (YAML)

**Choice:** YAML文件存储配置和规则

**Rationale:**
- 人类可读，便于手动编辑和版本控制
- 支持注释，便于理解配置含义
- Python原生支持（PyYAML）

**Structure:**
```
config/
├── config.yaml          # 主配置
├── rules/
│   ├── domestic-ip.yaml # 国内IP段
│   ├── domestic-domain.yaml # 国内域名
│   └── custom.yaml      # 自定义规则
└── subscriptions/
    └── nodes.yaml       # 订阅节点缓存
```

**Alternatives Considered:**
- SQLite: 查询效率高，但不便手动编辑
- JSON: 不支持注释

### D4: DNS Resolution - DoH with Remote DNS

**Choice:** 使用DoH (DNS over HTTPS) 配合远端DNS服务器

**Rationale:**
- 防止DNS污染
- 加密DNS查询，提高隐私性
- 可选择可信DNS服务（如Cloudflare、Google）

**Implementation:**
- 境外域名：通过代理使用远端DoH解析
- 国内域名：使用本地DNS或国内DoH（如阿里DNS）

### D5: API Framework - FastAPI

**Choice:** FastAPI 作为管理API和Web界面后端

**Rationale:**
- 高性能异步框架
- 自动生成OpenAPI文档
- 内置数据验证（Pydantic）
- 类型提示友好

### D6: Frontend - Simple HTML + Vanilla JS (Optional)

**Choice:** 简单的HTML + Vanilla JS 实现Web管理界面

**Rationale:**
- 功能简单，无需复杂前端框架
- 减少依赖和构建复杂度
- 可后续升级到Vue/React

## Module Design

### 1. Proxy Gateway Service

```python
# 核心模块结构
proxy_gateway/
├── __init__.py
├── server.py           # 代理服务器主入口
├── protocols/
│   ├── socks5.py       # SOCKS5协议实现
│   └── http_proxy.py   # HTTP代理实现
├── subscription/
│   ├── fetcher.py      # 订阅获取
│   ├── parser.py       # 订阅解析
│   └── scheduler.py    # 定时更新
├── node_selector/
│   ├── base.py         # 选择器基类
│   ├── manual.py       # 手动选择
│   └── auto.py         # 自动选择（延迟最低）
└── access_control/
    ├── ip_filter.py    # IP白名单/黑名单
    └── auth.py         # 用户名密码认证
```

### 2. Routing Rules Service

```python
routing_rules/
├── __init__.py
├── matcher.py          # 规则匹配引擎
├── loaders/
│   ├── domain.py       # 域名规则加载
│   ├── ip_cidr.py      # IP段规则加载
│   └── custom.py       # 自定义规则加载
├── dns/
│   ├── resolver.py     # DNS解析器
│   └── cache.py        # DNS缓存
└── hot_reload.py       # 规则热更新
```

### 3. Client Config Service

```python
client_config/
├── __init__.py
├── pac_generator.py    # PAC文件生成
├── static/             # 静态文件（配置指南）
│   ├── windows.md
│   ├── macos.md
│   └── browser.md
└── status_api.py       # 状态查询API
```

### 4. Monitoring Service

```python
monitoring/
├── __init__.py
├── traffic.py          # 流量统计
├── connections.py      # 连接状态
├── logging_config.py   # 日志配置
├── alerts/
│   ├── base.py         # 告警基类
│   ├── email.py        # 邮件告警
│   └── webhook.py      # Webhook告警
└── api/
    ├── routes.py       # 管理API路由
    └── web/            # Web界面
```

## Data Flow

```
客户端请求
    │
    ▼
┌─────────────────┐
│ SOCKS5/HTTP     │  1. 接收代理请求
│ 代理监听端口     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ DNS解析         │  2. 解析目标域名
│ (DoH + 缓存)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ 规则匹配        │  3. 判断直连还是代理
│ (域名/IP规则)   │
└────────┬────────┘
         │
    ┌────┴────┐
    │         │
    ▼         ▼
 直连      代理转发
    │         │
    │         ▼
    │    ┌─────────────┐
    │    │ 节点选择     │  4. 选择代理节点
    │    └──────┬──────┘
    │           │
    │           ▼
    │    ┌─────────────┐
    │    │ 代理核心     │  5. 转发到境外节点
    │    │ (Clash等)   │
    │    └──────┬──────┘
    │           │
    └─────┬─────┘
          │
          ▼
      目标服务器
```

## Configuration Schema

```yaml
# config.yaml
server:
  socks5_port: 1080
  http_port: 8080
  api_port: 9090
  bind_address: "0.0.0.0"  # 局域网监听

subscription:
  url: "https://example.com/subscribe"
  update_interval: 24  # hours
  auto_update: true

proxy:
  mode: "auto"  # manual | auto
  default_node: null  # manual模式下的默认节点
  max_connections: 200

access_control:
  enabled: false
  whitelist: []  # ["192.168.1.10", "192.168.1.20"]
  blacklist: []
  auth:
    enabled: false
    username: null
    password: null

routing:
  proxy_dns: true  # 代理域名使用远端DNS
  dns_servers:
    remote: "https://dns.google/dns-query"
    domestic: "https://dns.alidns.com/dns-query"
  rule_update_interval: 168  # hours (weekly)

monitoring:
  enabled: true
  log_level: "INFO"  # DEBUG | INFO | WARN | ERROR
  log_file: "/var/log/proxy-gateway/app.log"
  traffic_stats: true
  alerts:
    enabled: false
    email:
      smtp_server: null
      recipient: null
    webhook:
      url: null
```

## Risks / Trade-offs

| 风险/权衡 | 影响 | 缓解措施 |
|----------|------|---------|
| 代理核心依赖 | 依赖外部程序，可能存在兼容性问题 | 支持多种代理核心后端（Clash、sing-box），提供切换选项 |
| 规则库过时 | 国内网站误走代理 | 定期自动更新规则，提供手动更新接口 |
| 单点故障 | 网关宕机导致所有设备无法代理 | 部署监控告警，文档说明国内访问不受影响 |
| 性能瓶颈 | 高并发时可能延迟增加 | 使用asyncio异步I/O，连接池复用，性能测试验证 |
| 订阅限制 | 订阅可能有流量/设备限制 | 流量统计和配额告警，避免滥用 |

## Migration Plan

### Phase 1: Core Infrastructure (Week 1-2)
1. 搭建项目结构，配置管理模块
2. 实现SOCKS5/HTTP代理监听
3. 集成代理核心（Clash）

### Phase 2: Routing & Rules (Week 2-3)
1. 实现域名/IP规则匹配
2. 实现DNS防污染
3. 规则热更新机制

### Phase 3: Client Services (Week 3-4)
1. PAC文件生成
2. 配置指南文档
3. 状态API

### Phase 4: Monitoring (Week 4-5)
1. 流量统计
2. 日志系统
3. 管理API和Web界面

### Rollback Strategy
- 所有配置文件版本控制
- 代理核心独立运行，本系统崩溃不影响核心功能
- 提供systemd服务配置，支持自动重启

## Open Questions

1. **代理核心选择**: 优先支持Clash还是sing-box？建议先支持Clash，社区更活跃。
2. **Web界面复杂度**: 是否需要用户认证？建议初期简化，后续按需添加。
3. **PAC更新机制**: 客户端PAC缓存时间设置？建议通过HTTP缓存头控制。
