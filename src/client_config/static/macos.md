# macOS 客户端配置指南

本指南将帮助您在 macOS 系统上配置代理网关，实现智能分流上网。

## 前提条件

- 网关服务器已正常运行
- 您已获取网关服务器的 IP 地址（例如：`192.168.1.100`）
- 默认端口配置：
  - HTTP 代理端口：`8080`
  - SOCKS5 代理端口：`1080`
  - PAC 自动配置端口：`9090`

## 方法一：系统代理设置（推荐）

### macOS Ventura (13.0) 及更新版本

1. **打开系统设置**
   - 点击屏幕左上角 **Apple 图标**
   - 选择 **系统设置**

2. **进入网络设置**
   - 在侧边栏中点击 **网络**

3. **选择网络服务**
   - 选择当前使用的网络（如 Wi-Fi 或以太网）
   - 点击右侧的 **详细信息** 按钮

4. **配置代理**
   - 点击 **代理** 标签

5. **选择配置方式**

   **方式 A：自动代理配置（PAC）**
   - 勾选 **自动代理配置**
   - 在 URL 栏中输入：
     ```
     http://网关IP:9090/pac
     ```
   - 例如：`http://192.168.1.100:9090/pac`

   **方式 B：手动代理配置**
   - 勾选 **网页代理 (HTTP)**
     - 网页代理服务器：`192.168.1.100`
     - 端口：`8080`
   - 勾选 **安全网页代理 (HTTPS)**
     - 服务器：`192.168.1.100`
     - 端口：`8080`
   - 勾选 **SOCKS 代理**
     - SOCKS 代理服务器：`192.168.1.100`
     - 端口：`1080`

   **配置例外（可选）**
   - 在 **忽略这些主机与域的代理设置** 中添加：
     ```
     *.cn, *.local, 192.168.*, localhost, 127.0.0.1
     ```

6. **保存设置**
   - 点击 **好**

### macOS Monterey (12.0) 及更早版本

1. **打开系统偏好设置**
   - 点击屏幕左上角 **Apple 图标**
   - 选择 **系统偏好设置**
   - 点击 **网络**

2. **选择网络服务**
   - 在左侧列表中选择当前使用的网络
   - 点击 **高级** 按钮

3. **配置代理**
   - 切换到 **代理** 标签

4. **配置代理选项**（与上述相同）

5. **保存设置**
   - 点击 **好**
   - 点击 **应用**

## 方法二：终端命令行配置

### 使用 networksetup 命令

```bash
# 列出所有网络服务
networksetup -listallnetworkservices

# 设置 HTTP 代理（替换 "Wi-Fi" 为您的网络服务名称）
sudo networksetup -setwebproxy "Wi-Fi" 网关IP 8080

# 设置 HTTPS 代理
sudo networksetup -setsecurewebproxy "Wi-Fi" 网关IP 8080

# 设置 SOCKS 代理
sudo networksetup -setsocksfirewallproxy "Wi-Fi" 网关IP 1080

# 设置 PAC 自动配置
sudo networksetup -setautoproxyurl "Wi-Fi" "http://网关IP:9090/pac"

# 启用代理
sudo networksetup -setwebproxystate "Wi-Fi" on
sudo networksetup -setsecurewebproxystate "Wi-Fi" on
sudo networksetup -setsocksfirewallproxystate "Wi-Fi" on

# 禁用代理
sudo networksetup -setwebproxystate "Wi-Fi" off
sudo networksetup -setsecurewebproxystate "Wi-Fi" off
sudo networksetup -setsocksfirewallproxystate "Wi-Fi" off
```

### 环境变量配置

添加到 shell 配置文件（`~/.zshrc` 或 `~/.bash_profile`）：

```bash
# 编辑配置文件
nano ~/.zshrc

# 添加以下内容
export http_proxy="http://网关IP:8080"
export https_proxy="http://网关IP:8080"
export all_proxy="socks5://网关IP:1080"
export no_proxy="localhost,127.0.0.1,*.cn,192.168.*"

# 保存后使配置生效
source ~/.zshrc
```

### 创建便捷脚本

创建 `~/proxy.sh` 脚本：

```bash
#!/bin/bash

GATEWAY_IP="192.168.1.100"
HTTP_PORT=8080
SOCKS_PORT=1080
NETWORK_SERVICE="Wi-Fi"

proxy_on() {
    # 系统代理
    sudo networksetup -setwebproxy "$NETWORK_SERVICE" $GATEWAY_IP $HTTP_PORT
    sudo networksetup -setsecurewebproxy "$NETWORK_SERVICE" $GATEWAY_IP $HTTP_PORT
    sudo networksetup -setsocksfirewallproxy "$NETWORK_SERVICE" $GATEWAY_IP $SOCKS_PORT
    sudo networksetup -setwebproxystate "$NETWORK_SERVICE" on
    sudo networksetup -setsecurewebproxystate "$NETWORK_SERVICE" on
    sudo networksetup -setsocksfirewallproxystate "$NETWORK_SERVICE" on

    # 环境变量
    export http_proxy="http://${GATEWAY_IP}:${HTTP_PORT}"
    export https_proxy="http://${GATEWAY_IP}:${HTTP_PORT}"
    export all_proxy="socks5://${GATEWAY_IP}:${SOCKS_PORT}"

    echo "代理已开启: $GATEWAY_IP"
}

proxy_off() {
    sudo networksetup -setwebproxystate "$NETWORK_SERVICE" off
    sudo networksetup -setsecurewebproxystate "$NETWORK_SERVICE" off
    sudo networksetup -setsocksfirewallproxystate "$NETWORK_SERVICE" off

    unset http_proxy https_proxy all_proxy

    echo "代理已关闭"
}

case "$1" in
    on)  proxy_on ;;
    off) proxy_off ;;
    *)   echo "用法: source ~/proxy.sh {on|off}" ;;
esac
```

使用方法：
```bash
# 开启代理
source ~/proxy.sh on

# 关闭代理
source ~/proxy.sh off
```

## 方法三：浏览器单独配置

### Safari

Safari 使用系统代理设置，请参考方法一配置系统代理。

### Google Chrome

Chrome 使用系统代理设置，配置方法与 Safari 相同。

### Firefox（支持独立代理配置）

1. 点击右上角 **菜单** 按钮（三条横线）
2. 选择 **设置**
3. 滚动到底部，点击 **网络设置**
4. 选择配置方式：
   - **自动代理配置 URL**：`http://网关IP:9090/pac`
   - 或 **手动代理配置**：
     - HTTP 代理：`网关IP`，端口：`8080`
     - 勾选 **也将此代理用于 HTTPS**
     - SOCKS Host：`网关IP`，端口：`1080`，选择 **SOCKS v5**
5. 点击 **确定**

## 方法四：使用 SwitchyOmega 扩展（推荐）

SwitchyOmega 提供更灵活的代理切换功能：

1. **安装扩展**
   - Chrome: 从 Chrome 网上应用店安装
   - Firefox: 从 Firefox Add-ons 安装
   - 或访问：https://switchyomega.org

2. **配置代理**
   - 点击扩展图标 > **选项**
   - 点击 **新建情景模式**
   - 选择 **代理服务器**
   - 填写信息：
     - 情景模式名称：`Proxy Gateway`
     - 代理协议：`SOCKS5`
     - 代理服务器：`网关IP`
     - 代理端口：`1080`

3. **配置自动切换（可选）**
   - 点击 **新建情景模式**
   - 选择 **自动切换模式**
   - 添加规则列表：
     - 规则列表网址：使用 GFWList
     - 或手动添加需要代理的域名

4. **应用配置**
   - 点击 **应用选项**
   - 点击扩展图标选择情景模式

## 验证配置

### 测试代理连接

```bash
# 测试 HTTP 代理
curl -x http://网关IP:8080 http://ip.sb

# 测试 SOCKS5 代理
curl -x socks5://网关IP:1080 http://ip.sb

# 检查当前 IP
curl ip.sb

# 测试延迟
ping 网关IP
```

### 浏览器测试

1. 访问 https://www.google.com - 应能正常访问
2. 访问 https://ip.sb - 显示代理节点 IP
3. 访问 https://www.baidu.com - 应正常访问且快速

## 常见问题

### 1. 代理无法连接

**检查步骤：**

```bash
# 检查网络连通性
ping 网关IP

# 检查端口是否开放
nc -zv 网关IP 8080
nc -zv 网关IP 1080

# 检查当前代理设置
networksetup -getwebproxy "Wi-Fi"
networksetup -getsecurewebproxy "Wi-Fi"
networksetup -getsocksfirewallproxy "Wi-Fi"
```

### 2. 需要频繁输入密码

**解决方法：**

编辑 sudoers 文件，允许无密码执行 networksetup：

```bash
sudo visudo

# 添加以下行（替换 username 为您的用户名）
username ALL=(ALL) NOPASSWD: /usr/sbin/networksetup
```

### 3. Git/ npm/ pip 不使用代理

**Git 配置：**

```bash
# 设置代理
git config --global http.proxy http://网关IP:8080
git config --global https.proxy http://网关IP:8080

# 取消代理
git config --global --unset http.proxy
git config --global --unset https.proxy
```

**npm 配置：**

```bash
# 设置代理
npm config set proxy http://网关IP:8080
npm config set https-proxy http://网关IP:8080

# 取消代理
npm config delete proxy
npm config delete https-proxy
```

**pip 配置：**

在 `~/.pip/pip.conf` 中添加：

```ini
[global]
proxy = http://网关IP:8080
```

### 4. 部分应用不走代理

某些应用需要单独配置代理设置：
- **Docker Desktop**: 设置 > Resources > Proxies
- **VS Code**: 设置中搜索 "proxy"
- **Postman**: Settings > Proxy

## 进阶配置

### 使用 launchd 自动设置代理

创建 `~/Library/LaunchAgents/com.user.proxy.plist`：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.user.proxy</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>-c</string>
        <string>networksetup -setautoproxyurl "Wi-Fi" "http://192.168.1.100:9090/pac"</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>
```

加载配置：

```bash
launchctl load ~/Library/LaunchAgents/com.user.proxy.plist
```

---

如有问题，请联系网络管理员或查看网关服务器的 Web 管理界面：`http://网关IP:9090`
