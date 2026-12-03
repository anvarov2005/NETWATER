/**
 * NETWATER - Clean Event-Driven Real-Time WebSocket Architecture
 * STRICTLY SOFTWARE-BASED (NO EXTERNAL CLOUD SERVICES REQUIRED).
 * 
 * Features:
 * - Resilient WebSocket stream connecting to /ws/telemetry
 * - Latency ping-pong tracking (round-trip time ms) & connected clients counter
 * - Automatic exponential backoff reconnection with jitter
 * - Connection status monitoring with glowing indicator badge & tooltip
 * - Live dashboard statistics updates
 * - Live virtual sensor readings telemetry updates
 * - Live network simulation status updates
 * - Full Notification Center drawer with live alert cards
 * - Real-time alert acknowledgment & resolution synchronized across all browser clients
 */

class TelemetrySocket {
    constructor() {
        this.ws = null;
        this.listeners = [];
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 50;
        this.isConnected = false;
        this.isReconnecting = false;
        this.latencyMs = 0;
        this.connectedClients = 1;
        this.sequenceNumber = 0;
        this.lastAlarmIds = new Set();
        this.pingInterval = null;
        this.hasShownDisconnectToast = false;
    }

    connect() {
        const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const host = window.location.host;
        const url = `${protocol}//${host}/ws/telemetry`;

        try {
            this.ws = new WebSocket(url);

            this.ws.onopen = () => {
                this.isConnected = true;
                this.isReconnecting = false;
                const wasReconnect = this.reconnectAttempts > 0;
                this.reconnectAttempts = 0;
                this._updateStatusBadge("online");

                if (wasReconnect && typeof showToast === "function") {
                    showToast("✅ Jonli telemetriya aloqasi qayta tiklandi!", "success");
                }
                this.hasShownDisconnectToast = false;

                // Start ping-pong latency check
                this._startPingInterval();

                // Request initial fresh snapshot
                this.requestSnapshot();
            };

            this.ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    this._routeMessage(data);
                } catch (e) {
                    console.error("WebSocket message parse error:", e);
                }
            };

            this.ws.onclose = () => {
                this.isConnected = false;
                this._stopPingInterval();
                this._updateStatusBadge("reconnecting");

                if (!this.hasShownDisconnectToast && typeof showToast === "function") {
                    showToast("⚠️ Server bilan jonli aloqa uzildi. Qayta ulanmoqda...", "warning");
                    this.hasShownDisconnectToast = true;
                }

                this._scheduleReconnect();
            };

            this.ws.onerror = (err) => {
                console.warn("WebSocket stream error:", err);
                if (this.ws) {
                    this.ws.close();
                }
            };
        } catch (e) {
            console.error("WebSocket connection failure:", e);
            this._scheduleReconnect();
        }
    }

    _scheduleReconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            this._updateStatusBadge("offline");
            return;
        }

        this.reconnectAttempts++;
        this.isReconnecting = true;
        this._updateStatusBadge("reconnecting");

        // Exponential backoff with random jitter (1.0s to 5.0s)
        const baseDelay = Math.min(5000, 1000 * Math.pow(1.4, this.reconnectAttempts));
        const jitter = Math.random() * 500;
        const delay = baseDelay + jitter;

        setTimeout(() => {
            if (!this.isConnected) {
                this.connect();
            }
        }, delay);
    }

    _startPingInterval() {
        this._stopPingInterval();
        this.pingInterval = setInterval(() => {
            if (this.isConnected && this.ws && this.ws.readyState === WebSocket.OPEN) {
                const clientTime = Date.now();
                this.ws.send(JSON.stringify({
                    action: "ping",
                    client_time: clientTime
                }));
            }
        }, 8000);
    }

    _stopPingInterval() {
        if (this.pingInterval) {
            clearInterval(this.pingInterval);
            this.pingInterval = null;
        }
    }

    _updateStatusBadge(status) {
        const badge = document.getElementById("ws-status-indicator");
        const clientStatusText = document.getElementById("notif-client-status");

        if (status === "online") {
            if (badge) {
                badge.className = "status-dot online";
                badge.title = `🟢 Jonli aloqa o'rnatilgan (WebSocket Online | Latency: ${this.latencyMs}ms | Mijozlar: ${this.connectedClients})`;
            }
            if (clientStatusText) {
                clientStatusText.textContent = `🟢 Aloqa faol (${this.latencyMs}ms | ${this.connectedClients} ta mijoz)`;
                clientStatusText.style.color = "var(--emerald, #10b981)";
            }
        } else if (status === "reconnecting") {
            if (badge) {
                badge.className = "status-dot reconnecting";
                badge.title = `🟡 Qayta ulanmoqda (Urinish: #${this.reconnectAttempts})...`;
            }
            if (clientStatusText) {
                clientStatusText.textContent = `🟡 Qayta ulanmoqda (#${this.reconnectAttempts})...`;
                clientStatusText.style.color = "var(--amber, #f59e0b)";
            }
        } else {
            if (badge) {
                badge.className = "status-dot offline";
                badge.title = "🔴 Aloqa uzilgan (WebSocket Offline)";
            }
            if (clientStatusText) {
                clientStatusText.textContent = "🔴 Aloqa uzilgan";
                clientStatusText.style.color = "var(--crimson, #f43f5e)";
            }
        }
    }

    _routeMessage(data) {
        if (data.seq !== undefined) {
            this.sequenceNumber = data.seq;
        }
        if (data.connected_clients !== undefined) {
            this.connectedClients = data.connected_clients;
        }

        // Pong response for latency measurement
        if (data.type === "pong") {
            if (data.client_time) {
                this.latencyMs = Math.max(1, Date.now() - data.client_time);
                this._updateStatusBadge("online");
            }
            return;
        }

        // Telemetry Update
        if (data.type === "telemetry_update") {
            this._handleTelemetryUpdate(data);
        }

        // Multi-client synchronization: Alert Acknowledged
        else if (data.type === "alert_acknowledged") {
            this._handleRemoteAlertAcknowledged(data);
        }

        // Multi-client synchronization: Alert Resolved
        else if (data.type === "alert_resolved") {
            this._handleRemoteAlertResolved(data);
        }
    }

    _handleTelemetryUpdate(data) {
        // 1. Audio buzzer check for critical alarms
        if (data.alarms && Array.isArray(data.alarms)) {
            let hasNewCritical = false;
            for (const alm of data.alarms) {
                if (alm.severity === "critical" && !alm.is_acknowledged && !this.lastAlarmIds.has(alm.id)) {
                    hasNewCritical = true;
                }
            }
            if (hasNewCritical && window.tacticalAudio) {
                tacticalAudio.playCriticalAlarm();
            }
            this.lastAlarmIds = new Set(data.alarms.map(a => a.id));
        }

        // 2. Update Notification Center with fresh alert telemetry
        if (window.NotificationCenter) {
            NotificationCenter.updateFromTelemetry(data);
        }

        // 3. Notify all registered component listeners
        for (const listener of this.listeners) {
            try {
                listener(data);
            } catch (e) {
                console.error("Error in telemetry listener:", e);
            }
        }
    }

    _handleRemoteAlertAcknowledged(data) {
        if (window.NotificationCenter) {
            NotificationCenter.markItemAcknowledged(data.alert_id);
        }
        if (window.LeakDetectionModule && typeof LeakDetectionModule.loadAll === "function") {
            LeakDetectionModule.loadAll();
        }
        if (typeof showToast === "function") {
            showToast(`Ogohlantirish #${data.alert_id} tasdiqlandi (${data.operator || "Operator"})`, "info");
        }
    }

    _handleRemoteAlertResolved(data) {
        if (window.NotificationCenter) {
            NotificationCenter.removeItem(data.alert_id);
        }
        if (window.LeakDetectionModule && typeof LeakDetectionModule.loadAll === "function") {
            LeakDetectionModule.loadAll();
        }
        if (typeof showToast === "function") {
            showToast(`Ogohlantirish #${data.alert_id} bartaraf etildi!`, "success");
        }
    }

    addListener(fn) {
        this.listeners.push(fn);
    }

    removeListener(fn) {
        this.listeners = this.listeners.filter(l => l !== fn);
    }

    requestSnapshot() {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ action: "request_snapshot" }));
        }
    }

    sendAcknowledgeAlert(alertId, alertType = "water_alert", operator = "Operator", note = "") {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({
                action: "acknowledge_alert",
                alert_id: alertId,
                alert_type: alertType,
                operator,
                note
            }));
        }
    }

    sendResolveAlert(alertId, alertType = "water_alert", operator = "Operator", note = "") {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({
                action: "resolve_alert",
                alert_id: alertId,
                alert_type: alertType,
                operator,
                note
            }));
        }
    }
}

// -------------------------------------------------------------
// Notification Center Controller
// -------------------------------------------------------------
const NotificationCenter = {
    state: {
        isOpen: false,
        activeFilter: "all", // "all" | "leaks" | "critical"
        alerts: []
    },

    init() {
        const bellBtn = document.getElementById("btn-notification-bell");
        const dropdown = document.getElementById("notification-center-dropdown");
        const markAllBtn = document.getElementById("btn-mark-all-read");
        const linkViewAll = document.getElementById("link-notif-view-all");

        if (bellBtn) {
            bellBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                this.toggle();
            });
        }

        if (markAllBtn) {
            markAllBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                this.acknowledgeAll();
            });
        }

        if (linkViewAll) {
            linkViewAll.addEventListener("click", (e) => {
                e.preventDefault();
                this.close();
                if (typeof switchTab === "function") {
                    switchTab("alerts");
                }
            });
        }

        // Filter tabs
        const tabBtns = document.querySelectorAll(".notif-tab-btn");
        tabBtns.forEach(btn => {
            btn.addEventListener("click", (e) => {
                e.stopPropagation();
                tabBtns.forEach(b => b.classList.remove("active"));
                btn.classList.add("active");
                this.state.activeFilter = btn.dataset.filter || "all";
                this.render();
            });
        });

        // Close dropdown when clicking outside
        document.addEventListener("click", (e) => {
            if (this.state.isOpen && dropdown && !dropdown.contains(e.target) && !bellBtn.contains(e.target)) {
                this.close();
            }
        });
    },

    toggle() {
        if (this.state.isOpen) {
            this.close();
        } else {
            this.open();
        }
    },

    open() {
        const dropdown = document.getElementById("notification-center-dropdown");
        if (dropdown) {
            dropdown.classList.add("open");
            this.state.isOpen = true;
            this.render();
        }
    },

    close() {
        const dropdown = document.getElementById("notification-center-dropdown");
        if (dropdown) {
            dropdown.classList.remove("open");
            this.state.isOpen = false;
        }
    },

    updateFromTelemetry(packet) {
        const allAlerts = [];

        // 1. Water leak & anomaly alerts
        if (packet.water_alerts && Array.isArray(packet.water_alerts)) {
            packet.water_alerts.forEach(a => {
                allAlerts.push({
                    id: a.id,
                    type: "water_alert",
                    anomaly_type: a.anomaly_type,
                    title: a.title_uz || a.title_ru,
                    severity: (a.severity || "Warning").toLowerCase(),
                    location: `Bino #${a.building_id || 1}, Qavat ${a.floor_number || 1}, Xonadon №${a.apartment_number || "--"}`,
                    meter_id: a.meter_id,
                    time: a.detection_time,
                    measured_values: a.measured_values,
                    recommended_action: a.recommended_inspection_action || a.recommended_action,
                    is_suspected_leak: Boolean(a.is_suspected_leak),
                    is_acknowledged: Boolean(a.is_acknowledged),
                    is_resolved: Boolean(a.is_resolved)
                });
            });
        }

        // 2. SCADA process alarms
        if (packet.alarms && Array.isArray(packet.alarms)) {
            packet.alarms.forEach(a => {
                if (!a.is_resolved) {
                    allAlerts.push({
                        id: a.id,
                        type: "scada_alarm",
                        anomaly_type: a.code || "SCADA",
                        title: a.title_uz || a.title_ru,
                        severity: (a.severity || "warning").toLowerCase(),
                        location: `SCADA: ${a.device_id || a.node_id || "Tizim"}`,
                        meter_id: null,
                        time: a.timestamp,
                        measured_values: null,
                        recommended_action: a.description_uz || a.description_ru,
                        is_suspected_leak: false,
                        is_acknowledged: Boolean(a.is_acknowledged),
                        is_resolved: Boolean(a.is_resolved)
                    });
                }
            });
        }

        this.state.alerts = allAlerts;
        this.updateBadgeCounts();
        if (this.state.isOpen) {
            this.render();
        }
    },

    updateBadgeCounts() {
        const unack = this.state.alerts.filter(a => !a.is_acknowledged && !a.is_resolved);
        const unackCount = unack.length;

        const badge = document.getElementById("notification-badge");
        const bellBtn = document.getElementById("btn-notification-bell");

        if (badge) {
            badge.textContent = unackCount;
            badge.style.display = unackCount > 0 ? "inline-block" : "none";
        }

        if (bellBtn) {
            if (unackCount > 0) {
                bellBtn.classList.add("has-unacknowledged");
            } else {
                bellBtn.classList.remove("has-unacknowledged");
            }
        }

        // Tab sub-counters
        const elAll = document.getElementById("notif-count-all");
        const elLeaks = document.getElementById("notif-count-leaks");
        const elCrit = document.getElementById("notif-count-crit");

        if (elAll) elAll.textContent = this.state.alerts.length;
        if (elLeaks) elLeaks.textContent = this.state.alerts.filter(a => a.is_suspected_leak).length;
        if (elCrit) elCrit.textContent = this.state.alerts.filter(a => a.severity === "critical").length;
    },

    render() {
        const container = document.getElementById("notification-items-list");
        if (!container) return;

        let items = this.state.alerts.filter(a => !a.is_resolved);

        if (this.state.activeFilter === "leaks") {
            items = items.filter(a => a.is_suspected_leak);
        } else if (this.state.activeFilter === "critical") {
            items = items.filter(a => a.severity === "critical");
        }

        container.innerHTML = "";

        if (items.length === 0) {
            container.innerHTML = `
                <div style="text-align: center; padding: 24px; color: var(--text-muted); font-size: 12px;">
                    <svg viewBox="0 0 24 24" style="width: 28px; height: 28px; fill: var(--emerald, #10b981); margin-bottom: 6px; display: inline-block;"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>
                    <div>Yangi xabarnomalar mavjud emas.</div>
                    <div style="font-size: 10px; opacity: 0.8; margin-top: 2px;">Barcha virtual datchiklar xavfsiz holatda.</div>
                </div>
            `;
            return;
        }

        items.forEach(item => {
            const card = document.createElement("div");
            card.className = `notification-item-card sev-${item.severity}`;

            const timeStr = item.time ? new Date(item.time).toLocaleTimeString() : "Hozirgina";
            let mvSnippet = "";
            if (item.measured_values) {
                const mv = item.measured_values;
                if (mv.flow_rate_lpm !== undefined) mvSnippet += `Q: ${mv.flow_rate_lpm} L/daq `;
                if (mv.pressure_bar !== undefined) mvSnippet += `| P: ${mv.pressure_bar} bar`;
            }

            const leakTag = item.is_suspected_leak
                ? `<span class="badge" style="background: rgba(245,158,11,0.2); color: #f59e0b; border: 1px solid rgba(245,158,11,0.4); font-size: 9px; padding: 1px 4px;">⚠️ Shubhali sizish</span>`
                : "";

            let actionHtml = `<div style="display: flex; gap: 4px; margin-top: 4px; justify-content: flex-end;">`;
            if (!item.is_acknowledged) {
                actionHtml += `<button class="btn btn-xs btn-outline" onclick="NotificationCenter.ackItem(${item.id}, '${item.type}')" style="font-size: 9px; padding: 2px 6px;">Tasdiqlash</button>`;
            }
            actionHtml += `<button class="btn btn-xs btn-primary" onclick="NotificationCenter.resolveItem(${item.id}, '${item.type}')" style="font-size: 9px; padding: 2px 6px;">Bartaraf etish</button>`;
            actionHtml += `</div>`;

            card.innerHTML = `
                <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 6px;">
                    <div style="font-size: 11px; font-weight: 700; color: var(--text-primary); line-height: 1.3;">
                        ${item.title}
                    </div>
                    <span style="font-size: 9px; color: var(--text-muted); white-space: nowrap;">${timeStr}</span>
                </div>
                <div style="display: flex; gap: 6px; align-items: center; flex-wrap: wrap;">
                    <span style="font-size: 10px; color: var(--cyan, #00f0ff);">${item.location}</span>
                    ${leakTag}
                </div>
                ${mvSnippet ? `<div style="font-size: 10px; color: var(--text-secondary); font-family: monospace;">${mvSnippet}</div>` : ""}
                ${actionHtml}
            `;

            container.appendChild(card);
        });
    },

    async ackItem(alertId, alertType) {
        const op = localStorage.getItem("netwater_username") || "Operator";
        telemetrySocket.sendAcknowledgeAlert(alertId, alertType, op, "Xabarlar markazidan tasdiqlandi");
        this.markItemAcknowledged(alertId);
    },

    async resolveItem(alertId, alertType) {
        const note = prompt("Bartaraf etish bo'yicha qisqa izoh:", "Xabarlar markazidan hal etildi");
        if (note === null) return;
        const op = localStorage.getItem("netwater_username") || "Operator";
        telemetrySocket.sendResolveAlert(alertId, alertType, op, note || "Hal etildi");
        this.removeItem(alertId);
    },

    async acknowledgeAll() {
        const unack = this.state.alerts.filter(a => !a.is_acknowledged && !a.is_resolved);
        const op = localStorage.getItem("netwater_username") || "Operator";
        for (const item of unack) {
            telemetrySocket.sendAcknowledgeAlert(item.id, item.type, op, "Barchasi tasdiqlandi");
            item.is_acknowledged = true;
        }
        this.updateBadgeCounts();
        this.render();
        if (typeof showToast === "function") {
            showToast("Barcha faol xabarnomalar tasdiqlandi", "info");
        }
    },

    markItemAcknowledged(alertId) {
        const item = this.state.alerts.find(a => a.id === alertId);
        if (item) {
            item.is_acknowledged = true;
            this.updateBadgeCounts();
            this.render();
        }
    },

    removeItem(alertId) {
        this.state.alerts = this.state.alerts.filter(a => a.id !== alertId);
        this.updateBadgeCounts();
        this.render();
    }
};

// Singleton instances
const telemetrySocket = new TelemetrySocket();
window.telemetrySocket = telemetrySocket;
window.NotificationCenter = NotificationCenter;

document.addEventListener("DOMContentLoaded", () => {
    NotificationCenter.init();
    telemetrySocket.connect();
});
