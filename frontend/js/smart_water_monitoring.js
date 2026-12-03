/**
 * NETWATER - Complete Smart Water Monitoring Interface
 * STRICTLY NO HARDWARE - Pure Software Simulation Telemetry
 * 
 * Features:
 * - Total building consumption & volume
 * - Individual apartment consumption & telemetry
 * - Individual meter status (Normal, Continuous Flow, Leak, Surge, Low Pressure, Failure)
 * - Current simulated flow rate (L/min) & simulated pressure (bar)
 * - Hourly, daily, weekly, and monthly statistics
 * - Interactive Chart.js graphs
 * - Apartment comparison module
 * - Full time-series meter history modal
 * - Date filtering (Today, Yesterday, 7 Days, 30 Days, This Month, Custom)
 * - CSV and authentic Excel (.xlsx) export
 * - Operator simulation controls (Start, Pause, Resume, Reset, Speed, Scenarios)
 */

(function () {
    let currentBuildingId = "BLD-01";
    let currentPeriod = "daily";
    let activeStartDate = null;
    let activeEndDate = null;
    let selectedApartmentIds = ["101", "102", "201", "202", "301", "302"];
    let refreshTimer = null;

    let chartConsumption = null;
    let chartDynamics = null;
    let chartComparison = null;
    let chartMeterHistory = null;

    const SCENARIO_NAMES = {
        normal: { uz: "Me'yorda (Normal)", ru: "В норме (Норма)", color: "#10b981", badge: "status-tag-green" },
        continuous_flow: { uz: "Uzluksiz oqim (Continuous Flow)", ru: "Непрерывный разбор", color: "#f59e0b", badge: "status-tag-amber" },
        sudden_increase: { uz: "Keskin ko'payish (Surge Spike)", ru: "Резкий скачок", color: "#f97316", badge: "status-tag-orange" },
        pipe_leakage: { uz: "Quvur sizishi (Pipe Leakage)", ru: "Утечка трубы", color: "#ef4444", badge: "status-tag-red" },
        pressure_drop: { uz: "Bosim pasayishi (Pressure Drop)", ru: "Падение давления", color: "#a855f7", badge: "status-tag-purple" },
        meter_failure: { uz: "Aloqa uzilishi (Meter Failure)", ru: "Сбой связи счетчика", color: "#dc2626", badge: "status-tag-darkred" }
    };

    function tText(uz, ru) {
        return (window.currentLanguage === "ru") ? ru : uz;
    }

    // -------------------------------------------------------------
    // Initialization & Lifecycle
    // -------------------------------------------------------------
    window.initSmartWaterMonitoring = async function () {
        console.log("Initializing Smart Water Monitoring Interface...");
        setupEventListeners();
        setupDateFilterPresets();
        await loadBuildingOverview();
        await loadStatisticsChart();
        await loadApartmentComparison();
        
        // Auto-refresh periodically if simulation is running
        if (refreshTimer) clearInterval(refreshTimer);
        refreshTimer = setInterval(async () => {
            const pane = document.getElementById("view-meters");
            if (pane && pane.classList.contains("active")) {
                await loadBuildingOverview(false);
            }
        }, 6000);
    };

    window.loadWaterMetersView = function () {
        window.initSmartWaterMonitoring();
    };

    function setupEventListeners() {
        // Refresh button
        const refreshBtn = document.getElementById("swm-btn-refresh");
        if (refreshBtn) {
            refreshBtn.onclick = () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                loadBuildingOverview(true);
                loadStatisticsChart();
                loadApartmentComparison();
            };
        }

        // Export Buttons
        const exportCsvBtn = document.getElementById("swm-btn-export-csv");
        if (exportCsvBtn) {
            exportCsvBtn.onclick = () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                const url = API.getWaterMonitoringExportUrl("csv", currentBuildingId, activeStartDate, activeEndDate);
                window.location.href = url;
            };
        }

        const exportExcelBtn = document.getElementById("swm-btn-export-excel");
        if (exportExcelBtn) {
            exportExcelBtn.onclick = () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                const url = API.getWaterMonitoringExportUrl("excel", currentBuildingId, activeStartDate, activeEndDate);
                window.location.href = url;
            };
        }

        // Simulation Operator Controls
        const btnPlay = document.getElementById("swm-sim-play");
        if (btnPlay) {
            btnPlay.onclick = async () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                await API.controlWaterMonitoringSimulation("resume");
                loadBuildingOverview(false);
            };
        }

        const btnPause = document.getElementById("swm-sim-pause");
        if (btnPause) {
            btnPause.onclick = async () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                await API.controlWaterMonitoringSimulation("pause");
                loadBuildingOverview(false);
            };
        }

        const btnReset = document.getElementById("swm-sim-reset");
        if (btnReset) {
            btnReset.onclick = async () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                await API.controlWaterMonitoringSimulation("reset");
                if (window.showToast) window.showToast(tText("Simulyatsiya boshlang'ich holatga qaytarildi", "Симуляция сброшена в исходное состояние"));
                loadBuildingOverview(true);
                loadStatisticsChart();
            };
        }

        const btnStep1m = document.getElementById("swm-sim-step-1m");
        if (btnStep1m) {
            btnStep1m.onclick = async () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                await API.controlWaterMonitoringSimulation("step", 1.0, 60.0, true);
                loadBuildingOverview(false);
            };
        }

        const btnStep1h = document.getElementById("swm-sim-step-1h");
        if (btnStep1h) {
            btnStep1h.onclick = async () => {
                if (window.tacticalAudio) window.tacticalAudio.playClick();
                await API.controlWaterMonitoringSimulation("step", 1.0, 3600.0, true);
                loadBuildingOverview(false);
                loadStatisticsChart();
            };
        }

        const speedSelect = document.getElementById("swm-sim-speed-select");
        if (speedSelect) {
            speedSelect.onchange = async () => {
                const spd = parseFloat(speedSelect.value) || 1.0;
                await API.controlWaterMonitoringSimulation("set_speed", spd);
            };
        }

        // Global Anomaly Injector
        const applyScenarioBtn = document.getElementById("swm-btn-apply-scenario");
        if (applyScenarioBtn) {
            applyScenarioBtn.onclick = async () => {
                const scSelect = document.getElementById("swm-scenario-select");
                const scTarget = document.getElementById("swm-scenario-target");
                if (!scSelect || !scTarget) return;
                const sc = scSelect.value;
                const target = scTarget.value;
                try {
                    await API.setWaterMonitoringMeterScenario(target, sc, 1.2);
                    if (window.showToast) window.showToast(tText(`Ssenariy faollashtirildi: ${sc}`, `Сценарий активирован: ${sc}`));
                    loadBuildingOverview(false);
                } catch (err) {
                    if (window.showToast) window.showToast(err.message, "error");
                }
            };
        }

        // Table search filter
        const searchInput = document.getElementById("swm-table-search");
        if (searchInput) {
            searchInput.oninput = () => filterMetersTable();
        }

        const statusFilter = document.getElementById("swm-status-filter");
        if (statusFilter) {
            statusFilter.onchange = () => filterMetersTable();
        }

        // Period switcher buttons
        const periodBtns = document.querySelectorAll(".swm-period-btn");
        periodBtns.forEach(btn => {
            btn.onclick = () => {
                periodBtns.forEach(b => b.classList.remove("active"));
                btn.classList.add("active");
                currentPeriod = btn.getAttribute("data-period");
                loadStatisticsChart();
            };
        });

        // Floor compare filters
        const floorBtns = document.querySelectorAll(".swm-floor-filter-btn");
        floorBtns.forEach(btn => {
            btn.onclick = () => {
                floorBtns.forEach(b => b.classList.remove("active"));
                btn.classList.add("active");
                const floor = btn.getAttribute("data-floor");
                if (floor === "all") {
                    selectedApartmentIds = ["101", "102", "201", "202", "301", "302", "401", "501"];
                } else {
                    selectedApartmentIds = [
                        `${floor}01`, `${floor}02`, `${floor}03`, `${floor}04`
                    ];
                }
                loadApartmentComparison();
            };
        });
    }

    function setupDateFilterPresets() {
        const presetBtns = document.querySelectorAll(".swm-date-preset-btn");
        const startDateInput = document.getElementById("swm-filter-start-date");
        const endDateInput = document.getElementById("swm-filter-end-date");
        const applyDateBtn = document.getElementById("swm-btn-apply-dates");

        const now = new Date();
        const formatDate = (d) => d.toISOString().split("T")[0];

        presetBtns.forEach(btn => {
            btn.onclick = () => {
                presetBtns.forEach(b => b.classList.remove("active"));
                btn.classList.add("active");
                const preset = btn.getAttribute("data-preset");

                if (preset === "today") {
                    activeStartDate = formatDate(now);
                    activeEndDate = formatDate(now);
                } else if (preset === "yesterday") {
                    const y = new Date(now.getTime() - 24 * 3600 * 1000);
                    activeStartDate = formatDate(y);
                    activeEndDate = formatDate(y);
                } else if (preset === "last7") {
                    const l7 = new Date(now.getTime() - 7 * 24 * 3600 * 1000);
                    activeStartDate = formatDate(l7);
                    activeEndDate = formatDate(now);
                } else if (preset === "last30") {
                    const l30 = new Date(now.getTime() - 30 * 24 * 3600 * 1000);
                    activeStartDate = formatDate(l30);
                    activeEndDate = formatDate(now);
                } else if (preset === "thismonth") {
                    const mStart = new Date(now.getFullYear(), now.getMonth(), 1);
                    activeStartDate = formatDate(mStart);
                    activeEndDate = formatDate(now);
                }

                if (startDateInput) startDateInput.value = activeStartDate || "";
                if (endDateInput) endDateInput.value = activeEndDate || "";

                loadBuildingOverview();
                loadStatisticsChart();
                loadApartmentComparison();
            };
        });

        if (applyDateBtn && startDateInput && endDateInput) {
            applyDateBtn.onclick = () => {
                activeStartDate = startDateInput.value || null;
                activeEndDate = endDateInput.value || null;
                loadBuildingOverview();
                loadStatisticsChart();
                loadApartmentComparison();
            };
        }
    }

    // -------------------------------------------------------------
    // Data Loading: Building Overview & Meter Telemetry
    // -------------------------------------------------------------
    async function loadBuildingOverview(showSpinner = true) {
        try {
            const data = await API.getWaterMonitoringOverview(currentBuildingId, activeStartDate, activeEndDate);
            if (!data) return;

            renderKPIs(data.summary, data.building);
            renderApartmentsTable(data.apartments);
            updateSimulationIndicator(data.summary.simulation_status);
        } catch (err) {
            console.error("Error loading building overview:", err);
        }
    }

    function renderKPIs(summary, building) {
        if (!summary) return;

        setText("swm-kpi-building-name", building.name || "Navoiy sh., Amir Temur 14-uy");
        setText("swm-kpi-total-consumption", `${summary.total_consumption_m3.toFixed(2)} m³`);
        setText("swm-kpi-total-liters", `${summary.total_volume_liters.toLocaleString()} L`);
        setText("swm-kpi-current-flow", `${summary.current_flow_rate_lpm.toFixed(1)} L/daq`);
        setText("swm-kpi-avg-pressure", `${summary.average_pressure_bar.toFixed(2)} bar`);
        setText("swm-kpi-active-meters", `${summary.active_meters_count} / ${summary.total_meters_count}`);
        setText("swm-kpi-anomalies", `${summary.anomalous_meters_count} ta nosozlik`);

        // Pressure status color indicator
        const pressBadge = document.getElementById("swm-kpi-pressure-badge");
        if (pressBadge) {
            if (summary.average_pressure_bar >= 2.8 && summary.average_pressure_bar <= 4.2) {
                pressBadge.className = "badge badge-success";
                pressBadge.innerText = tText("Gidravlik me'yor (Optimal)", "В норме (Оптимально)");
            } else if (summary.average_pressure_bar < 2.0) {
                pressBadge.className = "badge badge-danger";
                pressBadge.innerText = tText("Kritik past bosim", "Критически низкое");
            } else {
                pressBadge.className = "badge badge-warning";
                pressBadge.innerText = tText("Bosim tebranishi", "Колебание давления");
            }
        }
    }

    function updateSimulationIndicator(sim) {
        if (!sim) return;
        const statusEl = document.getElementById("swm-sim-state-text");
        const clockEl = document.getElementById("swm-sim-clock-text");
        const speedSelect = document.getElementById("swm-sim-speed-select");

        if (statusEl) {
            if (sim.is_paused) {
                statusEl.innerHTML = `<span style="color: #f59e0b;">⏸ ${tText("To'xtatilgan", "Пауза")}</span>`;
            } else {
                statusEl.innerHTML = `<span style="color: #10b981;">▶ ${tText("Ishlayapti", "Работает")}</span>`;
            }
        }
        if (clockEl) {
            clockEl.innerText = `${sim.simulated_clock} UTC`;
        }
        if (speedSelect && speedSelect.value != sim.speed_multiplier) {
            speedSelect.value = sim.speed_multiplier;
        }
    }

    function renderApartmentsTable(apartments) {
        const tbody = document.getElementById("swm-apartments-tbody");
        if (!tbody) return;

        tbody.innerHTML = "";
        if (!apartments || apartments.length === 0) {
            tbody.innerHTML = `<tr><td colspan="10" style="text-align: center; padding: 24px;">${tText("Hisoblagichlar topilmadi", "Счетчики не найдены")}</td></tr>`;
            return;
        }

        apartments.forEach(a => {
            const tr = document.createElement("tr");
            tr.className = "swm-meter-row";
            tr.setAttribute("data-apt", a.apartment_number);
            tr.setAttribute("data-status", a.meter_status);
            tr.setAttribute("data-resident", a.resident_name.toLowerCase());

            const scInfo = SCENARIO_NAMES[a.meter_status] || {
                uz: a.meter_status,
                ru: a.meter_status,
                color: "#10b981",
                badge: "status-tag-green"
            };

            const commBadge = (a.communication_status === "online")
                ? `<span class="status-tag-green">ONLINE</span>`
                : `<span class="status-tag-red">OFFLINE</span>`;

            // Pressure color coding
            let pressureColor = "#10b981";
            if (a.pressure_bar < 1.5) pressureColor = "#ef4444";
            else if (a.pressure_bar < 2.5) pressureColor = "#f59e0b";

            tr.innerHTML = `
                <td>
                    <div style="font-weight: 700; color: var(--cyan);">${a.apartment_number}</div>
                    <small style="color: var(--text-muted); font-size: 11px;">${a.floor_number}-qavat</small>
                </td>
                <td>
                    <div style="font-weight: 500;">${a.resident_name}</div>
                    <small style="color: var(--text-muted); font-family: monospace; font-size: 10px;">${a.subscriber_id}</small>
                </td>
                <td>
                    <div style="font-family: monospace; font-size: 12px; font-weight: 600;">${a.meter_id}</div>
                    <small style="color: var(--text-muted); font-size: 10px;">${a.meter_number}</small>
                </td>
                <td>
                    <span id="swm-status-${a.meter_id}" class="${scInfo.badge}">${tText(scInfo.uz, scInfo.ru)}</span>
                </td>
                <td>
                    <div id="swm-comm-${a.meter_id}" style="display: flex; align-items: center; gap: 6px;">
                        ${commBadge}
                        <span style="font-size: 10px; color: var(--text-muted);">${a.battery_level}%</span>
                    </div>
                </td>
                <td>
                    <span id="swm-flow-${a.meter_id}" class="value-highlight" style="font-size: 13px;">${a.current_flow_rate_lpm.toFixed(1)}</span>
                    <small style="color: var(--text-muted);">L/daq</small>
                </td>
                <td>
                    <span id="swm-vol-${a.meter_id}" style="font-family: monospace;">${a.total_volume_liters.toLocaleString()}</span>
                    <small style="color: var(--text-muted);">L</small>
                </td>
                <td>
                    <span id="swm-cons-${a.meter_id}" class="value-highlight" style="font-size: 14px; font-weight: 700; color: #00f0ff;">${a.consumption_m3.toFixed(2)}</span>
                    <small style="color: var(--text-muted);">m³</small>
                </td>
                <td>
                    <span id="swm-press-${a.meter_id}" style="font-weight: 600; color: ${pressureColor};">${a.pressure_bar.toFixed(2)}</span>
                    <small style="color: var(--text-muted);">bar</small>
                </td>
                <td>
                    <div style="display: flex; gap: 6px;">
                        <button class="btn btn-sm btn-outline" onclick="window.openMeterHistoryModal('${a.meter_id}', '${a.apartment_number}', '${a.resident_name}')" title="${tText("Tarixni ko'rish", "Просмотр истории")}">
                            📊 ${tText("Tarix", "История")}
                        </button>
                        <button class="btn btn-sm btn-outline" onclick="window.openMeterScenarioModal('${a.meter_id}', '${a.apartment_number}')" title="${tText("Simulyatsiya", "Симуляция")}">
                            ⚡ ${tText("Ssenariy", "Сценарий")}
                        </button>
                    </div>
                </td>
            `;
            tbody.appendChild(tr);
        });
    }

    function filterMetersTable() {
        const query = (document.getElementById("swm-table-search")?.value || "").toLowerCase().trim();
        const status = document.getElementById("swm-status-filter")?.value || "all";
        const rows = document.querySelectorAll(".swm-meter-row");

        rows.forEach(r => {
            const apt = r.getAttribute("data-apt") || "";
            const resident = r.getAttribute("data-resident") || "";
            const rStatus = r.getAttribute("data-status") || "";

            const matchesText = !query || apt.includes(query) || resident.includes(query);
            const matchesStatus = (status === "all") || (rStatus === status);

            r.style.display = (matchesText && matchesStatus) ? "" : "none";
        });
    }

    // -------------------------------------------------------------
    // Interactive Chart.js Graphs (Hourly, Daily, Weekly, Monthly)
    // -------------------------------------------------------------
    async function loadStatisticsChart() {
        try {
            const data = await API.getWaterMonitoringStatistics(currentBuildingId, null, currentPeriod, activeStartDate, activeEndDate);
            if (!data) return;

            renderConsumptionChart(data);
            renderDynamicsChart(data);
        } catch (err) {
            console.error("Error loading consumption statistics chart:", err);
        }
    }

    function renderConsumptionChart(data) {
        const canvas = document.getElementById("swm-chart-consumption");
        if (!canvas) return;

        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const gridColor = isLight ? "rgba(203, 213, 225, 0.6)" : "rgba(0, 240, 255, 0.12)";
        const textColor = isLight ? "#475569" : "#94a3b8";

        if (chartConsumption) {
            chartConsumption.destroy();
        }

        chartConsumption = new Chart(canvas, {
            type: "bar",
            data: {
                labels: data.labels,
                datasets: [
                    {
                        label: tText("Suv Iste'moli (m³)", "Потребление воды (м³)"),
                        data: data.consumption_m3,
                        backgroundColor: "rgba(0, 240, 255, 0.45)",
                        borderColor: "#00f0ff",
                        borderWidth: 2,
                        borderRadius: 4,
                        yAxisID: "y"
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 600 },
                plugins: {
                    legend: {
                        labels: { color: textColor, font: { family: "JetBrains Mono", size: 11 } }
                    },
                    tooltip: {
                        mode: "index",
                        intersect: false,
                        callbacks: {
                            label: (ctx) => ` ${ctx.dataset.label}: ${ctx.raw} m³`
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: gridColor },
                        ticks: { color: textColor, font: { family: "JetBrains Mono", size: 10 } }
                    },
                    y: {
                        grid: { color: gridColor },
                        ticks: { color: textColor, font: { family: "JetBrains Mono", size: 10 } },
                        title: { display: true, text: "Iste'mol (m³)", color: textColor }
                    }
                }
            }
        });
    }

    function renderDynamicsChart(data) {
        const canvas = document.getElementById("swm-chart-dynamics");
        if (!canvas) return;

        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const gridColor = isLight ? "rgba(203, 213, 225, 0.6)" : "rgba(0, 240, 255, 0.12)";
        const textColor = isLight ? "#475569" : "#94a3b8";

        if (chartDynamics) {
            chartDynamics.destroy();
        }

        chartDynamics = new Chart(canvas, {
            type: "line",
            data: {
                labels: data.labels,
                datasets: [
                    {
                        label: tText("Simulyatsiya qilingan Oqim (L/daq)", "Расход воды (л/мин)"),
                        data: data.flow_rate_lpm,
                        borderColor: "#10b981",
                        backgroundColor: "rgba(16, 185, 129, 0.15)",
                        fill: true,
                        tension: 0.35,
                        yAxisID: "yFlow"
                    },
                    {
                        label: tText("Simulyatsiya qilingan Bosim (bar)", "Давление (бар)"),
                        data: data.pressure_bar,
                        borderColor: "#f59e0b",
                        borderDash: [5, 5],
                        borderWidth: 2,
                        tension: 0.25,
                        yAxisID: "yPress"
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 600 },
                plugins: {
                    legend: {
                        labels: { color: textColor, font: { family: "JetBrains Mono", size: 11 } }
                    }
                },
                scales: {
                    x: {
                        grid: { color: gridColor },
                        ticks: { color: textColor, font: { family: "JetBrains Mono", size: 10 } }
                    },
                    yFlow: {
                        type: "linear",
                        position: "left",
                        grid: { color: gridColor },
                        ticks: { color: "#10b981", font: { family: "JetBrains Mono", size: 10 } },
                        title: { display: true, text: "Oqim (L/daq)", color: "#10b981" }
                    },
                    yPress: {
                        type: "linear",
                        position: "right",
                        grid: { drawOnChartArea: false },
                        ticks: { color: "#f59e0b", font: { family: "JetBrains Mono", size: 10 } },
                        title: { display: true, text: "Bosim (bar)", color: "#f59e0b" },
                        min: 0,
                        max: 6
                    }
                }
            }
        });
    }

    // -------------------------------------------------------------
    // Apartment Comparison Tool
    // -------------------------------------------------------------
    async function loadApartmentComparison() {
        try {
            const data = await API.compareApartments(currentBuildingId, selectedApartmentIds, activeStartDate, activeEndDate);
            if (!data) return;

            renderComparisonSummary(data);
            renderComparisonChart(data.chart);
        } catch (err) {
            console.error("Error loading apartment comparison:", err);
        }
    }

    function renderComparisonSummary(data) {
        setText("swm-comp-highest-val", `${data.highest_consumer.apartment_number} (${data.highest_consumer.consumption_m3.toFixed(2)} m³)`);
        setText("swm-comp-lowest-val", `${data.lowest_consumer.apartment_number} (${data.lowest_consumer.consumption_m3.toFixed(2)} m³)`);
        setText("swm-comp-avg-val", `${data.average_consumption_m3.toFixed(2)} m³`);
    }

    function renderComparisonChart(chartData) {
        const canvas = document.getElementById("swm-chart-comparison");
        if (!canvas) return;

        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const gridColor = isLight ? "rgba(203, 213, 225, 0.6)" : "rgba(0, 240, 255, 0.12)";
        const textColor = isLight ? "#475569" : "#94a3b8";

        if (chartComparison) {
            chartComparison.destroy();
        }

        chartComparison = new Chart(canvas, {
            type: "bar",
            data: {
                labels: chartData.labels,
                datasets: [
                    {
                        label: tText("Xonadon Iste'moli (m³)", "Потребление квартиры (м³)"),
                        data: chartData.consumption_m3,
                        backgroundColor: "rgba(0, 240, 255, 0.55)",
                        borderColor: "#00f0ff",
                        borderWidth: 2,
                        borderRadius: 4
                    },
                    {
                        label: tText("Oqim Tezligi (L/daq)", "Расход (л/мин)"),
                        data: chartData.flow_rate_lpm,
                        backgroundColor: "rgba(16, 185, 129, 0.45)",
                        borderColor: "#10b981",
                        borderWidth: 2,
                        borderRadius: 4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 600 },
                plugins: {
                    legend: {
                        labels: { color: textColor, font: { family: "JetBrains Mono", size: 11 } }
                    }
                },
                scales: {
                    x: {
                        grid: { color: gridColor },
                        ticks: { color: textColor, font: { family: "JetBrains Mono", size: 10 } }
                    },
                    y: {
                        grid: { color: gridColor },
                        ticks: { color: textColor, font: { family: "JetBrains Mono", size: 10 } }
                    }
                }
            }
        });
    }

    // -------------------------------------------------------------
    // Meter History Modal with Time-Series Graph
    // -------------------------------------------------------------
    window.openMeterHistoryModal = async function (meterId, aptNumber, residentName) {
        if (window.tacticalAudio) window.tacticalAudio.playClick();
        const modal = document.getElementById("swm-meter-history-modal");
        if (!modal) return;

        setText("swm-modal-meter-id", meterId);
        setText("swm-modal-apt-number", `Xonadon ${aptNumber} (${residentName})`);

        const tbody = document.getElementById("swm-modal-history-tbody");
        if (tbody) tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; padding: 20px;">Yuklanmoqda...</td></tr>`;

        modal.classList.add("open");

        try {
            const data = await API.getMeterHistory(meterId, activeStartDate, activeEndDate, 60);
            renderMeterHistoryData(data);
        } catch (err) {
            if (tbody) tbody.innerHTML = `<tr><td colspan="7" style="color: #ef4444; text-align: center;">${err.message}</td></tr>`;
        }
    };

    function renderMeterHistoryData(data) {
        const tbody = document.getElementById("swm-modal-history-tbody");
        if (!tbody) return;

        tbody.innerHTML = "";
        if (!data.readings || data.readings.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" style="text-align: center;">Tarixiy yozuvlar topilmadi</td></tr>`;
            return;
        }

        data.readings.forEach(r => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td style="font-family: monospace;">${r.formatted_time}</td>
                <td><strong style="color: var(--cyan);">${r.reading_value_m3.toFixed(3)}</strong> m³</td>
                <td>${r.flow_rate_lpm.toFixed(1)} L/daq</td>
                <td>${r.pressure_bar.toFixed(2)} bar</td>
                <td>${r.pulse_count.toLocaleString()}</td>
                <td>${r.battery_pct}%</td>
                <td><span class="status-tag-green">${r.status_flags}</span></td>
            `;
            tbody.appendChild(tr);
        });

        // Render modal history chart
        const canvas = document.getElementById("swm-chart-modal-history");
        if (!canvas) return;

        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const textColor = isLight ? "#475569" : "#94a3b8";

        if (chartMeterHistory) {
            chartMeterHistory.destroy();
        }

        chartMeterHistory = new Chart(canvas, {
            type: "line",
            data: {
                labels: data.chart.labels,
                datasets: [
                    {
                        label: "Iste'mol (m³)",
                        data: data.chart.consumption,
                        borderColor: "#00f0ff",
                        backgroundColor: "rgba(0, 240, 255, 0.15)",
                        fill: true,
                        tension: 0.3
                    },
                    {
                        label: "Oqim tezligi (L/daq)",
                        data: data.chart.flow_rate,
                        borderColor: "#10b981",
                        tension: 0.3
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 400 },
                plugins: {
                    legend: { labels: { color: textColor, font: { size: 10 } } }
                },
                scales: {
                    x: { ticks: { color: textColor, font: { size: 9 } } },
                    y: { ticks: { color: textColor, font: { size: 9 } } }
                }
            }
        });
    }

    // -------------------------------------------------------------
    // Meter Scenario Injection Modal
    // -------------------------------------------------------------
    window.openMeterScenarioModal = function (meterId, aptNumber) {
        if (window.tacticalAudio) window.tacticalAudio.playClick();
        const modal = document.getElementById("swm-meter-scenario-modal");
        if (!modal) return;

        setText("swm-scenario-modal-meter", meterId);
        setText("swm-scenario-modal-apt", `Xonadon ${aptNumber}`);

        const btnApply = document.getElementById("swm-scenario-modal-apply");
        if (btnApply) {
            btnApply.onclick = async () => {
                const sc = document.getElementById("swm-scenario-modal-select")?.value || "normal";
                const intensity = parseFloat(document.getElementById("swm-scenario-modal-intensity")?.value) || 1.0;
                try {
                    await API.setWaterMonitoringMeterScenario(meterId, sc, intensity);
                    if (window.showToast) window.showToast(`${meterId} uchun ${sc} faollashtirildi!`);
                    modal.classList.remove("open");
                    loadBuildingOverview(false);
                } catch (err) {
                    if (window.showToast) window.showToast(err.message, "error");
                }
            };
        }

        modal.classList.add("open");
    };

    function setText(id, text) {
        const el = document.getElementById(id);
        if (el) el.innerText = text;
    }

    // Live WebSocket Telemetry Handler for Virtual Water Sensors
    window.handleLiveWaterSensorsUpdate = function (virtualSensors, dStats) {
        if (dStats) {
            if (dStats.total_building_consumption_m3 !== undefined) {
                setText("swm-kpi-total-consumption", `${dStats.total_building_consumption_m3.toFixed(2)} m³`);
            }
            if (dStats.total_building_volume_liters !== undefined) {
                setText("swm-kpi-total-liters", `${dStats.total_building_volume_liters.toLocaleString()} L`);
            }
            if (dStats.total_building_flow_lpm !== undefined) {
                setText("swm-kpi-current-flow", `${dStats.total_building_flow_lpm.toFixed(1)} L/daq`);
            }
            if (dStats.average_pressure_bar !== undefined) {
                setText("swm-kpi-avg-pressure", `${dStats.average_pressure_bar.toFixed(2)} bar`);
            }
            if (dStats.active_meters_count !== undefined) {
                setText("swm-kpi-active-meters", `${dStats.online_meters_count} / ${dStats.active_meters_count}`);
            }
            if (dStats.suspected_leaks_count !== undefined) {
                setText("swm-kpi-anomalies", `${dStats.suspected_leaks_count} ta shubhali sizish`);
            }
        }

        if (virtualSensors && Array.isArray(virtualSensors)) {
            virtualSensors.forEach(m => {
                const flowEl = document.getElementById(`swm-flow-${m.meter_id}`);
                if (flowEl) flowEl.innerText = m.flow_rate_lpm.toFixed(1);

                const volEl = document.getElementById(`swm-vol-${m.meter_id}`);
                if (volEl) volEl.innerText = m.total_volume_liters.toLocaleString();

                const consEl = document.getElementById(`swm-cons-${m.meter_id}`);
                if (consEl) consEl.innerText = m.consumption_m3.toFixed(2);

                const pressEl = document.getElementById(`swm-press-${m.meter_id}`);
                if (pressEl) {
                    pressEl.innerText = m.pressure_bar.toFixed(2);
                    pressEl.style.color = (m.pressure_bar < 1.5) ? "#ef4444" : (m.pressure_bar < 2.5 ? "#f59e0b" : "#10b981");
                }
            });
        }
    };

})();
