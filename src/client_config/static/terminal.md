# 终端代理配置指南

本指南介绍如何在各种终端环境中配置代理网关，让命令行工具也能通过代理访问网络。

## 前提条件

- 网关服务器已正常运行
- 网关服务器 IP 地址（例如：`192.168.1.100`）
- 默认端口：
  - HTTP 代理：`8080`
  - SOCKS5 代理：`1080`

---

## 一、环境变量配置（通用方法）

### Linux / macOS (Bash)

编辑 `~/.bashrc` 或 `~/.bash_profile`：

```bash
# 添加以下内容
export http_proxy="http://192.168.1.100:8080"
export https_proxy="http://192.168.1.100:8080"
export all_proxy="socks5://192.168.1.100:1080"
export no_proxy="localhost,127.0.0.1,192.168.*,*.cn"

# 使配置生效
source ~/.bashrc
```

### Linux / macOS (Zsh)

编辑 `~/.zshrc`：

```bash
# 添加以下内容
export http_proxy="http://192.168.1.100:8080"
export https_proxy="http://192.168.1.100:8080"
export all_proxy="socks5://192.168.1.100:1080"
export no_proxy="localhost,127.0.0.1,192.168.*,*.cn"

# 使配置生效
source ~/.zshrc
```

### Windows PowerShell

```powershell
# 临时设置（当前会话）
$env:http_proxy = "http://192.168.1.100:8080"
$env:https_proxy = "http://192.168.1.100:8080"
$env:all_proxy = "socks5://192.168.1.100:1080"

# 永久设置（用户环境变量）
[Environment]::SetEnvironmentVariable("http_proxy", "http://192.168.1.100:8080", "User")
[Environment]::SetEnvironmentVariable("https_proxy", "http://192.168.1.100:8080", "User")
[Environment]::SetEnvironmentVariable("all_proxy", "socks5://192.168.1.100:1080", "User")
```

### Windows CMD

```cmd
# 临时设置
set http_proxy=http://192.168.1.100:8080
set https_proxy=http://192.168.1.100:8080
set all_proxy=socks5://192.168.1.100:1080

# 永久设置
setx http_proxy "http://192.168.1.100:8080"
setx https_proxy "http://192.168.1.100:8080"
setx all_proxy "socks5://192.168.1.100:1080"
```

---

## 二、便捷脚本

### Linux / macOS 代理切换脚本

创建 `~/proxy.sh`：

```bash
#!/bin/bash

# 配置区域
GATEWAY_IP="192.168.1.100"
HTTP_PORT=8080
SOCKS_PORT=1080

# 开启代理
proxy_on() {
    export http_proxy="http://${GATEWAY_IP}:${HTTP_PORT}"
    export https_proxy="http://${GATEWAY_IP}:${HTTP_PORT}"
    export all_proxy="socks5://${GATEWAY_IP}:${SOCKS_PORT}"
    export no_proxy="localhost,127.0.0.1,192.168.*,*.cn"
    echo "✅ 代理已开启: ${GATEWAY_IP}"
    echo "   HTTP: ${http_proxy}"
    echo "   SOCKS: ${all_proxy}"
}

# 关闭代理
proxy_off() {
    unset http_proxy https_proxy all_proxy no_proxy
    echo "❌ 代理已关闭"
}

# 查看状态
proxy_status() {
    if [ -n "$http_proxy" ]; then
        echo "✅ 代理已开启"
        echo "   HTTP: ${http_proxy}"
        echo "   SOCKS: ${all_proxy}"
    else
        echo "❌ 代理未开启"
    fi
}

# 测试代理
proxy_test() {
    echo "测试代理连接..."
    local ip=$(curl -s --connect-timeout 5 -x ${http_proxy} https://ip.sb)
    if [ $? -eq 0 ]; then
        echo "✅ 代理工作正常"
        echo "   出口 IP: ${ip}"
    else
        echo "❌ 代理连接失败"
    fi
}

# 主函数
case "$1" in
    on)     proxy_on ;;
    off)    proxy_off ;;
    status) proxy_status ;;
    test)   proxy_test ;;
    *)
        echo "用法: source ~/proxy.sh {on|off|status|test}"
        echo ""
        echo "命令说明:"
        echo "  on     - 开启代理"
        echo "  off    - 关闭代理"
        echo "  status - 查看状态"
        echo "  test   - 测试连接"
        ;;
esac
```

使用方法：

```bash
# 添加执行权限
chmod +x ~/proxy.sh

# 使用（注意使用 source 或 . 来执行）
source ~/proxy.sh on      # 开启代理
source ~/proxy.sh off     # 关闭代理
source ~/proxy.sh status  # 查看状态
source ~/proxy.sh test    # 测试连接
```

### Windows PowerShell 脚本

创建 `proxy.ps1`：

```powershell
param(
    [Parameter(Position=0)]
    [ValidateSet("on", "off", "status", "test")]
    [string]$Action = "status",

    [string]$GatewayIP = "192.168.1.100"
)

$HTTP_PORT = 8080
$SOCKS_PORT = 1080

function Proxy-On {
    $env:http_proxy = "http://${GatewayIP}:${HTTP_PORT}"
    $env:https_proxy = "http://${GatewayIP}:${HTTP_PORT}"
    $env:all_proxy = "socks5://${GatewayIP}:${SOCKS_PORT}"
    Write-Host "✅ 代理已开启: $GatewayIP" -ForegroundColor Green
    Write-Host "   HTTP: $($env:http_proxy)"
    Write-Host "   SOCKS: $($env:all_proxy)"
}

function Proxy-Off {
    $env:http_proxy = $null
    $env:https_proxy = $null
    $env:all_proxy = $null
    Write-Host "❌ 代理已关闭" -ForegroundColor Yellow
}

function Proxy-Status {
    if ($env:http_proxy) {
        Write-Host "✅ 代理已开启" -ForegroundColor Green
        Write-Host "   HTTP: $($env:http_proxy)"
        Write-Host "   SOCKS: $($env:all_proxy)"
    } else {
        Write-Host "❌ 代理未开启" -ForegroundColor Yellow
    }
}

function Proxy-Test {
    Write-Host "测试代理连接..."
    try {
        $ip = Invoke-RestMethod -Uri "https://ip.sb/json" -TimeoutSec 10
        Write-Host "✅ 代理工作正常" -ForegroundColor Green
        Write-Host "   出口 IP: $($ip.ip) ($($ip.country))"
    } catch {
        Write-Host "❌ 代理连接失败: $_" -ForegroundColor Red
    }
}

switch ($Action) {
    "on"     { Proxy-On }
    "off"    { Proxy-Off }
    "status" { Proxy-Status }
    "test"   { Proxy-Test }
}
```

使用方法：

```powershell
# 开启代理
.\proxy.ps1 on

# 关闭代理
.\proxy.ps1 off

# 查看状态
.\proxy.ps1 status

# 测试连接
.\proxy.ps1 test
```

---

## 三、常用工具代理配置

### Git

```bash
# HTTP/HTTPS 协议代理
git config --global http.proxy http://192.168.1.100:8080
git config --global https.proxy http://192.168.1.100:8080

# SOCKS5 代理（推荐）
git config --global http.proxy socks5://192.168.1.100:1080
git config --global https.proxy socks5://192.168.1.100:1080

# 只对特定域名使用代理
git config --global http.https://github.com.proxy socks5://192.168.1.100:1080

# 取消代理
git config --global --unset http.proxy
git config --global --unset https.proxy

# 查看当前配置
git config --global --list | grep proxy
```

### npm (Node.js)

```bash
# 设置代理
npm config set proxy http://192.168.1.100:8080
npm config set https-proxy http://192.168.1.100:8080

# 使用 SOCKS5（需要额外工具支持）
npm config set proxy socks5://192.168.1.100:1080
npm config set https-proxy socks5://192.168.1.100:1080

# 取消代理
npm config delete proxy
npm config delete https-proxy

# 使用淘宝镜像（国内推荐）
npm config set registry https://registry.npmmirror.com
```

### yarn

```bash
# 设置代理
yarn config set proxy http://192.168.1.100:8080
yarn config set https-proxy http://192.168.1.100:8080

# 取消代理
yarn config delete proxy
yarn config delete https-proxy
```

### pip (Python)

创建或编辑 `~/.pip/pip.conf` (Linux/macOS) 或 `%APPDATA%\pip\pip.ini` (Windows)：

```ini
[global]
proxy = http://192.168.1.100:8080
trusted-host = pypi.org
               pypi.python.org
               files.pythonhosted.org

# 使用国内镜像（推荐）
index-url = https://pypi.tuna.tsinghua.edu.cn/simple
```

命令行方式：

```bash
# 临时使用代理
pip install package_name --proxy http://192.168.1.100:8080
```

### conda

编辑 `~/.condarc`：

```yaml
proxy_servers:
  http: http://192.168.1.100:8080
  https: http://192.168.1.100:8080
```

### curl

```bash
# 临时使用代理
curl -x http://192.168.1.100:8080 https://www.google.com
curl -x socks5://192.168.1.100:1080 https://www.google.com

# 配置文件 (~/.curlrc)
echo "proxy = http://192.168.1.100:8080" >> ~/.curlrc

# 使用环境变量（推荐）
export http_proxy="http://192.168.1.100:8080"
curl https://www.google.com
```

### wget

```bash
# 临时使用代理
wget -e use_proxy=yes -e http_proxy=192.168.1.100:8080 https://www.google.com

# 配置文件 (~/.wgetrc)
echo "use_proxy = on" >> ~/.wgetrc
echo "http_proxy = http://192.168.1.100:8080" >> ~/.wgetrc
echo "https_proxy = http://192.168.1.100:8080" >> ~/.wgetrc
```

### SSH

通过代理连接远程服务器：

```bash
# 使用 ProxyCommand
ssh -o ProxyCommand="nc -X 5 -x 192.168.1.100:1080 %h %p" user@remote.host

# 配置文件 (~/.ssh/config)
Host github.com
    HostName github.com
    User git
    ProxyCommand nc -X 5 -x 192.168.1.100:1080 %h %p
```

### Docker

配置 Docker 守护进程：

编辑 `/etc/docker/daemon.json`：

```json
{
  "proxies": {
    "default": {
      "httpProxy": "http://192.168.1.100:8080",
      "httpsProxy": "http://192.168.1.100:8080",
      "noProxy": "localhost,127.0.0.1,192.168.*"
    }
  }
}
```

重启 Docker：

```bash
sudo systemctl restart docker
```

Docker 客户端配置：

编辑 `~/.docker/config.json`：

```json
{
  "proxies": {
    "default": {
      "httpProxy": "http://192.168.1.100:8080",
      "httpsProxy": "http://192.168.1.100:8080"
    }
  }
}
```

### apt (Debian/Ubuntu)

创建 `/etc/apt/apt.conf.d/proxy`：

```
Acquire::http::Proxy "http://192.168.1.100:8080";
Acquire::https::Proxy "http://192.168.1.100:8080";
```

### yum/dnf (CentOS/RHEL/Fedora)

编辑 `/etc/dnf/dnf.conf` 或 `/etc/yum.conf`：

```
proxy=http://192.168.1.100:8080
```

---

## 四、验证与测试

### 测试代理连接

```bash
# 测试 HTTP 代理
curl -x http://192.168.1.100:8080 https://ip.sb

# 测试 SOCKS5 代理
curl -x socks5://192.168.1.100:1080 https://ip.sb

# 查看详细连接信息
curl -v -x socks5://192.168.1.100:1080 https://www.google.com

# 测试 DNS（确保无泄漏）
curl -x socks5://192.168.1.100:1080 https://dnsleaktest.com
```

### 检查环境变量

```bash
# Linux/macOS
echo $http_proxy
echo $https_proxy
echo $all_proxy

# Windows PowerShell
$env:http_proxy
$env:https_proxy
$env:all_proxy

# Windows CMD
echo %http_proxy%
echo %https_proxy%
```

### 速度测试

```bash
# 测试下载速度
curl -x socks5://192.168.1.100:1080 -o /dev/null -w "速度: %{speed_download} bytes/sec\n" https://speed.cloudflare.com/__down?bytes=10000000
```

---

## 五、常见问题

### 1. 环境变量不生效

**原因：** 某些程序不读取标准环境变量

**解决方法：**
- 检查程序是否支持代理配置
- 使用程序特定的代理配置方式

### 2. SOCKS5 认证失败

**解决方法：**
```bash
# 带用户名密码
export all_proxy="socks5://username:password@192.168.1.100:1080"
```

### 3. Git clone 超时

**解决方法：**
```bash
# 增加超时时间
git config --global http.lowSpeedLimit 0
git config --global http.lowSpeedTime 999999

# 或使用 SSH 协议
git clone git@github.com:user/repo.git
```

### 4. pip 安装 SSL 错误

**解决方法：**
```bash
# 使用受信任主机
pip install package --trusted-host pypi.org --trusted-host files.pythonhosted.org
```

### 5. Docker pull 失败

**解决方法：**
```bash
# 使用国内镜像
echo '{"registry-mirrors": ["https://docker.mirrors.ustc.edu.cn"]}' | sudo tee /etc/docker/daemon.json
sudo systemctl restart docker
```

---

## 六、推荐配置总结

| 场景 | 推荐配置 |
|------|----------|
| 日常使用 | 环境变量 + PAC |
| 开发环境 | 环境变量 + 工具单独配置 |
| 临时使用 | curl -x / wget -e |
| 持续集成 | 环境变量注入 |

---

如有问题，请联系网络管理员或访问网关管理界面：`http://网关IP:9090`
