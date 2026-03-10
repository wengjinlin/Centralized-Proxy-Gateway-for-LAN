# Windows 客户端配置指南

本指南将帮助您在 Windows 系统上配置代理网关，实现智能分流上网。

## 前提条件

- 网关服务器已正常运行
- 您已获取网关服务器的 IP 地址（例如：`192.168.1.100`）
- 默认端口配置：
  - HTTP 代理端口：`8080`
  - SOCKS5 代理端口：`1080`
  - PAC 自动配置端口：`9090`

## 方法一：系统代理设置（推荐新手使用）

### Windows 10/11 设置步骤

1. **打开设置**
   - 点击 **开始** 按钮，选择 **设置**（齿轮图标）
   - 或按快捷键 `Win + I`

2. **进入网络设置**
   - 点击 **网络和 Internet**

3. **打开代理设置**
   - 在左侧菜单中选择 **代理**
   - 或在搜索框中输入"代理"

4. **配置自动代理（PAC）**
   - 在 **自动设置代理** 部分
   - 开启 **自动检测设置**（可选）
   - 开启 **使用设置脚本**
   - 在 **脚本地址** 中输入：
     ```
     http://网关IP:9090/pac
     ```
   - 例如：`http://192.168.1.100:9090/pac`
   - 点击 **保存**

### 配置手动代理

如果 PAC 方式不工作，可以配置手动代理：

1. **关闭自动代理**
   - 关闭 **使用设置脚本**

2. **开启手动代理**
   - 在 **手动设置代理** 部分
   - 开启 **使用代理服务器**

3. **填写代理信息**
   - **地址**：`192.168.1.100`（您的网关 IP）
   - **端口**：`8080`

4. **配置例外（重要）**
   - 点击 **不使用代理服务器的地址开头的条目**
   - 添加以下地址（国内网站直连）：
     ```
     *.cn;*.com.cn;*.edu.cn;*.gov.cn;localhost;127.0.0.1;192.168.*
     ```

5. **保存设置**
   - 点击 **保存**

## 方法二：浏览器单独配置

### Microsoft Edge

1. 点击右上角 **...** 菜单
2. 选择 **设置**
3. 搜索 **代理** 或进入 **系统和性能** > **打开计算机的代理设置**
4. 这将跳转到系统代理设置，按上述方法配置

### Google Chrome

Chrome 使用系统代理设置，配置方法与 Edge 相同。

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

## 方法三：命令行配置

### 使用 netsh 命令

以管理员身份运行 PowerShell：

```powershell
# 设置 HTTP 代理
netsh winhttp set proxy 网关IP:8080

# 查看当前代理设置
netsh winhttp show proxy

# 重置代理设置
netsh winhttp reset proxy
```

### 环境变量方式（适用于命令行工具）

在 PowerShell 中设置：

```powershell
# 临时设置（当前会话有效）
$env:http_proxy = "http://网关IP:8080"
$env:https_proxy = "http://网关IP:8080"
$env:all_proxy = "socks5://网关IP:1080"

# 永久设置（添加到用户环境变量）
[Environment]::SetEnvironmentVariable("http_proxy", "http://网关IP:8080", "User")
[Environment]::SetEnvironmentVariable("https_proxy", "http://网关IP:8080", "User")
[Environment]::SetEnvironmentVariable("all_proxy", "socks5://网关IP:1080", "User")
```

在 CMD 中设置：

```cmd
# 临时设置
set http_proxy=http://网关IP:8080
set https_proxy=http://网关IP:8080
set all_proxy=socks5://网关IP:1080

# 永久设置
setx http_proxy "http://网关IP:8080"
setx https_proxy "http://网关IP:8080"
setx all_proxy "socks5://网关IP:1080"
```

## 验证配置

### 测试代理连接

1. **打开浏览器**，访问 https://www.google.com
   - 如果能正常访问，说明代理工作正常

2. **检查 IP 地址**
   - 访问 https://ip.sb 或 https://ifconfig.me
   - 应显示代理节点的 IP，而非您的真实 IP

3. **测试国内网站**
   - 访问 https://www.baidu.com
   - 应正常访问且速度较快（直连）

### 使用命令行测试

```powershell
# 测试 HTTP 代理
curl -x http://网关IP:8080 http://ip.sb

# 测试 SOCKS5 代理
curl -x socks5://网关IP:1080 http://ip.sb
```

## 常见问题

### 1. 代理无法连接

**检查项：**
- 确认网关服务器正在运行
- 检查防火墙是否允许相应端口
- 尝试 ping 网关 IP 确认网络连通

**解决方法：**
```powershell
# 测试端口连通性
Test-NetConnection -ComputerName 网关IP -Port 8080
```

### 2. 国内网站访问缓慢

**原因：** 所有流量都走了代理

**解决方法：**
- 使用 PAC 自动配置模式
- 或在手动代理中添加国内网站到例外列表

### 3. 部分程序不使用系统代理

某些程序（如 git、npm）需要单独配置：

```powershell
# Git 配置
git config --global http.proxy http://网关IP:8080
git config --global https.proxy http://网关IP:8080

# npm 配置
npm config set proxy http://网关IP:8080
npm config set https-proxy http://网关IP:8080

# pip 配置（在 %APPDATA%\pip\pip.ini 中添加）
[global]
proxy = http://网关IP:8080
```

### 4. 如何取消代理

**系统设置：**
- 进入 **设置** > **网络和 Internet** > **代理**
- 关闭 **使用代理服务器** 和 **使用设置脚本**

**命令行：**
```powershell
# 移除环境变量
[Environment]::SetEnvironmentVariable("http_proxy", $null, "User")
[Environment]::SetEnvironmentVariable("https_proxy", $null, "User")
[Environment]::SetEnvironmentVariable("all_proxy", $null, "User")

# 重置 netsh
netsh winhttp reset proxy
```

## 进阶配置

### 使用 SwitchyOmega 浏览器扩展

对于更灵活的代理切换，推荐使用 SwitchyOmega 扩展：

1. 在 Chrome/Edge/Firefox 扩展商店搜索并安装 **Proxy SwitchyOmega**
2. 点击扩展图标 > **选项**
3. 新建情景模式：
   - 选择 **代理服务器**
   - 代理协议：`SOCKS5`
   - 代理服务器：`网关IP`
   - 端口：`1080`
4. 创建自动切换规则（可选）
5. 点击 **应用选项**

### 配置脚本示例

创建 PowerShell 脚本 `set-proxy.ps1`：

```powershell
param(
    [string]$Action = "set",
    [string]$GatewayIP = "192.168.1.100"
)

$HTTP_PORT = 8080
$SOCKS_PORT = 1080

switch ($Action) {
    "set" {
        $env:http_proxy = "http://${GatewayIP}:${HTTP_PORT}"
        $env:https_proxy = "http://${GatewayIP}:${HTTP_PORT}"
        $env:all_proxy = "socks5://${GatewayIP}:${SOCKS_PORT}"
        Write-Host "代理已设置: $GatewayIP"
    }
    "unset" {
        $env:http_proxy = $null
        $env:https_proxy = $null
        $env:all_proxy = $null
        Write-Host "代理已取消"
    }
    default {
        Write-Host "用法: .\set-proxy.ps1 -Action set|unset -GatewayIP IP地址"
    }
}
```

---

如有问题，请联系网络管理员或查看网关服务器的 Web 管理界面：`http://网关IP:9090`
