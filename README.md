# Proxy Gateway

局域网集中代理网关系统 - 为局域网内多台设备提供统一的代理服务。

## 功能特性

- **双协议支持**: SOCKS5 和 HTTP 代理协议
- **智能分流**: 国内流量直连，境外流量走代理
- **订阅管理**: 自动获取和更新代理节点
- **节点选择**: 支持手动指定或自动选择最优节点
- **访问控制**: IP 白名单/黑名单，用户认证
- **流量监控**: 实时流量统计，历史记录
- **PAC 配置**: 自动生成 PAC 文件
- **Web 管理**: RESTful API 和 Web 界面

## 快速开始

### 安装

```bash
# 克隆仓库
git clone https://github.com/your-repo/proxy-gateway.git
cd proxy-gateway

# 安装依赖
pip install -e .

# 或使用 pip 安装
pip install proxy-gateway
```

### 配置

1. 复制配置模板:

```bash
cp config/config.yaml.example config/config.yaml
```

2. 编辑配置文件，设置订阅地址:

```yaml
subscription:
  url: "https://your-subscription-url"
```

### 运行

```bash
# 直接运行
proxy-gateway

# 或指定配置文件
proxy-gateway -c /path/to/config.yaml

# 或使用环境变量
PROXY_GATEWAY_CONFIG=/path/to/config.yaml proxy-gateway
```

## 配置说明

### 服务器配置

```yaml
server:
  socks5_port: 1080      # SOCKS5 代理端口
  http_port: 8080        # HTTP 代理端口
  api_port: 9090         # 管理 API 端口
  bind_address: "0.0.0.0" # 监听地址
```

### 订阅配置

```yaml
subscription:
  url: ""                # 代理订阅 URL
  update_interval: 24    # 更新间隔（小时）
  auto_update: true      # 自动更新
```

### 代理配置

```yaml
proxy:
  mode: "auto"           # auto 或 manual
  default_node: null     # manual 模式下的默认节点
  max_connections: 200   # 最大并发连接
```

### 访问控制

```yaml
access_control:
  enabled: false
  whitelist: []          # IP 白名单
  blacklist: []          # IP 黑名单
  auth:
    enabled: false
    username: null
    password: null
```

### DNS 配置

```yaml
routing:
  proxy_dns: true        # 代理域名使用远端 DNS
  dns_servers:
    remote: "https://dns.google/dns-query"
    domestic: "https://dns.alidns.com/dns-query"
```

## 客户端配置

### Windows

1. 打开 **设置** > **网络和 Internet** > **代理**
2. 在 **手动设置代理** 中开启 **使用代理服务器**
3. 地址: `网关IP`，端口: `8080`
4. 保存设置

### macOS

1. 打开 **系统偏好设置** > **网络**
2. 选择当前网络，点击 **高级**
3. 切换到 **代理** 标签
4. 勾选 **网页代理 (HTTP)** 和 **安全网页代理 (HTTPS)**
5. 填入网关IP和端口
6. 点击 **好** 保存

### 浏览器 (PAC 自动配置)

1. 在浏览器代理设置中选择 **自动代理配置**
2. URL 填入: `http://网关IP:9090/pac`
3. 保存设置

### 终端

```bash
# 设置环境变量
export http_proxy="http://网关IP:8080"
export https_proxy="http://网关IP:8080"
export all_proxy="socks5://网关IP:1080"

# 或添加到 ~/.bashrc 或 ~/.zshrc
```

## API 文档

启动服务后访问:
- Swagger UI: `http://网关IP:9090/docs`
- ReDoc: `http://网关IP:9090/redoc`

### 主要端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/api/status` | GET | 服务状态 |
| `/api/nodes` | GET | 节点列表 |
| `/api/traffic` | GET | 流量统计 |
| `/api/connections` | GET | 活跃连接 |
| `/pac` | GET | PAC 文件 |

## 环境变量

| 变量 | 描述 |
|------|------|
| `PROXY_GATEWAY_CONFIG` | 配置文件路径 |
| `PROXY_GATEWAY_SOCKS5_PORT` | SOCKS5 端口 |
| `PROXY_GATEWAY_HTTP_PORT` | HTTP 端口 |
| `PROXY_GATEWAY_API_PORT` | API 端口 |
| `PROXY_GATEWAY_LOG_LEVEL` | 日志级别 |
| `PROXY_GATEWAY_MAX_CONNECTIONS` | 最大连接数 |

## 系统服务 (Linux)

创建 systemd 服务:

```bash
sudo cp deploy/proxy-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable proxy-gateway
sudo systemctl start proxy-gateway
```

## Docker

```bash
# 构建镜像
docker build -t proxy-gateway .

# 运行容器
docker run -d \
  --name proxy-gateway \
  -p 1080:1080 \
  -p 8080:8080 \
  -p 9090:9090 \
  -v $(pwd)/config:/app/config \
  proxy-gateway
```

## 故障排查

### 代理无法连接

1. 检查服务是否运行: `curl http://localhost:9090/health`
2. 检查防火墙设置
3. 检查端口是否被占用

### 无法访问境外网站

1. 检查订阅是否更新: `curl http://localhost:9090/api/subscription`
2. 检查节点是否可用: `curl http://localhost:9090/api/nodes`
3. 检查分流规则是否正确

### 国内网站访问慢

1. 检查分流规则，确保国内域名在直连列表
2. 检查 DNS 配置，国内域名应使用国内 DNS

## 开发

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行测试
pytest

# 代码格式化
black src/
isort src/

# 类型检查
mypy src/
```

## 许可证

MIT License
