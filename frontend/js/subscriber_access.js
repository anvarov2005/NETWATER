/**
 * NETWATER - Subscriber Access Network (FTTH / GPON) Frontend Controller
 * Manages Virtual OLTs, PON Ports, ODN Splitters, ONUs, Ethernet & Wi-Fi Access,
 * Optical Signal Simulations (LOS, Ranging, Attenuation), and Subscriber Bindings.
 */

let currentAccessSummary = null;
let currentOnusList = [];
let currentOltsList = [];
let activeAccessSubTab = "ftth";

// ============================================================================
// Initialization & Sub-Tab Navigation
// ============================================================================

function initSubscriberAccess() {
    loadAccessSummary();
    loadOnusTable();
    loadOltsView();
}

function switchAccessSubTab(tabName) {
    activeAccessSubTab = tabName;
    if (window.tacticalAudio) tacticalAudio.playClick();

    const tabs = ["ftth", "olts", "tree", "subscribers"];
    tabs.forEach(t => {
        const btn = document.getElementById(`access-tab-btn-${t}`);
        const pane = document.getElementById(`access-pane-${t}`);
        if (btn) btn.classList.toggle("active", t === tabName);
        if (pane) pane.classList.toggle("active", t === tabName);
    });

    if (tabName === "ftth") {
        loadAccessSummary();
        loadOnusTable();
    } else if (tabName === "olts") {
        loadOltsView();
    } else if (tabName === "tree") {
        loadOpticalTopologyTree();
    } else if (tabName === "subscribers") {
        if (window.loadSubscribersTableOnly) window.loadSubscribersTableOnly();
    }
}

// ============================================================================
// 1. Optical Telemetry & Summary KPIs
// ============================================================================

async function loadAccessSummary() {
    try {
        const data = await API.getAccessSummary();
        currentAccessSummary = data;

        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val ?? "--";
        };

        setVal("access-kpi-olts", `${data.online_olts} / ${data.total_olts}`);
        setVal("access-kpi-ports", `${data.active_pon_ports} / ${data.total_pon_ports}`);
        setVal("access-kpi-onus", Number(data.total_onus).toLocaleString());
        setVal("access-kpi-online", `${data.online_onus} faol`);
        setVal("access-kpi-avg-power", `${data.avg_rx_power_dbm} dBm`);
        setVal("access-kpi-capacity", `${data.capacity_utilization_pct}%`);

        // Render Signal Distribution Gauge Bar
        renderSignalDistributionBar(data.signal_distribution, data.total_onus);
    } catch (e) {
        console.error("Error loading access summary:", e);
    }
}

function renderSignalDistributionBar(dist, total) {
    const bar = document.getElementById("access-signal-distribution-bar");
    if (!bar || !dist || total === 0) return;

    const optPct = Math.round((dist.optimal / total) * 100);
    const marPct = Math.round((dist.marginal / total) * 100);
    const critPct = Math.round((dist.critical / total) * 100);
    const losPct = Math.max(0, 100 - optPct - marPct - critPct);

    bar.innerHTML = `
        <div style="display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: rgba(255,255,255,0.06); margin-top: 6px;">
            <div style="width: ${optPct}%; background: #10b981;" title="Optimal: ${dist.optimal} ta (${optPct}%)"></div>
            <div style="width: ${marPct}%; background: #f59e0b;" title="Marginal: ${dist.marginal} ta (${marPct}%)"></div>
            <div style="width: ${critPct}%; background: #f97316;" title="Critical: ${dist.critical} ta (${critPct}%)"></div>
            <div style="width: ${losPct}%; background: #ef4444;" title="LOS / Cut: ${dist.los} ta (${losPct}%)"></div>
        </div>
        <div style="display: flex; justify-content: space-between; font-size: 10.5px; font-family: monospace; color: var(--text-muted); margin-top: 4px;">
            <span style="color: #10b981;">● Optimal: ${dist.optimal}</span>
            <span style="color: #f59e0b;">● Marginal: ${dist.marginal}</span>
            <span style="color: #f97316;">● Critical: ${dist.critical}</span>
            <span style="color: #ef4444;">● LOS/Cut: ${dist.los}</span>
        </div>
    `;
}

// ============================================================================
// 2. ONUs & Optical Distribution Network Table
// ============================================================================

async function loadOnusTable() {
    const tbody = document.getElementById("access-onus-tbody");
    if (!tbody) return;

    const statusFilter = document.getElementById("access-filter-status")?.value || "";
    const searchFilter = document.getElementById("access-filter-search")?.value.trim() || "";

    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:20px;"><div class="loading-spinner"></div></td></tr>`;

    try {
        const onus = await API.getOnus({ status: statusFilter, search: searchFilter });
        currentOnusList = onus || [];

        if (currentOnusList.length === 0) {
            tbody.innerHTML = `<tr><td colspan="9" class="empty-state-desc" style="text-align:center;">ONU qurilmalari topilmadi</td></tr>`;
            return;
        }

        tbody.innerHTML = currentOnusList.map(u => {
            const signalInfo = getSignalBadge(u.rx_optical_power_dbm, u.status);
            const statusBadge = getOnuStatusBadge(u.status);

            const subDisplay = u.subscriber_name 
                ? `<strong>${u.subscriber_name}</strong><br><span style="font-size:10.5px; color:var(--text-muted); font-family:monospace;">${u.subscriber_account}</span>` 
                : `<span style="color:var(--text-muted); font-size:11px;">Biriktirilmagan</span>`;

            const bldDisplay = u.building_name 
                ? `<span style="font-size:11px; color:var(--cyan);">${u.building_name}</span>`
                : `<span style="color:var(--text-muted); font-size:10px;">—</span>`;

            return `
                <tr>
                    <td>
                        <span style="font-family: monospace; font-weight: 700; color: var(--cyan);">${u.serial_number}</span>
                        ${u.loid ? `<br><span style="font-size: 10px; color: var(--text-muted); font-family: monospace;">${u.loid}</span>` : ""}
                    </td>
                    <td>
                        <strong>${u.name}</strong>
                        <div style="font-size: 10.5px; color: var(--text-muted);">${u.model}</div>
                    </td>
                    <td>
                        <span class="badge badge-outline" style="font-family: monospace; font-size: 11px;">${u.olt_id}</span>
                        <div style="font-size: 11px; font-weight: 600; color: var(--text-secondary); margin-top: 2px;">${u.pon_port_id?.split('-').pop().toUpperCase() || 'PON'}</div>
                    </td>
                    <td>
                        <span style="font-family: monospace; font-weight: 600;">${u.fiber_distance_km} km</span>
                        <div style="font-size: 10.5px; color: #c084fc; font-family: monospace;">Splitter ${u.splitter_ratio}</div>
                    </td>
                    <td>
                        <div class="signal-badge ${signalInfo.cls}" title="Loss: ${u.optical_loss_db} dB">
                            ${signalInfo.icon} ${u.rx_optical_power_dbm} dBm
                        </div>
                    </td>
                    <td>
                        ${subDisplay}
                        <div>${bldDisplay}</div>
                    </td>
                    <td>
                        <div style="display: flex; gap: 4px; flex-wrap: wrap;">
                            <span class="badge-eth" title="4 ta Gigabit Ethernet portlar"><i class="fas fa-network-wired"></i> 4xGE</span>
                            ${u.wifi_enabled ? `<span class="badge-wifi" title="Wi-Fi 6 Faol (${u.wifi_clients} ta mijoz)"><i class="fas fa-wifi"></i> ${u.wifi_clients} cli</span>` : `<span class="badge badge-outline" style="font-size:10px;">Wi-Fi Off</span>`}
                        </div>
                    </td>
                    <td>${statusBadge}</td>
                    <td style="text-align: right; white-space: nowrap;">
                        <button class="btn btn-xs btn-outline" onclick="openOnuDetailModal('${u.id}')" title="Tafsilotlar & Interfeyslar"><i class="fas fa-info-circle"></i></button>
                        ${u.status === "online" ? `
                            <button class="btn btn-xs btn-outline" onclick="handleSimulateDisconnect('${u.id}', 'fiber_cut')" title="Optik kabelni uzish (LOS)" style="color: #ef4444; border-color: rgba(239,68,68,0.4);"><i class="fas fa-cut"></i></button>
                            <button class="btn btn-xs btn-outline" onclick="handleSimulateAttenuation('${u.id}')" title="Optik degradatsiya / buralish (+12dB)" style="color: #f59e0b; border-color: rgba(245,158,11,0.4);"><i class="fas fa-wave-square"></i></button>
                        ` : `
                            <button class="btn btn-xs btn-outline" onclick="handleSimulateReconnect('${u.id}')" title="Kabelni ulash va Ranging qilish" style="color: #10b981; border-color: rgba(16,185,129,0.4);"><i class="fas fa-plug"></i></button>
                        `}
                        <button class="btn btn-xs btn-outline" onclick="openAssignSubscriberModal('${u.id}')" title="Abonent biriktirish"><i class="fas fa-user-link"></i></button>
                        <button class="btn btn-xs btn-outline" onclick="handleDeleteOnu('${u.id}')" title="O'chirish" style="color: #ef4444; border-color: rgba(239,68,68,0.4);"><i class="fas fa-trash"></i></button>
                    </td>
                </tr>
            `;
        }).join("");

    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="9" style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</td></tr>`;
    }
}

function getSignalBadge(rxPower, status) {
    if (status === "fiber_cut" || status === "offline" || rxPower < -32.0) {
        return { cls: "signal-los", icon: "🔴", label: "LOS" };
    }
    if (rxPower >= -24.0) {
        return { cls: "signal-optimal", icon: "🟢", label: "Optimal" };
    }
    if (rxPower >= -28.0) {
        return { cls: "signal-marginal", icon: "🟡", label: "Marginal" };
    }
    return { cls: "signal-critical", icon: "🟠", label: "Critical" };
}

function getOnuStatusBadge(status) {
    switch (status) {
        case "online":
            return `<span class="badge badge-success"><i class="fas fa-check-circle"></i> Online</span>`;
        case "fiber_cut":
            return `<span class="badge badge-danger"><i class="fas fa-exclamation-triangle"></i> Fiber Cut (LOS)</span>`;
        case "dying_gasp":
            return `<span class="badge badge-warning"><i class="fas fa-bolt"></i> Dying Gasp</span>`;
        case "ranging":
            return `<span class="badge badge-info"><i class="fas fa-sync fa-spin"></i> Ranging</span>`;
        default:
            return `<span class="badge badge-outline">${status}</span>`;
    }
}

// ============================================================================
// 3. Virtual OLT & PON Port Management View
// ============================================================================

async function loadOltsView() {
    const container = document.getElementById("access-olts-container");
    if (!container) return;

    container.innerHTML = `<div style="text-align:center; padding:30px;"><div class="loading-spinner"></div></div>`;

    try {
        const olts = await API.getOlts();
        currentOltsList = olts || [];

        if (currentOltsList.length === 0) {
            container.innerHTML = `<div class="empty-state-desc" style="text-align:center;">OLT qurilmalari mavjud emas.</div>`;
            return;
        }

        container.innerHTML = currentOltsList.map(olt => {
            const portsHtml = (olt.pon_ports || []).map(p => `
                <tr>
                    <td style="font-family: monospace; font-weight: 700;">${p.port_number}</td>
                    <td><span class="badge badge-info" style="font-family: monospace;">${p.transceiver_class}</span></td>
                    <td style="font-family: monospace; color: var(--cyan);">${p.tx_optical_power_dbm} dBm</td>
                    <td style="font-family: monospace;">${p.rx_sensitivity_dbm} dBm</td>
                    <td style="font-family: monospace;">1:${p.max_split_ratio}</td>
                    <td>
                        <span class="badge badge-outline" style="font-family: monospace;">${p.registered_onus_count} / ${p.max_split_ratio}</span>
                    </td>
                    <td>
                        ${p.admin_state === "up" 
                            ? `<span class="badge badge-success"><i class="fas fa-arrow-up"></i> UP</span>` 
                            : `<span class="badge badge-danger"><i class="fas fa-arrow-down"></i> DOWN</span>`}
                    </td>
                    <td style="text-align: right;">
                        <button class="btn btn-xs ${p.admin_state === 'up' ? 'btn-outline' : 'btn-success'}" onclick="handleTogglePonPort('${p.id}')">
                            ${p.admin_state === 'up' ? 'O\'chirish (Down)' : 'Yoqish (Up)'}
                        </button>
                    </td>
                </tr>
            `).join("");

            return `
                <div class="cyber-card" style="margin-bottom: 20px; padding: 18px;">
                    <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px; flex-wrap: wrap; gap: 8px;">
                        <div>
                            <div style="display: flex; align-items: center; gap: 10px;">
                                <h3 style="margin: 0; font-size: 15px; color: var(--cyan);">${olt.name}</h3>
                                <span class="badge badge-success">${olt.status.toUpperCase()}</span>
                            </div>
                            <div style="font-size: 11.5px; color: var(--text-muted); margin-top: 4px;">
                                <strong>${olt.model}</strong> (${olt.vendor}) &bull; IP: <span style="font-family: monospace; color: var(--cyan);">${olt.management_ip}</span> &bull; ${olt.location}
                            </div>
                        </div>
                        <div style="display: flex; gap: 6px;">
                            <button class="btn btn-xs btn-primary" onclick="openCreatePonPortModal('${olt.id}')">+ PON Port qo'shish</button>
                            <button class="btn btn-xs btn-outline" onclick="handleDeleteOlt('${olt.id}')" style="color: #ef4444;"><i class="fas fa-trash"></i></button>
                        </div>
                    </div>

                    <!-- PON Ports Table -->
                    <div class="cyber-table-container">
                        <table class="cyber-table">
                            <thead>
                                <tr>
                                    <th style="width: 110px;">Port</th>
                                    <th style="width: 120px;">Transceiver</th>
                                    <th style="width: 130px;">Tx Quvvat</th>
                                    <th style="width: 130px;">Rx Chegara</th>
                                    <th style="width: 110px;">Split Ratio</th>
                                    <th style="width: 130px;">Bandlik</th>
                                    <th style="width: 100px;">Holat</th>
                                    <th style="width: 120px; text-align: right;">Boshqarish</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${portsHtml.length ? portsHtml : `<tr><td colspan="8" class="empty-state-desc" style="text-align:center;">Portlar topilmadi</td></tr>`}
                            </tbody>
                        </table>
                    </div>
                </div>
            `;
        }).join("");

    } catch (e) {
        container.innerHTML = `<div style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</div>`;
    }
}

async function handleTogglePonPort(portId) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    try {
        const res = await API.togglePonPort(portId);
        if (window.showToast) showToast(res.message);
        await loadOltsView();
        await loadAccessSummary();
        await loadOnusTable();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

// ============================================================================
// 4. Hierarchical Optical Distribution Network (ODN) Tree View
// ============================================================================

async function loadOpticalTopologyTree() {
    const container = document.getElementById("access-odn-tree-container");
    if (!container) return;

    container.innerHTML = `<div style="text-align:center; padding:30px;"><div class="loading-spinner"></div></div>`;

    try {
        const tree = await API.getOpticalTopologyTree();

        if (!tree || tree.length === 0) {
            container.innerHTML = `<div class="empty-state-desc" style="text-align:center;">Topologiya mavjud emas</div>`;
            return;
        }

        container.innerHTML = tree.map(olt => {
            const portsHtml = (olt.pon_ports || []).map(port => {
                const onusCards = (port.onus || []).map(u => {
                    const signalInfo = getSignalBadge(u.rx_power_dbm, u.status);
                    return `
                        <div class="odn-onu-card">
                            <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 4px;">
                                <strong style="font-size: 11.5px; color: var(--text-primary);">${u.name}</strong>
                                <span class="signal-badge ${signalInfo.cls}" style="font-size: 10px; padding: 1px 5px;">${u.rx_power_dbm} dBm</span>
                            </div>
                            <div style="font-size: 10.5px; color: var(--text-muted); font-family: monospace; margin-bottom: 6px;">
                                S/N: ${u.serial_number} &bull; ${u.distance_km} km
                            </div>
                            <div style="font-size: 11px; color: var(--cyan); margin-bottom: 6px;">
                                <i class="fas fa-home"></i> ${u.subscriber_name || 'Biriktirilmagan'}
                            </div>
                            <div style="display: flex; justify-content: space-between; align-items: center; border-top: 1px solid rgba(255,255,255,0.06); padding-top: 4px; font-size: 10px;">
                                <span class="badge-eth"><i class="fas fa-network-wired"></i> 4xGE</span>
                                ${u.wifi_enabled ? `<span class="badge-wifi"><i class="fas fa-wifi"></i> Wi-Fi 6</span>` : `<span style="color:var(--text-muted);">Wi-Fi Off</span>`}
                            </div>
                        </div>
                    `;
                }).join("");

                return `
                    <div class="odn-port-row">
                        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                            <span style="font-size: 12.5px; font-weight: 700; color: var(--text-primary); font-family: monospace;">
                                🔌 ${port.port_number} [${port.transceiver_class}]
                            </span>
                            <span class="odn-splitter-box">
                                <i class="fas fa-share-alt"></i> Passiv Optik Splitter (1:${port.max_split_ratio})
                            </span>
                            <span style="font-size: 11px; color: var(--text-muted);">
                                (${port.registered_onus_count} ta ONU ulangan)
                            </span>
                        </div>
                        <div class="odn-onu-cards-grid">
                            ${onusCards.length ? onusCards : `<div style="font-size: 11px; color: var(--text-muted); padding: 6px;">Ushbu PON portiga ONU biriktirilmagan</div>`}
                        </div>
                    </div>
                `;
            }).join("");

            return `
                <div class="odn-olt-box">
                    <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 10px;">
                        <span style="font-size: 16px;">🏢</span>
                        <div>
                            <strong style="font-size: 13.5px; color: var(--cyan);">${olt.name}</strong>
                            <span style="font-size: 11px; color: var(--text-muted); margin-left: 8px;">(${olt.model} &bull; ${olt.ip_address} &bull; ${olt.location})</span>
                        </div>
                    </div>
                    ${portsHtml}
                </div>
            `;
        }).join("");

    } catch (e) {
        container.innerHTML = `<div style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</div>`;
    }
}

// ============================================================================
// 5. Simulation Actions & Handlers
// ============================================================================

async function handleSimulateDisconnect(onuId, reason = "fiber_cut") {
    if (window.tacticalAudio) tacticalAudio.playAlarm();
    try {
        const res = await API.simulateOnuDisconnect(onuId, reason);
        if (window.showToast) showToast(res.message);
        await loadOnusTable();
        await loadAccessSummary();
        if (activeAccessSubTab === "tree") loadOpticalTopologyTree();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

async function handleSimulateReconnect(onuId) {
    if (window.tacticalAudio) tacticalAudio.playSuccess();
    try {
        const res = await API.simulateOnuReconnect(onuId);
        if (window.showToast) showToast(res.message);
        await loadOnusTable();
        await loadAccessSummary();
        if (activeAccessSubTab === "tree") loadOpticalTopologyTree();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

async function handleSimulateAttenuation(onuId) {
    if (window.tacticalAudio) tacticalAudio.playWarning();
    try {
        const res = await API.simulateOnuAttenuation(onuId, 12.0);
        if (window.showToast) showToast(res.message);
        await loadOnusTable();
        await loadAccessSummary();
        if (activeAccessSubTab === "tree") loadOpticalTopologyTree();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

// ============================================================================
// 6. Modals & Detail Inspectors
// ============================================================================

async function openOnuDetailModal(onuId) {
    if (window.openAuthModal) openAuthModal("modal-onu-detail");
    const titleEl = document.getElementById("onu-detail-title");
    const bodyEl = document.getElementById("onu-detail-body");
    if (!bodyEl) return;

    bodyEl.innerHTML = `<div style="text-align:center; padding:30px;"><div class="loading-spinner"></div></div>`;

    try {
        const onu = await API.getOnuDetail(onuId);
        if (titleEl) titleEl.textContent = `${onu.name} (${onu.serial_number})`;

        const ethHtml = (onu.ethernet_ports || []).map(p => `
            <div style="background: rgba(15,23,42,0.6); border: 1px solid rgba(255,255,255,0.08); border-radius: 4px; padding: 8px 12px; display: flex; justify-content: space-between; align-items: center;">
                <div style="display: flex; align-items: center; gap: 8px;">
                    <span style="font-family: monospace; font-weight: 700; color: var(--cyan);">${p.port}</span>
                    <span style="font-size: 11px; color: var(--text-secondary);">${p.connected_device}</span>
                </div>
                <div style="display: flex; align-items: center; gap: 6px;">
                    <span class="badge badge-outline" style="font-size: 10px;">VLAN ${p.vlan_id}</span>
                    <span class="badge ${p.status === 'up' ? 'badge-success' : 'badge-danger'}" style="font-size: 10px;">${p.status.toUpperCase()}</span>
                </div>
            </div>
        `).join("");

        const wifi = onu.wifi_config || {};

        bodyEl.innerHTML = `
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 14px;">
                <div class="subnet-kpi-card">
                    <span class="subnet-kpi-label">Optik Signal (Rx Power):</span>
                    <span class="subnet-kpi-val" style="color: ${onu.signal_health_color};">${onu.rx_optical_power_dbm} dBm</span>
                    <div style="font-size: 10.5px; color: var(--text-muted); margin-top: 2px;">${onu.signal_health_label}</div>
                </div>
                <div class="subnet-kpi-card">
                    <span class="subnet-kpi-label">Optik Zaryad & Masofa:</span>
                    <span class="subnet-kpi-val">${onu.fiber_distance_km} km</span>
                    <div style="font-size: 10.5px; color: var(--text-muted); margin-top: 2px;">So'nish: ${onu.optical_loss_db} dB (Splitter ${onu.splitter_ratio})</div>
                </div>
            </div>

            <!-- Ethernet Access Ports -->
            <div style="margin-bottom: 14px;">
                <div style="font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; margin-bottom: 6px;">
                    <i class="fas fa-network-wired"></i> Ethernet LAN Interfeyslari (4x GE Ports):
                </div>
                <div style="display: flex; flex-direction: column; gap: 6px;">
                    ${ethHtml}
                </div>
            </div>

            <!-- Wi-Fi Access Configuration -->
            <div>
                <div style="font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; margin-bottom: 6px;">
                    <i class="fas fa-wifi"></i> Simsiz Wi-Fi Kirish Nuqtasi (ONT AP):
                </div>
                <div style="background: rgba(15,23,42,0.6); border: 1px solid rgba(255,255,255,0.08); border-radius: 4px; padding: 10px 12px; font-size: 11.5px;">
                    <div style="display: flex; justify-content: space-between; margin-bottom: 4px;">
                        <span>SSID Nomi:</span>
                        <strong style="color: var(--cyan); font-family: monospace;">${wifi.ssid || 'NETWATER-ONT'}</strong>
                    </div>
                    <div style="display: flex; justify-content: space-between; margin-bottom: 4px;">
                        <span>Standart va Chastota:</span>
                        <span>${wifi.standards || '802.11ax'} (${wifi.bands || 'Dual-Band'})</span>
                    </div>
                    <div style="display: flex; justify-content: space-between; margin-bottom: 4px;">
                        <span>Xavfsizlik:</span>
                        <span>${wifi.security || 'WPA3-Personal'}</span>
                    </div>
                    <div style="display: flex; justify-content: space-between;">
                        <span>Ulangan mijozlar:</span>
                        <span class="badge badge-info" style="font-size: 10.5px;">${wifi.connected_clients_count || 0} ta faol qurilma</span>
                    </div>
                </div>
            </div>
        `;

    } catch (e) {
        bodyEl.innerHTML = `<div style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</div>`;
    }
}

function openCreateOltModal() {
    const form = document.getElementById("form-create-olt");
    if (form) form.reset();
    if (window.openAuthModal) openAuthModal("modal-create-olt");
}

async function handleCreateOltSubmit(event) {
    event.preventDefault();
    const name = document.getElementById("modal-olt-name")?.value.trim();
    const model = document.getElementById("modal-olt-model")?.value.trim();
    const ip = document.getElementById("modal-olt-ip")?.value.trim();
    const mac = document.getElementById("modal-olt-mac")?.value.trim();
    const loc = document.getElementById("modal-olt-location")?.value.trim();

    if (!name || !ip) return;

    try {
        await API.createOlt({
            name: name,
            model: model || "Huawei SmartAX MA5800-X7",
            management_ip: ip,
            mac_address: mac || "52:54:00:20:01:01",
            location: loc || "Central SCADA Telecom Exchange"
        });

        if (window.closeAuthModal) closeAuthModal("modal-create-olt");
        if (window.showToast) showToast(`Virtual OLT '${name}' yaratildi`);
        await loadOltsView();
        await loadAccessSummary();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

async function handleDeleteOlt(oltId) {
    if (!confirm(`Haqiqatan ham OLT '${oltId}' ni o'chirmoqchimisiz? Barcha biriktirilgan PON portlar ham o'chiriladi.`)) return;

    try {
        await API.deleteOlt(oltId);
        if (window.showToast) showToast(`OLT '${oltId}' o'chirildi`);
        await loadOltsView();
        await loadAccessSummary();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

function openCreatePonPortModal(oltId) {
    const form = document.getElementById("form-create-pon-port");
    if (form) form.reset();
    document.getElementById("modal-port-olt-id").value = oltId;
    if (window.openAuthModal) openAuthModal("modal-create-pon-port");
}

async function handleCreatePonPortSubmit(event) {
    event.preventDefault();
    const oltId = document.getElementById("modal-port-olt-id")?.value;
    const portNum = document.getElementById("modal-port-number")?.value.trim();
    const trans = document.getElementById("modal-port-class")?.value;
    const tx = parseFloat(document.getElementById("modal-port-tx")?.value || "4.5");
    const split = parseInt(document.getElementById("modal-port-split")?.value || "64");

    if (!oltId || !portNum) return;

    try {
        await API.createPonPort(oltId, {
            port_number: portNum,
            transceiver_class: trans,
            tx_optical_power_dbm: tx,
            max_split_ratio: split
        });

        if (window.closeAuthModal) closeAuthModal("modal-create-pon-port");
        if (window.showToast) showToast(`PON port '${portNum}' qo'shildi`);
        await loadOltsView();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

function openRegisterOnuModal() {
    const form = document.getElementById("form-register-onu");
    if (form) form.reset();

    // Populate OLT & PON Port selector
    populateOltPortDropdowns();
    if (window.openAuthModal) openAuthModal("modal-register-onu");
}

async function populateOltPortDropdowns() {
    const oltSel = document.getElementById("modal-onu-olt-id");
    const portSel = document.getElementById("modal-onu-port-id");
    if (!oltSel || !portSel) return;

    try {
        const olts = await API.getOlts();
        oltSel.innerHTML = olts.map(o => `<option value="${o.id}">${o.name} (${o.management_ip})</option>`).join("");
        updatePortDropdownForSelectedOlt();
    } catch (e) {
        console.error(e);
    }
}

function updatePortDropdownForSelectedOlt() {
    const oltSel = document.getElementById("modal-onu-olt-id");
    const portSel = document.getElementById("modal-onu-port-id");
    if (!oltSel || !portSel) return;

    const selectedOltId = oltSel.value;
    const foundOlt = currentOltsList.find(o => o.id === selectedOltId);
    if (foundOlt && foundOlt.pon_ports) {
        portSel.innerHTML = foundOlt.pon_ports.map(p => `
            <option value="${p.id}">${p.port_number} [${p.transceiver_class}]</option>
        `).join("");
    }
}

async function handleRegisterOnuSubmit(event) {
    event.preventDefault();
    const serial = document.getElementById("modal-onu-serial")?.value.trim();
    const loid = document.getElementById("modal-onu-loid")?.value.trim();
    const name = document.getElementById("modal-onu-name")?.value.trim();
    const model = document.getElementById("modal-onu-model")?.value.trim();
    const oltId = document.getElementById("modal-onu-olt-id")?.value;
    const portId = document.getElementById("modal-onu-port-id")?.value;
    const dist = parseFloat(document.getElementById("modal-onu-dist")?.value || "2.5");
    const splitter = document.getElementById("modal-onu-splitter")?.value || "1:32";

    if (!serial || !name || !oltId || !portId) return;

    try {
        const res = await API.registerOnu({
            serial_number: serial,
            loid: loid,
            name: name,
            model: model,
            olt_id: oltId,
            pon_port_id: portId,
            fiber_distance_km: dist,
            splitter_ratio: splitter
        });

        if (window.closeAuthModal) closeAuthModal("modal-register-onu");
        if (window.showToast) showToast(`ONU '${serial}' ro'yxatdan o'tkazildi (Rx: ${res.rx_optical_power_dbm} dBm)`);
        await loadOnusTable();
        await loadAccessSummary();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

async function handleDeleteOnu(onuId) {
    if (!confirm(`Haqiqatan ham ONU '${onuId}' ni o'chirmoqchimisiz?`)) return;

    try {
        await API.deleteOnu(onuId);
        if (window.showToast) showToast(`ONU '${onuId}' o'chirildi`);
        await loadOnusTable();
        await loadAccessSummary();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

function openAssignSubscriberModal(onuId) {
    document.getElementById("modal-assign-onu-id").value = onuId;
    const subSel = document.getElementById("modal-assign-sub-id");

    // Fetch subscribers from API
    fetch("/api/management/subscribers")
        .then(r => r.json())
        .then(subs => {
            if (subSel) {
                subSel.innerHTML = subs.map(s => `
                    <option value="${s.id}">${s.full_name} [${s.account_number}] - ${s.address || 'Bino'}</option>
                `).join("");
            }
            if (window.openAuthModal) openAuthModal("modal-assign-subscriber");
        })
        .catch(e => alert(`Abonentlarni yuklashda xatolik: ${e.message}`));
}

async function handleAssignSubscriberSubmit(event) {
    event.preventDefault();
    const onuId = document.getElementById("modal-assign-onu-id")?.value;
    const subId = document.getElementById("modal-assign-sub-id")?.value;

    if (!onuId || !subId) return;

    try {
        const res = await API.assignSubscriberToOnu(onuId, subId);
        if (window.closeAuthModal) closeAuthModal("modal-assign-subscriber");
        if (window.showToast) showToast(`Abonent '${res.subscriber_name}' ONU ga biriktirildi`);
        await loadOnusTable();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

// Global exports
window.initSubscriberAccess = initSubscriberAccess;
window.switchAccessSubTab = switchAccessSubTab;
window.loadAccessSummary = loadAccessSummary;
window.loadOnusTable = loadOnusTable;
window.loadOltsView = loadOltsView;
window.loadOpticalTopologyTree = loadOpticalTopologyTree;
window.handleTogglePonPort = handleTogglePonPort;
window.handleSimulateDisconnect = handleSimulateDisconnect;
window.handleSimulateReconnect = handleSimulateReconnect;
window.handleSimulateAttenuation = handleSimulateAttenuation;
window.openOnuDetailModal = openOnuDetailModal;
window.openCreateOltModal = openCreateOltModal;
window.handleCreateOltSubmit = handleCreateOltSubmit;
window.handleDeleteOlt = handleDeleteOlt;
window.openCreatePonPortModal = openCreatePonPortModal;
window.handleCreatePonPortSubmit = handleCreatePonPortSubmit;
window.openRegisterOnuModal = openRegisterOnuModal;
window.updatePortDropdownForSelectedOlt = updatePortDropdownForSelectedOlt;
window.handleRegisterOnuSubmit = handleRegisterOnuSubmit;
window.handleDeleteOnu = handleDeleteOnu;
window.openAssignSubscriberModal = openAssignSubscriberModal;
window.handleAssignSubscriberSubmit = handleAssignSubscriberSubmit;
