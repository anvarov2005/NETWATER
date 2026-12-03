/**
 * NETWATER Intelligent Water Anomaly & Leak Detection Frontend Module
 * STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).
 * 
 * Features:
 * - Real-time leak & anomaly telemetry monitoring
 * - Continuous flow, nighttime consumption, sudden surge, unusual pattern,
 *   pressure drop, and communication failure analysis
 * - Strictly supported severity badges: Information (cyan), Warning (amber), Critical (crimson)
 * - Strict 'Suspected leak' (Shubhali sizib chiqish) terminology
 * - Configurable detection rules editor with live thresholds update
 * - Deterministic normal and abnormal scenario runner & verification
 * - Acknowledgment & resolution workflow
 */

const LeakDetectionModule = {
    state: {
        activeSubTab: "leak_detection", // "leak_detection" | "scada_alarms"
        alerts: [],
        total: 0,
        rules: {},
        stats: null,
        filters: {
            building_id: "BLD-01",
            floor_number: "",
            severity: "",
            anomaly_type: "",
            is_resolved: "false",
            is_suspected_leak: ""
        }
    },

    init() {
        this.bindEvents();
        // Load initial data if alerts view is active
        const alertsView = document.getElementById("view-alerts");
        if (alertsView && alertsView.classList.contains("active")) {
            this.loadAll();
        }
    },

    bindEvents() {
        // Sub-tabs toggle
        const btnTabLeak = document.getElementById("btn-subtab-leak-detection");
        const btnTabScada = document.getElementById("btn-subtab-scada-alarms");
        if (btnTabLeak && btnTabScada) {
            btnTabLeak.addEventListener("click", () => this.switchSubTab("leak_detection"));
            btnTabScada.addEventListener("click", () => this.switchSubTab("scada_alarms"));
        }

        // Action buttons
        const btnScan = document.getElementById("btn-leak-scan-now");
        if (btnScan) btnScan.addEventListener("click", () => this.scanNow());

        const btnOpenRules = document.getElementById("btn-open-leak-rules");
        if (btnOpenRules) btnOpenRules.addEventListener("click", () => this.openRulesModal());

        const btnOpenScenarios = document.getElementById("btn-open-leak-scenarios");
        if (btnOpenScenarios) btnOpenScenarios.addEventListener("click", () => this.openScenariosModal());

        // Filter events
        const filterIds = [
            "leak-filter-building",
            "leak-filter-floor",
            "leak-filter-severity",
            "leak-filter-anomaly-type",
            "leak-filter-status",
            "leak-filter-suspected-only"
        ];
        filterIds.forEach(id => {
            const el = document.getElementById(id);
            if (el) {
                el.addEventListener("change", () => this.applyFilters());
            }
        });

        // Rules modal actions
        const btnSaveRules = document.getElementById("btn-save-leak-rules");
        if (btnSaveRules) btnSaveRules.addEventListener("click", () => this.saveRules());

        const btnResetRules = document.getElementById("btn-reset-leak-rules");
        if (btnResetRules) btnResetRules.addEventListener("click", () => this.resetRules());

        // Scenario modal action
        const btnRunScenario = document.getElementById("btn-run-leak-scenario");
        if (btnRunScenario) btnRunScenario.addEventListener("click", () => this.runSelectedScenario());
    },

    switchSubTab(tabName) {
        this.state.activeSubTab = tabName;
        const btnTabLeak = document.getElementById("btn-subtab-leak-detection");
        const btnTabScada = document.getElementById("btn-subtab-scada-alarms");
        const paneLeak = document.getElementById("pane-leak-detection");
        const paneScada = document.getElementById("pane-scada-alarms");

        if (tabName === "leak_detection") {
            if (btnTabLeak) btnTabLeak.classList.add("active");
            if (btnTabScada) btnTabScada.classList.remove("active");
            if (paneLeak) paneLeak.style.display = "block";
            if (paneScada) paneScada.style.display = "none";
            this.loadAll();
        } else {
            if (btnTabLeak) btnTabLeak.classList.remove("active");
            if (btnTabScada) btnTabScada.classList.add("active");
            if (paneLeak) paneLeak.style.display = "none";
            if (paneScada) paneScada.style.display = "block";
            if (typeof loadAlertsView === "function") {
                loadAlertsView();
            }
        }
    },

    async loadAll() {
        await Promise.all([
            this.loadAlerts(),
            this.loadStats()
        ]);
    },

    applyFilters() {
        const bld = document.getElementById("leak-filter-building")?.value || "";
        const flr = document.getElementById("leak-filter-floor")?.value || "";
        const sev = document.getElementById("leak-filter-severity")?.value || "";
        const typ = document.getElementById("leak-filter-anomaly-type")?.value || "";
        const stat = document.getElementById("leak-filter-status")?.value || "";
        const susp = document.getElementById("leak-filter-suspected-only")?.checked;

        this.state.filters.building_id = bld;
        this.state.filters.floor_number = flr;
        this.state.filters.severity = sev;
        this.state.filters.anomaly_type = typ;

        if (stat === "active") {
            this.state.filters.is_resolved = "false";
        } else if (stat === "resolved") {
            this.state.filters.is_resolved = "true";
        } else {
            this.state.filters.is_resolved = "";
        }

        this.state.filters.is_suspected_leak = susp ? "true" : "";
        this.loadAlerts();
    },

    async loadAlerts() {
        const tbody = document.getElementById("leak-alerts-table-tbody");
        if (!tbody) return;

        tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; padding: 24px;"><div class="loading-spinner"></div> <span data-i18n="loading_text">Yuklanmoqda...</span></td></tr>`;

        try {
            const params = {
                limit: 100,
                offset: 0
            };
            if (this.state.filters.building_id) params.building_id = this.state.filters.building_id;
            if (this.state.filters.floor_number !== "") params.floor_number = this.state.filters.floor_number;
            if (this.state.filters.severity) params.severity = this.state.filters.severity;
            if (this.state.filters.anomaly_type) params.anomaly_type = this.state.filters.anomaly_type;
            if (this.state.filters.is_resolved !== "") params.is_resolved = this.state.filters.is_resolved;
            if (this.state.filters.is_suspected_leak !== "") params.is_suspected_leak = this.state.filters.is_suspected_leak;

            const res = await API.getLeakDetectionAlerts(params);
            this.state.alerts = res.items || [];
            this.state.total = res.total || 0;
            this.renderTable(this.state.alerts);
        } catch (err) {
            tbody.innerHTML = `<tr><td colspan="9" style="color: var(--color-danger); text-align: center; padding: 18px;">Xatolik: ${err.message}</td></tr>`;
        }
    },

    async loadStats() {
        try {
            const stats = await API.getLeakDetectionStats(this.state.filters.building_id || null);
            this.state.stats = stats;
            this.renderKpis(stats);
        } catch (err) {
            console.warn("Failed to load leak stats:", err);
        }
    },

    renderKpis(stats) {
        if (!stats) return;
        const elTotal = document.getElementById("leak-kpi-total");
        const elSuspected = document.getElementById("leak-kpi-suspected");
        const elCritical = document.getElementById("leak-kpi-critical");
        const elWarning = document.getElementById("leak-kpi-warning");

        if (elTotal) elTotal.textContent = stats.total_alerts || 0;
        if (elSuspected) elSuspected.textContent = stats.suspected_leaks || 0;
        if (elCritical) elCritical.textContent = (stats.by_severity && stats.by_severity.Critical) || 0;
        if (elWarning) {
            const w = (stats.by_severity && stats.by_severity.Warning) || 0;
            const inf = (stats.by_severity && stats.by_severity.Information) || 0;
            elWarning.textContent = `${w} / ${inf}`;
        }
    },

    renderTable(alerts) {
        const tbody = document.getElementById("leak-alerts-table-tbody");
        if (!tbody) return;

        tbody.innerHTML = "";
        if (!alerts || alerts.length === 0) {
            const isUz = (typeof currentLanguage !== "undefined" ? currentLanguage : "uz") === "uz";
            tbody.innerHTML = `
                <tr>
                    <td colspan="9" style="text-align: center; padding: 32px; color: var(--text-secondary);">
                        <svg viewBox="0 0 24 24" style="width: 36px; height: 36px; fill: var(--color-success); margin-bottom: 8px; display: inline-block;"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>
                        <div style="font-size: 14px; font-weight: 600;">${isUz ? "Anomaliyalar yoki sizib chiqishlar aniqlanmadi" : "Аномалии или утечки не обнаружены"}</div>
                        <div style="font-size: 11px; opacity: 0.8; margin-top: 4px;">${isUz ? "Barcha virtual hisoblagichlar me'yoriy chegaralar doirasida ishlamoqda" : "Все виртуальные счетчики работают в пределах штатной нормы"}</div>
                    </td>
                </tr>
            `;
            return;
        }

        const isUz = (typeof currentLanguage !== "undefined" ? currentLanguage : "uz") === "uz";

        alerts.forEach((alert, index) => {
            const tr = document.createElement("tr");

            // Severity styling
            const sev = (alert.severity || "Warning").toLowerCase();
            let sevBadgeClass = "badge-warning";
            let sevLabel = "Warning";
            if (sev === "critical") {
                sevBadgeClass = "badge-danger";
                sevLabel = "Critical";
            } else if (sev === "information" || sev === "info") {
                sevBadgeClass = "badge-info";
                sevLabel = "Information";
            }

            // Anomaly Type Labels
            const typeLabels = {
                continuous_flow: isUz ? "Uzluksiz oqim" : "Непрерывный поток",
                nighttime_consumption: isUz ? "Tungi sarf" : "Ночной расход",
                sudden_increase: isUz ? "To'satdan sakrash" : "Внезапный скачок",
                unusual_pattern: isUz ? "Noodatiy grafik" : "Нетипичный график",
                pressure_drop: isUz ? "Bosim pasayishi" : "Падение давления",
                communication_failure: isUz ? "Aloqa uzilishi" : "Сбой связи",
            };
            const typeLabel = typeLabels[alert.anomaly_type] || alert.anomaly_type;

            // Suspected leak badge
            const isSuspected = alert.is_suspected_leak;
            const leakBadge = isSuspected
                ? `<span class="badge" style="background: rgba(255, 152, 0, 0.2); color: #ff9800; border: 1px solid rgba(255,152,0,0.5); font-size: 10px;" title="Gidravlik/telemetrik ma'lumotlar asosida shubhali sizib chiqish deb baholangan">⚠️ ${isUz ? "Shubhali sizib chiqish" : "Подозрение на утечку"}</span>`
                : `<span class="badge badge-outline" style="font-size: 10px;">${isUz ? "Telemetriya hodisasi" : "Телеметрия"}</span>`;

            // Measured Values summary string
            const mv = alert.measured_values || {};
            let mvHtml = "";
            if (mv.flow_rate_lpm !== undefined) {
                mvHtml += `<div><strong>Q:</strong> <code>${mv.flow_rate_lpm} L/daq</code></div>`;
            }
            if (mv.pressure_bar !== undefined || mv.measured_pressure_bar !== undefined) {
                const p = mv.pressure_bar !== undefined ? mv.pressure_bar : mv.measured_pressure_bar;
                mvHtml += `<div><strong>P:</strong> <code>${p} bar</code></div>`;
            }
            if (mv.duration_minutes !== undefined) {
                mvHtml += `<div><strong>Davomiyligi:</strong> <code>${mv.duration_minutes} daq</code></div>`;
            }
            if (mv.flow_delta_lpm !== undefined) {
                mvHtml += `<div><strong>ΔQ:</strong> <code>+${mv.flow_delta_lpm} L/daq</code></div>`;
            }
            if (mv.deviation_ratio !== undefined) {
                mvHtml += `<div><strong>Chetlanish:</strong> <code>${mv.deviation_ratio}x</code></div>`;
            }
            if (!mvHtml) {
                mvHtml = `<span style="color: var(--text-muted); font-size: 11px;">--</span>`;
            }

            // Detection Time
            const timeStr = alert.detection_time ? new Date(alert.detection_time).toLocaleTimeString() : "--";
            const dateStr = alert.detection_time ? new Date(alert.detection_time).toLocaleDateString() : "";

            // Title
            const title = isUz ? alert.title_uz : alert.title_ru;

            // Recommended Action (collapsible or clamped)
            const recAction = alert.recommended_inspection_action || alert.recommended_action || "Ko'rik talab etiladi";

            // Status & Actions
            let statusBadge = "";
            if (alert.is_resolved) {
                statusBadge = `<span class="badge badge-success" style="font-size: 10px;">${isUz ? "Bartaraf etildi" : "Устранено"}</span>`;
            } else if (alert.is_acknowledged) {
                statusBadge = `<span class="badge badge-warning" style="font-size: 10px;">${isUz ? "Tasdiqlangan" : "Подтверждено"}</span>`;
            } else {
                statusBadge = `<span class="badge badge-danger" style="font-size: 10px;">${isUz ? "Faol" : "Активно"}</span>`;
            }

            // Build action buttons
            let actionBtns = `<div style="display: flex; gap: 4px; flex-wrap: wrap;">`;
            if (!alert.is_acknowledged && !alert.is_resolved) {
                actionBtns += `<button class="btn btn-xs btn-outline" onclick="LeakDetectionModule.acknowledgeAlert(${alert.id})" title="${isUz ? "Tasdiqlash" : "Подтвердить"}">👁️ ${isUz ? "Tasdiqlash" : "Принять"}</button>`;
            }
            if (!alert.is_resolved) {
                actionBtns += `<button class="btn btn-xs btn-primary" onclick="LeakDetectionModule.resolveAlert(${alert.id})" title="${isUz ? "Bartaraf etildi" : "Устранить"}">✔️ ${isUz ? "Yopish" : "Закрыть"}</button>`;
            }
            actionBtns += `<button class="btn btn-xs btn-outline" onclick="LeakDetectionModule.showDetail(${alert.id})" title="${isUz ? "Tafsilotlar" : "Детали"}">ℹ️</button>`;
            actionBtns += `</div>`;

            tr.innerHTML = `
                <td><code>#${alert.id}</code></td>
                <td>
                    <div style="font-weight: 600; font-size: 12px;">${timeStr}</div>
                    <div style="font-size: 10px; color: var(--text-muted);">${dateStr}</div>
                </td>
                <td>
                    <div style="font-weight: 600;">${alert.building_name || alert.building_id || "Bino #1"}</div>
                    <div style="font-size: 11px; color: var(--text-muted);">${alert.floor_number ? alert.floor_number + "-qavat" : "--"}</div>
                </td>
                <td>
                    <div style="font-weight: 600;">Xonadon №${alert.apartment_number || "--"}</div>
                    <div style="font-size: 10px; color: var(--text-secondary); font-family: monospace;">${alert.meter_id || "--"}</div>
                </td>
                <td>
                    <span class="badge badge-outline" style="font-size: 10px; border-color: rgba(0,229,255,0.4);">${typeLabel}</span>
                </td>
                <td>
                    <span class="badge ${sevBadgeClass}" style="font-size: 11px;">${alert.severity}</span>
                </td>
                <td>
                    ${leakBadge}
                </td>
                <td style="font-size: 11px; line-height: 1.4;">
                    ${mvHtml}
                </td>
                <td style="max-width: 280px; font-size: 11px; line-height: 1.3; color: var(--text-secondary);">
                    <div style="font-weight: 600; color: var(--text-primary); margin-bottom: 2px;">${title}</div>
                    <div>${recAction}</div>
                </td>
                <td>
                    <div style="margin-bottom: 6px;">${statusBadge}</div>
                    ${actionBtns}
                </td>
            `;

            tbody.appendChild(tr);
        });
    },

    async scanNow() {
        const bldId = this.state.filters.building_id || "BLD-01";
        try {
            if (typeof showToast === "function") {
                showToast("Datchiklarni skanerlash boshlandi...", "info");
            }
            const res = await API.scanLeakDetectionMeters(bldId);
            if (typeof showToast === "function") {
                showToast(`Skanerlash yakunlandi: ${res.alerts_detected_count} ta hodisa aniqlandi`, "success");
            }
            await this.loadAll();
        } catch (err) {
            if (typeof showToast === "function") {
                showToast(`Skanerlashda xatolik: ${err.message}`, "error");
            }
        }
    },

    async acknowledgeAlert(alertId) {
        try {
            const operator = localStorage.getItem("netwater_username") || "Operator";
            await API.acknowledgeLeakDetectionAlert(alertId, operator, "Dispecher tasdiqladi");
            if (typeof showToast === "function") {
                showToast(`Ogohlantirish #${alertId} tasdiqlandi`, "info");
            }
            await this.loadAll();
        } catch (err) {
            if (typeof showToast === "function") {
                showToast(`Xatolik: ${err.message}`, "error");
            }
        }
    },

    async resolveAlert(alertId) {
        const note = prompt("Bartaraf etish bo'yicha izoh (ixtiyoriy):", "Plumbing fixtures inspected and resolved");
        if (note === null) return;
        try {
            const operator = localStorage.getItem("netwater_username") || "Operator";
            await API.resolveLeakDetectionAlert(alertId, operator, note || "Bartaraf etildi");
            if (typeof showToast === "function") {
                showToast(`Ogohlantirish #${alertId} bartaraf etildi deb belgilandi`, "success");
            }
            await this.loadAll();
        } catch (err) {
            if (typeof showToast === "function") {
                showToast(`Xatolik: ${err.message}`, "error");
            }
        }
    },

    async showDetail(alertId) {
        try {
            const alert = await API.getLeakDetectionAlertDetail(alertId);
            const modal = document.getElementById("modal-leak-detail");
            const body = document.getElementById("modal-leak-detail-body");
            if (!modal || !body) return;

            const isUz = (typeof currentLanguage !== "undefined" ? currentLanguage : "uz") === "uz";
            body.innerHTML = `
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px;">
                    <div>
                        <h4 style="margin: 0; font-size: 16px;">${isUz ? alert.title_uz : alert.title_ru}</h4>
                        <div style="font-size: 12px; color: var(--text-muted); margin-top: 4px;">ID: #${alert.id} | ${alert.detection_time}</div>
                    </div>
                    <span class="badge ${alert.severity === 'Critical' ? 'badge-danger' : (alert.severity === 'Warning' ? 'badge-warning' : 'badge-info')}" style="font-size: 12px;">
                        ${alert.severity}
                    </span>
                </div>

                <div class="stat-card" style="margin-bottom: 14px; background: rgba(0,0,0,0.25);">
                    <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; font-size: 12px;">
                        <div><strong>Bino:</strong> ${alert.building_name || alert.building_id}</div>
                        <div><strong>Qavat:</strong> ${alert.floor_number || "--"}</div>
                        <div><strong>Xonadon:</strong> №${alert.apartment_number || "--"}</div>
                        <div><strong>Hisoblagich:</strong> <code>${alert.meter_id}</code></div>
                        <div><strong>Anomaliya turi:</strong> <code>${alert.anomaly_type}</code></div>
                        <div><strong>Shubhali sizib chiqish:</strong> ${alert.is_suspected_leak ? "HA (Shubhali)" : "YO'Q (Telemetriya)"}</div>
                    </div>
                </div>

                <div style="margin-bottom: 14px;">
                    <label class="metric-label">O'lchangan ko'rsatkichlar (Measured Values):</label>
                    <pre style="background: rgba(0,0,0,0.5); padding: 10px; border-radius: 4px; font-size: 11px; overflow-x: auto; color: var(--color-cyan);">${JSON.stringify(alert.measured_values, null, 2)}</pre>
                </div>

                <div style="margin-bottom: 14px;">
                    <label class="metric-label">Tavsiya etilgan texnik ko'rik amali:</label>
                    <div style="padding: 10px; background: rgba(255,152,0,0.1); border-left: 3px solid #ff9800; font-size: 12px; line-height: 1.4;">
                        ${alert.recommended_inspection_action || alert.recommended_action}
                    </div>
                </div>

                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 11px; color: var(--text-secondary);">
                    <div><strong>Holati:</strong> ${alert.is_resolved ? "Bartaraf etilgan" : (alert.is_acknowledged ? "Tasdiqlangan" : "Kutilmoqda")}</div>
                    <div><strong>Tasdiqlagan:</strong> ${alert.acknowledged_by || "--"}</div>
                </div>
            `;

            modal.classList.add("open");
        } catch (err) {
            if (typeof showToast === "function") showToast(err.message, "error");
        }
    },

    // -------------------------------------------------------------
    // Configurable Detection Rules
    // -------------------------------------------------------------
    async openRulesModal() {
        const modal = document.getElementById("modal-leak-rules");
        if (!modal) return;
        try {
            const rules = await API.getLeakDetectionRules();
            this.state.rules = rules;
            this.renderRulesForm(rules);
            modal.classList.add("open");
        } catch (err) {
            if (typeof showToast === "function") showToast(err.message, "error");
        }
    },

    renderRulesForm(rules) {
        // Continuous flow
        const cf = rules.continuous_flow || {};
        this.setVal("rule-cf-flow", cf.flow_threshold_lpm ?? 1.5);
        this.setVal("rule-cf-duration", cf.min_duration_minutes ?? 60);
        this.setVal("rule-cf-crit-flow", cf.critical_flow_lpm ?? 8.0);
        this.setChecked("rule-cf-enabled", cf.enabled ?? true);

        // Nighttime consumption
        const nc = rules.nighttime_consumption || {};
        this.setVal("rule-nc-start", nc.night_start_hour ?? 22.5);
        this.setVal("rule-nc-end", nc.night_end_hour ?? 6.0);
        this.setVal("rule-nc-flow", nc.warning_flow_threshold_lpm ?? 1.2);
        this.setChecked("rule-nc-enabled", nc.enabled ?? true);

        // Sudden increase
        const si = rules.sudden_increase || {};
        this.setVal("rule-si-warn-surge", si.warning_surge_delta_lpm ?? 20.0);
        this.setVal("rule-si-crit-surge", si.critical_surge_delta_lpm ?? 35.0);
        this.setVal("rule-si-mult", si.surge_multiplier ?? 3.5);
        this.setChecked("rule-si-enabled", si.enabled ?? true);

        // Unusual pattern
        const up = rules.unusual_pattern || {};
        this.setVal("rule-up-warn-mult", up.warning_multiplier ?? 2.5);
        this.setVal("rule-up-crit-mult", up.critical_multiplier ?? 4.5);
        this.setChecked("rule-up-enabled", up.enabled ?? true);

        // Pressure drop
        const pd = rules.pressure_drop || {};
        this.setVal("rule-pd-nominal", pd.nominal_pressure_bar ?? 3.0);
        this.setVal("rule-pd-warn", pd.warning_pressure_bar ?? 1.8);
        this.setVal("rule-pd-crit", pd.critical_pressure_bar ?? 1.1);
        this.setChecked("rule-pd-enabled", pd.enabled ?? true);

        // Communication failure
        const comm = rules.communication_failure || {};
        this.setVal("rule-comm-timeout", comm.warning_timeout_seconds ?? 120);
        this.setVal("rule-comm-crit-timeout", comm.critical_timeout_seconds ?? 1800);
        this.setChecked("rule-comm-enabled", comm.enabled ?? true);
    },

    setVal(id, val) {
        const el = document.getElementById(id);
        if (el) el.value = val;
    },

    setChecked(id, val) {
        const el = document.getElementById(id);
        if (el) el.checked = Boolean(val);
    },

    async saveRules() {
        try {
            // Update continuous flow
            await API.updateLeakDetectionRule("continuous_flow", {
                enabled: document.getElementById("rule-cf-enabled")?.checked,
                flow_threshold_lpm: parseFloat(document.getElementById("rule-cf-flow")?.value || 1.5),
                min_duration_minutes: parseFloat(document.getElementById("rule-cf-duration")?.value || 60),
                critical_flow_lpm: parseFloat(document.getElementById("rule-cf-crit-flow")?.value || 8.0)
            });

            // Update nighttime consumption
            await API.updateLeakDetectionRule("nighttime_consumption", {
                enabled: document.getElementById("rule-nc-enabled")?.checked,
                night_start_hour: parseFloat(document.getElementById("rule-nc-start")?.value || 22.5),
                night_end_hour: parseFloat(document.getElementById("rule-nc-end")?.value || 6.0),
                warning_flow_threshold_lpm: parseFloat(document.getElementById("rule-nc-flow")?.value || 1.2)
            });

            // Update sudden increase
            await API.updateLeakDetectionRule("sudden_increase", {
                enabled: document.getElementById("rule-si-enabled")?.checked,
                warning_surge_delta_lpm: parseFloat(document.getElementById("rule-si-warn-surge")?.value || 20.0),
                critical_surge_delta_lpm: parseFloat(document.getElementById("rule-si-crit-surge")?.value || 35.0),
                surge_multiplier: parseFloat(document.getElementById("rule-si-mult")?.value || 3.5)
            });

            // Update unusual pattern
            await API.updateLeakDetectionRule("unusual_pattern", {
                enabled: document.getElementById("rule-up-enabled")?.checked,
                warning_multiplier: parseFloat(document.getElementById("rule-up-warn-mult")?.value || 2.5),
                critical_multiplier: parseFloat(document.getElementById("rule-up-crit-mult")?.value || 4.5)
            });

            // Update pressure drop
            await API.updateLeakDetectionRule("pressure_drop", {
                enabled: document.getElementById("rule-pd-enabled")?.checked,
                nominal_pressure_bar: parseFloat(document.getElementById("rule-pd-nominal")?.value || 3.0),
                warning_pressure_bar: parseFloat(document.getElementById("rule-pd-warn")?.value || 1.8),
                critical_pressure_bar: parseFloat(document.getElementById("rule-pd-crit")?.value || 1.1)
            });

            // Update communication failure
            await API.updateLeakDetectionRule("communication_failure", {
                enabled: document.getElementById("rule-comm-enabled")?.checked,
                warning_timeout_seconds: parseFloat(document.getElementById("rule-comm-timeout")?.value || 120),
                critical_timeout_seconds: parseFloat(document.getElementById("rule-comm-crit-timeout")?.value || 1800)
            });

            if (typeof showToast === "function") {
                showToast("Barcha aniqlash qoidalari muvaffaqiyatli saqlandi!", "success");
            }
            document.getElementById("modal-leak-rules")?.classList.remove("open");
        } catch (err) {
            if (typeof showToast === "function") {
                showToast(`Qoidalarni saqlashda xatolik: ${err.message}`, "error");
            }
        }
    },

    async resetRules() {
        if (!confirm("Barcha qoidalarni dastlabki standart parametrlarga qaytarishni xohlaysizmi?")) return;
        try {
            const res = await API.resetLeakDetectionRules();
            this.state.rules = res.rules;
            this.renderRulesForm(res.rules);
            if (typeof showToast === "function") {
                showToast("Qoidalar standart holatga qaytarildi", "info");
            }
        } catch (err) {
            if (typeof showToast === "function") {
                showToast(`Qoidalarni tiklashda xatolik: ${err.message}`, "error");
            }
        }
    },

    // -------------------------------------------------------------
    // Deterministic Test Scenario Runner
    // -------------------------------------------------------------
    openScenariosModal() {
        const modal = document.getElementById("modal-leak-scenarios");
        if (modal) modal.classList.add("open");
    },

    async runSelectedScenario() {
        const scenarioSelect = document.getElementById("leak-scenario-select");
        const outBox = document.getElementById("leak-scenario-output");
        if (!scenarioSelect || !outBox) return;

        const scenarioType = scenarioSelect.value;
        outBox.innerHTML = `<div class="loading-spinner"></div> Sinov amalga oshirilmoqda...`;

        try {
            const res = await API.runLeakDetectionTestScenario(scenarioType, {});
            const isUz = (typeof currentLanguage !== "undefined" ? currentLanguage : "uz") === "uz";

            let alertsHtml = "";
            if (res.alerts && res.alerts.length > 0) {
                alertsHtml = `
                    <div style="margin-top: 10px;">
                        <strong>Aniqlangan ogohlantirishlar (${res.alerts.length}):</strong>
                        <ul style="margin: 6px 0 0 16px; padding: 0;">
                            ${res.alerts.map(a => `
                                <li style="margin-bottom: 4px;">
                                    <span class="badge ${a.severity === 'Critical' ? 'badge-danger' : (a.severity === 'Warning' ? 'badge-warning' : 'badge-info')}">${a.severity}</span>
                                    <strong>${a.title_uz || a.title_ru}</strong>
                                    <div style="font-size: 11px; color: var(--text-secondary);">${a.recommended_action}</div>
                                </li>
                            `).join('')}
                        </ul>
                    </div>
                `;
            } else {
                alertsHtml = `<div style="margin-top: 8px; color: var(--color-success);">✅ Nolta ogohlantirish (Me'yoriy holat to'liq tasdiqlandi).</div>`;
            }

            outBox.innerHTML = `
                <div style="border-left: 3px solid ${res.test_passed ? 'var(--color-success)' : 'var(--color-danger)'}; padding-left: 10px;">
                    <div style="display: flex; justify-content: space-between; align-items: center;">
                        <span style="font-size: 13px; font-weight: 700; color: ${res.test_passed ? 'var(--color-success)' : 'var(--color-danger)'};">
                            ${res.test_passed ? 'SINOV MUVAFFAQIYATLI (PASSED)' : 'SINOVDA XATOLIK (FAILED)'}
                        </span>
                        <span style="font-size: 10px; color: var(--text-muted);">${res.executed_at}</span>
                    </div>
                    <div style="font-size: 12px; margin-top: 6px; line-height: 1.4;">
                        ${res.summary}
                    </div>
                    ${alertsHtml}
                </div>
            `;
        } catch (err) {
            outBox.innerHTML = `<div style="color: var(--color-danger);">Xatolik: ${err.message}</div>`;
        }
    }
};

// Initialize on DOMContentLoaded and expose to window
window.LeakDetectionModule = LeakDetectionModule;
document.addEventListener("DOMContentLoaded", () => {
    LeakDetectionModule.init();
});
