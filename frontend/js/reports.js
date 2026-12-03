/**
 * NETWATER Academic & Industrial Reporting System Controller
 * Handles report navigation across all 8 domains, filter synchronization,
 * interactive Chart.js previews, and multi-format exports (PDF, Excel, CSV).
 */

class ReportsController {
    constructor() {
        this.activeReportType = "daily_consumption";
        this.currentReportData = null;
        this.filterOptions = null;
        this.previewChart = null;
        this.cachedRows = [];
    }

    async init() {
        console.log("Initializing NETWATER Reporting System...");
        try {
            await this.loadFilterOptions();
            this.bindEvents();
            await this.loadReportPreview();
        } catch (err) {
            console.error("Error during ReportsController init:", err);
        }
    }

    async loadFilterOptions() {
        try {
            this.filterOptions = await api.getReportFilterOptions();
            this.populateFilterDropdowns();
        } catch (err) {
            console.warn("Could not load reporting filter options:", err);
        }
    }

    populateFilterDropdowns() {
        if (!this.filterOptions) return;

        // Populate Buildings
        const bldSelect = document.getElementById("report-filter-building");
        if (bldSelect) {
            bldSelect.innerHTML = '<option value="">Barcha binolar / All Buildings</option>';
            (this.filterOptions.buildings || []).forEach(b => {
                const opt = document.createElement("option");
                opt.value = b.id;
                opt.textContent = `${b.name} (${b.id}) - ${b.district}`;
                if (b.id === "BLD-01") opt.selected = true;
                bldSelect.appendChild(opt);
            });
        }

        // Populate Apartments based on selected building
        this.updateApartmentDropdown();

        // Populate Date Bounds
        const bounds = this.filterOptions.date_bounds;
        if (bounds) {
            const startInput = document.getElementById("report-filter-start-date");
            const endInput = document.getElementById("report-filter-end-date");
            if (startInput && !startInput.value && bounds.min_date) {
                startInput.value = bounds.min_date.split("T")[0];
            }
            if (endInput && !endInput.value && bounds.max_date) {
                endInput.value = bounds.max_date.split("T")[0];
            }
        }
    }

    updateApartmentDropdown() {
        const bldSelect = document.getElementById("report-filter-building");
        const aptSelect = document.getElementById("report-filter-apartment");
        if (!aptSelect || !this.filterOptions) return;

        const selBld = bldSelect ? bldSelect.value : "";
        aptSelect.innerHTML = '<option value="">Barcha xonadonlar / All Apartments</option>';

        const apts = (this.filterOptions.apartments || []).filter(a => !selBld || a.building_id === selBld);
        apts.forEach(a => {
            const opt = document.createElement("option");
            opt.value = a.apartment_number;
            opt.textContent = `${a.apartment_number}-xonadon (${a.resident_name})`;
            aptSelect.appendChild(opt);
        });
    }

    bindEvents() {
        // 1. Report Type Selector Cards / Tabs
        document.querySelectorAll(".report-type-card").forEach(card => {
            card.addEventListener("click", () => {
                const rptId = card.getAttribute("data-report-type");
                if (rptId && rptId !== this.activeReportType) {
                    this.selectReportType(rptId);
                }
            });
        });

        // 2. Building filter change updates apartment dropdown
        const bldSelect = document.getElementById("report-filter-building");
        if (bldSelect) {
            bldSelect.addEventListener("change", () => {
                this.updateApartmentDropdown();
            });
        }

        // 3. Date Presets
        document.querySelectorAll(".btn-date-preset").forEach(btn => {
            btn.addEventListener("click", () => {
                document.querySelectorAll(".btn-date-preset").forEach(b => b.classList.remove("active"));
                btn.classList.add("active");

                const preset = btn.getAttribute("data-preset");
                this.applyDatePreset(preset);
            });
        });

        // 4. Apply Filters Button
        const btnApply = document.getElementById("btn-apply-report-filters");
        if (btnApply) {
            btnApply.addEventListener("click", () => {
                this.loadReportPreview();
            });
        }

        // 5. Refresh Button
        const btnRefresh = document.getElementById("btn-report-refresh");
        if (btnRefresh) {
            btnRefresh.addEventListener("click", () => {
                this.loadReportPreview();
            });
        }

        // 6. Export Buttons: PDF, XLSX, CSV
        const btnPdf = document.getElementById("btn-report-export-pdf");
        if (btnPdf) {
            btnPdf.addEventListener("click", () => this.downloadExport("pdf"));
        }

        const btnXlsx = document.getElementById("btn-report-export-xlsx");
        if (btnXlsx) {
            btnXlsx.addEventListener("click", () => this.downloadExport("xlsx"));
        }

        const btnCsv = document.getElementById("btn-report-export-csv");
        if (btnCsv) {
            btnCsv.addEventListener("click", () => this.downloadExport("csv"));
        }

        // 7. Table Search Filter
        const searchInput = document.getElementById("report-table-search");
        if (searchInput) {
            searchInput.addEventListener("input", (e) => {
                this.filterTableRows(e.target.value.toLowerCase());
            });
        }
    }

    applyDatePreset(preset) {
        const startInput = document.getElementById("report-filter-start-date");
        const endInput = document.getElementById("report-filter-end-date");
        if (!startInput || !endInput) return;

        const now = new Date();
        const formatDate = (d) => d.toISOString().split("T")[0];

        endInput.value = formatDate(now);

        if (preset === "today") {
            startInput.value = formatDate(now);
        } else if (preset === "week") {
            const lastWeek = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
            startInput.value = formatDate(lastWeek);
        } else if (preset === "month") {
            const lastMonth = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
            startInput.value = formatDate(lastMonth);
        } else if (preset === "all") {
            if (this.filterOptions && this.filterOptions.date_bounds) {
                startInput.value = this.filterOptions.date_bounds.min_date.split("T")[0];
                endInput.value = this.filterOptions.date_bounds.max_date.split("T")[0];
            } else {
                startInput.value = "2026-01-01";
            }
        }
    }

    selectReportType(reportId) {
        this.activeReportType = reportId;

        // Update active card styling
        document.querySelectorAll(".report-type-card").forEach(card => {
            if (card.getAttribute("data-report-type") === reportId) {
                card.classList.add("active");
            } else {
                card.classList.remove("active");
            }
        });

        // Toggle filter visibility depending on report domain
        const aptGroup = document.getElementById("report-filter-group-apartment");
        const sevGroup = document.getElementById("report-filter-group-severity");
        const bldGroup = document.getElementById("report-filter-group-building");

        if (aptGroup) {
            aptGroup.style.display = ["daily_consumption", "water_anomaly"].includes(reportId) ? "flex" : "none";
        }
        if (sevGroup) {
            sevGroup.style.display = (reportId === "water_anomaly") ? "flex" : "none";
        }
        if (bldGroup) {
            bldGroup.style.display = (reportId === "network_simulation") ? "none" : "flex";
        }

        this.loadReportPreview();
    }

    getFilterValues() {
        const startVal = document.getElementById("report-filter-start-date")?.value || null;
        const endVal = document.getElementById("report-filter-end-date")?.value || null;
        const bldVal = document.getElementById("report-filter-building")?.value || null;
        const aptVal = document.getElementById("report-filter-apartment")?.value || null;
        const sevVal = document.getElementById("report-filter-severity")?.value || null;

        return {
            report_type: this.activeReportType,
            start_date: startVal,
            end_date: endVal,
            building_id: bldVal,
            apartment_number: aptVal,
            severity: sevVal
        };
    }

    async loadReportPreview() {
        const loadingEl = document.getElementById("report-preview-loading");
        const contentEl = document.getElementById("report-preview-content");

        if (loadingEl) loadingEl.style.display = "flex";
        if (contentEl) contentEl.style.opacity = "0.5";

        try {
            const params = this.getFilterValues();
            const data = await api.getReportPreview(params);
            this.currentReportData = data;
            this.cachedRows = data.rows || [];

            this.renderAcademicBanner(data.metadata);
            this.renderKpiCards(data.kpis);
            this.renderChart(data);
            this.renderTable(data.columns, data.rows);
            this.renderMethodologyNotes(data.methodology_notes);

            if (window.showToast) {
                window.showToast("Hisobot ma'lumotlari yangilandi", "info");
            }
        } catch (err) {
            console.error("Error loading report preview:", err);
            if (window.showToast) {
                window.showToast("Hisobotni yuklashda xatolik: " + err.message, "danger");
            }
        } finally {
            if (loadingEl) loadingEl.style.display = "none";
            if (contentEl) contentEl.style.opacity = "1";
        }
    }

    renderAcademicBanner(meta) {
        if (!meta) return;

        const titleEl = document.getElementById("report-preview-title");
        const idEl = document.getElementById("report-preview-id");
        const genEl = document.getElementById("report-preview-generated");
        const stdEl = document.getElementById("report-preview-standard");
        const winEl = document.getElementById("report-preview-window");

        if (titleEl) titleEl.textContent = meta.title_uz || meta.title_en;
        if (idEl) idEl.textContent = meta.report_id || "-";
        if (genEl) genEl.textContent = meta.generated_at || "-";
        if (stdEl) stdEl.textContent = meta.academic_standard || "ISO 4064 / IWA Guidelines";
        if (winEl) winEl.textContent = meta.date_range || "Belgilangan davr / Active Window";
    }

    renderKpiCards(kpis) {
        const container = document.getElementById("report-kpis-container");
        if (!container) return;

        if (!kpis || kpis.length === 0) {
            container.innerHTML = '<div style="color: var(--text-muted); font-size: 12px;">Ko\'rsatkichlar mavjud emas</div>';
            return;
        }

        container.innerHTML = kpis.map(k => `
            <div class="report-kpi-card" style="border-top: 3px solid ${k.color || 'var(--cyan)'};">
                <div class="report-kpi-label">${k.label}</div>
                <div class="report-kpi-value" style="color: ${k.color || 'var(--cyan)'};">${k.value}</div>
                <div class="report-kpi-sub">${k.sub || ''}</div>
            </div>
        `).join("");
    }

    renderChart(data) {
        const chartCanvas = document.getElementById("report-preview-chart");
        if (!chartCanvas || !window.Chart) return;

        if (this.previewChart) {
            this.previewChart.destroy();
            this.previewChart = null;
        }

        const rows = data.rows || [];
        const rptType = data.metadata.report_type;

        let chartConfig = null;

        if (rptType === "daily_consumption") {
            const sampleRows = rows.slice(0, 24).reverse();
            chartConfig = {
                type: "line",
                data: {
                    labels: sampleRows.map(r => r.timestamp.split(" ")[1] || r.timestamp),
                    datasets: [
                        {
                            label: "Oqim tezligi (L/daq)",
                            data: sampleRows.map(r => r.flow_rate_lpm),
                            borderColor: "#00F0FF",
                            backgroundColor: "rgba(0, 240, 255, 0.15)",
                            fill: true,
                            tension: 0.35,
                            yAxisID: "y"
                        },
                        {
                            label: "Bosim (bar)",
                            data: sampleRows.map(r => r.pressure_bar),
                            borderColor: "#A855F7",
                            borderDash: [4, 4],
                            tension: 0.2,
                            yAxisID: "y1"
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: { title: { display: true, text: "Oqim (L/min)" }, grid: { color: "rgba(255,255,255,0.05)" } },
                        y1: { position: "right", title: { display: true, text: "Bosim (bar)" }, grid: { drawOnChartArea: false } }
                    }
                }
            };
        } else if (rptType === "monthly_consumption") {
            chartConfig = {
                type: "bar",
                data: {
                    labels: rows.map(r => r.date),
                    datasets: [
                        {
                            label: "Sutkalik sarf (m³)",
                            data: rows.map(r => r.daily_consumption_m3),
                            backgroundColor: rows.map(r => r.day_type === "Weekend" ? "#F59E0B" : "#0284C7")
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: { y: { title: { display: true, text: "Hajm (m³)" } } }
                }
            };
        } else if (rptType === "apartment_comparison") {
            const topRows = rows.slice(0, 12);
            chartConfig = {
                type: "bar",
                data: {
                    labels: topRows.map(r => `Xonadon ${r.apartment}`),
                    datasets: [
                        {
                            label: "Iste'mol (m³)",
                            data: topRows.map(r => r.consumption_m3),
                            backgroundColor: "#10B981"
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false
                }
            };
        } else if (rptType === "water_anomaly") {
            // Count severity distribution
            const sevCounts = { Information: 0, Warning: 0, Critical: 0 };
            rows.forEach(r => {
                if (sevCounts[r.severity] !== undefined) sevCounts[r.severity]++;
            });
            chartConfig = {
                type: "doughnut",
                data: {
                    labels: ["Information", "Warning", "Critical"],
                    datasets: [{
                        data: [sevCounts.Information, sevCounts.Warning, sevCounts.Critical],
                        backgroundColor: ["#0284C7", "#F59E0B", "#EF4444"]
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { position: "bottom" } }
                }
            };
        }

        if (chartConfig) {
            document.getElementById("report-chart-container").style.display = "block";
            this.previewChart = new Chart(chartCanvas, chartConfig);
        } else {
            document.getElementById("report-chart-container").style.display = "none";
        }
    }

    renderTable(columns, rows) {
        const thead = document.getElementById("report-preview-table-thead");
        const tbody = document.getElementById("report-preview-table-tbody");
        const counterEl = document.getElementById("report-table-row-count");

        if (!thead || !tbody) return;

        // Render Thead
        thead.innerHTML = `<tr>${columns.map(c => `
            <th style="text-align: ${c.align || 'left'}; width: ${c.width || 'auto'}px;">
                ${c.title}
            </th>
        `).join("")}</tr>`;

        // Render Tbody
        this.renderTableBodyRows(rows, columns);

        if (counterEl) {
            counterEl.textContent = `Jami: ${rows.length} yozuv`;
        }
    }

    renderTableBodyRows(rows, columns) {
        const tbody = document.getElementById("report-preview-table-tbody");
        if (!tbody) return;

        if (!rows || rows.length === 0) {
            tbody.innerHTML = `<tr><td colspan="${columns.length}" style="text-align: center; color: var(--text-muted); padding: 24px;">Tanlangan filtrlar bo'yicha ma'lumot topilmadi</td></tr>`;
            return;
        }

        tbody.innerHTML = rows.map((r, idx) => `
            <tr>${columns.map(c => {
                const val = r[c.key] !== undefined && r[c.key] !== null ? r[c.key] : "-";
                let badgeClass = "";
                if (c.key === "severity") {
                    badgeClass = val === "Critical" ? "badge badge-danger" : (val === "Warning" ? "badge badge-warning" : "badge badge-info");
                    return `<td style="text-align: center;"><span class="${badgeClass}">${val}</span></td>`;
                }
                if (c.key === "status" || c.key === "is_suspected_leak") {
                    const isAlert = ["Yes", "Fault", "OFFLINE", "SEVERED"].includes(String(val));
                    badgeClass = isAlert ? "badge badge-danger" : "badge badge-success";
                    return `<td style="text-align: center;"><span class="${badgeClass}">${val}</span></td>`;
                }
                return `<td style="text-align: ${c.align || 'left'};">${val}</td>`;
            }).join("")}</tr>
        `).join("");
    }

    filterTableRows(query) {
        if (!this.currentReportData) return;
        const columns = this.currentReportData.columns || [];

        if (!query.trim()) {
            this.renderTableBodyRows(this.cachedRows, columns);
            document.getElementById("report-table-row-count").textContent = `Jami: ${this.cachedRows.length} yozuv`;
            return;
        }

        const filtered = this.cachedRows.filter(r => {
            return Object.values(r).some(v => String(v).toLowerCase().includes(query));
        });

        this.renderTableBodyRows(filtered, columns);
        document.getElementById("report-table-row-count").textContent = `Qidiruv natijasi: ${filtered.length} / ${this.cachedRows.length} yozuv`;
    }

    renderMethodologyNotes(notes) {
        const el = document.getElementById("report-methodology-text");
        if (el) el.textContent = notes || "Ushbu hisobot NETWATER ilmiy-tadqiqot platformasining virtual simulyatsiya ma'lumotlari asosida tuzilgan.";
    }

    downloadExport(format) {
        const params = this.getFilterValues();
        params.format = format;

        const url = api.getReportExportUrl(params);

        if (window.showToast) {
            const formatNames = { pdf: "PDF hujjati", xlsx: "Excel (.xlsx) kitobi", csv: "CSV fayli" };
            window.showToast(`Hisobot eksport qilinmoqda: ${formatNames[format] || format}...`, "info");
        }

        // Trigger native browser file download
        const a = document.createElement("a");
        a.href = url;
        a.download = "";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
    }
}

// Global instance
window.reportsController = new ReportsController();
