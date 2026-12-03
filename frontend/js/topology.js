/**
 * NETWATER - Interactive SCADA OT Network Topology Laboratory
 * Powered by Cytoscape.js.
 * Full laboratory features: Drag-and-Drop devices (Router, Switch, Server, PC, AP),
 * virtual link creation/severance/repair, live telemetry, preset save/load,
 * zoom/pan/fit controls, and SQLite database persistence.
 */

class NetworkTopologyLaboratory {
    constructor(containerId) {
        this.containerId = containerId;
        this.container = document.getElementById(containerId);
        this.cy = null;
        this.mode = "select"; // "select" or "connect"
        this.connectSourceNode = null;
        this.selectedElement = null;
        this.nodes = [];
        this.links = [];
        this.isInitialized = false;
        this.positionSaveTimeout = null;

        if (this.container && typeof cytoscape !== "undefined") {
            this.initCytoscape();
        }
    }

    initCytoscape() {
        if (!this.container) return;
        const isLight = document.documentElement.getAttribute("data-theme") === "light";

        this.cy = cytoscape({
            container: this.container,
            boxSelectionEnabled: false,
            autounselectify: false,
            wheelSensitivity: 0.25,
            minZoom: 0.2,
            maxZoom: 3.5,
            style: this.getCytoscapeStyles(isLight),
            elements: [],
            layout: {
                name: "preset"
            }
        });

        this._setupEventListeners();
        this.isInitialized = true;
    }

    getCytoscapeStyles(isLight = false) {
        const textPrimary = isLight ? "#0f172a" : "#f8fafc";
        const textMuted = isLight ? "#64748b" : "#94a3b8";
        const edgeBg = isLight ? "#f1f5f9" : "#0a0f1d";

        return [
            // Core Node Styling
            {
                selector: "node",
                style: {
                    "width": "64px",
                    "height": "64px",
                    "background-color": "#0d1b2a",
                    "border-width": "2px",
                    "border-color": "#00f0ff",
                    "label": "data(displayName)",
                    "text-valign": "bottom",
                    "text-halign": "center",
                    "text-margin-y": 8,
                    "font-family": "'JetBrains Mono', monospace",
                    "font-size": "11px",
                    "font-weight": "bold",
                    "color": textPrimary,
                    "text-wrap": "wrap",
                    "text-max-width": "140px",
                    "text-background-color": edgeBg,
                    "text-background-opacity": 0.85,
                    "text-background-padding": "3px",
                    "text-border-color": "data(themeColor)",
                    "text-border-width": "1px",
                    "text-border-opacity": 0.6,
                    "transition-property": "border-color, border-width, background-color, opacity",
                    "transition-duration": "0.2s"
                }
            },
            // Node Types Custom Shapes & Glow
            {
                selector: "node[type = 'router']",
                style: {
                    "shape": "hexagon",
                    "background-color": "#082f49",
                    "border-color": "#00f0ff",
                    "data(themeColor)": "#00f0ff"
                }
            },
            {
                selector: "node[type = 'switch']",
                style: {
                    "shape": "round-rectangle",
                    "background-color": "#064e3b",
                    "border-color": "#10b981",
                    "data(themeColor)": "#10b981"
                }
            },
            {
                selector: "node[type = 'server']",
                style: {
                    "shape": "round-rectangle",
                    "background-color": "#3b0764",
                    "border-color": "#c084fc",
                    "data(themeColor)": "#c084fc"
                }
            },
            {
                selector: "node[type = 'pc']",
                style: {
                    "shape": "round-rectangle",
                    "background-color": "#1e3a8a",
                    "border-color": "#60a5fa",
                    "data(themeColor)": "#60a5fa"
                }
            },
            {
                selector: "node[type = 'access_point']",
                style: {
                    "shape": "ellipse",
                    "background-color": "#451a03",
                    "border-color": "#fbbf24",
                    "data(themeColor)": "#fbbf24"
                }
            },
            {
                selector: "node[type = 'gateway']",
                style: {
                    "shape": "diamond",
                    "width": "72px",
                    "height": "72px",
                    "background-color": "#451a03",
                    "border-color": "#fbbf24",
                    "data(themeColor)": "#fbbf24"
                }
            },
            {
                selector: "node[type = 'rtu']",
                style: {
                    "shape": "octagon",
                    "background-color": "#14532d",
                    "border-color": "#34d399",
                    "data(themeColor)": "#34d399"
                }
            },
            // Node Statuses
            {
                selector: "node[status = 'offline']",
                style: {
                    "border-color": "#ef4444",
                    "background-color": "#450a0a",
                    "opacity": 0.55
                }
            },
            {
                selector: "node[status = 'degraded']",
                style: {
                    "border-color": "#f59e0b",
                    "background-color": "#451a03"
                }
            },
            // Node Selected & Connecting States
            {
                selector: "node:selected",
                style: {
                    "border-width": "4px",
                    "border-color": "#38bdf8",
                    "shadow-blur": "15px",
                    "shadow-color": "#38bdf8",
                    "shadow-opacity": 0.8
                }
            },
            {
                selector: "node.connect-source",
                style: {
                    "border-width": "5px",
                    "border-color": "#f43f5e",
                    "shadow-blur": "20px",
                    "shadow-color": "#f43f5e",
                    "shadow-opacity": 1.0
                }
            },
            // Core Edge Styling
            {
                selector: "edge",
                style: {
                    "width": 3,
                    "curve-style": "bezier",
                    "line-color": "#00f0ff",
                    "target-arrow-shape": "none",
                    "label": "data(latencyLabel)",
                    "font-family": "'JetBrains Mono', monospace",
                    "font-size": "9px",
                    "font-weight": "600",
                    "color": textPrimary,
                    "text-background-color": edgeBg,
                    "text-background-opacity": 0.85,
                    "text-background-padding": "2px",
                    "text-border-color": "data(lineColor)",
                    "text-border-width": "1px",
                    "text-rotation": "autorotate",
                    "transition-property": "line-color, width, line-style",
                    "transition-duration": "0.2s"
                }
            },
            // Edge Types & Statuses
            {
                selector: "edge[link_type = 'fiber']",
                style: {
                    "width": 4,
                    "line-color": "#00f0ff",
                    "data(lineColor)": "#00f0ff"
                }
            },
            {
                selector: "edge[link_type = 'ethernet']",
                style: {
                    "width": 3,
                    "line-color": "#10b981",
                    "data(lineColor)": "#10b981"
                }
            },
            {
                selector: "edge[link_type = 'wireless']",
                style: {
                    "width": 2.5,
                    "line-style": "dashed",
                    "line-color": "#a855f7",
                    "data(lineColor)": "#a855f7"
                }
            },
            {
                selector: "edge[status = 'degraded']",
                style: {
                    "line-style": "dashed",
                    "line-color": "#f59e0b",
                    "data(lineColor)": "#f59e0b",
                    "width": 4
                }
            },
            {
                selector: "edge[status = 'severed']",
                style: {
                    "line-style": "dotted",
                    "line-color": "#ef4444",
                    "data(lineColor)": "#ef4444",
                    "opacity": 0.7,
                    "width": 3
                }
            },
            {
                selector: "edge:selected",
                style: {
                    "width": 5,
                    "line-color": "#38bdf8",
                    "shadow-blur": "10px",
                    "shadow-color": "#38bdf8",
                    "shadow-opacity": 0.9
                }
            }
        ];
    }

    _setupEventListeners() {
        if (!this.cy) return;

        // Node Click Handler
        this.cy.on("tap", "node", (evt) => {
            const node = evt.target;
            if (this.mode === "connect") {
                this._handleConnectNodeTap(node);
            } else {
                this._selectNode(node);
            }
        });

        // Edge Click Handler
        this.cy.on("tap", "edge", (evt) => {
            const edge = evt.target;
            this._selectEdge(edge);
        });

        // Background Tap (Unselect)
        this.cy.on("tap", (evt) => {
            if (evt.target === this.cy) {
                if (this.mode === "connect" && this.connectSourceNode) {
                    this.connectSourceNode.removeClass("connect-source");
                    this.connectSourceNode = null;
                }
                this._clearInspector();
            }
        });

        // Auto-save layout coordinates when user stops dragging
        this.cy.on("dragfree", "node", () => {
            clearTimeout(this.positionSaveTimeout);
            this.positionSaveTimeout = setTimeout(() => {
                this.saveCurrentLayoutPositions();
            }, 500);
        });
    }

    updateData(nodes, links) {
        if (!this.cy) {
            this.initCytoscape();
            if (!this.cy) return;
        }

        this.nodes = nodes || [];
        this.links = links || [];

        // Build elements array for Cytoscape
        const elements = [];

        for (const n of this.nodes) {
            const ipStr = n.ip_address || "10.0.0.1";
            elements.push({
                group: "nodes",
                data: {
                    id: n.id,
                    name: n.name,
                    displayName: `${n.name}\n[${ipStr}]`,
                    type: n.node_type || "router",
                    ip: ipStr,
                    mac: n.mac_address || "--",
                    status: n.status || "online",
                    cpu: n.cpu_load || 15.0,
                    memory: n.memory_load || 25.0,
                    device_id: n.device_id || null,
                    themeColor: "#00f0ff"
                },
                position: {
                    x: n.pos_x || (150 + Math.random() * 500),
                    y: n.pos_y || (100 + Math.random() * 300)
                }
            });
        }

        for (const l of this.links) {
            let latencyLabel = `${l.latency_ms} ms`;
            if (l.status === "severed") {
                latencyLabel = "SEVERED";
            } else if (l.status === "degraded") {
                latencyLabel = `⚠️ ${l.latency_ms}ms (${l.packet_loss_pct}%)`;
            }

            elements.push({
                group: "edges",
                data: {
                    id: l.id,
                    source: l.source_node_id,
                    target: l.target_node_id,
                    link_type: l.link_type || "ethernet",
                    status: l.status || "healthy",
                    latency_ms: l.latency_ms || 5.0,
                    latencyLabel: latencyLabel,
                    bandwidth_kbps: l.bandwidth_kbps || 10000.0,
                    packet_loss_pct: l.packet_loss_pct || 0.0,
                    lineColor: l.link_type === "fiber" ? "#00f0ff" : (l.link_type === "wireless" ? "#a855f7" : "#10b981")
                }
            });
        }

        // Batch replace
        this.cy.batch(() => {
            this.cy.elements().remove();
            this.cy.add(elements);
        });

        // Populate simulation endpoints dropdowns
        if (window.populateSimulationEndpoints) {
            window.populateSimulationEndpoints(this.nodes);
        }

        // If inspector currently displays an element, refresh its data
        if (this.selectedElement) {
            const freshEle = this.cy.getElementById(this.selectedElement.id());
            if (freshEle && freshEle.length > 0) {
                if (freshEle.isNode()) {
                    this._renderNodeInspector(freshEle);
                } else {
                    this._renderEdgeInspector(freshEle);
                }
            } else {
                this._clearInspector();
            }
        }
    }

    _handleConnectNodeTap(node) {
        if (!this.connectSourceNode) {
            this.connectSourceNode = node;
            node.addClass("connect-source");
            if (window.showToast) {
                showToast(`Manba tanlandi: ${node.data("name")}. Endi nishon tugunni bosing.`);
            }
            if (window.tacticalAudio) tacticalAudio.playClick();
        } else {
            const srcId = this.connectSourceNode.id();
            const targetId = node.id();

            if (srcId === targetId) {
                if (window.showToast) showToast("Qurilmani o'z-o'ziga ulab bo'lmaydi.");
                this.connectSourceNode.removeClass("connect-source");
                this.connectSourceNode = null;
                return;
            }

            // Open Create Link Modal with src and target pre-selected
            if (window.openCreateLinkModal) {
                window.openCreateLinkModal(srcId, targetId);
            }

            this.connectSourceNode.removeClass("connect-source");
            this.connectSourceNode = null;
        }
    }

    _selectNode(node) {
        this.selectedElement = node;
        if (window.tacticalAudio) tacticalAudio.playClick();
        this._renderNodeInspector(node);
    }

    _selectEdge(edge) {
        this.selectedElement = edge;
        if (window.tacticalAudio) tacticalAudio.playClick();
        this._renderEdgeInspector(edge);
    }

    _renderNodeInspector(node) {
        const body = document.getElementById("topo-inspector-body");
        const title = document.getElementById("topo-inspector-title");
        const subtitle = document.getElementById("topo-inspector-subtitle");
        if (!body) return;

        const d = node.data();
        if (title) title.textContent = `${d.type.toUpperCase()}: ${d.name}`;
        if (subtitle) subtitle.textContent = `ID: ${d.id} | Boshqaruv IP: ${d.ip}`;

        // Find connected edges
        const connectedEdges = node.connectedEdges();
        const linksListHtml = connectedEdges.map(e => {
            const ed = e.data();
            const otherNodeId = ed.source === d.id ? ed.target : ed.source;
            const otherNode = this.cy.getElementById(otherNodeId);
            const otherName = otherNode.length > 0 ? otherNode.data("name") : otherNodeId;
            const statusClass = ed.status === "healthy" ? "status-tag-green" : (ed.status === "degraded" ? "status-tag-yellow" : "status-tag-red");

            return `
                <div style="display: flex; justify-content: space-between; align-items: center; padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 11px;">
                    <div>
                        <strong>${otherName}</strong> <span style="font-size: 10px; color: var(--text-muted); font-family: monospace;">(${ed.link_type})</span>
                        <div style="font-size: 10px; color: var(--cyan);">${ed.latency_ms} ms / ${ed.packet_loss_pct}% loss</div>
                    </div>
                    <div style="display: flex; gap: 4px; align-items: center;">
                        <span class="${statusClass}">${ed.status.toUpperCase()}</span>
                        <button class="btn btn-xs btn-danger" onclick="handleDeleteLinkDirect('${ed.id}')" title="Aloqani uzish">✕</button>
                    </div>
                </div>
            `;
        }).join("") || `<div style="font-size: 11px; color: var(--text-muted); padding: 8px 0;">Ulangan aloqa liniyalari yo'q</div>`;

        const statusTagClass = d.status === "online" ? "status-tag-green" : (d.status === "rebooting" ? "status-tag-yellow" : (d.status === "degraded" ? "status-tag-yellow" : "status-tag-red"));
        const rebootBanner = d.status === "rebooting" ? `
            <div style="background: rgba(245, 158, 11, 0.15); border: 1px solid #f59e0b; color: #f59e0b; padding: 6px 10px; border-radius: 4px; font-size: 11px; margin-bottom: 10px; display: flex; align-items: center; gap: 6px;">
                <i class="fas fa-sync-alt fa-spin"></i> <strong>QURILMA QAYTA YUKLANMOQDA (REBOOTING)</strong>
            </div>
        ` : "";

        body.innerHTML = `
            ${rebootBanner}
            <div style="margin-bottom: 14px;">
                <div class="topo-stat-row"><span class="stat-label">Qurilma ID:</span><span class="stat-val"><code>${d.id}</code></span></div>
                <div class="topo-stat-row"><span class="stat-label">Turi:</span><span class="stat-val" style="color: var(--cyan);">${d.type.toUpperCase()}</span></div>
                <div class="topo-stat-row"><span class="stat-label">Boshqaruv IP:</span><span class="stat-val"><code>${d.ip}</code></span></div>
                <div class="topo-stat-row"><span class="stat-label">MAC Manzil:</span><span class="stat-val"><code style="font-size: 10px;">${d.mac}</code></span></div>
                <div class="topo-stat-row"><span class="stat-label">Operatsion holat:</span><span class="stat-val"><span class="${statusTagClass}">${d.status.toUpperCase()}</span></span></div>
            </div>

            <!-- CPU & RAM live meters -->
            <div style="margin-bottom: 14px; background: rgba(0,0,0,0.2); padding: 10px; border-radius: 4px;">
                <div style="display: flex; justify-content: space-between; font-size: 11px; margin-bottom: 4px;">
                    <span>CPU yuklanishi:</span>
                    <strong style="color: var(--cyan);">${d.cpu}%</strong>
                </div>
                <div style="background: rgba(255,255,255,0.1); height: 6px; border-radius: 3px; overflow: hidden; margin-bottom: 8px;">
                    <div style="background: var(--cyan); width: ${Math.min(d.cpu, 100)}%; height: 100%;"></div>
                </div>

                <div style="display: flex; justify-content: space-between; font-size: 11px; margin-bottom: 4px;">
                    <span>Xotira (RAM):</span>
                    <strong style="color: var(--emerald);">${d.memory}%</strong>
                </div>
                <div style="background: rgba(255,255,255,0.1); height: 6px; border-radius: 3px; overflow: hidden;">
                    <div style="background: var(--emerald); width: ${Math.min(d.memory, 100)}%; height: 100%;"></div>
                </div>
            </div>

            <!-- Connected Links Section -->
            <div style="margin-bottom: 14px;">
                <div style="font-size: 11px; font-weight: 700; color: var(--text-secondary); text-transform: uppercase; margin-bottom: 6px;">
                    Ulangan aloqa liniyalari (${connectedEdges.length}):
                </div>
                ${linksListHtml}
            </div>

            <!-- Node Control Actions -->
            <div style="display: flex; flex-direction: column; gap: 8px; margin-top: auto;">
                <div style="display: flex; gap: 6px;">
                    <button class="btn btn-sm btn-outline" style="flex: 1;" onclick="startConnectFromNode('${d.id}')">🔗 Bog'lash</button>
                    <button class="btn btn-sm btn-outline" style="flex: 1;" onclick="openEditNodeModal('${d.id}')">✏ Tahrirlash</button>
                </div>
                <div style="display: flex; gap: 6px;">
                    <button class="btn btn-sm btn-outline" style="flex: 1;" onclick="openPortsModal('${d.id}')" title="Interfeys portlari holati va hisoblagichlari">🔌 Portlar</button>
                    <button class="btn btn-sm btn-outline" style="flex: 1;" onclick="openIPConfigModal('${d.id}')" title="IP, maska va shlyuzni sozlash">🌐 IP Shlyuz</button>
                </div>
                <button class="btn btn-sm btn-warning" onclick="handleRestartDeviceDirect('${d.id}', '${d.name.replace(/'/g, "\\'")}')" title="Qurilmani dasturiy qayta yuklash">
                    🔄 Qayta yuklash (Restart)
                </button>
                <button class="btn btn-sm btn-danger" onclick="handleDeleteNode('${d.id}', '${d.name.replace(/'/g, "\\'")}')">🗑 Tugunni o'chirish</button>
            </div>
        `;
    }

    _renderEdgeInspector(edge) {
        const body = document.getElementById("topo-inspector-body");
        const title = document.getElementById("topo-inspector-title");
        const subtitle = document.getElementById("topo-inspector-subtitle");
        if (!body) return;

        const ed = edge.data();
        const srcNode = this.cy.getElementById(ed.source);
        const tgtNode = this.cy.getElementById(ed.target);
        const srcName = srcNode.length > 0 ? srcNode.data("name") : ed.source;
        const tgtName = tgtNode.length > 0 ? tgtNode.data("name") : ed.target;

        if (title) title.textContent = `Aloqa liniyasi: ${ed.id}`;
        if (subtitle) subtitle.textContent = `${srcName} ↔ ${tgtName}`;

        const statusTagClass = ed.status === "healthy" ? "status-tag-green" : (ed.status === "degraded" ? "status-tag-yellow" : "status-tag-red");

        body.innerHTML = `
            <div style="margin-bottom: 14px;">
                <div class="topo-stat-row"><span class="stat-label">Liniya ID:</span><span class="stat-val"><code>${ed.id}</code></span></div>
                <div class="topo-stat-row"><span class="stat-label">Kabel turi:</span><span class="stat-val" style="color: var(--cyan); font-weight: 700;">${ed.link_type.toUpperCase()}</span></div>
                <div class="topo-stat-row"><span class="stat-label">Holat:</span><span class="stat-val"><span class="${statusTagClass}">${ed.status.toUpperCase()}</span></span></div>
                <div class="topo-stat-row"><span class="stat-label">Tezlik (Bandwidth):</span><span class="stat-val">${(ed.bandwidth_kbps / 1000).toFixed(1)} Mbps</span></div>
                <div class="topo-stat-row"><span class="stat-label">Kechikish (Ping):</span><span class="stat-val"><code>${ed.latency_ms} ms</code></span></div>
                <div class="topo-stat-row"><span class="stat-label">Yo'qotish (Loss):</span><span class="stat-val"><code>${ed.packet_loss_pct}%</code></span></div>
            </div>

            <!-- Fast Link Condition Mutation Controls -->
            <div style="margin-bottom: 16px;">
                <div style="font-size: 11px; font-weight: 700; color: var(--text-secondary); text-transform: uppercase; margin-bottom: 8px;">
                    Kabelni boshqarish / Sabotaj:
                </div>
                <div style="display: flex; flex-direction: column; gap: 8px;">
                    <button class="btn btn-sm btn-danger" onclick="handleSetLinkStatus('${ed.id}', 'severed')">
                        ⚡ Kabelni uzish (Sever Link)
                    </button>
                    <button class="btn btn-sm btn-warning" onclick="handleSetLinkStatus('${ed.id}', 'degraded', 180.0, 30.0)">
                        🐌 Sekinlashtirish (Degrade Latency)
                    </button>
                    <button class="btn btn-sm btn-success" onclick="handleSetLinkStatus('${ed.id}', 'healthy')">
                        🛠 Tiklash (Restore Healthy)
                    </button>
                </div>
            </div>

            <!-- Remove link button -->
            <div style="margin-top: auto;">
                <button class="btn btn-sm btn-outline" style="width: 100%; color: #f87171; border-color: rgba(239,68,68,0.4);" onclick="handleDeleteLinkDirect('${ed.id}')">
                    🗑 Ulanishni butunlay o'chirish
                </button>
            </div>
        `;
    }

    _clearInspector() {
        this.selectedElement = null;
        const body = document.getElementById("topo-inspector-body");
        const title = document.getElementById("topo-inspector-title");
        const subtitle = document.getElementById("topo-inspector-subtitle");
        if (!body) return;

        if (title) title.textContent = "Laboratoriya Telemetriyasi";
        if (subtitle) subtitle.textContent = "Tafsilotlarni ko'rish yoki boshqarish uchun tugun yoki liniyani tanlang";

        body.innerHTML = `
            <div class="empty-state" style="padding: 30px 10px;">
                <div style="font-size: 28px; margin-bottom: 8px; opacity: 0.5;">📡</div>
                <div class="empty-state-title" style="font-size: 13px;">Tugun tanlanmagan</div>
                <div class="empty-state-desc" style="font-size: 11px;">Topologiyadagi istalgan router, switch, server yoki kabelni bosing.</div>
            </div>
        `;
    }

    async saveCurrentLayoutPositions() {
        if (!this.cy) return;
        const positions = [];
        this.cy.nodes().forEach(n => {
            const pos = n.position();
            positions.push({
                id: n.id(),
                pos_x: Math.round(pos.x),
                pos_y: Math.round(pos.y)
            });
        });

        try {
            await API.updateTopologyLayout(positions);
        } catch (e) {
            console.warn("Layout position save error:", e);
        }
    }

    zoomIn() {
        if (!this.cy) return;
        this.cy.zoom(this.cy.zoom() * 1.25);
    }

    zoomOut() {
        if (!this.cy) return;
        this.cy.zoom(this.cy.zoom() * 0.8);
    }

    fitScreen() {
        if (!this.cy) return;
        this.cy.fit(null, 50);
    }

    resetView() {
        if (!this.cy) return;
        this.cy.reset();
        this.cy.fit(null, 50);
    }

    autoLayout() {
        if (!this.cy) return;
        if (window.tacticalAudio) tacticalAudio.playClick();
        const layout = this.cy.layout({
            name: "cose",
            animate: true,
            animationDuration: 600,
            nodeRepulsion: 6000,
            idealEdgeLength: 120,
            padding: 50
        });
        layout.run();
        layout.on("layoutstop", () => {
            this.saveCurrentLayoutPositions();
        });
    }

    setMode(mode) {
        this.mode = mode;
        const btnSelect = document.getElementById("btn-mode-select");
        const btnConnect = document.getElementById("btn-mode-connect");

        if (mode === "connect") {
            if (btnSelect) btnSelect.classList.remove("active");
            if (btnConnect) btnConnect.classList.add("active");
            if (this.container) this.container.style.cursor = "crosshair";
            if (window.showToast) showToast("Bog'lash rejimi: 1-tugunni, so'ngra 2-tugunni bosing");
        } else {
            if (btnSelect) btnSelect.classList.add("active");
            if (btnConnect) btnConnect.classList.remove("active");
            if (this.container) this.container.style.cursor = "default";
            if (this.connectSourceNode) {
                this.connectSourceNode.removeClass("connect-source");
                this.connectSourceNode = null;
            }
        }
    }

    applyTheme() {
        if (!this.cy) return;
        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        this.cy.style(this.getCytoscapeStyles(isLight));
    }
}

// Global Laboratory Singleton
let cyLabInstance = null;

function initNetworkTopologyLaboratory() {
    if (!cyLabInstance) {
        cyLabInstance = new NetworkTopologyLaboratory("cy-topology-container");
    }
    return cyLabInstance;
}

// -------------------------------------------------------------
// Drag & Drop Virtual Devices from Laboratory Palette
// -------------------------------------------------------------
function handleDeviceDragStart(event, deviceType) {
    event.dataTransfer.setData("text/plain", deviceType);
    event.dataTransfer.effectAllowed = "copy";
    if (window.tacticalAudio) tacticalAudio.playClick();
}

function handleDeviceDragOver(event) {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
}

async function handleDeviceDrop(event) {
    event.preventDefault();
    const deviceType = event.dataTransfer.getData("text/plain");
    if (!deviceType || !cyLabInstance || !cyLabInstance.cy) return;

    const container = document.getElementById("cy-topology-container");
    if (!container) return;

    const rect = container.getBoundingClientRect();
    const pan = cyLabInstance.cy.pan();
    const zoom = cyLabInstance.cy.zoom();

    const modelX = Math.round((event.clientX - rect.left - pan.x) / zoom);
    const modelY = Math.round((event.clientY - rect.top - pan.y) / zoom);

    await spawnVirtualDeviceNode(deviceType, modelX, modelY);
}

async function quickAddDevice(deviceType) {
    if (!cyLabInstance || !cyLabInstance.cy) return;
    if (window.tacticalAudio) tacticalAudio.playClick();

    // Spawn near center of current viewport
    const container = document.getElementById("cy-topology-container");
    const rect = container ? container.getBoundingClientRect() : { width: 800, height: 500 };
    const pan = cyLabInstance.cy.pan();
    const zoom = cyLabInstance.cy.zoom();

    const modelX = Math.round((rect.width / 2 - pan.x) / zoom + (Math.random() * 80 - 40));
    const modelY = Math.round((rect.height / 2 - pan.y) / zoom + (Math.random() * 80 - 40));

    await spawnVirtualDeviceNode(deviceType, modelX, modelY);
}

async function spawnVirtualDeviceNode(deviceType, posX, posY) {
    const defaultNames = {
        "router": "Industrial Core Router",
        "switch": "Managed Field Switch",
        "server": "SCADA Host Server",
        "pc": "Dispatcher Workstation",
        "access_point": "Wireless OT Access Point"
    };

    const typePrefixes = {
        "router": "RTR",
        "switch": "SW",
        "server": "SRV",
        "pc": "PC",
        "access_point": "AP"
    };

    const prefix = typePrefixes[deviceType] || "DEV";
    const rndNum = Math.floor(Math.random() * 900) + 100;
    const name = `${defaultNames[deviceType] || deviceType} #${rndNum}`;
    const rndOctet = Math.floor(Math.random() * 200) + 10;
    const ip = `10.0.${Math.floor(Math.random() * 5) + 1}.${rndOctet}`;

    try {
        const res = await API.createNetworkNode({
            name: name,
            node_type: deviceType,
            ip_address: ip,
            pos_x: posX,
            pos_y: posY,
            status: "online"
        });

        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`Yangi ${deviceType.toUpperCase()} qo'shildi: ${name}`);

        // Refresh topology data
        if (window.loadNetworkTopology) {
            await window.loadNetworkTopology();
        }
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
        if (window.tacticalAudio) tacticalAudio.playWarningBeep();
    }
}

// -------------------------------------------------------------
// Interactive Tool Modes & Viewport HUD Exports
// -------------------------------------------------------------
function setTopologyMode(mode) {
    if (cyLabInstance) {
        cyLabInstance.setMode(mode);
    }
}

function cyZoomIn() {
    if (cyLabInstance) cyLabInstance.zoomIn();
}

function cyZoomOut() {
    if (cyLabInstance) cyLabInstance.zoomOut();
}

function cyFitScreen() {
    if (cyLabInstance) cyLabInstance.fitScreen();
}

function cyResetView() {
    if (cyLabInstance) cyLabInstance.resetView();
}

function cyAutoLayout() {
    if (cyLabInstance) cyLabInstance.autoLayout();
}

// -------------------------------------------------------------
// Node & Link Management Handlers
// -------------------------------------------------------------
function startConnectFromNode(nodeId) {
    if (!cyLabInstance || !cyLabInstance.cy) return;
    const node = cyLabInstance.cy.getElementById(nodeId);
    if (!node || node.length === 0) return;

    setTopologyMode("connect");
    cyLabInstance.connectSourceNode = node;
    node.addClass("connect-source");
    if (window.showToast) showToast(`Manba: ${node.data("name")}. Endi nishon tugunni bosing.`);
}

function openCreateLinkModal(sourceId, targetId = null) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const modal = document.getElementById("modal-topo-create-link");
    const srcInput = document.getElementById("topo-link-src-name");
    const srcHidden = document.getElementById("topo-link-src-id");
    const targetSelect = document.getElementById("topo-link-target-id");
    const err = document.getElementById("topo-link-error");
    if (err) err.style.display = "none";

    if (!cyLabInstance || !cyLabInstance.cy) return;
    const srcNode = cyLabInstance.cy.getElementById(sourceId);
    const srcName = srcNode.length > 0 ? srcNode.data("name") : sourceId;

    if (srcInput) srcInput.value = `${srcName} (${sourceId})`;
    if (srcHidden) srcHidden.value = sourceId;

    // Populate targets dropdown
    if (targetSelect) {
        targetSelect.innerHTML = "";
        cyLabInstance.cy.nodes().forEach(n => {
            if (n.id() !== sourceId) {
                const opt = document.createElement("option");
                opt.value = n.id();
                opt.textContent = `${n.data("name")} [${n.data("ip")}]`;
                if (targetId && n.id() === targetId) {
                    opt.selected = true;
                }
                targetSelect.appendChild(opt);
            }
        });
    }

    if (modal) modal.classList.add("open");
}

async function handleCreateLinkSubmit(event) {
    if (event) event.preventDefault();
    const srcId = document.getElementById("topo-link-src-id").value;
    const targetId = document.getElementById("topo-link-target-id").value;
    const linkType = document.getElementById("topo-link-type").value;
    const status = document.getElementById("topo-link-status").value;
    const err = document.getElementById("topo-link-error");
    const btn = document.getElementById("btn-submit-create-link");

    if (btn) btn.disabled = true;
    try {
        const bandwidth = linkType === "fiber" ? 100000.0 : (linkType === "ethernet" ? 10000.0 : 54000.0);
        const latency = linkType === "fiber" ? 1.2 : (linkType === "ethernet" ? 5.0 : 40.0);

        await API.createNetworkLink({
            source_node_id: srcId,
            target_node_id: targetId,
            link_type: linkType,
            bandwidth_kbps: bandwidth,
            latency_ms: latency,
            status: status
        });

        if (window.closeAuthModal) closeAuthModal("modal-topo-create-link");
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast("Virtual aloqa liniyasi muvaffaqiyatli yaratildi");
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (err) {
            err.textContent = e.message;
            err.style.display = "block";
        }
        if (window.tacticalAudio) tacticalAudio.playWarningBeep();
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function handleDeleteLinkDirect(linkId) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    if (!confirm(`Aloqa liniyasini (${linkId}) butunlay o'chirmoqchimisiz?`)) return;

    try {
        await API.deleteNetworkLink(linkId);
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`Aloqa liniyasi '${linkId}' o'chirildi`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

async function handleSetLinkStatus(linkId, status, latencyMs = null, packetLossPct = null) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    try {
        await API.setLinkStatus(linkId, status, latencyMs, packetLossPct);
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`Liniya holati '${status.toUpperCase()}' ga o'zgartirildi`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

async function handleDeleteNode(nodeId, name) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    if (!confirm(`Haqiqatan ham '${name}' (${nodeId}) tugunini va barcha bog'langan aloqalarini o'chirmoqchimisiz?`)) return;

    try {
        await API.deleteNetworkNode(nodeId);
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`Tugun '${nodeId}' o'chirildi`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

function openEditNodeModal(nodeId) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const modal = document.getElementById("modal-topo-edit-node");
    const idInput = document.getElementById("topo-edit-node-id");
    const nameInput = document.getElementById("topo-edit-node-name");
    const typeSelect = document.getElementById("topo-edit-node-type");
    const ipInput = document.getElementById("topo-edit-node-ip");
    const macInput = document.getElementById("topo-edit-node-mac");
    const statusSelect = document.getElementById("topo-edit-node-status");
    const err = document.getElementById("topo-edit-node-error");
    if (err) err.style.display = "none";

    if (!cyLabInstance || !cyLabInstance.cy) return;
    const node = cyLabInstance.cy.getElementById(nodeId);
    if (!node || node.length === 0) return;

    const d = node.data();
    if (idInput) idInput.value = d.id;
    if (nameInput) nameInput.value = d.name;
    if (typeSelect) typeSelect.value = d.type;
    if (ipInput) ipInput.value = d.ip;
    if (macInput) macInput.value = d.mac;
    if (statusSelect) statusSelect.value = d.status;

    if (modal) modal.classList.add("open");
}

async function handleEditNodeSubmit(event) {
    if (event) event.preventDefault();
    const nodeId = document.getElementById("topo-edit-node-id").value;
    const name = document.getElementById("topo-edit-node-name").value.trim();
    const nodeType = document.getElementById("topo-edit-node-type").value;
    const ip = document.getElementById("topo-edit-node-ip").value.trim();
    const mac = document.getElementById("topo-edit-node-mac").value.trim();
    const status = document.getElementById("topo-edit-node-status").value;
    const err = document.getElementById("topo-edit-node-error");

    try {
        await API.updateNetworkNode(nodeId, {
            name: name,
            node_type: nodeType,
            ip_address: ip,
            mac_address: mac,
            status: status
        });

        if (window.closeAuthModal) closeAuthModal("modal-topo-edit-node");
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`Tugun '${name}' yangilandi`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (err) {
            err.textContent = e.message;
            err.style.display = "block";
        }
    }
}

// -------------------------------------------------------------
// Topologies & Presets Persistence (Save / Load Modals)
// -------------------------------------------------------------
function openSaveTopologyModal() {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const modal = document.getElementById("modal-topo-save-preset");
    const nameInput = document.getElementById("topo-preset-name");
    const descInput = document.getElementById("topo-preset-desc");
    const err = document.getElementById("topo-save-error");
    if (err) err.style.display = "none";
    if (nameInput) nameInput.value = `SCADA Topology ${new Date().toLocaleDateString()}`;
    if (descInput) descInput.value = "";
    if (modal) modal.classList.add("open");
}

async function handleSavePresetSubmit(event) {
    if (event) event.preventDefault();
    const name = document.getElementById("topo-preset-name").value.trim();
    const desc = document.getElementById("topo-preset-desc").value.trim();
    const err = document.getElementById("topo-save-error");
    const btn = document.getElementById("btn-submit-save-preset");

    if (btn) btn.disabled = true;
    try {
        await API.saveTopologyPreset({
            name: name,
            description: desc
        });

        if (window.closeAuthModal) closeAuthModal("modal-topo-save-preset");
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`Topologiya '${name}' muvaffaqiyatli saqlandi!`);
    } catch (e) {
        if (err) {
            err.textContent = e.message;
            err.style.display = "block";
        }
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function openTopologyPresetsModal() {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const modal = document.getElementById("modal-topo-load-presets");
    const listContainer = document.getElementById("topo-presets-list");
    const err = document.getElementById("topo-load-error");
    if (err) err.style.display = "none";

    if (listContainer) {
        listContainer.innerHTML = `<div class="loading-container"><div class="loading-spinner"></div><span>Shablonlar yuklanmoqda...</span></div>`;
    }
    if (modal) modal.classList.add("open");

    try {
        const data = await API.getTopologyPresets();
        if (!listContainer) return;
        listContainer.innerHTML = "";

        if (!data.presets || data.presets.length === 0) {
            listContainer.innerHTML = `<div class="empty-state" style="padding: 20px;"><div class="empty-state-title">Shablonlar mavjud emas</div></div>`;
            return;
        }

        data.presets.forEach(p => {
            const card = document.createElement("div");
            card.style.cssText = "background: var(--bg-card); border: 1px solid var(--border-color); border-radius: 4px; padding: 12px; display: flex; justify-content: space-between; align-items: center;";
            card.innerHTML = `
                <div>
                    <div style="font-weight: 700; color: var(--cyan); font-family: 'JetBrains Mono', monospace; font-size: 13px;">${p.name}</div>
                    <div style="font-size: 11px; color: var(--text-muted); margin-top: 2px;">${p.description || '--'}</div>
                    <div style="font-size: 10px; color: var(--text-muted); font-family: monospace; margin-top: 4px;">Yaratilgan: ${p.created_at ? new Date(p.created_at).toLocaleDateString() : '--'}</div>
                </div>
                <div>
                    <button class="btn btn-sm btn-primary" onclick="loadSelectedPreset('${p.id}', '${p.name.replace(/'/g, "\\'")}')">Yuklash ⤓</button>
                </div>
            `;
            listContainer.appendChild(card);
        });
    } catch (e) {
        if (listContainer) listContainer.innerHTML = `<div class="error-banner">${e.message}</div>`;
    }
}

async function loadSelectedPreset(presetId, presetName) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    try {
        await API.loadTopologyPreset(presetId);
        if (window.closeAuthModal) closeAuthModal("modal-topo-load-presets");
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`'${presetName}' topologiyasi yuklandi`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Yuklashda xatolik: ${e.message}`);
    }
}

async function handleRepairAllLinks() {
    if (window.tacticalAudio) tacticalAudio.playClick();
    try {
        await API.repairAllNetworkLinks();
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast("Barcha aloqa liniyalari sog'lom holatga keltirildi");
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

// Window Global Exports for HTML inline onclick
window.initNetworkTopologyLaboratory = initNetworkTopologyLaboratory;
window.handleDeviceDragStart = handleDeviceDragStart;
window.handleDeviceDragOver = handleDeviceDragOver;
window.handleDeviceDrop = handleDeviceDrop;
window.quickAddDevice = quickAddDevice;
window.setTopologyMode = setTopologyMode;
window.cyZoomIn = cyZoomIn;
window.cyZoomOut = cyZoomOut;
window.cyFitScreen = cyFitScreen;
window.cyResetView = cyResetView;
window.cyAutoLayout = cyAutoLayout;
window.startConnectFromNode = startConnectFromNode;
window.openCreateLinkModal = openCreateLinkModal;
window.handleCreateLinkSubmit = handleCreateLinkSubmit;
window.handleDeleteLinkDirect = handleDeleteLinkDirect;
window.handleSetLinkStatus = handleSetLinkStatus;
window.handleDeleteNode = handleDeleteNode;
window.openEditNodeModal = openEditNodeModal;
window.handleEditNodeSubmit = handleEditNodeSubmit;
window.openSaveTopologyModal = openSaveTopologyModal;
window.handleSavePresetSubmit = handleSavePresetSubmit;
window.openTopologyPresetsModal = openTopologyPresetsModal;
window.loadSelectedPreset = loadSelectedPreset;
window.handleRepairAllLinks = handleRepairAllLinks;

// ============================================================================
// Software-Only Network Simulation Engine Frontend Controller
// Pure software packet-routing, ping simulation, scenarios, and event logs
// ============================================================================

function switchSimSubTab(tabName) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const tabs = ["ping", "scenarios", "events", "subnet"];
    tabs.forEach(t => {
        const btn = document.getElementById(`tab-btn-${t}`);
        const pane = document.getElementById(`sim-tab-content-${t}`);
        if (btn) btn.classList.toggle("active", t === tabName);
        if (pane) pane.classList.toggle("active", t === tabName);
    });

    if (tabName === "scenarios") {
        loadSimulationScenarios();
    } else if (tabName === "events") {
        loadSimulationEvents();
    } else if (tabName === "subnet") {
        if (window.loadSubnetModuleView) window.loadSubnetModuleView();
    }
}

function populateSimulationEndpoints(nodes) {
    const srcSel = document.getElementById("sim-ping-source");
    const tgtSel = document.getElementById("sim-ping-target");
    if (!srcSel || !tgtSel) return;

    const currentSrc = srcSel.value;
    const currentTgt = tgtSel.value;

    const options = (nodes || []).map(n => {
        const ip = n.ip_address || "0.0.0.0";
        return `<option value="${n.id}">${n.name} [${ip}]</option>`;
    }).join("");

    srcSel.innerHTML = options;
    tgtSel.innerHTML = options;

    if (currentSrc && srcSel.querySelector(`option[value="${currentSrc}"]`)) {
        srcSel.value = currentSrc;
    } else if (nodes.length > 0) {
        srcSel.value = nodes[0].id;
    }

    if (currentTgt && tgtSel.querySelector(`option[value="${currentTgt}"]`)) {
        tgtSel.value = currentTgt;
    } else if (nodes.length > 1) {
        tgtSel.value = nodes[1].id;
    }
}

async function handleRunPingSimulation() {
    const src = document.getElementById("sim-ping-source")?.value;
    const tgt = document.getElementById("sim-ping-target")?.value;
    const count = parseInt(document.getElementById("sim-ping-count")?.value || "4", 10);
    const size = parseInt(document.getElementById("sim-ping-size")?.value || "64", 10);
    const term = document.getElementById("sim-ping-terminal");
    const hopDiv = document.getElementById("sim-hop-diagram");
    const btn = document.getElementById("btn-run-ping");

    if (!src || !tgt) {
        if (window.showToast) showToast("Manba va mo'ljal tugunlarni tanlang.");
        return;
    }

    if (window.tacticalAudio) tacticalAudio.playClick();
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<i class="fas fa-spinner fa-spin"></i> Yuborilmoqda...`;
    }

    if (term) {
        term.textContent += `\n\n>> Executing simulated ping sequence from ${src} to ${tgt} (${count} packets, ${size} bytes)...\n`;
        term.scrollTop = term.scrollHeight;
    }

    try {
        const res = await API.simulatePing({
            source_node_id: src,
            target_node_id: tgt,
            packet_count: count,
            packet_size_bytes: size
        });

        if (term) {
            term.textContent += "\n" + res.terminal_output + "\n";
            term.scrollTop = term.scrollHeight;
        }

        // Render hop route pills
        if (hopDiv && res.hops && res.hops.length > 0) {
            hopDiv.innerHTML = res.hops.map((h, i) => {
                const isLast = i === res.hops.length - 1;
                return `
                    <span class="sim-hop-pill">${h.node_id}</span>
                    ${!isLast ? `<span class="sim-hop-arrow">➔ (${h.hop_latency_ms || 1.2}ms) ➔</span>` : ""}
                `;
            }).join("");
        }

        if (res.packet_loss_pct === 0) {
            if (window.tacticalAudio) tacticalAudio.playSuccess();
        } else {
            if (window.tacticalAudio) tacticalAudio.playAlert();
        }

        if (window.showToast) {
            showToast(`Simulyatsiya yakunlandi: ${res.packets_received}/${res.packets_transmitted} paket yetkazildi (${res.packet_loss_pct}% yo'qotish)`);
        }
    } catch (e) {
        if (term) {
            term.textContent += `\n[ERROR] Ping simulation failed: ${e.message}\n`;
            term.scrollTop = term.scrollHeight;
        }
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = `<i class="fas fa-play"></i> Ping yuborish`;
        }
    }
}

async function handleRunTracerouteSimulation() {
    const src = document.getElementById("sim-ping-source")?.value;
    const tgt = document.getElementById("sim-ping-target")?.value;
    const term = document.getElementById("sim-ping-terminal");
    const hopDiv = document.getElementById("sim-hop-diagram");
    const btn = document.getElementById("btn-run-traceroute");

    if (!src || !tgt) {
        if (window.showToast) showToast("Manba va mo'ljal tugunlarni tanlang.");
        return;
    }

    if (window.tacticalAudio) tacticalAudio.playClick();
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<i class="fas fa-spinner fa-spin"></i> Marshrut...`;
    }

    try {
        const res = await API.simulateTraceroute({
            source_node_id: src,
            target_node_id: tgt,
            max_hops: 15
        });

        if (term) {
            term.textContent += "\n\n" + res.terminal_output + "\n";
            term.scrollTop = term.scrollHeight;
        }

        if (hopDiv && res.hops && res.hops.length > 0) {
            hopDiv.innerHTML = res.hops.map((h, i) => {
                const isLast = i === res.hops.length - 1;
                return `
                    <span class="sim-hop-pill">${h.node_name} [${h.ip_address}]</span>
                    ${!isLast ? `<span class="sim-hop-arrow">➔ (${h.rtt_ms}ms) ➔</span>` : ""}
                `;
            }).join("");
        }

        if (window.tacticalAudio) tacticalAudio.playSuccess();
    } catch (e) {
        if (term) {
            term.textContent += `\n[ERROR] Traceroute failed: ${e.message}\n`;
            term.scrollTop = term.scrollHeight;
        }
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = `<i class="fas fa-route"></i> Traceroute`;
        }
    }
}

function clearPingTerminal() {
    const term = document.getElementById("sim-ping-terminal");
    if (term) {
        term.textContent = "NETWATER Virtual Network Simulation Engine [Terminal Cleared]\nReady for commands.\n";
    }
}

async function loadSimulationScenarios() {
    const container = document.getElementById("sim-scenarios-grid");
    if (!container) return;

    try {
        const scenarios = await API.getFailureScenarios();
        container.innerHTML = scenarios.map(s => {
            const isHeal = s.id === "scenario_heal_all";
            const btnClass = isHeal ? "btn-success" : (s.severity === "critical" ? "btn-danger" : "btn-warning");
            const btnText = isHeal ? "Tiklash (Restore)" : "Ishga tushirish (Inject)";
            const iconColor = isHeal ? "var(--emerald)" : (s.severity === "critical" ? "var(--rose)" : "var(--amber)");

            return `
                <div class="scenario-card">
                    <div>
                        <div class="scenario-card-header">
                            <div class="scenario-card-icon" style="color: ${iconColor};">
                                <i class="fas ${s.icon || 'fa-exclamation-triangle'}"></i>
                            </div>
                            <div>
                                <div class="scenario-card-title">${s.title_uz || s.title}</div>
                                <span class="status-tag ${isHeal ? 'status-tag-green' : (s.severity === 'critical' ? 'status-tag-red' : 'status-tag-yellow')}" style="font-size: 9px; margin-top: 2px;">
                                    ${s.severity.toUpperCase()}
                                </span>
                            </div>
                        </div>
                        <div class="scenario-card-desc">${s.description_uz || s.description}</div>
                    </div>
                    <div style="margin-top: 8px;">
                        <button class="btn btn-sm ${btnClass}" style="width: 100%;" onclick="handleExecuteScenarioDirect('${s.id}')">
                            <i class="fas ${isHeal ? 'fa-shield-alt' : 'fa-bolt'}"></i> ${btnText}
                        </button>
                    </div>
                </div>
            `;
        }).join("");
    } catch (e) {
        container.innerHTML = `<div class="error-banner">${e.message}</div>`;
    }
}

async function handleExecuteScenarioDirect(scenarioId) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    try {
        const res = await API.executeFailureScenario(scenarioId);
        if (scenarioId === "scenario_heal_all") {
            if (window.tacticalAudio) tacticalAudio.playSuccess();
        } else {
            if (window.tacticalAudio) tacticalAudio.playAlert();
        }
        if (window.showToast) showToast(res.summary);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Stsenariy xatoligi: ${e.message}`);
    }
}

async function loadSimulationEvents() {
    const tbody = document.getElementById("sim-events-tbody");
    if (!tbody) return;

    const severity = document.getElementById("sim-event-severity")?.value || "";
    const search = document.getElementById("sim-event-search")?.value || "";

    try {
        const events = await API.getNetworkEvents({ severity, search, limit: 30 });
        if (!events || events.length === 0) {
            tbody.innerHTML = `<tr><td colspan="6" class="text-muted" style="text-align: center; padding: 20px;">Tarmoq hodisalari qaydlari topilmadi.</td></tr>`;
            return;
        }

        tbody.innerHTML = events.map(e => {
            const sevClass = e.severity === "critical" ? "status-tag-red" : (e.severity === "error" ? "status-tag-red" : (e.severity === "warning" ? "status-tag-yellow" : "status-tag-green"));
            const timeStr = new Date(e.timestamp).toLocaleTimeString();
            return `
                <tr>
                    <td style="font-family: monospace; font-size: 11px;">${timeStr}</td>
                    <td><span class="${sevClass}" style="font-size: 9px;">${e.severity.toUpperCase()}</span></td>
                    <td><code>${e.event_type}</code></td>
                    <td>${e.source_node_id || '--'}</td>
                    <td style="font-size: 11.5px;">${e.message_uz || e.message}</td>
                    <td><span class="status-tag status-tag-cyan" style="font-size: 8px;">SIMULATED</span></td>
                </tr>
            `;
        }).join("");
    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="6" class="error-banner">${e.message}</td></tr>`;
    }
}

async function handleRestartDeviceDirect(nodeId, nodeName) {
    if (!confirm(`Qurilma '${nodeName || nodeId}' dasturiy ravishda qayta yuklansinmi? (6 soniya tarmoqdan uziladi)`)) return;
    if (window.tacticalAudio) tacticalAudio.playClick();

    try {
        const res = await API.restartDeviceSimulation(nodeId, 6);
        if (window.showToast) showToast(`'${nodeId}' qayta yuklanmoqda... (6s kutish)`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

async function openPortsModal(nodeId) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const title = document.getElementById("topo-ports-modal-title");
    const sub = document.getElementById("topo-ports-modal-subtitle");
    const tbody = document.getElementById("topo-ports-tbody");

    if (title) title.textContent = `Virtual Portlar: ${nodeId}`;
    if (sub) sub.textContent = `Qurilma ID: ${nodeId} | Dasturiy interfeyslar`;
    if (tbody) tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; padding: 20px;">Yuklanmoqda...</td></tr>`;

    if (window.openAuthModal) openAuthModal("modal-topo-ports");

    try {
        const res = await API.getNodePorts(nodeId);
        const ports = res.ports || [];
        if (ports.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-muted" style="text-align: center;">Portlar mavjud emas</td></tr>`;
            return;
        }

        tbody.innerHTML = ports.map(p => {
            const isAdminUp = p.admin_state === "up";
            const isOperUp = p.oper_state === "up";
            const adminTag = isAdminUp ? `<span class="status-tag-green">UP</span>` : `<span class="status-tag-red">DOWN</span>`;
            const operTag = isOperUp ? `<span class="status-tag-green">UP</span>` : `<span class="status-tag-red">DOWN</span>`;
            const toggleBtnText = isAdminUp ? "O'chirish (Down)" : "Yoqish (Up)";
            const toggleBtnClass = isAdminUp ? "btn-danger" : "btn-success";

            return `
                <tr>
                    <td><strong>${p.port_id}</strong></td>
                    <td><code style="font-size: 10px;">${p.mac_address}</code></td>
                    <td>${(p.speed_mbps / 1000).toFixed(1)} Gbps</td>
                    <td>${adminTag}</td>
                    <td>${operTag}</td>
                    <td><span style="color: var(--cyan); font-family: monospace;">TX: ${p.tx_packets} / RX: ${p.rx_packets}</span></td>
                    <td>
                        <button class="btn btn-xs ${toggleBtnClass}" onclick="handleTogglePortDirect('${nodeId}', '${p.port_id}', '${isAdminUp ? 'down' : 'up'}')">
                            ${toggleBtnText}
                        </button>
                    </td>
                </tr>
            `;
        }).join("");
    } catch (e) {
        if (tbody) tbody.innerHTML = `<tr><td colspan="7" class="error-banner">${e.message}</td></tr>`;
    }
}

async function handleTogglePortDirect(nodeId, portId, targetState) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    try {
        await API.togglePortState(nodeId, portId, targetState);
        if (window.showToast) showToast(`Port ${portId} ${targetState.toUpperCase()} qilindi`);
        await openPortsModal(nodeId);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

function openIPConfigModal(nodeId) {
    if (window.tacticalAudio) tacticalAudio.playClick();
    const nodeInput = document.getElementById("topo-ip-node-id");
    const ipInput = document.getElementById("topo-ip-address");
    const subnetInput = document.getElementById("topo-ip-subnet");
    const gwInput = document.getElementById("topo-ip-gateway");
    const sub = document.getElementById("topo-ip-modal-subtitle");

    if (nodeInput) nodeInput.value = nodeId;
    if (sub) sub.textContent = `Tugun ID: ${nodeId}`;

    if (window.netTopologyLab && window.netTopologyLab.nodes) {
        const found = window.netTopologyLab.nodes.find(n => n.id === nodeId);
        if (found) {
            if (ipInput) ipInput.value = found.ip_address || "10.0.1.10";
            if (subnetInput) subnetInput.value = found.subnet_mask || "255.255.255.0";
            if (gwInput) gwInput.value = found.gateway_ip || "10.0.0.1";
        }
    }

    if (window.openAuthModal) openAuthModal("modal-topo-ip-config");
}

async function handleIPConfigSubmit(event) {
    event.preventDefault();
    const nodeId = document.getElementById("topo-ip-node-id")?.value;
    const ip = document.getElementById("topo-ip-address")?.value;
    const mask = document.getElementById("topo-ip-subnet")?.value;
    const gw = document.getElementById("topo-ip-gateway")?.value;

    if (!nodeId || !ip) return;
    if (window.tacticalAudio) tacticalAudio.playClick();

    try {
        await API.updateNodeIPConfig(nodeId, {
            ip_address: ip,
            subnet_mask: mask,
            gateway_ip: gw
        });
        if (window.closeAuthModal) closeAuthModal("modal-topo-ip-config");
        if (window.tacticalAudio) tacticalAudio.playSuccess();
        if (window.showToast) showToast(`'${nodeId}' IP marshrutlash konfiguratsiyasi saqlandi`);
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
    } catch (e) {
        if (window.showToast) showToast(`Xatolik: ${e.message}`);
    }
}

// Window Global Exports for Simulation Engine
window.switchSimSubTab = switchSimSubTab;
window.populateSimulationEndpoints = populateSimulationEndpoints;
window.handleRunPingSimulation = handleRunPingSimulation;
window.handleRunTracerouteSimulation = handleRunTracerouteSimulation;
window.clearPingTerminal = clearPingTerminal;
window.loadSimulationScenarios = loadSimulationScenarios;
window.handleExecuteScenarioDirect = handleExecuteScenarioDirect;
window.loadSimulationEvents = loadSimulationEvents;
window.handleRestartDeviceDirect = handleRestartDeviceDirect;
window.openPortsModal = openPortsModal;
window.handleTogglePortDirect = handleTogglePortDirect;
window.openIPConfigModal = openIPConfigModal;
window.handleIPConfigSubmit = handleIPConfigSubmit;
