/**
 * Proxy Gateway Web UI Application
 */

// Configuration
const CONFIG = {
    API_BASE: '/api',
    REFRESH_INTERVAL: 30000, // 30 seconds
    STORAGE_KEY: 'proxy_gateway_api_key'
};

// Application State
const state = {
    apiKey: localStorage.getItem(CONFIG.STORAGE_KEY) || '',
    currentPage: 'dashboard',
    refreshTimer: null,
    config: null
};

// Utility Functions
const utils = {
    formatBytes(bytes) {
        if (bytes === 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    },

    formatDuration(seconds) {
        if (seconds < 60) return `${Math.floor(seconds)}秒`;
        if (seconds < 3600) return `${Math.floor(seconds / 60)}分`;
        return `${Math.floor(seconds / 3600)}小时`;
    },

    formatTime(timestamp) {
        if (!timestamp) return '-';
        const date = new Date(timestamp * 1000);
        return date.toLocaleString('zh-CN');
    },

    formatRelativeTime(timestamp) {
        if (!timestamp) return '-';
        const now = Date.now();
        const diff = now - (timestamp * 1000);
        const minutes = Math.floor(diff / 60000);
        const hours = Math.floor(diff / 3600000);
        const days = Math.floor(diff / 86400000);

        if (minutes < 1) return '刚刚';
        if (minutes < 60) return `${minutes}分钟前`;
        if (hours < 24) return `${hours}小时前`;
        return `${days}天前`;
    },

    getLatencyClass(latency) {
        if (latency === null || latency === undefined) return 'unknown';
        if (latency < 100) return 'fast';
        if (latency < 300) return 'medium';
        return 'slow';
    },

    showLoading(element) {
        element.innerHTML = '<td colspan="10" class="loading"><span class="loading-spinner"></span> 加载中...</td>';
    }
};

// Toast Notification System
const toast = {
    show(message, type = 'info') {
        const container = document.getElementById('toast-container');
        const toastEl = document.createElement('div');
        toastEl.className = `toast ${type}`;
        toastEl.textContent = message;
        container.appendChild(toastEl);

        setTimeout(() => {
            toastEl.remove();
        }, 3000);
    },

    success(message) { this.show(message, 'success'); },
    error(message) { this.show(message, 'error'); },
    warning(message) { this.show(message, 'warning'); },
    info(message) { this.show(message, 'info'); }
};

// API Client
const api = {
    async request(endpoint, options = {}) {
        const url = CONFIG.API_BASE + endpoint;
        const headers = {
            'Content-Type': 'application/json',
            ...options.headers
        };

        if (state.apiKey) {
            headers['X-API-Key'] = state.apiKey;
        }

        try {
            const response = await fetch(url, {
                ...options,
                headers
            });

            if (response.status === 401) {
                ui.showLoginModal();
                throw new Error('需要认证');
            }

            if (!response.ok) {
                const error = await response.json().catch(() => ({ detail: '请求失败' }));
                throw new Error(error.detail || '请求失败');
            }

            return await response.json();
        } catch (error) {
            console.error('API Error:', error);
            throw error;
        }
    },

    get(endpoint) {
        return this.request(endpoint);
    },

    post(endpoint, data) {
        return this.request(endpoint, {
            method: 'POST',
            body: JSON.stringify(data)
        });
    }
};

// UI Components
const ui = {
    init() {
        this.bindEvents();
        this.checkAuth();
    },

    bindEvents() {
        // Navigation
        document.querySelectorAll('.nav-item').forEach(item => {
            item.addEventListener('click', () => {
                const page = item.dataset.page;
                this.navigateTo(page);
            });
        });

        // Dashboard
        document.getElementById('refresh-dashboard')?.addEventListener('click', () => dashboard.refresh());
        document.getElementById('update-subscription')?.addEventListener('click', () => dashboard.updateSubscription());
        document.getElementById('quick-test-nodes')?.addEventListener('click', () => this.navigateTo('nodes'));
        document.getElementById('quick-view-connections')?.addEventListener('click', () => this.navigateTo('connections'));

        // Nodes
        document.getElementById('refresh-nodes')?.addEventListener('click', () => nodes.refresh());
        document.getElementById('test-all-nodes')?.addEventListener('click', () => nodes.testAll());
        document.querySelectorAll('input[name="node-mode"]').forEach(radio => {
            radio.addEventListener('change', (e) => nodes.setMode(e.target.value));
        });

        // Traffic
        document.getElementById('refresh-traffic')?.addEventListener('click', () => traffic.refresh());
        document.getElementById('traffic-period')?.addEventListener('change', () => traffic.refresh());

        // Connections
        document.getElementById('refresh-connections')?.addEventListener('click', () => connections.refresh());

        // Config
        document.getElementById('save-config')?.addEventListener('click', () => config.save());
        document.getElementById('reset-config')?.addEventListener('click', () => config.reset());

        // Config tabs
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const tab = btn.dataset.tab;
                document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
                document.querySelectorAll('.config-panel').forEach(p => p.classList.remove('active'));
                btn.classList.add('active');
                document.getElementById(`config-${tab}`)?.classList.add('active');
            });
        });

        // Logs
        document.getElementById('refresh-logs')?.addEventListener('click', () => logs.refresh());
        document.getElementById('log-level-filter')?.addEventListener('change', () => logs.refresh());

        // Login modal
        document.getElementById('login-submit')?.addEventListener('click', () => this.login());
        document.getElementById('login-api-key')?.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.login();
        });
    },

    navigateTo(page) {
        state.currentPage = page;

        // Update navigation
        document.querySelectorAll('.nav-item').forEach(item => {
            item.classList.toggle('active', item.dataset.page === page);
        });

        // Show page
        document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
        document.getElementById(`page-${page}`)?.classList.add('active');

        // Load page data
        switch (page) {
            case 'dashboard':
                dashboard.refresh();
                break;
            case 'nodes':
                nodes.refresh();
                break;
            case 'traffic':
                traffic.refresh();
                break;
            case 'connections':
                connections.refresh();
                break;
            case 'config':
                config.load();
                break;
            case 'logs':
                logs.refresh();
                break;
        }
    },

    checkAuth() {
        if (state.apiKey) {
            this.verifyApiKey();
        } else {
            this.showLoginModal();
        }
    },

    showLoginModal() {
        document.getElementById('login-modal')?.classList.add('show');
    },

    hideLoginModal() {
        document.getElementById('login-modal')?.classList.remove('show');
    },

    async verifyApiKey() {
        try {
            await api.get('/status');
            this.hideLoginModal();
            this.updateConnectionStatus(true);
            this.navigateTo('dashboard');
            this.startAutoRefresh();
        } catch (error) {
            this.showLoginModal();
            this.updateConnectionStatus(false);
        }
    },

    async login() {
        const keyInput = document.getElementById('login-api-key');
        const rememberCheckbox = document.getElementById('remember-key');

        state.apiKey = keyInput.value.trim();

        if (rememberCheckbox.checked) {
            localStorage.setItem(CONFIG.STORAGE_KEY, state.apiKey);
        } else {
            localStorage.removeItem(CONFIG.STORAGE_KEY);
        }

        await this.verifyApiKey();
    },

    updateConnectionStatus(online) {
        const indicator = document.getElementById('connection-status');
        if (indicator) {
            indicator.className = `status-indicator ${online ? 'online' : 'offline'}`;
            indicator.textContent = online ? '在线' : '离线';
        }
    },

    startAutoRefresh() {
        if (state.refreshTimer) {
            clearInterval(state.refreshTimer);
        }
        state.refreshTimer = setInterval(() => {
            if (state.currentPage === 'dashboard') {
                dashboard.refresh();
            }
        }, CONFIG.REFRESH_INTERVAL);
    }
};

// Dashboard Module
const dashboard = {
    async refresh() {
        try {
            const [status, subscription, traffic] = await Promise.all([
                api.get('/status'),
                api.get('/subscription').catch(() => null),
                api.get('/traffic').catch(() => null)
            ]);

            this.updateStatus(status);
            this.updateSubscription(subscription);
            this.updateTraffic(traffic);
            ui.updateConnectionStatus(true);
        } catch (error) {
            ui.updateConnectionStatus(false);
            toast.error('刷新失败: ' + error.message);
        }
    },

    updateStatus(status) {
        // Service status
        const statusBadge = document.getElementById('service-status');
        if (statusBadge && status.status === 'running') {
            statusBadge.innerHTML = `
                <span class="status-badge running">
                    <span class="status-icon"></span>
                    运行中
                </span>
            `;
        }

        // Connections
        if (status.connections) {
            document.getElementById('active-connections').textContent = status.connections.active;
            document.getElementById('max-connections').textContent = status.connections.max;
        }
    },

    updateSubscription(subscription) {
        if (!subscription) return;

        document.getElementById('node-count').textContent = subscription.node_count || 0;

        // Mask URL for security
        const url = subscription.url || '-';
        const maskedUrl = url.length > 30 ? url.substring(0, 30) + '...' : url;
        document.getElementById('sub-url').textContent = maskedUrl;

        document.getElementById('sub-last-update').textContent =
            utils.formatTime(subscription.last_update ? new Date(subscription.last_update).getTime() / 1000 : null);
        document.getElementById('sub-auto-update').textContent =
            subscription.is_running ? '已启用' : '已禁用';
    },

    updateTraffic(traffic) {
        if (!traffic || !traffic.totals) return;

        document.getElementById('total-traffic').textContent =
            utils.formatBytes(traffic.totals.total_bytes || 0);
    },

    async updateSubscription() {
        try {
            toast.info('正在更新订阅...');
            const result = await api.post('/subscription/update', {});
            toast.success(`订阅更新成功，共 ${result.node_count} 个节点`);
            this.refresh();
        } catch (error) {
            toast.error('订阅更新失败: ' + error.message);
        }
    }
};

// Nodes Module
const nodes = {
    async refresh() {
        try {
            const nodeList = await api.get('/nodes');
            this.renderList(nodeList);
        } catch (error) {
            toast.error('获取节点列表失败');
        }
    },

    renderList(nodeList) {
        const tbody = document.getElementById('nodes-list');
        if (!tbody) return;

        if (!nodeList || nodeList.length === 0) {
            tbody.innerHTML = '<tr><td colspan="7" class="empty-state">暂无节点数据</td></tr>';
            return;
        }

        tbody.innerHTML = nodeList.map(node => {
            const latencyClass = utils.getLatencyClass(node.latency);
            const statusClass = node.available ? 'available' : 'unavailable';
            const statusText = node.available ? '可用' : '不可用';
            const latencyText = node.latency ? `${node.latency}ms` : '-';

            return `
                <tr>
                    <td>${node.name}</td>
                    <td>${node.type}</td>
                    <td>${node.server}</td>
                    <td>${node.port}</td>
                    <td class="latency ${latencyClass}">${latencyText}</td>
                    <td><span class="node-status ${statusClass}">${statusText}</span></td>
                    <td>
                        <button class="btn btn-sm btn-primary" onclick="nodes.select('${node.name}')">选择</button>
                    </td>
                </tr>
            `;
        }).join('');
    },

    async testAll() {
        try {
            toast.info('正在测试所有节点...');
            const result = await api.post('/nodes/test', {});
            toast.success('节点测试完成');
            this.refresh();
        } catch (error) {
            toast.error('节点测试失败: ' + error.message);
        }
    },

    async select(nodeName) {
        try {
            await api.post('/nodes/select', { node_name: nodeName });
            toast.success(`已选择节点: ${nodeName}`);
        } catch (error) {
            toast.error('选择节点失败: ' + error.message);
        }
    },

    async setMode(mode) {
        try {
            await api.post('/config', { proxy: { mode } });
            toast.success(`已切换到${mode === 'auto' ? '自动' : '手动'}模式`);
        } catch (error) {
            toast.error('切换模式失败');
        }
    }
};

// Traffic Module
const traffic = {
    chartData: [],

    async refresh() {
        try {
            const period = document.getElementById('traffic-period')?.value || '24h';
            let endpoint = '/traffic';

            if (period === '24h') {
                endpoint = '/traffic/hourly?hours=24';
            } else if (period === '7d') {
                endpoint = '/traffic/daily?days=7';
            }

            const [summary, detailed] = await Promise.all([
                api.get('/traffic'),
                api.get(endpoint).catch(() => null)
            ]);

            this.updateSummary(summary);
            this.updateChart(detailed);
        } catch (error) {
            toast.error('获取流量数据失败');
        }
    },

    updateSummary(summary) {
        if (!summary) return;

        if (summary.totals) {
            document.getElementById('traffic-sent').textContent =
                utils.formatBytes(summary.totals.total_sent || 0);
            document.getElementById('traffic-received').textContent =
                utils.formatBytes(summary.totals.total_received || 0);
            document.getElementById('active-clients').textContent =
                summary.active_clients || 0;
        }

        // Update clients table
        if (summary.top_clients) {
            const tbody = document.getElementById('clients-list');
            if (tbody) {
                if (summary.top_clients.length === 0) {
                    tbody.innerHTML = '<tr><td colspan="6" class="empty-state">暂无流量数据</td></tr>';
                } else {
                    tbody.innerHTML = summary.top_clients.map(client => `
                        <tr>
                            <td>${client.client_ip}</td>
                            <td>${utils.formatBytes(client.bytes_sent)}</td>
                            <td>${utils.formatBytes(client.bytes_received)}</td>
                            <td>${utils.formatBytes(client.total_bytes)}</td>
                            <td>${client.connection_count}</td>
                            <td>${utils.formatRelativeTime(client.last_activity)}</td>
                        </tr>
                    `).join('');
                }
            }
        }
    },

    updateChart(data) {
        const container = document.querySelector('.chart-container');
        if (!container) return;

        if (!data) {
            container.innerHTML = '<div class="empty-state">暂无流量数据</div>';
            return;
        }

        const entries = Object.entries(data);
        if (entries.length === 0) {
            container.innerHTML = '<div class="empty-state">暂无流量数据</div>';
            return;
        }

        // Prepare chart data
        let maxBytes = 0;
        const chartData = entries.map(([key, clients]) => {
            let sent = 0, received = 0;
            Object.values(clients).forEach(c => {
                sent += c.bytes_sent || 0;
                received += c.bytes_received || 0;
            });
            const total = sent + received;
            if (total > maxBytes) maxBytes = total;
            return { label: key, sent, received, total };
        });

        // Create canvas chart
        container.innerHTML = `
            <div class="chart-wrapper">
                <canvas id="traffic-canvas" width="800" height="300"></canvas>
                <div class="chart-legend">
                    <span class="legend-item">
                        <span class="legend-color sent"></span>
                        <span>发送</span>
                    </span>
                    <span class="legend-item">
                        <span class="legend-color received"></span>
                        <span>接收</span>
                    </span>
                </div>
            </div>
        `;

        // Draw chart on canvas
        const canvas = document.getElementById('traffic-canvas');
        if (canvas) {
            this.drawBarChart(canvas, chartData, maxBytes);
        }
    },

    drawBarChart(canvas, data, maxValue) {
        const ctx = canvas.getContext('2d');
        const width = canvas.width;
        const height = canvas.height;
        const padding = { top: 20, right: 80, bottom: 60, left: 20 };

        // Clear canvas
        ctx.clearRect(0, 0, width, height);

        const chartWidth = width - padding.left - padding.right;
        const chartHeight = height - padding.top - padding.bottom;
        const barWidth = Math.max(10, (chartWidth / data.length) - 10);
        const barSpacing = (chartWidth - barWidth * data.length) / (data.length + 1);

        // Draw grid lines
        ctx.strokeStyle = '#e5e7eb';
        ctx.lineWidth = 1;
        for (let i = 0; i <= 5; i++) {
            const y = padding.top + (chartHeight / 5) * i;
            ctx.beginPath();
            ctx.moveTo(padding.left, y);
            ctx.lineTo(width - padding.right, y);
            ctx.stroke();

            // Draw Y-axis labels
            const value = maxValue - (maxValue / 5) * i;
            ctx.fillStyle = '#9ca3af';
            ctx.font = '11px sans-serif';
            ctx.textAlign = 'right';
            ctx.fillText(utils.formatBytes(value), width - 10, y + 4);
        }

        // Draw bars
        data.forEach((item, index) => {
            const x = padding.left + barSpacing + index * (barWidth + barSpacing);
            const sentHeight = maxValue > 0 ? (item.sent / maxValue) * chartHeight : 0;
            const receivedHeight = maxValue > 0 ? (item.received / maxValue) * chartHeight : 0;

            // Draw received bar (bottom)
            ctx.fillStyle = '#10b981';
            ctx.fillRect(
                x,
                padding.top + chartHeight - receivedHeight,
                barWidth / 2 - 1,
                receivedHeight
            );

            // Draw sent bar (top, stacked)
            ctx.fillStyle = '#3b82f6';
            ctx.fillRect(
                x + barWidth / 2,
                padding.top + chartHeight - sentHeight,
                barWidth / 2 - 1,
                sentHeight
            );

            // Draw X-axis labels
            ctx.fillStyle = '#6b7280';
            ctx.font = '10px sans-serif';
            ctx.textAlign = 'center';
            ctx.save();
            ctx.translate(x + barWidth / 2, height - 10);
            ctx.rotate(-Math.PI / 4);
            ctx.fillText(item.label, 0, 0);
            ctx.restore();
        });
    }
};

// Connections Module
const connections = {
    async refresh() {
        try {
            const [status, connList] = await Promise.all([
                api.get('/status'),
                api.get('/connections')
            ]);

            this.updateStats(status);
            this.renderList(connList);
        } catch (error) {
            toast.error('获取连接数据失败');
        }
    },

    updateStats(status) {
        if (status && status.connections) {
            document.getElementById('conn-active').textContent = status.connections.active;
            document.getElementById('conn-available').textContent = status.connections.available_slots;
        }
    },

    renderList(connList) {
        const tbody = document.getElementById('connections-list');
        if (!tbody) return;

        if (!connList || connList.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="empty-state">暂无活跃连接</td></tr>';
            return;
        }

        tbody.innerHTML = connList.map(conn => `
            <tr>
                <td>${conn.id.substring(0, 8)}</td>
                <td>${conn.client_ip}:${conn.client_port}</td>
                <td>${conn.target_host}:${conn.target_port}</td>
                <td>${conn.node || '-'}</td>
                <td><span class="node-status available">${conn.state}</span></td>
                <td>${utils.formatDuration(conn.duration)}</td>
                <td>${utils.formatBytes(conn.bytes_sent + conn.bytes_received)}</td>
                <td>
                    <button class="btn btn-sm btn-danger" onclick="connections.close('${conn.id}')">关闭</button>
                </td>
            </tr>
        `).join('');
    },

    async close(connId) {
        toast.info('功能开发中');
    }
};

// Config Module
const config = {
    async load() {
        try {
            const cfg = await api.get('/config');
            state.config = cfg;
            this.populateForm(cfg);
        } catch (error) {
            toast.error('加载配置失败');
        }
    },

    populateForm(cfg) {
        // Server
        if (cfg.server) {
            document.getElementById('cfg-socks5-port').value = cfg.server.socks5_port || '';
            document.getElementById('cfg-http-port').value = cfg.server.http_port || '';
            document.getElementById('cfg-api-port').value = cfg.server.api_port || '';
            document.getElementById('cfg-bind-address').value = cfg.server.bind_address || '';
        }

        // Subscription
        if (cfg.subscription) {
            document.getElementById('cfg-sub-url').value = cfg.subscription.url || '';
            document.getElementById('cfg-sub-interval').value = cfg.subscription.update_interval || '';
            document.getElementById('cfg-sub-auto').checked = cfg.subscription.auto_update || false;
        }

        // Proxy
        if (cfg.proxy) {
            document.getElementById('cfg-proxy-mode').value = cfg.proxy.mode || 'auto';
            document.getElementById('cfg-max-conn').value = cfg.proxy.max_connections || '';
            document.getElementById('cfg-conn-timeout').value = cfg.proxy.connection_timeout || '';
            document.getElementById('cfg-idle-timeout').value = cfg.proxy.idle_timeout || '';
        }

        // Access Control
        if (cfg.access_control) {
            document.getElementById('cfg-access-enabled').checked = cfg.access_control.enabled || false;
            document.getElementById('cfg-whitelist').value = (cfg.access_control.whitelist || []).join('\n');
            document.getElementById('cfg-blacklist').value = (cfg.access_control.blacklist || []).join('\n');

            if (cfg.access_control.auth) {
                document.getElementById('cfg-auth-enabled').checked = cfg.access_control.auth.enabled || false;
                document.getElementById('cfg-auth-username').value = cfg.access_control.auth.username || '';
                document.getElementById('cfg-auth-password').value = cfg.access_control.auth.password || '';
            }
        }

        // Routing
        if (cfg.routing) {
            document.getElementById('cfg-proxy-dns').checked = cfg.routing.proxy_dns || false;
            document.getElementById('cfg-remote-dns').value = cfg.routing.dns_servers?.remote || '';
            document.getElementById('cfg-domestic-dns').value = cfg.routing.dns_servers?.domestic || '';
            document.getElementById('cfg-dns-ttl').value = cfg.routing.dns_cache_ttl || '';
        }

        // Monitoring
        if (cfg.monitoring) {
            document.getElementById('cfg-monitoring-enabled').checked = cfg.monitoring.enabled || false;
            document.getElementById('cfg-log-level').value = cfg.monitoring.log_level || 'INFO';
            document.getElementById('cfg-traffic-stats').checked = cfg.monitoring.traffic_stats || false;
        }
    },

    collectForm() {
        return {
            server: {
                socks5_port: parseInt(document.getElementById('cfg-socks5-port').value) || 1080,
                http_port: parseInt(document.getElementById('cfg-http-port').value) || 8080,
                api_port: parseInt(document.getElementById('cfg-api-port').value) || 9090,
                bind_address: document.getElementById('cfg-bind-address').value || '0.0.0.0'
            },
            subscription: {
                url: document.getElementById('cfg-sub-url').value || '',
                update_interval: parseInt(document.getElementById('cfg-sub-interval').value) || 24,
                auto_update: document.getElementById('cfg-sub-auto').checked
            },
            proxy: {
                mode: document.getElementById('cfg-proxy-mode').value,
                max_connections: parseInt(document.getElementById('cfg-max-conn').value) || 200,
                connection_timeout: parseInt(document.getElementById('cfg-conn-timeout').value) || 30,
                idle_timeout: parseInt(document.getElementById('cfg-idle-timeout').value) || 300
            },
            access_control: {
                enabled: document.getElementById('cfg-access-enabled').checked,
                whitelist: document.getElementById('cfg-whitelist').value.split('\n').filter(s => s.trim()),
                blacklist: document.getElementById('cfg-blacklist').value.split('\n').filter(s => s.trim()),
                auth: {
                    enabled: document.getElementById('cfg-auth-enabled').checked,
                    username: document.getElementById('cfg-auth-username').value || null,
                    password: document.getElementById('cfg-auth-password').value || null
                }
            },
            routing: {
                proxy_dns: document.getElementById('cfg-proxy-dns').checked,
                dns_servers: {
                    remote: document.getElementById('cfg-remote-dns').value,
                    domestic: document.getElementById('cfg-domestic-dns').value
                },
                dns_cache_ttl: parseInt(document.getElementById('cfg-dns-ttl').value) || 300
            },
            monitoring: {
                enabled: document.getElementById('cfg-monitoring-enabled').checked,
                log_level: document.getElementById('cfg-log-level').value,
                traffic_stats: document.getElementById('cfg-traffic-stats').checked
            }
        };
    },

    async save() {
        try {
            const cfg = this.collectForm();
            // Note: The actual API endpoint for saving config needs to be implemented
            toast.info('保存配置功能需要后端API支持');
            console.log('Config to save:', cfg);
        } catch (error) {
            toast.error('保存配置失败');
        }
    },

    reset() {
        if (state.config) {
            this.populateForm(state.config);
            toast.info('已重置为当前配置');
        }
    }
};

// Logs Module
const logs = {
    async refresh() {
        try {
            const alerts = await api.get('/alerts?limit=20');
            this.renderAlerts(alerts);
        } catch (error) {
            toast.error('获取日志失败');
        }
    },

    renderAlerts(alerts) {
        const container = document.getElementById('alerts-list');
        if (!container) return;

        if (!alerts || alerts.length === 0) {
            container.innerHTML = '<div class="empty-state">暂无告警记录</div>';
            return;
        }

        container.innerHTML = alerts.map(alert => {
            const iconClass = alert.severity === 'error' ? 'error' :
                              alert.severity === 'warning' ? 'warning' : 'info';
            const icon = alert.severity === 'error' ? '!' :
                         alert.severity === 'warning' ? '?' : 'i';

            return `
                <div class="alert-item">
                    <div class="alert-icon ${iconClass}">${icon}</div>
                    <div class="alert-content">
                        <div class="alert-title">${alert.title}</div>
                        <div class="alert-message">${alert.message}</div>
                        <div class="alert-time">${utils.formatTime(alert.timestamp)}</div>
                    </div>
                </div>
            `;
        }).join('');
    }
};

// Add simple chart styles
const chartStyles = document.createElement('style');
chartStyles.textContent = `
    .simple-chart {
        padding: 10px 0;
    }
    .chart-bar {
        display: flex;
        align-items: center;
        margin-bottom: 8px;
        gap: 12px;
    }
    .chart-bar-label {
        width: 120px;
        font-size: 0.75rem;
        color: var(--secondary-color);
        flex-shrink: 0;
    }
    .chart-bar-track {
        flex: 1;
        height: 20px;
        background-color: #f3f4f6;
        border-radius: 4px;
        overflow: hidden;
    }
    .chart-bar-fill {
        height: 100%;
        background-color: var(--primary-color);
        border-radius: 4px;
        transition: width 0.3s;
    }
    .chart-bar-value {
        width: 80px;
        font-size: 0.75rem;
        color: var(--text-color);
        text-align: right;
    }
`;
document.head.appendChild(chartStyles);

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => ui.init());
