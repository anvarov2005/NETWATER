/**
 * NETWATER - REST API Client
 * Interfaces with backend endpoints for devices, management, network, alarms, simulation,
 * and authenticated Role-Based Access Control (RBAC).
 */

const API = {
    getToken() {
        return localStorage.getItem("netwater_token");
    },

    setToken(token) {
        if (token) {
            localStorage.setItem("netwater_token", token);
        } else {
            localStorage.removeItem("netwater_token");
        }
    },

    getCurrentUser() {
        try {
            const raw = localStorage.getItem("netwater_user");
            return raw ? JSON.parse(raw) : null;
        } catch (e) {
            return null;
        }
    },

    setCurrentUser(user) {
        if (user) {
            localStorage.setItem("netwater_user", JSON.stringify(user));
        } else {
            localStorage.removeItem("netwater_user");
        }
    },

    async authFetch(url, options = {}) {
        options.headers = options.headers || {};
        const token = this.getToken();
        if (token && !options.headers["Authorization"]) {
            options.headers["Authorization"] = `Bearer ${token}`;
        }
        const res = await fetch(url, options);
        if (res.status === 401) {
            // Unauthorized - token might have expired
            console.warn("API request returned 401 Unauthorized for:", url);
        }
        return res;
    },

    // ---------------------------------------------------------
    // Authentication & RBAC Endpoints
    // ---------------------------------------------------------
    async login(username, password) {
        const res = await fetch("/api/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Kirish xatoligi (Ошибка авторизации)");
        }
        if (data.access_token) {
            this.setToken(data.access_token);
            this.setCurrentUser(data.user);
        }
        return data;
    },

    async logout() {
        try {
            await this.authFetch("/api/auth/logout", { method: "POST" });
        } catch (e) {
            console.warn("Logout error:", e);
        } finally {
            this.setToken(null);
            this.setCurrentUser(null);
        }
        return { success: true };
    },

    async getMe() {
        const res = await this.authFetch("/api/auth/me");
        if (!res.ok) {
            this.setToken(null);
            this.setCurrentUser(null);
            return null;
        }
        const user = await res.json();
        this.setCurrentUser(user);
        return user;
    },

    async changePassword(currentPassword, newPassword, confirmPassword) {
        const res = await this.authFetch("/api/auth/change-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                current_password: currentPassword,
                new_password: newPassword,
                confirm_password: confirmPassword
            })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Parolni o'zgartirishda xatolik yuz berdi");
        }
        return data;
    },

    async getRoles() {
        const res = await this.authFetch("/api/auth/roles");
        return res.json();
    },

    async getUsers() {
        const res = await this.authFetch("/api/auth/users");
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || "Foydalanuvchilarni yuklashda xatolik");
        }
        return res.json();
    },

    async createUser(userData) {
        const res = await this.authFetch("/api/auth/users", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(userData)
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Foydalanuvchi yaratishda xatolik");
        }
        return data;
    },

    async updateUser(userId, userData) {
        const res = await this.authFetch(`/api/auth/users/${userId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(userData)
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Foydalanuvchini yangilashda xatolik");
        }
        return data;
    },

    async deleteUser(userId) {
        const res = await this.authFetch(`/api/auth/users/${userId}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Foydalanuvchini o'chirishda xatolik");
        }
        return data;
    },

    // ---------------------------------------------------------
    // Dashboard Analytics & Real-Time Stats
    // ---------------------------------------------------------
    async getDashboardStats() {
        const res = await this.authFetch("/api/dashboard/stats");
        return res.json();
    },

    async getDashboardCharts(period = "daily", startDate = null, endDate = null) {
        let url = `/api/dashboard/charts?period=${period}`;
        if (startDate) url += `&start_date=${encodeURIComponent(startDate)}`;
        if (endDate) url += `&end_date=${encodeURIComponent(endDate)}`;
        const res = await this.authFetch(url);
        return res.json();
    },

    // Health
    async getHealth() {
        const res = await fetch("/api/health");
        return res.json();
    },

    // Devices & Telemetry
    async getDevices(type = null, zone = null) {
        let url = "/api/devices";
        const params = new URLSearchParams();
        if (type) params.append("device_type", type);
        if (zone) params.append("zone", zone);
        if (params.toString()) url += "?" + params.toString();
        const res = await this.authFetch(url);
        return res.json();
    },

    async getDevice(id) {
        const res = await this.authFetch(`/api/devices/${id}`);
        return res.json();
    },

    async controlDevice(id, action, value = null, reason = "Operator command") {
        const res = await this.authFetch(`/api/devices/${id}/control`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action, value, reason })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Qurilmani boshqarishda ruxsat yo'q");
        }
        return data;
    },

    async getWaterBalance() {
        const res = await this.authFetch("/api/telemetry/balance");
        return res.json();
    },

    async getDeviceHistory(deviceId, limit = 30) {
        const res = await this.authFetch(`/api/telemetry/history/${deviceId}?limit=${limit}`);
        return res.json();
    },

    // Management (Buildings, Subscribers, Meters)
    async getBuildings() {
        const res = await this.authFetch("/api/management/buildings");
        return res.json();
    },

    async getBuildingDetail(id) {
        const res = await this.authFetch(`/api/management/buildings/${id}`);
        return res.json();
    },

    async getSubscribers(search = null, status = null) {
        let url = "/api/management/subscribers";
        const params = new URLSearchParams();
        if (search) params.append("search", search);
        if (status) params.append("status", status);
        if (params.toString()) url += "?" + params.toString();
        const res = await this.authFetch(url);
        return res.json();
    },

    async getWaterMeters(status = null, meterType = null, search = null) {
        let url = "/api/management/water-meters";
        const params = new URLSearchParams();
        if (status) params.append("status", status);
        if (meterType) params.append("meter_type", meterType);
        if (search) params.append("search", search);
        if (params.toString()) url += "?" + params.toString();
        const res = await this.authFetch(url);
        return res.json();
    },

    async getMeterReadings(meterId, limit = 24) {
        const res = await this.authFetch(`/api/management/water-meters/${meterId}/readings?limit=${limit}`);
        return res.json();
    },

    async getNetworkInfrastructure() {
        const res = await this.authFetch("/api/management/network-infra");
        return res.json();
    },

    // ---------------------------------------------------------
    // Network Infrastructure Management (Virtual Devices CRUD, Filters, Config, Events)
    // ---------------------------------------------------------
    async getNetworkDevices(search = null, deviceType = null, status = null) {
        let url = "/api/network-infra/devices";
        const params = new URLSearchParams();
        if (search) params.append("search", search);
        if (deviceType && deviceType !== "all") params.append("device_type", deviceType);
        if (status && status !== "all") params.append("status", status);
        if (params.toString()) url += "?" + params.toString();
        const res = await this.authFetch(url);
        return res.json();
    },

    async getNetworkDeviceDetail(id) {
        const res = await this.authFetch(`/api/network-infra/devices/${id}`);
        return res.json();
    },

    async createNetworkDevice(deviceData) {
        const res = await this.authFetch("/api/network-infra/devices", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(deviceData)
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Qurilma yaratishda xatolik");
        }
        return data;
    },

    async updateNetworkDevice(id, deviceData) {
        const res = await this.authFetch(`/api/network-infra/devices/${id}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(deviceData)
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Qurilmani yangilashda xatolik");
        }
        return data;
    },

    async deleteNetworkDevice(id) {
        const res = await this.authFetch(`/api/network-infra/devices/${id}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Qurilmani o'chirishda xatolik");
        }
        return data;
    },

    async getNetworkDeviceEvents(id) {
        const res = await this.authFetch(`/api/network-infra/devices/${id}/events`);
        return res.json();
    },

    async updateNetworkDeviceConfig(id, configuration) {
        const res = await this.authFetch(`/api/network-infra/devices/${id}/configuration`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ configuration })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Konfiguratsiyani saqlashda xatolik");
        }
        return data;
    },

    // Network Simulator
    async getTopology() {
        const res = await this.authFetch("/api/network/topology");
        return res.json();
    },

    async getNetworkTopology() {
        return this.getTopology();
    },

    async getNetworkSummary() {
        const res = await this.authFetch("/api/network/summary");
        return res.json();
    },

    async setLinkStatus(linkId, status, latencyMs = null, packetLossPct = null) {
        const res = await this.authFetch(`/api/network/links/${linkId}/status`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                status,
                latency_ms: latencyMs,
                packet_loss_pct: packetLossPct
            })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Tarmoq liniyasini o'zgartirishda ruxsat yo'q");
        }
        return data;
    },

    async repairAllNetworkLinks() {
        const res = await this.authFetch("/api/network/repair", { method: "POST" });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Tarmoqni tiklashda ruxsat yo'q");
        }
        return data;
    },

    // Interactive Topology Editor CRUD & Presets
    async createNetworkNode(nodeData) {
        const res = await this.authFetch("/api/network/nodes", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(nodeData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Tugun yaratishda xatolik");
        return data;
    },

    async updateNetworkNode(nodeId, nodeData) {
        const res = await this.authFetch(`/api/network/nodes/${nodeId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(nodeData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Tugunni yangilashda xatolik");
        return data;
    },

    async deleteNetworkNode(nodeId) {
        const res = await this.authFetch(`/api/network/nodes/${nodeId}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Tugunni o'chirishda xatolik");
        return data;
    },

    async createNetworkLink(linkData) {
        const res = await this.authFetch("/api/network/links", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(linkData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Ulanish yaratishda xatolik");
        return data;
    },

    async updateNetworkLink(linkId, linkData) {
        const res = await this.authFetch(`/api/network/links/${linkId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(linkData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Ulanishni yangilashda xatolik");
        return data;
    },

    async deleteNetworkLink(linkId) {
        const res = await this.authFetch(`/api/network/links/${linkId}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Ulanishni o'chirishda xatolik");
        return data;
    },

    async updateTopologyLayout(positions) {
        const res = await this.authFetch("/api/network/topology/layout", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ positions })
        });
        return res.json();
    },

    async getTopologyPresets() {
        const res = await this.authFetch("/api/network/presets");
        return res.json();
    },

    async saveTopologyPreset(presetData) {
        const res = await this.authFetch("/api/network/presets", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(presetData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Topologiyani saqlashda xatolik");
        return data;
    },

    async loadTopologyPreset(presetId) {
        const res = await this.authFetch(`/api/network/presets/${presetId}/load`, {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Topologiyani yuklashda xatolik");
        return data;
    },

    // Software-Only Network Simulation Engine APIs
    async simulatePing(payload) {
        const res = await this.authFetch("/api/network/simulation/ping", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Ping simulyatsiyasida xatolik");
        return data;
    },

    async simulateTraceroute(payload) {
        const res = await this.authFetch("/api/network/simulation/traceroute", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Traceroute simulyatsiyasida xatolik");
        return data;
    },

    async restartDeviceSimulation(nodeId, durationSeconds = 6) {
        const res = await this.authFetch("/api/network/simulation/restart-device", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ node_id: nodeId, duration_seconds: durationSeconds })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Qurilmani qayta yuklashda xatolik");
        return data;
    },

    async getNodePorts(nodeId) {
        const res = await this.authFetch(`/api/network/simulation/ports/${encodeURIComponent(nodeId)}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Portlar ma'lumotlarini olishda xatolik");
        return data;
    },

    async togglePortState(nodeId, portId, adminState = null) {
        const res = await this.authFetch(`/api/network/simulation/ports/${encodeURIComponent(nodeId)}/${encodeURIComponent(portId)}/toggle`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ admin_state: adminState })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Port holatini o'zgartirishda xatolik");
        return data;
    },

    async updateNodeIPConfig(nodeId, payload) {
        const res = await this.authFetch(`/api/network/simulation/nodes/${encodeURIComponent(nodeId)}/ip-config`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "IP konfiguratsiyasini saqlashda xatolik");
        return data;
    },

    async getFailureScenarios() {
        const res = await this.authFetch("/api/network/simulation/scenarios");
        return res.json();
    },

    async executeFailureScenario(scenarioId) {
        const res = await this.authFetch(`/api/network/simulation/scenarios/${encodeURIComponent(scenarioId)}/execute`, {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Stsenariyni bajarishda xatolik");
        return data;
    },

    async healNetworkSimulation() {
        const res = await this.authFetch("/api/network/simulation/heal", {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Tarmoqni tiklashda xatolik");
        return data;
    },

    async getNetworkEvents(params = {}) {
        const q = new URLSearchParams();
        if (params.severity) q.append("severity", params.severity);
        if (params.node_id) q.append("node_id", params.node_id);
        if (params.event_type) q.append("event_type", params.event_type);
        if (params.search) q.append("search", params.search);
        if (params.limit) q.append("limit", params.limit);
        const res = await this.authFetch(`/api/network/simulation/events?${q.toString()}`);
        return res.json();
    },

    // IP, Subnet Calculation, VLAN, and DHCP Simulation APIs
    async calculateSubnet(ipAddress, prefixOrMask = "24") {
        const res = await this.authFetch("/api/network/subnet/calculate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ip_address: ipAddress, prefix_or_mask: String(prefixOrMask) })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "IP va subnet hisoblashda xatolik");
        return data;
    },

    async divideSubnet(payload) {
        const res = await this.authFetch("/api/network/subnet/divide", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Subnet ajratishda xatolik");
        return data;
    },

    async validateGateway(gatewayIp, subnetCidr) {
        const res = await this.authFetch("/api/network/subnet/validate-gateway", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ gateway_ip: gatewayIp, subnet_cidr: subnetCidr })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Shlyuzni tekshirishda xatolik");
        return data;
    },

    async getVlans() {
        const res = await this.authFetch("/api/network/vlans");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "VLANlar ro'yxatini olishda xatolik");
        return data;
    },

    async createVlan(vlanData) {
        const res = await this.authFetch("/api/network/vlans", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(vlanData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "VLAN yaratishda xatolik");
        return data;
    },

    async updateVlan(vlanId, vlanData) {
        const res = await this.authFetch(`/api/network/vlans/${encodeURIComponent(vlanId)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(vlanData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "VLANni yangilashda xatolik");
        return data;
    },

    async deleteVlan(vlanId) {
        const res = await this.authFetch(`/api/network/vlans/${encodeURIComponent(vlanId)}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "VLANni o'chirishda xatolik");
        return data;
    },

    async assignPortVlan(payload) {
        const res = await this.authFetch("/api/network/vlans/assign-port", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Portga VLAN biriktirishda xatolik");
        return data;
    },

    async getDhcpPools() {
        const res = await this.authFetch("/api/network/dhcp/pools");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "DHCP hovuzlarini olishda xatolik");
        return data;
    },

    async createDhcpPool(poolData) {
        const res = await this.authFetch("/api/network/dhcp/pools", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(poolData)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "DHCP hovuzini yaratishda xatolik");
        return data;
    },

    async requestDhcpLease(payload) {
        const res = await this.authFetch("/api/network/dhcp/request-lease", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "DHCP ijarasi olishda xatolik");
        return data;
    },

    async releaseDhcpLease(leaseId) {
        const res = await this.authFetch(`/api/network/dhcp/release-lease/${encodeURIComponent(leaseId)}`, {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "DHCP ijarasini ozod qilishda xatolik");
        return data;
    },

    async getDhcpLeases(poolId = null) {
        let url = "/api/network/dhcp/leases";
        if (poolId) url += `?pool_id=${encodeURIComponent(poolId)}`;
        const res = await this.authFetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "DHCP ijaralarini olishda xatolik");
        return data;
    },

    // Alarms
    async getAlarms(severity = null, activeOnly = true) {
        let url = `/api/alarms?active_only=${activeOnly}`;
        if (severity) url += `&severity=${severity}`;
        const res = await this.authFetch(url);
        return res.json();
    },

    async acknowledgeAlarm(alarmId, operator = "SCADA_OPERATOR", note = null) {
        const res = await this.authFetch(`/api/alarms/${alarmId}/acknowledge`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ operator, note })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Avariyani tasdiqlashda ruxsat yo'q");
        }
        return data;
    },

    async autoMitigate(actionType) {
        const res = await this.authFetch("/api/alarms/auto-mitigate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action_type: actionType })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Avariyani avto-bartaraf etishda ruxsat yo'q");
        }
        return data;
    },

    // Simulation
    async getSimState() {
        const res = await this.authFetch("/api/simulation/state");
        return res.json();
    },

    async controlSim(action, speedMultiplier = 1.0) {
        const res = await this.authFetch("/api/simulation/control", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action, speed_multiplier: speedMultiplier })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Simulyatsiyani boshqarishda ruxsat yo'q");
        }
        return data;
    },

    async injectAnomaly(anomalyType, targetId, intensity = 1.0, durationSeconds = 120) {
        const res = await this.authFetch("/api/simulation/anomaly", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                anomaly_type: anomalyType,
                target_id: targetId,
                intensity: parseFloat(intensity),
                duration_seconds: parseInt(durationSeconds)
            })
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Anomaliya yuborishda ruxsat yo'q");
        }
        return data;
    },

    async clearAllAnomalies() {
        const res = await this.authFetch("/api/simulation/clear", { method: "POST" });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Anomaliyalarni tozalashda ruxsat yo'q");
        }
        return data;
    },

    async getScenarios() {
        const res = await this.authFetch("/api/simulation/scenarios");
        return res.json();
    },

    async activateScenario(scenarioId) {
        const res = await this.authFetch(`/api/simulation/scenarios/${scenarioId}/activate`, { method: "POST" });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.detail || "Ssenariyni faollashtirishda ruxsat yo'q");
        }
        return data;
    },

    async getAuditTrail(limit = 50) {
        const res = await this.authFetch(`/api/simulation/audit?limit=${limit}`);
        return res.json();
    },

    async getMqttMessages(limit = 30) {
        const res = await this.authFetch(`/api/simulation/mqtt?limit=${limit}`);
        return res.json();
    },

    // ---------------------------------------------------------
    // Subscriber Access Network (FTTH / GPON) APIs
    // ---------------------------------------------------------
    async getAccessSummary() {
        const res = await this.authFetch("/api/access/summary");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Optik tarmoq statistikasini olishda xatolik");
        return data;
    },

    async calculateOpticalBudget(payload) {
        const res = await this.authFetch("/api/access/calculate-budget", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Optik quvvatni hisoblashda xatolik");
        return data;
    },

    async getOlts() {
        const res = await this.authFetch("/api/access/olts");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "OLT qurilmalari ro'yxatini olishda xatolik");
        return data;
    },

    async createOlt(payload) {
        const res = await this.authFetch("/api/access/olts", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "OLT yaratishda xatolik");
        return data;
    },

    async updateOlt(oltId, payload) {
        const res = await this.authFetch(`/api/access/olts/${encodeURIComponent(oltId)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "OLTni yangilashda xatolik");
        return data;
    },

    async deleteOlt(oltId) {
        const res = await this.authFetch(`/api/access/olts/${encodeURIComponent(oltId)}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "OLTni o'chirishda xatolik");
        return data;
    },

    async createPonPort(oltId, payload) {
        const res = await this.authFetch(`/api/access/olts/${encodeURIComponent(oltId)}/ports`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "PON portini yaratishda xatolik");
        return data;
    },

    async togglePonPort(portId, adminState = null) {
        let url = `/api/access/ports/${encodeURIComponent(portId)}/toggle`;
        if (adminState) url += `?admin_state=${adminState}`;
        const res = await this.authFetch(url, { method: "POST" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "PON port holatini o'zgartirishda xatolik");
        return data;
    },

    async getOnus(params = {}) {
        const q = new URLSearchParams();
        if (params.status) q.append("status", params.status);
        if (params.olt_id) q.append("olt_id", params.olt_id);
        if (params.pon_port_id) q.append("pon_port_id", params.pon_port_id);
        if (params.search) q.append("search", params.search);
        const res = await this.authFetch(`/api/access/onus?${q.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "ONU qurilmalarini olishda xatolik");
        return data;
    },

    async getOnuDetail(onuId) {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "ONU tafsilotlarini olishda xatolik");
        return data;
    },

    async registerOnu(payload) {
        const res = await this.authFetch("/api/access/onus", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "ONU ro'yxatdan o'tkazishda xatolik");
        return data;
    },

    async updateOnu(onuId, payload) {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "ONU yangilashda xatolik");
        return data;
    },

    async deleteOnu(onuId) {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}`, {
            method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "ONU o'chirishda xatolik");
        return data;
    },

    async assignSubscriberToOnu(onuId, subscriberId) {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}/assign-subscriber`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ subscriber_id: subscriberId })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Abonentni biriktirishda xatolik");
        return data;
    },

    async simulateOnuDisconnect(onuId, reason = "fiber_cut") {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}/simulate-disconnect`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ reason })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Aloqani uzish simulyatsiyasida xatolik");
        return data;
    },

    async simulateOnuReconnect(onuId) {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}/simulate-reconnect`, {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Qayta ulanish simulyatsiyasida xatolik");
        return data;
    },

    async simulateOnuAttenuation(onuId, addedAttenuationDb = 6.0) {
        const res = await this.authFetch(`/api/access/onus/${encodeURIComponent(onuId)}/simulate-attenuation`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ added_attenuation_db: parseFloat(addedAttenuationDb) })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Optik degradatsiya simulyatsiyasida xatolik");
        return data;
    },

    async getOpticalTopologyTree() {
        const res = await this.authFetch("/api/access/topology-tree");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Optik topologiya daraxtini olishda xatolik");
        return data;
    },

    // ---------------------------------------------------------
    // Smart Water Monitoring & Virtual Sensors APIs
    // ---------------------------------------------------------
    async getWaterMonitoringOverview(buildingId = "BLD-01", startDate = null, endDate = null) {
        const q = new URLSearchParams();
        if (buildingId) q.set("building_id", buildingId);
        if (startDate) q.set("start_date", startDate);
        if (endDate) q.set("end_date", endDate);
        const res = await this.authFetch(`/api/water-monitoring/overview?${q.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Monitoring ma'lumotlarini yuklashda xatolik");
        return data;
    },

    async getWaterMonitoringStatistics(buildingId = "BLD-01", meterId = null, period = "daily", startDate = null, endDate = null) {
        const q = new URLSearchParams();
        if (buildingId) q.set("building_id", buildingId);
        if (meterId) q.set("meter_id", meterId);
        if (period) q.set("period", period);
        if (startDate) q.set("start_date", startDate);
        if (endDate) q.set("end_date", endDate);
        const res = await this.authFetch(`/api/water-monitoring/statistics?${q.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Iste'mol statistikasini yuklashda xatolik");
        return data;
    },

    async compareApartments(buildingId = "BLD-01", apartmentIds = null, startDate = null, endDate = null) {
        const q = new URLSearchParams();
        if (buildingId) q.set("building_id", buildingId);
        if (apartmentIds) q.set("apartment_ids", Array.isArray(apartmentIds) ? apartmentIds.join(",") : apartmentIds);
        if (startDate) q.set("start_date", startDate);
        if (endDate) q.set("end_date", endDate);
        const res = await this.authFetch(`/api/water-monitoring/compare?${q.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Xonadonlarni solishtirishda xatolik");
        return data;
    },

    async getMeterHistory(meterId, startDate = null, endDate = null, limit = 100) {
        const q = new URLSearchParams();
        if (startDate) q.set("start_date", startDate);
        if (endDate) q.set("end_date", endDate);
        if (limit) q.set("limit", limit);
        const res = await this.authFetch(`/api/water-monitoring/meters/${encodeURIComponent(meterId)}/history?${q.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Hisoblagich tarixini yuklashda xatolik");
        return data;
    },

    getWaterMonitoringExportUrl(format = "csv", buildingId = "BLD-01", startDate = null, endDate = null) {
        const q = new URLSearchParams();
        q.set("format", format);
        if (buildingId) q.set("building_id", buildingId);
        if (startDate) q.set("start_date", startDate);
        if (endDate) q.set("end_date", endDate);
        return `/api/water-monitoring/export?${q.toString()}`;
    },

    async controlWaterMonitoringSimulation(action, speedMultiplier = 1.0, seconds = 60.0, persist = false) {
        const res = await this.authFetch("/api/water-monitoring/simulation/control", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                action,
                speed_multiplier: speedMultiplier,
                seconds,
                persist
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Simulyatsiyani boshqarishda xatolik");
        return data;
    },

    async setWaterMonitoringMeterScenario(meterId, scenario, intensity = 1.0) {
        const res = await this.authFetch(`/api/water-monitoring/meters/${encodeURIComponent(meterId)}/scenario`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                scenario,
                intensity: parseFloat(intensity)
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Ssenariyni o'rnatishda xatolik");
        return data;
    },

    // -------------------------------------------------------------
    // MODULE: Intelligent Water Anomaly & Leak Detection API
    // -------------------------------------------------------------
    async getLeakDetectionAlerts(params = {}) {
        const q = new URLSearchParams();
        if (params.building_id) q.set("building_id", params.building_id);
        if (params.floor_number !== undefined && params.floor_number !== null && params.floor_number !== "") {
            q.set("floor_number", params.floor_number);
        }
        if (params.apartment_number) q.set("apartment_number", params.apartment_number);
        if (params.meter_id) q.set("meter_id", params.meter_id);
        if (params.severity) q.set("severity", params.severity);
        if (params.anomaly_type) q.set("anomaly_type", params.anomaly_type);
        if (params.is_resolved !== undefined && params.is_resolved !== null && params.is_resolved !== "") {
            q.set("is_resolved", params.is_resolved);
        }
        if (params.is_suspected_leak !== undefined && params.is_suspected_leak !== null && params.is_suspected_leak !== "") {
            q.set("is_suspected_leak", params.is_suspected_leak);
        }
        if (params.limit) q.set("limit", params.limit);
        if (params.offset) q.set("offset", params.offset);

        const res = await this.authFetch(`/api/leak-detection/alerts?${q.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Sizib chiqish ogohlantirishlarini yuklashda xatolik");
        return data;
    },

    async getLeakDetectionAlertDetail(alertId) {
        const res = await this.authFetch(`/api/leak-detection/alerts/${alertId}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `Ogohlantirish #${alertId} tafsilotlarini yuklashda xatolik`);
        return data;
    },

    async acknowledgeLeakDetectionAlert(alertId, operator = "Operator", note = null) {
        const res = await this.authFetch(`/api/leak-detection/alerts/${alertId}/acknowledge`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ operator, note })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `Ogohlantirish #${alertId}ni tasdiqlashda xatolik`);
        return data;
    },

    async resolveLeakDetectionAlert(alertId, operator = "Operator", note = null) {
        const res = await this.authFetch(`/api/leak-detection/alerts/${alertId}/resolve`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ operator, note })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `Ogohlantirish #${alertId}ni bartaraf etishda xatolik`);
        return data;
    },

    async getLeakDetectionRules() {
        const res = await this.authFetch("/api/leak-detection/rules");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Aniqlash qoidalarini yuklashda xatolik");
        return data;
    },

    async updateLeakDetectionRule(ruleId, updates) {
        const res = await this.authFetch(`/api/leak-detection/rules/${ruleId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(updates)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `Qoida '${ruleId}'ni yangilashda xatolik`);
        return data;
    },

    async resetLeakDetectionRules() {
        const res = await this.authFetch("/api/leak-detection/rules/reset", {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Qoidalarni dastlabki holatga qaytarishda xatolik");
        return data;
    },

    async scanLeakDetectionMeters(buildingId = "BLD-01") {
        const res = await this.authFetch(`/api/leak-detection/scan?building_id=${encodeURIComponent(buildingId)}`, {
            method: "POST"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Datchiklarni skanerlashda xatolik");
        return data;
    },

    async runLeakDetectionTestScenario(scenarioType, config = {}) {
        const res = await this.authFetch(`/api/leak-detection/scenarios/${encodeURIComponent(scenarioType)}/test`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(config)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `Ssenariy '${scenarioType}'ni sinashda xatolik`);
        return data;
    },

    async getLeakDetectionStats(buildingId = null) {
        const q = buildingId ? `?building_id=${encodeURIComponent(buildingId)}` : "";
        const res = await this.authFetch(`/api/leak-detection/statistics${q}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Statistikani yuklashda xatolik");
        return data;
    },

    // =========================================================================
    // 10. ACADEMIC & INDUSTRIAL REPORTING SYSTEM API
    // =========================================================================
    async getReportTypes() {
        const res = await this.authFetch("/api/reports/types");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Hisobot turlarini yuklashda xatolik");
        return data.reports || [];
    },

    async getReportFilterOptions() {
        const res = await this.authFetch("/api/reports/filter-options");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Hisobot filtrlarini yuklashda xatolik");
        return data.options || {};
    },

    async getReportPreview(params = {}) {
        const qs = new URLSearchParams();
        for (const [k, v] of Object.entries(params)) {
            if (v !== null && v !== undefined && v !== "") {
                qs.append(k, v);
            }
        }
        const res = await this.authFetch(`/api/reports/preview?${qs.toString()}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Hisobot ma'lumotlarini yuklashda xatolik");
        return data.report;
    },

    getReportExportUrl(params = {}) {
        const qs = new URLSearchParams();
        for (const [k, v] of Object.entries(params)) {
            if (v !== null && v !== undefined && v !== "") {
                qs.append(k, v);
            }
        }
        return `/api/reports/export?${qs.toString()}`;
    }
};
