/**
 * NETWATER - Master Application Controller
 * Wires together all 10 Navigation Modules, Dual Themes, REST APIs, WebSockets, Modals, and Audio Alerts.
 */

let flowChartInstance = null;
let pressureChartInstance = null;
let scadaSchematicInstance = null;
let networkTopologyInstance = null;

let currentDevicesMap = {};
let activeTab = "dashboard";
let currentTheme = localStorage.getItem("netwater_theme") || "dark";
let selectedBuildingId = "BLD-01";
let activeSubscriberData = null;

let dashboardChartInstance = null;
let currentDashboardPeriod = "daily";
let dashboardFilterStartDate = null;
let dashboardFilterEndDate = null;
let lastDashboardStats = null;
let lastStatsFetchTime = 0;
let currentUser = null;
let cachedUsersList = [];

document.addEventListener("DOMContentLoaded", () => {
    // 1. Initialize Theme (Dark Cyber or Light Industrial)
    applyTheme(currentTheme);
    const themeBtn = document.getElementById("btn-theme-toggle");
    if (themeBtn) {
        themeBtn.addEventListener("click", () => {
            tacticalAudio.playClick();
            toggleTheme();
        });
    }

    // 2. Initialize Language (Uzbek Latin or Russian)
    const savedLang = localStorage.getItem("netwater_lang") || "uz";
    setLanguage(savedLang);

    // 3. Audio Alert Toggle
    const audioBtn = document.getElementById("btn-audio-toggle");
    if (audioBtn) {
        updateAudioBtnLabel(audioBtn);
        audioBtn.addEventListener("click", () => {
            tacticalAudio.toggle();
            updateAudioBtnLabel(audioBtn);
        });
    }

    // 4. Language Switchers
    document.querySelectorAll(".lang-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            tacticalAudio.playClick();
            setLanguage(btn.dataset.lang);
            renderCurrentView();
        });
    });

    // 5. Sidebar Toggle (Desktop Collapse & Mobile Drawer)
    const sidebar = document.getElementById("app-sidebar");
    const sidebarToggleBtn = document.getElementById("btn-sidebar-toggle");
    const mobileMenuBtn = document.getElementById("btn-mobile-menu-toggle");
    const sidebarBackdrop = document.getElementById("sidebar-backdrop");

    if (sidebarToggleBtn && sidebar) {
        sidebarToggleBtn.addEventListener("click", () => {
            tacticalAudio.playClick();
            sidebar.classList.toggle("collapsed");
        });
    }

    if (mobileMenuBtn && sidebar && sidebarBackdrop) {
        mobileMenuBtn.addEventListener("click", () => {
            tacticalAudio.playClick();
            sidebar.classList.toggle("open");
            sidebarBackdrop.classList.toggle("active");
        });

        sidebarBackdrop.addEventListener("click", () => {
            sidebar.classList.remove("open");
            sidebarBackdrop.classList.remove("active");
        });
    }

    // 6. Sidebar 10-Item Navigation Routing
    document.querySelectorAll(".sidebar-nav-item").forEach(item => {
        item.addEventListener("click", (e) => {
            e.preventDefault();
            const tabId = item.dataset.tab;
            if (tabId) {
                tacticalAudio.playClick();
                switchTab(tabId);
                // Close mobile sidebar if open
                if (sidebar) sidebar.classList.remove("open");
                if (sidebarBackdrop) sidebarBackdrop.classList.remove("active");
            }
        });
    });

    // 7. Global Topbar Search & Keyboard Shortcut (Ctrl+K or /)
    const searchInput = document.getElementById("global-search-input");
    if (searchInput) {
        searchInput.addEventListener("input", (e) => {
            handleGlobalSearch(e.target.value.toLowerCase().trim());
        });
    }

    document.addEventListener("keydown", (e) => {
        if ((e.ctrlKey && e.key === "k") || (e.key === "/" && document.activeElement !== searchInput)) {
            if (searchInput) {
                e.preventDefault();
                searchInput.focus();
                searchInput.select();
            }
        }
        if (e.key === "Escape") {
            closeAllModals();
        }
    });

    // 8. Initialize Simulation Controls & Drawers
    setupSimulationControls();
    setupDeviceDrawer();
    setupAnomalyControls();
    setupNetworkModal();
    setupSubscriberModal();
    setupMeterModal();
    setupAlarmsAndMitigation();
    setupScenariosAndAnalytics();

    // 9. Initialize Canvas Visualizers
    flowChartInstance = new TelemetryChart("chart-flow", {
        title: "Intake Flow vs Outflow",
        unit: "m³/h",
        color: "#00f0ff",
        color2: "#10b981",
        minVal: 50,
        maxVal: 500
    });

    pressureChartInstance = new TelemetryChart("chart-pressure", {
        title: "System Main Pressure",
        unit: "bar",
        color: "#f59e0b",
        minVal: 1.0,
        maxVal: 8.0
    });

    scadaSchematicInstance = new ScadaSchematic("scada-canvas");
    networkTopologyInstance = initNetworkTopologyLaboratory();

    // 10. Connect Live WebSocket Telemetry Feed
    const telemetrySocket = new TelemetrySocket();
    telemetrySocket.addListener(handleLiveTelemetryUpdate);
    telemetrySocket.connect();

    // 11. Initialize Auth Session & Initial Data Load
    initAuthSession().then(() => {
        renderCurrentView();
    });
});

// -------------------------------------------------------------
// Dual Theme Controller
// -------------------------------------------------------------
function applyTheme(theme) {
    currentTheme = theme;
    localStorage.setItem("netwater_theme", theme);
    document.documentElement.setAttribute("data-theme", theme);

    const themeBtnText = document.getElementById("theme-btn-text");
    if (themeBtnText) {
        themeBtnText.textContent = theme === "dark" ? t("theme_toggle_dark") : t("theme_toggle_light");
    }

    // Trigger canvas redraws with theme-adaptive colors
    if (flowChartInstance) flowChartInstance.render();
    if (pressureChartInstance) pressureChartInstance.render();
    if (scadaSchematicInstance) scadaSchematicInstance.render();
    if (networkTopologyInstance && networkTopologyInstance.applyTheme) {
        networkTopologyInstance.applyTheme();
    }
    if (dashboardChartInstance) {
        loadDashboardChart(currentDashboardPeriod, dashboardFilterStartDate, dashboardFilterEndDate);
    }
}

function toggleTheme() {
    applyTheme(currentTheme === "dark" ? "light" : "dark");
}

function updateAudioBtnLabel(btn) {
    if (!btn) return;
    const isMuted = !tacticalAudio.enabled;
    btn.textContent = isMuted ? t("emergency_audio_off") : t("emergency_audio_on");
    btn.classList.toggle("btn-danger", isMuted);
    btn.classList.toggle("btn-outline", !isMuted);
}

// -------------------------------------------------------------
// Navigation Router (10 Views)
// -------------------------------------------------------------
function switchTab(tabId) {
    activeTab = tabId;

    document.querySelectorAll(".sidebar-nav-item").forEach(item => {
        item.classList.toggle("active", item.dataset.tab === tabId);
    });

    document.querySelectorAll(".view-pane").forEach(pane => {
        pane.classList.remove("active");
    });

    const targetPane = document.getElementById(`view-${tabId}`);
    if (targetPane) {
        targetPane.classList.add("active");
    }

    renderCurrentView();
}

function renderCurrentView() {
    switch (activeTab) {
        case "dashboard":
            loadDashboardView();
            if (flowChartInstance) flowChartInstance.render();
            if (pressureChartInstance) pressureChartInstance.render();
            break;
        case "scada":
            if (scadaSchematicInstance) scadaSchematicInstance.render();
            break;
        case "network-simulator":
            loadNetworkTopology();
            if (window.initSubnetModule) window.initSubnetModule();
            if (networkTopologyInstance && networkTopologyInstance.cy) {
                setTimeout(() => {
                    networkTopologyInstance.cy.resize();
                    networkTopologyInstance.cy.fit(null, 40);
                }, 80);
            }
            break;
        case "network-infra":
            loadNetworkInfraView();
            break;
        case "subscribers":
            loadSubscribersView();
            if (window.initSubscriberAccess) window.initSubscriberAccess();
            break;
        case "buildings":
            loadBuildingsView();
            break;
        case "meters":
            if (window.initSmartWaterMonitoring) {
                window.initSmartWaterMonitoring();
            } else {
                loadWaterMetersView();
            }
            break;
        case "alerts":
            if (window.LeakDetectionModule) {
                window.LeakDetectionModule.loadAll();
            }
            loadAlertsView();
            break;
        case "reports":
            if (window.reportsController) {
                window.reportsController.init();
            }
            refreshAuditTrail();
            refreshScenarios();
            break;
        case "settings":
            refreshMqttFeed();
            loadSettingsUsers();
            break;
    }
}

// -------------------------------------------------------------
// Live Telemetry Event Processing
// -------------------------------------------------------------
function handleLiveTelemetryUpdate(data) {
    if (!data) return;

    // 1. Update Sim Clock & Status
    const dStats = data.dashboard || {};
    const simTime = dStats.sim_time || data.simulated_time || data.sim_time;
    if (simTime) {
        updateText("sim-clock", simTime);
    }
    const statusBadge = document.getElementById("sim-status-badge");
    if (statusBadge) {
        const isRunning = dStats.sim_running ?? (data.sim_running ?? !data.is_paused);
        statusBadge.textContent = isRunning ? t("status_running") : t("status_paused");
        statusBadge.className = `badge ${isRunning ? "badge-running" : "badge-paused"}`;
    }

    // 2. Update KPI Pills & Dashboard Metrics
    const inflow = dStats.inflow_rate_m3h ?? (data.metrics?.inflow_m3h ?? 418.5);
    const outflow = data.metrics?.outflow_m3h ?? (inflow * 0.98);
    const lossPct = dStats.district_water_loss_pct ?? (data.metrics?.nrw_loss_pct ?? 1.4);
    const pressure = dStats.average_pressure_bar ?? (data.metrics?.avg_pressure_bar ?? 5.4);
    const netHealth = dStats.network_health_pct ?? (data.metrics?.network_health_pct ?? 100);
    const alarmCount = dStats.active_alerts_count ?? (data.active_alarms_count ?? (data.alarms?.length || 0));

    updateText("badge-inflow", `${inflow.toFixed(1)} m³/h`);
    updateText("badge-pressure", `${pressure.toFixed(1)} bar`);
    updateText("badge-net-health", `${netHealth}%`);
    updateText("badge-alarms-count", alarmCount);

    const alarmsPill = document.getElementById("badge-alarms-pill");
    if (alarmsPill) {
        alarmsPill.classList.toggle("critical", alarmCount > 0);
    }

    const navBadge = document.getElementById("nav-alerts-badge");
    if (navBadge) {
        navBadge.textContent = alarmCount;
        navBadge.className = `badge nav-badge ${alarmCount > 0 ? "badge-danger" : "badge-info"}`;
    }

    updateText("metric-val-inflow", inflow.toFixed(1));
    updateText("metric-val-outflow", outflow.toFixed(1));
    updateText("metric-val-loss", `${lossPct.toFixed(1)}%`);
    updateText("metric-val-pressure", pressure.toFixed(1));

    // 3. Live Virtual Water Sensors Telemetry
    if (window.handleLiveWaterSensorsUpdate) {
        window.handleLiveWaterSensorsUpdate(data.virtual_sensors, dStats);
    }

    // 4. Stream Telemetry Points to Live Charts
    if (flowChartInstance) {
        flowChartInstance.pushData(inflow, outflow);
    }
    if (pressureChartInstance) {
        pressureChartInstance.pushData(pressure);
    }

    // 5. Update SCADA Visualizer Devices
    if (data.devices) {
        currentDevicesMap = data.devices;
        if (scadaSchematicInstance) {
            scadaSchematicInstance.updateDevices(data.devices);
        }
    }

    // 6. Update Network Simulator KPIs & Status
    const netStatus = data.network_status || data.network;
    if (netStatus) {
        const totalNodes = netStatus.nodes_count || netStatus.total_nodes || 9;
        const onlineNodes = netStatus.online_nodes || 9;
        const severedLinks = netStatus.down_links || netStatus.severed_links || 0;
        const avgLat = netStatus.average_latency_ms || netStatus.avg_latency_ms || 2.5;
        const loss = netStatus.packet_loss_pct || 0.0;

        updateText("net-kpi-online", `${onlineNodes}/${totalNodes}`);
        updateText("net-kpi-severed", severedLinks);
        updateText("net-kpi-latency", `${avgLat.toFixed(1)} ms`);
        updateText("net-kpi-loss", `${loss.toFixed(1)}%`);
    }

    // 7. Real-Time Dashboard Tab Updates
    if (activeTab === "dashboard") {
        updateText("dash-sub-con-flow", `Joriy sarf: ${inflow.toFixed(1)} m³/h`);
        updateText("dash-val-sys-pressure", pressure.toFixed(2));
        updateText("dash-sub-net-health", `Tarmoq sog'lomligi: ${netHealth}%`);

        if (dStats.total_building_consumption_m3 !== undefined) {
            updateText("dash-val-day-cons", `${dStats.total_building_consumption_m3} m³`);
        }
        if (dStats.suspected_leaks_count !== undefined) {
            updateText("dash-val-leak-count", dStats.suspected_leaks_count);
        }

        if (netStatus) {
            updateText("dash-val-net-total", netStatus.nodes_count || netStatus.total_nodes || 20);
            updateText("dash-val-dev-active", netStatus.online_nodes || 20);
            updateText("dash-val-dev-inactive", netStatus.down_links || netStatus.severed_links || 0);
        }

        if (Date.now() - lastStatsFetchTime > 8000) {
            loadDashboardStats();
        }
    }

    // 8. Play Tactical Chimes for New Alarms
    if (data.new_alarms && data.new_alarms.length > 0) {
        const hasCritical = data.new_alarms.some(a => a.severity === "critical");
        if (hasCritical) {
            tacticalAudio.playCriticalAlarm();
        } else {
            tacticalAudio.playWarningBeep();
        }
    }
}

function updateText(elId, val) {
    const el = document.getElementById(elId);
    if (el) el.textContent = val;
}

// -------------------------------------------------------------
// MODULE 1: Functional NETWATER Dashboard (FastAPI & Chart.js)
// -------------------------------------------------------------
async function loadDashboardView() {
    await loadDashboardStats();
    await loadDashboardChart(currentDashboardPeriod, dashboardFilterStartDate, dashboardFilterEndDate);
}

async function loadDashboardStats() {
    try {
        const stats = await API.getDashboardStats();
        lastDashboardStats = stats;
        lastStatsFetchTime = Date.now();

        // 1. Total network devices
        updateText("dash-val-net-total", stats.network_devices.total);
        updateText("dash-sub-net-total", `${stats.network_devices.active} onlayn, ${stats.network_devices.inactive} oflayn`);

        // 2. Active and inactive devices
        updateText("dash-val-dev-active", stats.network_devices.active);
        updateText("dash-val-dev-inactive", stats.network_devices.inactive);
        const netPct = Math.round((stats.network_devices.active / Math.max(1, stats.network_devices.total)) * 100);
        updateText("dash-sub-dev-status", `${netPct}% tarmoq faolligi`);

        // 3. Total subscribers
        updateText("dash-val-subs-total", stats.subscribers.total);
        updateText("dash-sub-subs-active", `${stats.subscribers.active} ta faol iste'molchi`);

        // 4. Total buildings and apartments
        updateText("dash-val-bld-total", stats.buildings.total_buildings);
        updateText("dash-val-apt-total", stats.buildings.total_apartments);

        // 5. Total water consumption
        updateText("dash-val-con-total", stats.water_consumption.total_consumption_m3.toLocaleString());
        updateText("dash-sub-con-flow", `Joriy sarf: ${stats.water_consumption.current_flow_m3h} m³/h`);

        // 6. Active virtual water meters
        updateText("dash-val-meters-active", stats.water_meters.active);
        updateText("dash-val-meters-total", `${stats.water_meters.total} jami`);

        // 7. Water leak warnings
        const leakCount = stats.water_leak_warnings.active_leak_count;
        updateText("dash-val-leak-count", leakCount);
        const leakCard = document.getElementById("dash-card-leak");
        const leakBadge = document.getElementById("dash-badge-leak-status");
        const leakSub = document.getElementById("dash-sub-leak-info");

        if (leakCount > 0) {
            if (leakCard) leakCard.classList.add("warning-state");
            if (leakBadge) {
                leakBadge.textContent = "OGOHLANTIRISH";
                leakBadge.className = "badge badge-danger";
            }
            if (leakSub) leakSub.textContent = `${leakCount} ta trassada sizib chiqish qayd etildi`;
        } else {
            if (leakCard) leakCard.classList.remove("warning-state");
            if (leakBadge) {
                leakBadge.textContent = "NORMAL";
                leakBadge.className = "badge badge-running";
            }
            if (leakSub) leakSub.textContent = "Barcha magistrallar xavfsiz";
        }

        // 8. System pressure & network health
        updateText("dash-val-sys-pressure", stats.water_consumption.current_pressure_bar.toFixed(2));
        updateText("dash-sub-net-health", `Tarmoq sog'lomligi: ${netPct}%`);

        // 9. Recent System Events Table
        renderDashboardRecentEvents(stats.recent_events);
    } catch (e) {
        console.warn("Error fetching dashboard stats:", e);
    }
}

function renderDashboardRecentEvents(events) {
    const tbody = document.getElementById("dash-recent-events-tbody");
    if (!tbody) return;

    tbody.innerHTML = "";
    if (!events || events.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5"><div class="empty-state" style="padding: 20px;"><div class="empty-state-title">${t("empty_title")}</div><div class="empty-state-desc">Tizimda hodisalar qayd etilmagan.</div></div></td></tr>`;
        return;
    }

    events.forEach(ev => {
        const tr = document.createElement("tr");
        const timeStr = ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : "--";
        const statusBadge = ev.status === "success" ? "status-tag-green" : "status-tag-red";
        tr.innerHTML = `
            <td><code>${timeStr}</code></td>
            <td><strong>${ev.action}</strong></td>
            <td><code>${ev.operator}</code></td>
            <td>${ev.details ? (ev.details.length > 40 ? ev.details.substring(0, 40) + '...' : ev.details) : '--'}</td>
            <td><span class="${statusBadge}">${(ev.status || 'OK').toUpperCase()}</span></td>
        `;
        tbody.appendChild(tr);
    });
}

// -------------------------------------------------------------
// Chart.js Consumption & Hydro Dynamics (Daily, Weekly, Monthly)
// -------------------------------------------------------------
async function loadDashboardChart(period = "daily", startDate = null, endDate = null) {
    const canvas = document.getElementById("chartjs-dashboard-canvas");
    const emptyState = document.getElementById("chartjs-empty-state");
    if (!canvas) return;

    try {
        const data = await API.getDashboardCharts(period, startDate, endDate);

        // Check for empty state
        if (!data || !data.labels || data.labels.length === 0 || data.total_consumption === 0) {
            canvas.style.display = "none";
            if (emptyState) emptyState.style.display = "flex";
            updateText("dash-chart-sum-consumption", "0.0 m³");
            updateText("dash-chart-avg-flow", "0.0 m³/h");
            updateText("dash-chart-avg-pressure", "0.0 bar");
            updateText("dash-chart-record-count", "0 ta");
            return;
        }

        canvas.style.display = "block";
        if (emptyState) emptyState.style.display = "none";

        // Update Summary KPI Bar
        updateText("dash-chart-sum-consumption", `${data.total_consumption.toLocaleString()} m³`);
        updateText("dash-chart-avg-flow", `${data.avg_flow_rate.toFixed(1)} m³/h`);
        updateText("dash-chart-avg-pressure", `${data.avg_pressure.toFixed(2)} bar`);
        updateText("dash-chart-record-count", `${data.count} ta`);

        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const gridColor = isLight ? "rgba(203, 213, 225, 0.7)" : "rgba(0, 240, 255, 0.10)";
        const textColor = isLight ? "#475569" : "rgba(148, 163, 184, 0.85)";
        const barColor = isLight ? "rgba(2, 132, 199, 0.55)" : "rgba(0, 240, 255, 0.45)";
        const barBorderColor = isLight ? "#0284c7" : "#00f0ff";
        const lineColor = isLight ? "#059669" : "#10b981";
        const tooltipBg = isLight ? "#ffffff" : "#0f172a";
        const tooltipTitle = isLight ? "#0284c7" : "#00f0ff";
        const tooltipBody = isLight ? "#0f172a" : "#f8fafc";

        if (dashboardChartInstance) {
            dashboardChartInstance.destroy();
            dashboardChartInstance = null;
        }

        if (typeof Chart === "undefined") {
            console.warn("Chart.js not yet loaded.");
            return;
        }

        const ctx = canvas.getContext("2d");
        dashboardChartInstance = new Chart(ctx, {
            type: "bar",
            data: {
                labels: data.labels,
                datasets: [
                    {
                        type: "bar",
                        label: `${t("dash_metric_consumption")} (m³)`,
                        data: data.consumption,
                        backgroundColor: barColor,
                        borderColor: barBorderColor,
                        borderWidth: 1.5,
                        borderRadius: 3,
                        yAxisID: "y",
                        order: 2
                    },
                    {
                        type: "line",
                        label: `${t("dash_metric_flow")} (m³/h)`,
                        data: data.flow_rate,
                        borderColor: lineColor,
                        backgroundColor: isLight ? "rgba(5, 150, 105, 0.08)" : "rgba(16, 185, 129, 0.15)",
                        borderWidth: 2.5,
                        pointRadius: data.labels.length > 20 ? 1.5 : 3.5,
                        pointHoverRadius: 6,
                        pointBackgroundColor: lineColor,
                        fill: true,
                        tension: 0.35,
                        yAxisID: "y1",
                        order: 1
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: "index",
                    intersect: false
                },
                plugins: {
                    legend: {
                        display: true,
                        position: "top",
                        labels: {
                            color: textColor,
                            font: {
                                family: "'JetBrains Mono', monospace",
                                size: 11
                            },
                            usePointStyle: true,
                            boxWidth: 8
                        }
                    },
                    tooltip: {
                        backgroundColor: tooltipBg,
                        borderColor: barBorderColor,
                        borderWidth: 1,
                        titleColor: tooltipTitle,
                        bodyColor: tooltipBody,
                        titleFont: { family: "'JetBrains Mono', monospace", weight: "bold" },
                        bodyFont: { family: "'JetBrains Mono', monospace" },
                        padding: 10,
                        displayColors: true
                    }
                },
                scales: {
                    x: {
                        grid: { color: gridColor },
                        ticks: {
                            color: textColor,
                            font: { family: "'JetBrains Mono', monospace", size: 10 },
                            maxRotation: 45
                        }
                    },
                    y: {
                        type: "linear",
                        display: true,
                        position: "left",
                        grid: { color: gridColor },
                        ticks: {
                            color: textColor,
                            font: { family: "'JetBrains Mono', monospace", size: 10 }
                        },
                        title: {
                            display: true,
                            text: "m³",
                            color: textColor,
                            font: { family: "'JetBrains Mono', monospace", size: 10 }
                        }
                    },
                    y1: {
                        type: "linear",
                        display: true,
                        position: "right",
                        grid: { drawOnChartArea: false },
                        ticks: {
                            color: lineColor,
                            font: { family: "'JetBrains Mono', monospace", size: 10 }
                        },
                        title: {
                            display: true,
                            text: "m³/h",
                            color: lineColor,
                            font: { family: "'JetBrains Mono', monospace", size: 10 }
                        }
                    }
                }
            }
        });
    } catch (e) {
        console.warn("Error rendering Chart.js dashboard chart:", e);
    }
}

window.setDashboardChartPeriod = function(period) {
    tacticalAudio.playClick();
    currentDashboardPeriod = period;

    document.querySelectorAll(".chart-period-btn").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.period === period);
    });

    loadDashboardChart(currentDashboardPeriod, dashboardFilterStartDate, dashboardFilterEndDate);
};

window.applyDashboardDateFilter = function() {
    tacticalAudio.playClick();
    const startInput = document.getElementById("dash-chart-start-date");
    const endInput = document.getElementById("dash-chart-end-date");

    dashboardFilterStartDate = startInput?.value || null;
    dashboardFilterEndDate = endInput?.value || null;

    if (dashboardFilterStartDate && dashboardFilterEndDate && dashboardFilterStartDate > dashboardFilterEndDate) {
        showToast("Boshlanish sanasi tugash sanasidan katta bo'lishi mumkin emas!");
        return;
    }

    loadDashboardChart(currentDashboardPeriod, dashboardFilterStartDate, dashboardFilterEndDate);
    showToast(`${t("dash_filter_apply")}: ${dashboardFilterStartDate || "Boshidan"} - ${dashboardFilterEndDate || "Hozirgacha"}`);
};

window.resetDashboardDateFilter = function() {
    tacticalAudio.playClick();
    const startInput = document.getElementById("dash-chart-start-date");
    const endInput = document.getElementById("dash-chart-end-date");
    if (startInput) startInput.value = "";
    if (endInput) endInput.value = "";

    dashboardFilterStartDate = null;
    dashboardFilterEndDate = null;

    loadDashboardChart(currentDashboardPeriod, null, null);
    showToast(t("dash_filter_reset"));
};

window.loadDashboardView = function() {
    tacticalAudio.playClick();
    loadDashboardStats();
    loadDashboardChart(currentDashboardPeriod, dashboardFilterStartDate, dashboardFilterEndDate);
    showToast("Dashboard ma'lumotlari yangilandi");
};

// -------------------------------------------------------------
// MODULE 2: Network Infrastructure View
// -------------------------------------------------------------
let netSearchTimeout = null;
let currentConfigDeviceId = null;

function handleNetworkDeviceSearch() {
    clearTimeout(netSearchTimeout);
    netSearchTimeout = setTimeout(() => {
        loadNetworkInfraView();
    }, 250);
}

function resetNetworkDeviceFilters() {
    tacticalAudio.playClick();
    const searchInput = document.getElementById("net-infra-search-input");
    const typeSelect = document.getElementById("net-infra-filter-type");
    const statusSelect = document.getElementById("net-infra-filter-status");
    if (searchInput) searchInput.value = "";
    if (typeSelect) typeSelect.value = "all";
    if (statusSelect) statusSelect.value = "all";
    loadNetworkInfraView();
}

function generateDefaultConfigTemplate(deviceType, name, ip, mac) {
    name = name || "Device";
    ip = ip || "10.0.0.1";
    mac = mac || "52:54:00:10:00:01";
    const hostname = name.toLowerCase().replace(/[^a-z0-9_-]/g, "-");
    if (deviceType === "router") {
        return `! NETWATER Industrial Router Configuration\nhostname ${hostname}\n!\nip routing\nip domain-name scada.netwater.local\n!\ninterface GigabitEthernet0/0\n description Primary SCADA OT Gateway\n ip address ${ip} 255.255.255.0\n duplex full\n speed 1000\n no shutdown\n!\nrouter ospf 1\n router-id ${ip}\n network 10.0.0.0 0.255.255.255 area 0\n!\nline vty 0 4\n transport input ssh\n login local\n!\nend`;
    } else if (deviceType === "switch") {
        return `! Moxa/Hirschmann Managed Industrial Switch Configuration\nhostname ${hostname}\nmac-address ${mac}\n!\nvlan 10\n name SCADA_TELEMETRY\nvlan 20\n name AMI_WATER_METERS\nvlan 99\n name MANAGEMENT\n!\ninterface vlan 99\n ip address ${ip} 255.255.255.0\n no shutdown\n!\nspanning-tree mode rstp\nspanning-tree priority 4096\n!\nport 1-4 trunk vlan 10,20,99\nport 5-8 access vlan 10\n!\nend`;
    } else if (deviceType === "server") {
        return JSON.stringify({
            hostname: hostname,
            os: "Ubuntu 24.04 LTS (Industrial Real-Time Kernel)",
            management_ip: ip,
            mac_address: mac,
            roles: ["SCADA Historian", "Time-Series Telemetry DB", "OPC-UA Server"],
            network: {
                interface: "eth0",
                dhcp: false,
                dns: ["10.0.0.1", "1.1.1.1"],
                firewall: "ufw active, ports 8000, 502, 1883 open"
            },
            services: ["postgresql.service", "mosquitto.service", "netwater-scada.service"]
        }, null, 2);
    } else if (deviceType === "pc") {
        return JSON.stringify({
            hostname: hostname,
            os: "SIMATIC Industrial OS / Windows 11 IoT Enterprise",
            ip_address: ip,
            mac_address: mac,
            user: "operator_dispatcher",
            autostart: ["NETWATER Web SCADA HMI", "Network Topology Supervisor"],
            security: {
                bitlocker: "enabled",
                usb_lock: "enabled",
                antivirus: "active"
            }
        }, null, 2);
    } else if (deviceType === "access_point") {
        return `# Ubiquiti / Cisco Industrial AP Configuration\nsys.hostname=${hostname}\nsys.ip=${ip}\nsys.mac=${mac}\nradio.1.band=5GHz\nradio.1.channel=36\nradio.1.txpower=24\nradio.1.ssid=NETWATER_OT_SECURE\nradio.1.security=WPA3-Enterprise\nradio.1.vlan=20\nradio.2.band=2.4GHz\nradio.2.ssid=NETWATER_METERS_AMR\nradio.2.vlan=10\nbridge.1.members=eth0,wlan0,wlan1\n`;
    }
    return `# Configuration for ${hostname} (${deviceType})`;
}

function handleDeviceTypeChange(type) {
    const isNew = !document.getElementById("net-dev-modal-id").value;
    if (!isNew) return;

    const modelInput = document.getElementById("net-dev-modal-model");
    const portsInput = document.getElementById("net-dev-modal-ports");
    const ipInput = document.getElementById("net-dev-modal-ip");
    const macInput = document.getElementById("net-dev-modal-mac");

    const rndHex = () => Math.floor(Math.random() * 256).toString(16).padStart(2, "0");
    const rndOctet = Math.floor(Math.random() * 200) + 10;

    if (type === "router") {
        if (modelInput) modelInput.value = "Cisco Catalyst Industrial IE-3400";
        if (portsInput) portsInput.value = "8";
        if (ipInput) ipInput.value = `10.0.0.${rndOctet}`;
        if (macInput) macInput.value = `52:54:00:10:${rndHex()}:${rndHex()}`;
    } else if (type === "switch") {
        if (modelInput) modelInput.value = "Moxa EDS-510E Managed Switch";
        if (portsInput) portsInput.value = "16";
        if (ipInput) ipInput.value = `10.0.1.${rndOctet}`;
        if (macInput) macInput.value = `52:54:00:20:${rndHex()}:${rndHex()}`;
    } else if (type === "server") {
        if (modelInput) modelInput.value = "Dell PowerEdge R650 SCADA Host";
        if (portsInput) portsInput.value = "4";
        if (ipInput) ipInput.value = `10.0.2.${rndOctet}`;
        if (macInput) macInput.value = `52:54:00:30:${rndHex()}:${rndHex()}`;
    } else if (type === "pc") {
        if (modelInput) modelInput.value = "Siemens SIMATIC IPC647E Industrial PC";
        if (portsInput) portsInput.value = "2";
        if (ipInput) ipInput.value = `10.0.3.${rndOctet}`;
        if (macInput) macInput.value = `52:54:00:40:${rndHex()}:${rndHex()}`;
    } else if (type === "access_point") {
        if (modelInput) modelInput.value = "Ubiquiti UniFi Industrial AP-AC";
        if (portsInput) portsInput.value = "2";
        if (ipInput) ipInput.value = `10.0.4.${rndOctet}`;
        if (macInput) macInput.value = `52:54:00:50:${rndHex()}:${rndHex()}`;
    }

    loadDefaultConfigTemplate();
}

function loadDefaultConfigTemplate() {
    const type = document.getElementById("net-dev-modal-type")?.value || "router";
    const name = document.getElementById("net-dev-modal-name")?.value || "Virtual Device";
    const ip = document.getElementById("net-dev-modal-ip")?.value || "10.0.0.1";
    const mac = document.getElementById("net-dev-modal-mac")?.value || "52:54:00:10:00:01";
    const configEl = document.getElementById("net-dev-modal-config");
    if (configEl) {
        configEl.value = generateDefaultConfigTemplate(type, name, ip, mac);
    }
}

function openCreateNetworkDeviceModal() {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-network-device");
    const title = document.getElementById("net-dev-modal-title");
    const err = document.getElementById("net-dev-modal-error");
    if (err) err.style.display = "none";
    if (title) title.textContent = t("infra_modal_add_title") || "Yangi virtual tarmoq qurilmasi qo'shish";

    document.getElementById("net-dev-modal-id").value = "";
    document.getElementById("net-dev-modal-name").value = "";
    document.getElementById("net-dev-modal-type").value = "router";
    document.getElementById("net-dev-modal-status").value = "online";
    document.getElementById("net-dev-modal-location").value = "Markaziy dispecherlik shkafi A-01";

    handleDeviceTypeChange("router");

    if (modal) modal.classList.add("open");
}

async function openEditNetworkDeviceModal(deviceId) {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-network-device");
    const title = document.getElementById("net-dev-modal-title");
    const err = document.getElementById("net-dev-modal-error");
    if (err) err.style.display = "none";

    try {
        const dev = await API.getNetworkDeviceDetail(deviceId);
        if (title) title.textContent = `${t("infra_modal_edit_title") || "Virtual qurilmani tahrirlash"}: ${dev.id}`;

        document.getElementById("net-dev-modal-id").value = dev.id;
        document.getElementById("net-dev-modal-name").value = dev.name;
        document.getElementById("net-dev-modal-type").value = dev.device_type;
        document.getElementById("net-dev-modal-model").value = dev.model || "";
        document.getElementById("net-dev-modal-ip").value = dev.management_ip || "";
        document.getElementById("net-dev-modal-mac").value = dev.mac_address || "";
        document.getElementById("net-dev-modal-ports").value = dev.port_count || (dev.interfaces ? dev.interfaces.length : 4);
        document.getElementById("net-dev-modal-status").value = dev.status || "online";
        document.getElementById("net-dev-modal-location").value = dev.location || "";
        document.getElementById("net-dev-modal-config").value = dev.configuration || "";

        if (modal) modal.classList.add("open");
    } catch (e) {
        showToast("Qurilma ma'lumotlarini yuklashda xatolik: " + e.message);
    }
}

async function handleNetworkDeviceFormSubmit(event) {
    if (event) event.preventDefault();
    const deviceId = document.getElementById("net-dev-modal-id").value;
    const err = document.getElementById("net-dev-modal-error");
    const btn = document.getElementById("btn-submit-net-dev");

    const payload = {
        name: document.getElementById("net-dev-modal-name").value.trim(),
        device_type: document.getElementById("net-dev-modal-type").value,
        model: document.getElementById("net-dev-modal-model").value.trim() || null,
        management_ip: document.getElementById("net-dev-modal-ip").value.trim() || null,
        mac_address: document.getElementById("net-dev-modal-mac").value.trim() || null,
        port_count: parseInt(document.getElementById("net-dev-modal-ports").value, 10) || 4,
        status: document.getElementById("net-dev-modal-status").value,
        location: document.getElementById("net-dev-modal-location").value.trim() || null,
        configuration: document.getElementById("net-dev-modal-config").value
    };

    if (btn) btn.disabled = true;
    try {
        if (!deviceId) {
            await API.createNetworkDevice(payload);
            showToast(`Yangi virtual qurilma '${payload.name}' yaratildi`);
        } else {
            await API.updateNetworkDevice(deviceId, payload);
            showToast(`Qurilma '${payload.name}' muvaffaqiyatli yangilandi`);
        }
        closeAuthModal("modal-network-device");
        loadNetworkInfraView();
        tacticalAudio.playSuccess();
    } catch (error) {
        if (err) {
            err.textContent = error.message;
            err.style.display = "block";
        }
        tacticalAudio.playWarningBeep();
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function handleDeleteNetworkDevice(deviceId, name) {
    tacticalAudio.playClick();
    if (!confirm(`Haqiqatan ham '${name}' (${deviceId}) virtual qurilmasini o'chirmoqchimisiz?`)) return;
    try {
        await API.deleteNetworkDevice(deviceId);
        showToast(`Qurilma '${deviceId}' o'chirildi`);
        loadNetworkInfraView();
        tacticalAudio.playSuccess();
    } catch (e) {
        showToast("Qurilmani o'chirishda xatolik: " + e.message);
        tacticalAudio.playWarningBeep();
    }
}

async function openDeviceConfigModal(deviceId) {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-network-device-config");
    const title = document.getElementById("net-config-modal-title");
    const sub = document.getElementById("net-config-modal-subtitle");
    const textarea = document.getElementById("net-config-modal-textarea");

    try {
        const dev = await API.getNetworkDeviceDetail(deviceId);
        currentConfigDeviceId = dev.id;
        if (title) title.textContent = `${t("infra_modal_config_title") || "Qurilma konfiguratsiyasi"}: ${dev.name}`;
        if (sub) sub.textContent = `ID: ${dev.id} | ${dev.device_type.toUpperCase()} | IP: ${dev.management_ip || '--'} | MAC: ${dev.mac_address || '--'}`;
        if (textarea) textarea.value = dev.configuration || "";

        const role = currentUser ? (currentUser.role || "viewer") : "viewer";
        const isNetOp = currentUser && (currentUser.is_superuser || role === "super_admin" || role === "admin" || role === "network_operator");
        const saveBtn = document.getElementById("btn-save-net-config");
        if (saveBtn) saveBtn.disabled = !isNetOp;

        if (modal) modal.classList.add("open");
    } catch (e) {
        showToast("Konfiguratsiyani yuklashda xatolik: " + e.message);
    }
}

async function saveDeviceConfiguration() {
    if (!currentConfigDeviceId) return;
    tacticalAudio.playClick();
    const btn = document.getElementById("btn-save-net-config");
    const textarea = document.getElementById("net-config-modal-textarea");
    if (!textarea) return;

    if (btn) btn.disabled = true;
    try {
        await API.updateNetworkDeviceConfig(currentConfigDeviceId, textarea.value);
        showToast(`'${currentConfigDeviceId}' konfiguratsiyasi saqlandi`);
        closeAuthModal("modal-network-device-config");
        tacticalAudio.playSuccess();
    } catch (e) {
        showToast("Konfiguratsiyani saqlashda xatolik: " + e.message);
        tacticalAudio.playWarningBeep();
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function openDeviceEventsModal(deviceId) {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-network-device-events");
    const title = document.getElementById("net-events-modal-title");
    const sub = document.getElementById("net-events-modal-subtitle");
    const tbody = document.getElementById("net-events-modal-tbody");

    if (title) title.textContent = `${t("infra_modal_events_title") || "Qurilma hodisalari jurnali"}: ${deviceId}`;
    if (tbody) tbody.innerHTML = `<tr><td colspan="5"><div class="loading-container"><div class="loading-spinner"></div><span>Yuklanmoqda...</span></div></td></tr>`;
    if (modal) modal.classList.add("open");

    try {
        const data = await API.getNetworkDeviceEvents(deviceId);
        const events = Array.isArray(data) ? data : (data.events || []);
        if (sub) sub.textContent = `Jami ${events.length} ta audit yozuvi`;

        if (!tbody) return;
        tbody.innerHTML = "";
        if (!events || events.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5"><div class="empty-state" style="padding: 20px;"><div class="empty-state-title">Hodisalar topilmadi</div><div class="empty-state-desc">Ushbu qurilma uchun audit yozuvlari mavjud emas.</div></div></td></tr>`;
            return;
        }

        events.forEach(ev => {
            const tr = document.createElement("tr");
            const rawTime = ev.timestamp || ev.created_at;
            const timeStr = rawTime ? new Date(rawTime).toLocaleString() : "--";
            const operatorStr = ev.operator || ev.username || "SYSTEM";
            const statusTag = ev.status === "success" ? "status-tag-green" : "status-tag-red";
            tr.innerHTML = `
                <td><code>${timeStr}</code></td>
                <td><code>${operatorStr}</code></td>
                <td><strong>${ev.action}</strong></td>
                <td><span style="font-size: 11px; color: var(--text-muted);">${ev.details || '--'}</span></td>
                <td><span class="${statusTag}">${(ev.status || 'OK').toUpperCase()}</span></td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        if (tbody) tbody.innerHTML = `<tr><td colspan="5">${renderErrorState(e.message, () => openDeviceEventsModal(deviceId))}</td></tr>`;
    }
}

async function loadNetworkInfraView() {
    const devicesTbody = document.getElementById("net-infra-devices-tbody");
    const connsTbody = document.getElementById("net-infra-conns-tbody");
    if (!devicesTbody) return;

    devicesTbody.innerHTML = `<tr><td colspan="9"><div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div></td></tr>`;

    try {
        const searchInput = document.getElementById("net-infra-search-input");
        const typeSelect = document.getElementById("net-infra-filter-type");
        const statusSelect = document.getElementById("net-infra-filter-status");

        const search = searchInput ? searchInput.value.trim() : null;
        const type = typeSelect ? typeSelect.value : null;
        const status = statusSelect ? statusSelect.value : null;

        const [deviceData, connData] = await Promise.all([
            API.getNetworkDevices(search, type, status),
            API.getNetworkInfrastructure().catch(() => ({ connections: [] }))
        ]);

        // Render KPI Summary
        if (deviceData.stats) {
            updateText("infra-kpi-total", deviceData.stats.total);
            updateText("infra-kpi-sub-online", `${deviceData.stats.online} ta onlayn tugun`);
            const routerSwitchCount = (deviceData.stats.by_type.router || 0) + (deviceData.stats.by_type.switch || 0);
            updateText("infra-kpi-routers-switches", routerSwitchCount);
            const serverPcCount = (deviceData.stats.by_type.server || 0) + (deviceData.stats.by_type.pc || 0);
            updateText("infra-kpi-servers-pcs", serverPcCount);
            updateText("infra-kpi-access-points", deviceData.stats.by_type.access_point || 0);
        }
        updateText("net-infra-table-count-badge", `${deviceData.devices ? deviceData.devices.length : 0} ta qurilma`);

        // Check user permission
        const role = currentUser ? (currentUser.role || "viewer") : "viewer";
        const isNetOp = currentUser && (currentUser.is_superuser || role === "super_admin" || role === "admin" || role === "network_operator");

        // Render Network Devices
        devicesTbody.innerHTML = "";
        if (!deviceData.devices || deviceData.devices.length === 0) {
            devicesTbody.innerHTML = `<tr><td colspan="9">${renderEmptyState()}</td></tr>`;
        } else {
            deviceData.devices.forEach(d => {
                const tr = document.createElement("tr");

                // Type badge & icon
                let typeBadge = `<span class="badge" style="background: rgba(0, 240, 255, 0.15); color: #00f0ff; border: 1px solid rgba(0, 240, 255, 0.4);"><i class="fas fa-network-wired"></i> Router</span>`;
                if (d.device_type === "switch") {
                    typeBadge = `<span class="badge" style="background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid rgba(16, 185, 129, 0.4);"><i class="fas fa-sitemap"></i> Switch</span>`;
                } else if (d.device_type === "server") {
                    typeBadge = `<span class="badge" style="background: rgba(139, 92, 246, 0.15); color: #a78bfa; border: 1px solid rgba(139, 92, 246, 0.4);"><i class="fas fa-server"></i> Server</span>`;
                } else if (d.device_type === "pc") {
                    typeBadge = `<span class="badge" style="background: rgba(59, 130, 246, 0.15); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.4);"><i class="fas fa-desktop"></i> PC</span>`;
                } else if (d.device_type === "access_point") {
                    typeBadge = `<span class="badge" style="background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.4);"><i class="fas fa-wifi"></i> AP</span>`;
                }

                // Status tag
                let statusTag = `<span class="status-tag-green">ONLINE</span>`;
                if (d.status === "offline") {
                    statusTag = `<span class="status-tag-red">OFFLINE</span>`;
                } else if (d.status === "degraded") {
                    statusTag = `<span class="status-tag-yellow">DEGRADED</span>`;
                } else if (d.status === "maintenance") {
                    statusTag = `<span class="badge badge-info">MAINTENANCE</span>`;
                }

                // Management IP & MAC
                const ipMacStr = `<div><code>${d.management_ip || '--'}</code></div><div style="font-size: 10px; color: var(--text-muted); font-family: monospace;">${d.mac_address || '--'}</div>`;

                // Ports summary
                const portsCount = d.port_count || (d.interfaces ? d.interfaces.length : 0);
                const portsBadge = `<span class="badge" style="background: rgba(255, 255, 255, 0.05); font-size: 11px;">${portsCount} port</span>`;

                // Actions
                const disabledAttr = isNetOp ? "" : "disabled title=\"Faqat administrator yoki tarmoq operatori ruxsatiga ega\"";
                const safeName = (d.name || "").replace(/'/g, "\\'");

                tr.innerHTML = `
                    <td><code>${d.id}</code></td>
                    <td><strong>${d.name}</strong></td>
                    <td>${typeBadge}</td>
                    <td><span style="font-size: 12px; color: var(--text-muted);">${d.model || "--"}</span></td>
                    <td>${ipMacStr}</td>
                    <td>${portsBadge}</td>
                    <td><span style="font-size: 12px;">${d.location || "--"}</span></td>
                    <td>${statusTag}</td>
                    <td>
                        <div style="display: flex; gap: 4px; align-items: center;">
                            <button class="btn btn-xs btn-outline" onclick="openDeviceConfigModal('${d.id}')" title="Konfiguratsiya (CLI/Script)">⚙ Config</button>
                            <button class="btn btn-xs btn-outline" onclick="openDeviceEventsModal('${d.id}')" title="Hodisalar jurnali">📜 Tarix</button>
                            <button class="btn btn-xs btn-outline" ${disabledAttr} onclick="openEditNetworkDeviceModal('${d.id}')" title="Tahrirlash">✏</button>
                            <button class="btn btn-xs btn-danger" ${disabledAttr} onclick="handleDeleteNetworkDevice('${d.id}', '${safeName}')" title="O'chirish">🗑</button>
                        </div>
                    </td>
                `;
                devicesTbody.appendChild(tr);
            });
        }

        // Render Interconnects
        if (connsTbody && connData && connData.connections) {
            connsTbody.innerHTML = "";
            if (connData.connections.length === 0) {
                connsTbody.innerHTML = `<tr><td colspan="6">${renderEmptyState()}</td></tr>`;
            } else {
                connData.connections.forEach(c => {
                    const tr = document.createElement("tr");
                    const statusClass = c.status === "up" ? "status-tag-green" : "status-tag-red";
                    tr.innerHTML = `
                        <td><code>${c.id}</code></td>
                        <td><code>${c.source_interface}</code></td>
                        <td><code>${c.target_interface}</code></td>
                        <td><span class="type-tag">${c.connection_type}</span></td>
                        <td><code>${c.bandwidth_mbps} Mbps / ${c.latency_ms} ms</code></td>
                        <td><span class="${statusClass}">${c.status.toUpperCase()}</span></td>
                    `;
                    connsTbody.appendChild(tr);
                });
            }
        }
    } catch (err) {
        devicesTbody.innerHTML = `<tr><td colspan="9">${renderErrorState(err.message, loadNetworkInfraView)}</td></tr>`;
    }
}

// -------------------------------------------------------------
// MODULE 3: Network Topology Simulator & Laboratory View
// -------------------------------------------------------------
async function loadNetworkTopology() {
    if (!networkTopologyInstance) {
        networkTopologyInstance = initNetworkTopologyLaboratory();
    }
    try {
        const topo = await API.getTopology();
        if (topo && topo.summary) {
            updateText("net-kpi-online", `${topo.summary.online_nodes}/${topo.summary.total_nodes}`);
            updateText("net-kpi-severed", topo.summary.severed_links);
            updateText("net-kpi-latency", `${topo.summary.average_latency_ms} ms`);
            updateText("net-kpi-loss", `${topo.summary.average_packet_loss_pct}%`);
        }
        if (networkTopologyInstance && topo && topo.nodes && topo.links) {
            networkTopologyInstance.updateData(topo.nodes, topo.links);
        }
        if (window.populateSimulationEndpoints && topo && topo.nodes) {
            window.populateSimulationEndpoints(topo.nodes);
        }
        if (window.loadSimulationEvents) {
            window.loadSimulationEvents();
        }
    } catch (e) {
        console.warn("Could not fetch network topology:", e);
    }
}

// -------------------------------------------------------------
// MODULE 4: Subscriber Access View
// -------------------------------------------------------------
async function loadSubscribersView() {
    const tbody = document.getElementById("subscribers-tbody");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="8"><div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div></td></tr>`;

    try {
        const searchVal = document.getElementById("sub-search-input")?.value || null;
        const subs = await API.getSubscribers(searchVal);

        tbody.innerHTML = "";
        if (!subs || subs.length === 0) {
            tbody.innerHTML = `<tr><td colspan="8">${renderEmptyState()}</td></tr>`;
            return;
        }

        subs.forEach(s => {
            const tr = document.createElement("tr");
            const statusTag = s.status === "active" ? "status-tag-green" : "status-tag-amber";
            tr.innerHTML = `
                <td><code>${s.account_number}</code></td>
                <td><strong>${s.full_name}</strong></td>
                <td><code>${s.phone}</code></td>
                <td>${s.address}</td>
                <td><span class="value-highlight">${s.balance.toLocaleString()}</span> <small>UZS</small></td>
                <td><span class="${statusTag}">${s.status.toUpperCase()}</span></td>
                <td><span class="badge badge-info">${s.meters_count} MTR</span></td>
                <td>
                    <button class="btn btn-sm btn-outline" onclick="showSubscriberModal('${s.id}', '${s.full_name.replace(/'/g, "\\'")}', '${s.account_number}', ${s.balance}, '${s.phone}', '${s.address.replace(/'/g, "\\'")}', '${s.status}')">${t("action_manage")}</button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="8">${renderErrorState(err.message, loadSubscribersView)}</td></tr>`;
    }
}

// -------------------------------------------------------------
// MODULE 5: Buildings & Apartments View
// -------------------------------------------------------------
async function loadBuildingsView() {
    const selectorBar = document.getElementById("buildings-selector-bar");
    const apartmentsGrid = document.getElementById("apartments-grid");
    if (!selectorBar || !apartmentsGrid) return;

    try {
        const buildings = await API.getBuildings();
        selectorBar.innerHTML = "";

        buildings.forEach(b => {
            const btn = document.createElement("button");
            btn.className = `building-tab-btn ${b.id === selectedBuildingId ? "active" : ""}`;
            btn.textContent = `${b.name} (${b.district})`;
            btn.addEventListener("click", () => {
                tacticalAudio.playClick();
                selectedBuildingId = b.id;
                document.querySelectorAll(".building-tab-btn").forEach(el => el.classList.remove("active"));
                btn.classList.add("active");
                renderBuildingDetails(b.id);
            });
            selectorBar.appendChild(btn);
        });

        if (buildings.length > 0) {
            if (!selectedBuildingId || !buildings.find(b => b.id === selectedBuildingId)) {
                selectedBuildingId = buildings[0].id;
            }
            renderBuildingDetails(selectedBuildingId);
        }
    } catch (err) {
        apartmentsGrid.innerHTML = renderErrorState(err.message, loadBuildingsView);
    }
}

async function renderBuildingDetails(buildingId) {
    const grid = document.getElementById("apartments-grid");
    if (!grid) return;

    grid.innerHTML = `<div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div>`;

    try {
        const b = await API.getBuildingDetail(buildingId);

        updateText("bld-meta-name", b.name);
        updateText("bld-meta-address", b.address);
        updateText("bld-meta-district", b.district);
        updateText("bld-meta-apts", b.apartments.length);

        grid.innerHTML = "";
        if (!b.apartments || b.apartments.length === 0) {
            grid.innerHTML = renderEmptyState();
            return;
        }

        b.apartments.forEach(apt => {
            const card = document.createElement("div");
            card.className = "apartment-card";
            const metersList = apt.meters.map(m => `<span class="badge badge-info">${m.id} (${m.reading} m³)</span>`).join(" ");

            card.innerHTML = `
                <div>
                    <div class="apartment-card-header">
                        <span class="apt-number">${t("table_apt_no")} ${apt.apartment_number}</span>
                        <span class="type-tag">${apt.area_sqm || 65} m²</span>
                    </div>
                    <div class="apt-resident">👤 ${apt.resident_name || "Unassigned"}</div>
                    <div class="apt-meta">📞 ${apt.contact_phone || "--"}</div>
                </div>
                <div style="margin-top: 12px; border-top: 1px solid var(--border-subtle); padding-top: 8px;">
                    <div class="apt-meta" style="margin-bottom: 4px;">🚰 ${t("table_apt_meter")}:</div>
                    <div>${metersList || '<span class="text-muted">No meter</span>'}</div>
                </div>
            `;
            grid.appendChild(card);
        });
    } catch (err) {
        grid.innerHTML = renderErrorState(err.message, () => renderBuildingDetails(buildingId));
    }
}

// -------------------------------------------------------------
// MODULE 7: Water Meters View
// -------------------------------------------------------------
async function loadWaterMetersView() {
    if (window.initSmartWaterMonitoring) {
        return window.initSmartWaterMonitoring();
    }
    const tbody = document.getElementById("water-meters-tbody");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="9"><div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div></td></tr>`;

    try {
        const meters = await API.getWaterMeters();
        tbody.innerHTML = "";
        if (!meters || meters.length === 0) {
            tbody.innerHTML = `<tr><td colspan="9">${renderEmptyState()}</td></tr>`;
            return;
        }

        meters.forEach(m => {
            const tr = document.createElement("tr");
            const statusTag = m.status === "active" ? "status-tag-green" : "status-tag-amber";
            const battClass = m.battery_level > 50 ? "high" : (m.battery_level > 20 ? "med" : "low");

            tr.innerHTML = `
                <td><code>${m.id}</code></td>
                <td><code>${m.meter_number}</code></td>
                <td><span class="type-tag">${m.meter_type} (DN${m.diameter_mm})</span></td>
                <td>${m.location}</td>
                <td>${m.subscriber_name}</td>
                <td><span class="value-highlight">${m.current_reading.toFixed(2)}</span> <small>m³</small></td>
                <td>
                    <div class="battery-gauge">
                        <div class="battery-pill">
                            <div class="battery-fill ${battClass}" style="width: ${m.battery_level}%;"></div>
                        </div>
                        <span>${m.battery_level}%</span>
                    </div>
                </td>
                <td><span class="${statusTag}">${m.status.toUpperCase()}</span></td>
                <td>
                    <button class="btn btn-sm btn-outline" onclick="showMeterAnalysisModal('${m.id}', '${m.meter_number}', '${m.meter_type} (DN${m.diameter_mm})', ${m.current_reading})">${t("table_mtr_action")}</button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="9">${renderErrorState(err.message, loadWaterMetersView)}</td></tr>`;
    }
}

// -------------------------------------------------------------
// MODULE 8: Alerts View
// -------------------------------------------------------------
async function loadAlertsView() {
    const tbody = document.getElementById("alerts-table-tbody");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="8"><div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div></td></tr>`;

    try {
        const alarms = await API.getAlarms(null, false);
        renderAlertsTable(alarms);
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="8">${renderErrorState(err.message, loadAlertsView)}</td></tr>`;
    }
}

function renderAlertsTable(alarms) {
    const tbody = document.getElementById("alerts-table-tbody");
    if (!tbody) return;

    tbody.innerHTML = "";
    if (!alarms || alarms.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8">${renderEmptyState(currentLanguage === "uz" ? "Barcha tizimlar xavfsiz me'yorda ishlamoqda" : "Все системы работают в штатном режиме")}</td></tr>`;
        return;
    }

    alarms.forEach(a => {
        const tr = document.createElement("tr");
        const title = currentLanguage === "uz" ? a.title_uz : a.title_ru;
        const sevClass = a.severity === "critical" ? "sev-critical" : (a.severity === "warning" ? "sev-warning" : "sev-info");
        const statusText = a.is_acknowledged ? t("status_acknowledged") : t("status_unacknowledged");
        const timeStr = a.timestamp ? new Date(a.timestamp).toLocaleTimeString() : "--";

        tr.innerHTML = `
            <td>#${a.id}</td>
            <td><code>${timeStr}</code></td>
            <td><span class="badge ${sevClass}">${a.severity.toUpperCase()}</span></td>
            <td><code>${a.code}</code></td>
            <td><strong>${title}</strong></td>
            <td>${a.device_id || a.node_id || "SYSTEM"}</td>
            <td>${statusText}</td>
            <td>
                ${!a.is_acknowledged ? `<button class="btn btn-sm btn-primary" onclick="ackAlarm(${a.id})">${t("btn_acknowledge")}</button>` : `<span class="text-muted">✓</span>`}
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// -------------------------------------------------------------
// MODULE 9: Reports & Scenarios View
// -------------------------------------------------------------
async function refreshAuditTrail() {
    const tbody = document.getElementById("audit-trail-tbody");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="5"><div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div></td></tr>`;

    try {
        const logs = await API.getAuditTrail(40);
        tbody.innerHTML = "";
        if (!logs || logs.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5">${renderEmptyState()}</td></tr>`;
            return;
        }

        logs.forEach(l => {
            const tr = document.createElement("tr");
            const tStr = l.timestamp ? new Date(l.timestamp).toLocaleTimeString() : "--";
            tr.innerHTML = `
                <td><code>${tStr}</code></td>
                <td><span class="badge badge-info">${l.action}</span></td>
                <td><code>${l.operator}</code></td>
                <td>${l.details || ""}</td>
                <td><span class="badge ${l.status === 'success' ? 'badge-running' : 'badge-danger'}">${l.status}</span></td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="5">${renderErrorState(err.message, refreshAuditTrail)}</td></tr>`;
    }
}

async function refreshScenarios() {
    const container = document.getElementById("scenarios-container");
    if (!container) return;

    container.innerHTML = `<div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div>`;

    try {
        const scenarios = await API.getScenarios();
        container.innerHTML = "";
        if (!scenarios || scenarios.length === 0) {
            container.innerHTML = renderEmptyState();
            return;
        }

        scenarios.forEach(s => {
            const card = document.createElement("div");
            card.className = `scenario-card ${s.is_active ? "active" : ""}`;
            const name = currentLanguage === "uz" ? s.name_uz : s.name_ru;
            const desc = currentLanguage === "uz" ? s.description_uz : s.description_ru;

            card.innerHTML = `
                <div>
                    <div class="scenario-header">
                        <h4>${name}</h4>
                        <span class="badge ${s.difficulty === 'Easy' ? 'badge-running' : (s.difficulty === 'Medium' ? 'badge-warning' : 'badge-danger')}">${s.difficulty}</span>
                    </div>
                    <p class="scenario-desc">${desc}</p>
                </div>
                <button class="btn btn-sm ${s.is_active ? 'btn-success' : 'btn-outline'}" onclick="activateScenario('${s.id}')">
                    ${s.is_active ? "ACTIVE" : t("btn_activate_scenario")}
                </button>
            `;
            container.appendChild(card);
        });
    } catch (err) {
        container.innerHTML = renderErrorState(err.message, refreshScenarios);
    }
}

// -------------------------------------------------------------
// MODULE 10: Settings View
// -------------------------------------------------------------
async function refreshMqttFeed() {
    const list = document.getElementById("mqtt-messages-list");
    if (!list) return;

    try {
        const data = await API.getMqttMessages(20);
        list.innerHTML = "";
        if (!data.messages || data.messages.length === 0) {
            list.innerHTML = `<li class="text-muted" style="padding: 10px; font-style: italic;">No MQTT packets recorded yet.</li>`;
            return;
        }

        data.messages.forEach(m => {
            const li = document.createElement("li");
            li.className = "mqtt-message-item";
            li.innerHTML = `
                <span class="mqtt-topic">${m.topic}</span>
                <span class="mqtt-payload">${JSON.stringify(m.payload)}</span>
            `;
            list.appendChild(li);
        });
    } catch (e) {
        list.innerHTML = `<li class="text-muted" style="color: var(--crimson);">Failed to load MQTT feed: ${e.message}</li>`;
    }
}

// -------------------------------------------------------------
// State Helpers: Empty States & Error Messages
// -------------------------------------------------------------
function renderEmptyState(customTitle = null) {
    return `
        <div class="empty-state">
            <svg class="empty-state-icon-svg" viewBox="0 0 24 24"><path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm0 16H5V5h14v14zM12 6c-3.31 0-6 2.69-6 6s2.69 6 6 6 6-2.69 6-6-2.69-6-6-6zm0 10c-2.21 0-4-1.79-4-4s1.79-4 4-4 4 1.79 4 4-1.79 4-4 4z"/></svg>
            <div class="empty-state-title">${customTitle || t("empty_title")}</div>
            <div class="empty-state-desc">${t("empty_desc")}</div>
        </div>
    `;
}

function renderErrorState(errMsg, retryFn) {
    return `
        <div class="error-banner">
            <div class="error-banner-content">
                <svg viewBox="0 0 24 24"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/></svg>
                <span><strong>${t("error_title")}:</strong> ${errMsg}</span>
            </div>
            <button class="btn btn-sm btn-outline" onclick="(${retryFn.toString()})()">${t("btn_retry")}</button>
        </div>
    `;
}

// -------------------------------------------------------------
// REAL INTERACTIVE MODALS (No alert popups!)
// -------------------------------------------------------------

function closeAllModals() {
    document.querySelectorAll(".cyber-modal").forEach(m => m.classList.remove("open"));
    const drawer = document.getElementById("device-drawer");
    if (drawer) drawer.classList.remove("open");
}

// 1. Real Subscriber Details Modal
function setupSubscriberModal() {
    const modal = document.getElementById("subscriber-modal");
    const closeBtn = document.getElementById("btn-sub-modal-close");
    const closeFooterBtn = document.getElementById("btn-sub-modal-close-footer");
    const rechargeBtn = document.getElementById("btn-sub-recharge");

    const hide = () => {
        tacticalAudio.playClick();
        if (modal) modal.classList.remove("open");
    };

    if (closeBtn) closeBtn.addEventListener("click", hide);
    if (closeFooterBtn) closeFooterBtn.addEventListener("click", hide);

    if (rechargeBtn) {
        rechargeBtn.addEventListener("click", () => {
            if (!activeSubscriberData) return;
            tacticalAudio.playSuccessChime();
            activeSubscriberData.balance += 50000;
            updateText("sub-modal-balance", `${activeSubscriberData.balance.toLocaleString()} UZS`);
            showToast(`+50,000 UZS ${currentLanguage === "uz" ? "to'landi" : "начислено"}`);
            loadSubscribersView();
        });
    }
}

window.showSubscriberModal = function(id, name, acc, bal, phone, address, status) {
    tacticalAudio.playClick();
    activeSubscriberData = { id, name, acc, balance: parseFloat(bal) || 0, phone, address, status };

    const modal = document.getElementById("subscriber-modal");
    if (!modal) return;

    updateText("sub-modal-name", name);
    updateText("sub-modal-acc", acc);
    updateText("sub-modal-phone", phone || "--");
    updateText("sub-modal-address", address || "--");
    updateText("sub-modal-status", (status || "ACTIVE").toUpperCase());
    updateText("sub-modal-balance", `${activeSubscriberData.balance.toLocaleString()} UZS`);

    modal.classList.add("open");
};

// 2. Real Water Meter Telemetry Analytics Modal
function setupMeterModal() {
    const modal = document.getElementById("meter-modal");
    const closeBtn = document.getElementById("btn-meter-modal-close");
    const closeFooterBtn = document.getElementById("btn-meter-modal-close-footer");

    const hide = () => {
        tacticalAudio.playClick();
        if (modal) modal.classList.remove("open");
    };

    if (closeBtn) closeBtn.addEventListener("click", hide);
    if (closeFooterBtn) closeFooterBtn.addEventListener("click", hide);
}

window.showMeterAnalysisModal = async function(meterId, meterNumber, meterType, currentReading) {
    tacticalAudio.playClick();
    const modal = document.getElementById("meter-modal");
    if (!modal) return;

    updateText("meter-modal-id", meterId);
    updateText("meter-modal-number", meterNumber || meterId);
    updateText("meter-modal-type", meterType || "Ultrasonic DN20");
    updateText("meter-modal-reading", `${parseFloat(currentReading || 0).toFixed(2)} m³`);

    const tbody = document.getElementById("meter-modal-readings-tbody");
    if (tbody) {
        tbody.innerHTML = `<tr><td colspan="7"><div class="loading-container"><div class="loading-spinner"></div><span>${t("loading_text")}</span></div></td></tr>`;
    }

    modal.classList.add("open");

    try {
        const readings = await API.getMeterReadings(meterId, 16);
        if (!tbody) return;

        tbody.innerHTML = "";
        if (!readings || readings.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7">${renderEmptyState()}</td></tr>`;
            return;
        }

        readings.forEach(r => {
            const tr = document.createElement("tr");
            const tStr = r.timestamp ? new Date(r.timestamp).toLocaleTimeString() : "--";
            tr.innerHTML = `
                <td><code>${tStr}</code></td>
                <td><span class="value-highlight">${r.reading_value.toFixed(2)}</span></td>
                <td><code>${r.flow_rate.toFixed(2)}</code></td>
                <td><code>${r.pressure.toFixed(2)}</code></td>
                <td>${r.temperature.toFixed(1)}°C</td>
                <td><code>${r.battery_pct}%</code></td>
                <td><code>${r.signal_rssi} dBm</code></td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        if (tbody) {
            tbody.innerHTML = `<tr><td colspan="7">${renderErrorState(err.message, () => showMeterAnalysisModal(meterId, meterNumber, meterType, currentReading))}</td></tr>`;
        }
    }
};

// 3. Network Link Sabotage/Repair Modal
let activeModalLinkId = null;

function setupNetworkModal() {
    const modal = document.getElementById("network-link-modal");
    const closeBtn = document.getElementById("btn-link-modal-close");
    if (closeBtn && modal) {
        closeBtn.addEventListener("click", () => {
            tacticalAudio.playClick();
            modal.classList.remove("open");
        });
    }

    const cutBtn = document.getElementById("btn-link-cut");
    if (cutBtn) {
        cutBtn.addEventListener("click", async () => {
            if (!activeModalLinkId) return;
            tacticalAudio.playClick();
            await API.setLinkStatus(activeModalLinkId, "severed");
            tacticalAudio.playCriticalAlarm();
            modal.classList.remove("open");
            showToast(`Link ${activeModalLinkId} Severed!`);
            loadNetworkTopology();
        });
    }

    const degradeBtn = document.getElementById("btn-link-degrade");
    if (degradeBtn) {
        degradeBtn.addEventListener("click", async () => {
            if (!activeModalLinkId) return;
            tacticalAudio.playClick();
            await API.setLinkStatus(activeModalLinkId, "degraded", 280.0, 35.0);
            modal.classList.remove("open");
            showToast(`Link ${activeModalLinkId} Degraded (280ms, 35% Loss)`);
            loadNetworkTopology();
        });
    }

    const restoreBtn = document.getElementById("btn-link-restore");
    if (restoreBtn) {
        restoreBtn.addEventListener("click", async () => {
            if (!activeModalLinkId) return;
            tacticalAudio.playClick();
            await API.setLinkStatus(activeModalLinkId, "healthy");
            tacticalAudio.playSuccessChime();
            modal.classList.remove("open");
            showToast(`Link ${activeModalLinkId} Restored`);
            loadNetworkTopology();
        });
    }

    const repairAllBtn = document.getElementById("btn-repair-all-links");
    if (repairAllBtn) {
        repairAllBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            await API.repairAllNetworkLinks();
            tacticalAudio.playSuccessChime();
            showToast(t("net_btn_repair_all"));
            loadNetworkTopology();
        });
    }
}

window.showLinkModal = function(link) {
    activeModalLinkId = link.id;
    const modal = document.getElementById("network-link-modal");
    if (!modal) return;

    updateText("modal-link-id", link.id);
    updateText("modal-link-source", link.source_node_id);
    updateText("modal-link-target", link.target_node_id);
    updateText("modal-link-type", link.link_type);
    updateText("modal-link-status", (link.status || "HEALTHY").toUpperCase());
    updateText("modal-link-latency", `${link.latency_ms} ms`);
    updateText("modal-link-loss", `${link.packet_loss_pct}%`);
    updateText("modal-link-traffic", `${link.traffic_kbps || 100} kbps`);
    updateText("modal-link-bandwidth", `${link.bandwidth_kbps || 10000} kbps`);

    modal.classList.add("open");
};

window.showNodeModal = function(node) {
    tacticalAudio.playClick();
    showToast(`Node ${node.id} (${node.name}): IP ${node.ip_address}, Status: ${node.status.toUpperCase()}`);
};

window.ackAlarm = async function(id) {
    tacticalAudio.playClick();
    await API.acknowledgeAlarm(id);
    tacticalAudio.playSuccessChime();
    showToast(`Alarm #${id} Acknowledged.`);
    loadAlertsView();
};

window.activateScenario = async function(id) {
    tacticalAudio.playClick();
    await API.activateScenario(id);
    tacticalAudio.playSuccessChime();
    showToast(`Scenario activated: ${id}`);
    refreshScenarios();
};

// -------------------------------------------------------------
// Global Search Filter Routing
// -------------------------------------------------------------
function handleGlobalSearch(term) {
    if (activeTab === "subscribers") {
        const input = document.getElementById("sub-search-input");
        if (input) input.value = term;
        loadSubscribersView();
    } else if (activeTab === "network-infra") {
        const input = document.getElementById("net-infra-search-input");
        if (input) input.value = term;
        loadNetworkInfraView();
    } else if (activeTab === "meters") {
        filterTableRows("water-meters-tbody", term);
    }
}

function filterTableRows(tbodyId, term) {
    const tbody = document.getElementById(tbodyId);
    if (!tbody) return;
    const rows = tbody.querySelectorAll("tr");
    rows.forEach(r => {
        const text = r.textContent.toLowerCase();
        r.style.display = (!term || text.includes(term)) ? "" : "none";
    });
}

// -------------------------------------------------------------
// Sliding Device Control Drawer (SCADA)
// -------------------------------------------------------------
let activeDrawerDeviceId = null;

function setupDeviceDrawer() {
    const drawer = document.getElementById("device-drawer");
    const closeBtn = document.getElementById("btn-drawer-close");
    if (closeBtn && drawer) {
        closeBtn.addEventListener("click", () => {
            tacticalAudio.playClick();
            drawer.classList.remove("open");
            activeDrawerDeviceId = null;
        });
    }

    const slider = document.getElementById("drawer-valve-slider");
    const sliderVal = document.getElementById("drawer-slider-val");
    if (slider && sliderVal) {
        slider.addEventListener("input", (e) => {
            sliderVal.textContent = `${e.target.value}%`;
        });
        slider.addEventListener("change", async (e) => {
            if (!activeDrawerDeviceId) return;
            const val = parseFloat(e.target.value);
            await API.controlDevice(activeDrawerDeviceId, "throttle", val);
            showToast(`${activeDrawerDeviceId} -> ${val}%`);
        });
    }

    const openValveBtn = document.getElementById("btn-drawer-open-valve");
    if (openValveBtn) {
        openValveBtn.addEventListener("click", async () => {
            if (!activeDrawerDeviceId) return;
            tacticalAudio.playClick();
            await API.controlDevice(activeDrawerDeviceId, "open");
            if (slider) slider.value = 100;
            if (sliderVal) sliderVal.textContent = "100%";
            showToast(`${activeDrawerDeviceId} Open (100%)`);
        });
    }

    const closeValveBtn = document.getElementById("btn-drawer-close-valve");
    if (closeValveBtn) {
        closeValveBtn.addEventListener("click", async () => {
            if (!activeDrawerDeviceId) return;
            tacticalAudio.playClick();
            await API.controlDevice(activeDrawerDeviceId, "close");
            if (slider) slider.value = 0;
            if (sliderVal) sliderVal.textContent = "0%";
            showToast(`${activeDrawerDeviceId} Closed (0%)`);
        });
    }

    const startPumpBtn = document.getElementById("btn-drawer-start-pump");
    if (startPumpBtn) {
        startPumpBtn.addEventListener("click", async () => {
            if (!activeDrawerDeviceId) return;
            tacticalAudio.playClick();
            await API.controlDevice(activeDrawerDeviceId, "start");
            showToast(`${activeDrawerDeviceId} Started`);
        });
    }

    const stopPumpBtn = document.getElementById("btn-drawer-stop-pump");
    if (stopPumpBtn) {
        stopPumpBtn.addEventListener("click", async () => {
            if (!activeDrawerDeviceId) return;
            tacticalAudio.playClick();
            await API.controlDevice(activeDrawerDeviceId, "stop");
            showToast(`${activeDrawerDeviceId} Stopped`);
        });
    }

    const calibrateBtn = document.getElementById("btn-drawer-calibrate");
    if (calibrateBtn) {
        calibrateBtn.addEventListener("click", async () => {
            if (!activeDrawerDeviceId) return;
            tacticalAudio.playClick();
            await API.controlDevice(activeDrawerDeviceId, "calibrate");
            tacticalAudio.playSuccessChime();
            showToast(`${activeDrawerDeviceId} Calibrated`);
        });
    }
}

window.openDeviceDrawer = function(deviceId) {
    const dev = currentDevicesMap[deviceId];
    if (!dev) return;
    activeDrawerDeviceId = deviceId;

    const drawer = document.getElementById("device-drawer");
    if (!drawer) return;

    updateText("drawer-device-id", dev.id);
    const name = (currentLanguage === "uz" ? dev.name_uz : dev.name_ru) || dev.name;
    updateText("drawer-device-name", name);
    updateText("drawer-device-zone", dev.zone);
    updateText("drawer-device-status", (dev.status || "ONLINE").toUpperCase());
    updateText("drawer-device-value", `${dev.current_value} ${dev.unit || ""}`);

    const valveControls = document.getElementById("drawer-valve-controls");
    const pumpControls = document.getElementById("drawer-pump-controls");
    const sensorControls = document.getElementById("drawer-sensor-controls");

    if (valveControls) valveControls.style.display = dev.device_type === "valve" ? "block" : "none";
    if (pumpControls) pumpControls.style.display = dev.device_type === "pump" ? "block" : "none";
    if (sensorControls) sensorControls.style.display = (dev.device_type === "flow_meter" || dev.device_type === "pressure_sensor" || dev.device_type === "quality_sensor") ? "block" : "none";

    if (dev.device_type === "valve") {
        const slider = document.getElementById("drawer-valve-slider");
        const sliderVal = document.getElementById("drawer-slider-val");
        const val = dev.percent_open ?? dev.current_value ?? 100;
        if (slider) slider.value = val;
        if (sliderVal) sliderVal.textContent = `${Math.round(val)}%`;
    }

    drawer.classList.add("open");
};

// -------------------------------------------------------------
// Simulation & Anomaly Controls Setup
// -------------------------------------------------------------
function setupSimulationControls() {
    const playPauseBtn = document.getElementById("btn-sim-playpause");
    if (playPauseBtn) {
        playPauseBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            const state = await API.getSimState();
            const nextAction = state.is_paused ? "resume" : "pause";
            await API.controlSim(nextAction);
            playPauseBtn.textContent = state.is_paused ? "⏸ PAUSE" : "▶ RESUME";
            showToast(`Simulation ${nextAction.toUpperCase()}`);
        });
    }

    const speedSelect = document.getElementById("sim-speed-select");
    if (speedSelect) {
        speedSelect.addEventListener("change", async (e) => {
            tacticalAudio.playClick();
            const speed = parseFloat(e.target.value);
            await API.controlSim("set_speed", speed);
            showToast(`Simulation speed: ${speed}x`);
        });
    }

    const resetBtn = document.getElementById("btn-reset-all");
    if (resetBtn) {
        resetBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            if (confirm("Reset simulation to nominal baseline?")) {
                await API.clearAllAnomalies();
                await API.repairAllNetworkLinks();
                await API.controlSim("reset");
                tacticalAudio.playSuccessChime();
                showToast("System reset to normal operation.");
            }
        });
    }

    const autoProtectBtn = document.getElementById("btn-auto-protect");
    if (autoProtectBtn) {
        autoProtectBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            const res = await API.autoMitigate("isolate_burst");
            tacticalAudio.playSuccessChime();
            showToast(currentLanguage === "uz" ? res.message_uz : res.message_ru);
        });
    }

    const quickBurstBtn = document.getElementById("btn-quick-burst");
    if (quickBurstBtn) {
        quickBurstBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            await API.injectAnomaly("pipe_burst", "FM-03", 2.0, 180);
            showToast(t("anomaly_pipe_burst") + " (DMA-2)");
        });
    }

    const quickIsolateBtn = document.getElementById("btn-quick-isolate");
    if (quickIsolateBtn) {
        quickIsolateBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            await API.controlDevice("VLV-02", "close");
            tacticalAudio.playSuccessChime();
            showToast("VLV-02 Closed (0%)");
        });
    }
}

function setupAnomalyControls() {
    const injectBtn = document.getElementById("btn-inject-anomaly");
    if (injectBtn) {
        injectBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            const type = document.getElementById("anomaly-type-select").value;
            const target = document.getElementById("anomaly-target-select").value;
            const intensity = document.getElementById("anomaly-intensity-slider").value;
            const duration = document.getElementById("anomaly-duration-input").value;

            await API.injectAnomaly(type, target, intensity, duration);
            tacticalAudio.playCriticalAlarm();
            showToast(`Injected ${type} on ${target}`);
        });
    }

    const clearBtn = document.getElementById("btn-clear-all-anomalies");
    if (clearBtn) {
        clearBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            await API.clearAllAnomalies();
            tacticalAudio.playSuccessChime();
            showToast(t("vse_btn_clear_all"));
        });
    }

    const slider = document.getElementById("anomaly-intensity-slider");
    const sliderVal = document.getElementById("anomaly-intensity-val");
    if (slider && sliderVal) {
        slider.addEventListener("input", (e) => {
            sliderVal.textContent = `${parseFloat(e.target.value).toFixed(1)}x`;
        });
    }
}

function setupAlarmsAndMitigation() {
    const autoMitigateBtn = document.getElementById("btn-auto-mitigate-alarms");
    if (autoMitigateBtn) {
        autoMitigateBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            const res = await API.autoMitigate("isolate_burst");
            tacticalAudio.playSuccessChime();
            showToast(currentLanguage === "uz" ? res.message_uz : res.message_ru);
            loadAlertsView();
        });
    }
}

function setupScenariosAndAnalytics() {
    const exportCsvBtn = document.getElementById("btn-export-csv");
    if (exportCsvBtn) {
        exportCsvBtn.addEventListener("click", () => {
            tacticalAudio.playClick();
            window.location.href = "/api/telemetry/export?format=csv";
        });
    }

    const exportJsonBtn = document.getElementById("btn-export-json");
    if (exportJsonBtn) {
        exportJsonBtn.addEventListener("click", async () => {
            tacticalAudio.playClick();
            const res = await fetch("/api/telemetry/export?format=json");
            const data = await res.json();
            const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `netwater_export_${Date.now()}.json`;
            a.click();
        });
    }
}

function showToast(msg) {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = "cyber-toast";
    toast.textContent = msg;
    container.appendChild(toast);

    setTimeout(() => {
        toast.classList.add("fade-out");
        setTimeout(() => toast.remove(), 400);
    }, 3200);
}

// -------------------------------------------------------------
// MODULE 11: Authentication & Role-Based Access Control (RBAC)
// -------------------------------------------------------------
async function initAuthSession() {
    try {
        const token = API.getToken();
        if (token) {
            const user = await API.getMe();
            if (user) {
                currentUser = user;
            } else {
                API.setToken(null);
                currentUser = null;
            }
        }

        // If not logged in, attempt auto-login as admin or set guest
        if (!currentUser) {
            try {
                const auto = await API.login("admin", "Admin2026!");
                currentUser = auto.user;
            } catch (e) {
                currentUser = null;
            }
        }
    } catch (e) {
        console.warn("Auth initialization note:", e);
    } finally {
        updateAuthUI();
        applyRolePermissions();
    }
}

function updateAuthUI() {
    const userNameEl = document.getElementById("topbar-user-name");
    const userRoleEl = document.getElementById("topbar-user-role-badge");
    const userAvatarEl = document.getElementById("topbar-user-avatar");
    const authBtn = document.getElementById("btn-topbar-auth");
    const changePwBtn = document.getElementById("btn-topbar-change-pw");

    const sideNameEl = document.getElementById("sidebar-user-name");
    const sideRoleEl = document.getElementById("sidebar-user-role");
    const sideAvatarEl = document.getElementById("sidebar-user-avatar");

    if (currentUser) {
        const initials = (currentUser.username || "OP").substring(0, 2).toUpperCase();
        const role = currentUser.role || "viewer";

        if (userNameEl) userNameEl.textContent = currentUser.username;
        if (userAvatarEl) userAvatarEl.textContent = initials;
        if (authBtn) {
            authBtn.textContent = t("auth_btn_logout");
            authBtn.classList.remove("btn-primary");
            authBtn.classList.add("btn-outline");
        }
        if (changePwBtn) changePwBtn.style.display = "inline-flex";

        if (userRoleEl) {
            userRoleEl.textContent = (currentUser.role_title || role).toUpperCase();
            userRoleEl.className = `badge badge-role-${role}`;
        }

        if (sideNameEl) sideNameEl.textContent = currentUser.full_name || currentUser.username;
        if (sideRoleEl) sideRoleEl.textContent = currentUser.role_title || role;
        if (sideAvatarEl) sideAvatarEl.textContent = initials;
    } else {
        if (userNameEl) userNameEl.textContent = "Mehmon (Guest)";
        if (userAvatarEl) userAvatarEl.textContent = "??";
        if (authBtn) {
            authBtn.textContent = t("auth_btn_login");
            authBtn.classList.add("btn-primary");
            authBtn.classList.remove("btn-outline");
        }
        if (changePwBtn) changePwBtn.style.display = "none";

        if (userRoleEl) {
            userRoleEl.textContent = "GUEST";
            userRoleEl.className = "badge badge-role-viewer";
        }

        if (sideNameEl) sideNameEl.textContent = "Guest Viewer";
        if (sideRoleEl) sideRoleEl.textContent = "Faqat ko'rish";
        if (sideAvatarEl) sideAvatarEl.textContent = "GS";
    }

    applyRolePermissions();
}

function applyRolePermissions() {
    const role = currentUser ? (currentUser.role || "viewer") : "viewer";
    const isSuper = currentUser && (currentUser.is_superuser || role === "super_admin");
    const isAdmin = isSuper || role === "admin";
    const isWaterOp = isAdmin || role === "water_operator";
    const isNetOp = isAdmin || role === "network_operator";

    // 1. Settings RBAC Card Visibility
    const rbacCard = document.getElementById("settings-rbac-card");
    if (rbacCard) {
        rbacCard.style.display = isAdmin ? "block" : "none";
    }

    // 2. SCADA Valve / Pump Manual Actuation Buttons
    const valveOpenBtn = document.getElementById("btn-valve-open");
    const valveCloseBtn = document.getElementById("btn-valve-close");
    const valveApplyBtn = document.getElementById("btn-valve-apply");
    [valveOpenBtn, valveCloseBtn, valveApplyBtn].forEach(btn => {
        if (btn) {
            btn.disabled = !isWaterOp;
            if (!isWaterOp) {
                btn.title = t("auth_access_restricted");
            } else {
                btn.removeAttribute("title");
            }
        }
    });

    // 3. Network Link & Device Mutation Buttons
    const linkSeverBtn = document.getElementById("btn-link-sever");
    const linkRestoreBtn = document.getElementById("btn-link-restore");
    const linkSaveBtn = document.getElementById("btn-link-modal-save");
    const createNetDevBtn = document.getElementById("btn-open-create-net-dev");
    [linkSeverBtn, linkRestoreBtn, linkSaveBtn, createNetDevBtn].forEach(btn => {
        if (btn) {
            btn.disabled = !isNetOp;
            if (!isNetOp) {
                btn.title = t("auth_access_restricted");
            } else {
                btn.removeAttribute("title");
            }
        }
    });

    // 4. Emergency / Scenario Controls
    const autoProtectBtn = document.getElementById("btn-auto-protect");
    const resetAllBtn = document.getElementById("btn-reset-all");
    const burstSimBtn = document.getElementById("btn-quick-burst");
    const isolateSimBtn = document.getElementById("btn-quick-isolate");
    [autoProtectBtn, resetAllBtn, burstSimBtn, isolateSimBtn].forEach(btn => {
        if (btn) {
            btn.disabled = (!isWaterOp && !isNetOp);
        }
    });
}

function openLoginModal() {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-auth-login");
    const err = document.getElementById("login-error-banner");
    if (err) err.style.display = "none";
    if (modal) modal.classList.add("open");
}

function openChangePasswordModal() {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-auth-change-password");
    const err = document.getElementById("pw-error-banner");
    if (err) err.style.display = "none";
    const curInput = document.getElementById("pw-input-current");
    const newInput = document.getElementById("pw-input-new");
    const confInput = document.getElementById("pw-input-confirm");
    if (curInput) curInput.value = "";
    if (newInput) newInput.value = "";
    if (confInput) confInput.value = "";
    if (modal) modal.classList.add("open");
}

function closeAuthModal(modalId) {
    tacticalAudio.playClick();
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.remove("open");
}

function fillLoginForm(username, password) {
    tacticalAudio.playClick();
    const uInput = document.getElementById("login-input-username");
    const pInput = document.getElementById("login-input-password");
    if (uInput) uInput.value = username;
    if (pInput) pInput.value = password;
}

function handleAuthButtonClick() {
    if (currentUser) {
        tacticalAudio.playClick();
        API.logout().then(() => {
            currentUser = null;
            updateAuthUI();
            showToast("Tizimdan muvaffaqiyatli chiqildi");
            openLoginModal();
        });
    } else {
        openLoginModal();
    }
}

async function handleLoginSubmit(e) {
    if (e) e.preventDefault();
    const uInput = document.getElementById("login-input-username");
    const pInput = document.getElementById("login-input-password");
    const err = document.getElementById("login-error-banner");
    const btn = document.getElementById("btn-submit-login");

    if (!uInput || !pInput) return;

    if (err) err.style.display = "none";
    if (btn) btn.disabled = true;

    try {
        const res = await API.login(uInput.value.trim(), pInput.value);
        currentUser = res.user;
        closeAuthModal("modal-auth-login");
        updateAuthUI();
        showToast(`Xush kelibsiz, ${currentUser.full_name || currentUser.username}!`);
        tacticalAudio.playClick();
        renderCurrentView();
    } catch (error) {
        if (err) {
            err.textContent = error.message;
            err.style.display = "block";
        }
        tacticalAudio.playWarningBeep();
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function handleChangePasswordSubmit(e) {
    if (e) e.preventDefault();
    const curInput = document.getElementById("pw-input-current");
    const newInput = document.getElementById("pw-input-new");
    const confInput = document.getElementById("pw-input-confirm");
    const err = document.getElementById("pw-error-banner");
    const btn = document.getElementById("btn-submit-change-pw");

    if (!curInput || !newInput || !confInput) return;

    if (newInput.value !== confInput.value) {
        if (err) {
            err.textContent = "Yangi parollar mos kelmadi!";
            err.style.display = "block";
        }
        return;
    }

    if (newInput.value.length < 8) {
        if (err) {
            err.textContent = "Yangi parol kamida 8 ta belgidan iborat bo'lishi kerak!";
            err.style.display = "block";
        }
        return;
    }

    if (btn) btn.disabled = true;
    try {
        await API.changePassword(curInput.value, newInput.value, confInput.value);
        closeAuthModal("modal-auth-change-password");
        showToast("Parol muvaffaqiyatli yangilandi!");
        tacticalAudio.playClick();
    } catch (error) {
        if (err) {
            err.textContent = error.message;
            err.style.display = "block";
        }
        tacticalAudio.playWarningBeep();
    } finally {
        if (btn) btn.disabled = false;
    }
}

// -------------------------------------------------------------
// User Management & RBAC Administration (Settings Pane)
// -------------------------------------------------------------
async function loadSettingsUsers() {
    const tbody = document.getElementById("settings-users-tbody");
    if (!tbody) return;

    const role = currentUser ? (currentUser.role || "viewer") : "viewer";
    const isAdmin = currentUser && (currentUser.is_superuser || role === "super_admin" || role === "admin");
    if (!isAdmin) return;

    tbody.innerHTML = `<tr><td colspan="7"><div class="loading-container"><div class="loading-spinner"></div><span>Foydalanuvchilar yuklanmoqda...</span></div></td></tr>`;

    try {
        const users = await API.getUsers();
        cachedUsersList = users;
        tbody.innerHTML = "";

        if (!users || users.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7"><div class="empty-state"><div class="empty-state-title">Foydalanuvchilar topilmadi</div></div></td></tr>`;
            return;
        }

        users.forEach(u => {
            const tr = document.createElement("tr");
            const roleBadgeClass = `badge-role-${u.role || 'viewer'}`;
            const statusBadge = u.is_active ? 
                `<span class="status-tag-green" style="cursor: pointer;" onclick="handleToggleUserStatus(${u.id}, true)" title="O'chirish uchun bosing">FAOL</span>` : 
                `<span class="status-tag-red" style="cursor: pointer;" onclick="handleToggleUserStatus(${u.id}, false)" title="Faollashtirish uchun bosing">NOFAOL</span>`;

            tr.innerHTML = `
                <td><code>#${u.id}</code></td>
                <td><strong>${u.username}</strong></td>
                <td>${u.full_name}</td>
                <td><code>${u.email}</code></td>
                <td><span class="badge ${roleBadgeClass}">${u.role_title || u.role}</span></td>
                <td>${statusBadge}</td>
                <td>
                    <div style="display: flex; gap: 6px;">
                        <button class="btn btn-sm btn-outline" onclick="openEditUserModal(${u.id})" style="padding: 2px 6px; font-size: 11px;">✏ Tahrirlash</button>
                        <button class="btn btn-sm btn-danger" onclick="handleDeleteUser(${u.id}, '${u.username}')" style="padding: 2px 6px; font-size: 11px;" ${u.id === 1 ? 'disabled' : ''}>🗑</button>
                    </div>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="7"><div class="error-banner">${e.message}</div></td></tr>`;
    }
}

function openCreateUserModal() {
    tacticalAudio.playClick();
    const modal = document.getElementById("modal-auth-user");
    const title = document.getElementById("user-modal-title");
    const err = document.getElementById("user-modal-error");
    const pwGroup = document.getElementById("user-modal-pw-group");
    const pwInput = document.getElementById("user-modal-password");

    if (err) err.style.display = "none";
    if (title) title.textContent = "Yangi foydalanuvchi qo'shish";
    if (pwGroup) pwGroup.style.display = "block";
    if (pwInput) pwInput.required = true;

    document.getElementById("user-modal-id").value = "";
    document.getElementById("user-modal-username").value = "";
    document.getElementById("user-modal-fullname").value = "";
    document.getElementById("user-modal-email").value = "";
    document.getElementById("user-modal-phone").value = "";
    document.getElementById("user-modal-role").value = "water_operator";
    document.getElementById("user-modal-is-active").checked = true;

    if (modal) modal.classList.add("open");
}

function openEditUserModal(userId) {
    tacticalAudio.playClick();
    const u = cachedUsersList.find(item => item.id === userId);
    if (!u) return;

    const modal = document.getElementById("modal-auth-user");
    const title = document.getElementById("user-modal-title");
    const err = document.getElementById("user-modal-error");
    const pwGroup = document.getElementById("user-modal-pw-group");
    const pwInput = document.getElementById("user-modal-password");

    if (err) err.style.display = "none";
    if (title) title.textContent = `Foydalanuvchini tahrirlash: ${u.username}`;
    if (pwGroup) pwGroup.style.display = "none";
    if (pwInput) pwInput.required = false;

    document.getElementById("user-modal-id").value = u.id;
    document.getElementById("user-modal-username").value = u.username;
    document.getElementById("user-modal-fullname").value = u.full_name;
    document.getElementById("user-modal-email").value = u.email;
    document.getElementById("user-modal-phone").value = u.phone_number || "";
    document.getElementById("user-modal-role").value = u.role || "viewer";
    document.getElementById("user-modal-is-active").checked = !!u.is_active;

    if (modal) modal.classList.add("open");
}

async function handleUserFormSubmit(e) {
    if (e) e.preventDefault();
    const userId = document.getElementById("user-modal-id").value;
    const err = document.getElementById("user-modal-error");
    const btn = document.getElementById("btn-submit-user");

    const payload = {
        username: document.getElementById("user-modal-username").value.trim(),
        full_name: document.getElementById("user-modal-fullname").value.trim(),
        email: document.getElementById("user-modal-email").value.trim(),
        phone_number: document.getElementById("user-modal-phone").value.trim() || null,
        role_name: document.getElementById("user-modal-role").value,
        is_active: document.getElementById("user-modal-is-active").checked
    };

    if (!userId) {
        payload.password = document.getElementById("user-modal-password").value;
        if (!payload.password || payload.password.length < 8) {
            if (err) {
                err.textContent = "Parol kamida 8 ta belgidan iborat bo'lishi kerak!";
                err.style.display = "block";
            }
            return;
        }
    }

    if (btn) btn.disabled = true;
    try {
        if (!userId) {
            await API.createUser(payload);
            showToast(`Foydalanuvchi '${payload.username}' yaratildi`);
        } else {
            await API.updateUser(userId, payload);
            showToast(`Foydalanuvchi '${payload.username}' yangilandi`);
        }
        closeAuthModal("modal-auth-user");
        loadSettingsUsers();
        tacticalAudio.playClick();
    } catch (error) {
        if (err) {
            err.textContent = error.message;
            err.style.display = "block";
        }
        tacticalAudio.playWarningBeep();
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function handleDeleteUser(userId, username) {
    if (!confirm(`Haqiqatan ham '${username}' foydalanuvchisini o'chirmoqchimisiz?`)) return;
    try {
        await API.deleteUser(userId);
        showToast(`Foydalanuvchi '${username}' o'chirildi`);
        loadSettingsUsers();
        tacticalAudio.playClick();
    } catch (e) {
        alert(e.message);
    }
}

async function handleToggleUserStatus(userId, currentStatus) {
    try {
        await API.updateUser(userId, { is_active: !currentStatus });
        showToast("Foydalanuvchi holati o'zgartirildi");
        loadSettingsUsers();
    } catch (e) {
        alert(e.message);
    }
}

// Window Global Exports for HTML inline onclick
window.openLoginModal = openLoginModal;
window.openChangePasswordModal = openChangePasswordModal;
window.closeAuthModal = closeAuthModal;
window.fillLoginForm = fillLoginForm;
window.handleAuthButtonClick = handleAuthButtonClick;
window.handleLoginSubmit = handleLoginSubmit;
window.handleChangePasswordSubmit = handleChangePasswordSubmit;
window.loadSettingsUsers = loadSettingsUsers;
window.openCreateUserModal = openCreateUserModal;
window.openEditUserModal = openEditUserModal;
window.handleUserFormSubmit = handleUserFormSubmit;
window.handleDeleteUser = handleDeleteUser;
window.handleToggleUserStatus = handleToggleUserStatus;

// Network Infrastructure Management Global Exports
window.loadNetworkInfraView = loadNetworkInfraView;
window.handleNetworkDeviceSearch = handleNetworkDeviceSearch;
window.resetNetworkDeviceFilters = resetNetworkDeviceFilters;
window.handleDeviceTypeChange = handleDeviceTypeChange;
window.loadDefaultConfigTemplate = loadDefaultConfigTemplate;
window.openCreateNetworkDeviceModal = openCreateNetworkDeviceModal;
window.openEditNetworkDeviceModal = openEditNetworkDeviceModal;
window.handleNetworkDeviceFormSubmit = handleNetworkDeviceFormSubmit;
window.handleDeleteNetworkDevice = handleDeleteNetworkDevice;
window.openDeviceConfigModal = openDeviceConfigModal;
window.saveDeviceConfiguration = saveDeviceConfiguration;
window.openDeviceEventsModal = openDeviceEventsModal;
window.loadNetworkTopology = loadNetworkTopology;
window.loadSubscribersTableOnly = loadSubscribersView;

