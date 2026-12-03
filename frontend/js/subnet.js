/**
 * NETWATER - Professional IP & Subnet Calculation, Division, VLAN, and DHCP Module
 * Fully integrated into the Network Simulator Workbench.
 */

let currentCalculatedSubnet = null;

// ============================================================================
// Initialization & Tab Management
// ============================================================================

function initSubnetModule() {
    populateCidrDropdown();
    // Default calculate on load
    runSubnetCalculation("10.0.1.0/24");
    loadVlansTable();
    loadDhcpPoolsAndLeases();
}

function loadSubnetModuleView() {
    if (!currentCalculatedSubnet) {
        runSubnetCalculation();
    }
    loadVlansTable();
    loadDhcpPoolsAndLeases();
}

function populateCidrDropdown() {
    const sel = document.getElementById("subnet-calc-prefix");
    if (!sel) return;

    const cidrPresets = [
        { prefix: 8, mask: "255.0.0.0", hosts: "16,777,214", desc: "Class A Large Net" },
        { prefix: 16, mask: "255.255.0.0", hosts: "65,534", desc: "Class B Campus" },
        { prefix: 20, mask: "255.255.240.0", hosts: "4,094", desc: "OT District Backbone" },
        { prefix: 22, mask: "255.255.252.0", hosts: "1,022", desc: "DMA Regional Cluster" },
        { prefix: 23, mask: "255.255.254.0", hosts: "510", desc: "Dual C Block" },
        { prefix: 24, mask: "255.255.255.0", hosts: "254", desc: "Standard LAN / OT Segment" },
        { prefix: 25, mask: "255.255.255.128", hosts: "126", desc: "Half C Segment" },
        { prefix: 26, mask: "255.255.255.192", hosts: "62", desc: "Quarter C Segment" },
        { prefix: 27, mask: "255.255.255.224", hosts: "30", desc: "RTU / PLC Workgroup" },
        { prefix: 28, mask: "255.255.255.240", hosts: "14", desc: "Small Station LAN" },
        { prefix: 29, mask: "255.255.255.248", hosts: "6", desc: "Redundant Cluster" },
        { prefix: 30, mask: "255.255.255.252", hosts: "2", desc: "Traditional P2P Link" },
        { prefix: 31, mask: "255.255.255.254", hosts: "2", desc: "RFC 3021 Modern P2P Link" },
        { prefix: 32, mask: "255.255.255.255", hosts: "1", desc: "Single Host Route (/32)" }
    ];

    sel.innerHTML = cidrPresets.map(c => `
        <option value="${c.prefix}" ${c.prefix === 24 ? "selected" : ""}>
            /${c.prefix} — ${c.mask} (${c.hosts} hosts, ${c.desc})
        </option>
    `).join("");
}

// ============================================================================
// 1. Interactive IP & Subnet Calculator
// ============================================================================

async function runSubnetCalculation(customInput = null) {
    const ipInput = document.getElementById("subnet-calc-ip");
    const prefixInput = document.getElementById("subnet-calc-prefix");
    const errBox = document.getElementById("subnet-calc-error");

    if (errBox) errBox.style.display = "none";

    let rawIp = customInput || (ipInput ? ipInput.value.trim() : "10.0.1.0/24");
    if (!rawIp) rawIp = "10.0.1.0";

    let prefix = prefixInput ? prefixInput.value : "24";

    // If input contains '/', extract prefix
    if (rawIp.includes("/")) {
        const parts = rawIp.split("/");
        rawIp = parts[0];
        prefix = parts[1];
        if (prefixInput) prefixInput.value = prefix;
    }

    try {
        const data = await API.calculateSubnet(rawIp, prefix);
        currentCalculatedSubnet = data;
        renderSubnetCalculationResults(data);
        if (ipInput) ipInput.value = data.input_ip;
        if (prefixInput) prefixInput.value = data.cidr_prefix;
    } catch (e) {
        if (errBox) {
            errBox.textContent = `Xatolik: ${e.message}`;
            errBox.style.display = "block";
        }
    }
}

function renderSubnetCalculationResults(data) {
    // Populate KPIs
    const setVal = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val ?? "--";
    };

    setVal("sub-kpi-net", `${data.network_address}/${data.cidr_prefix}`);
    setVal("sub-kpi-broadcast", data.broadcast_address);
    setVal("sub-kpi-mask", data.subnet_mask);
    setVal("sub-kpi-wildcard", data.wildcard_mask);
    setVal("sub-kpi-range", data.usable_range);
    setVal("sub-kpi-hosts", Number(data.usable_hosts).toLocaleString());
    setVal("sub-kpi-total", Number(data.total_addresses).toLocaleString());

    // Classification badge
    const scopeEl = document.getElementById("sub-kpi-scope");
    if (scopeEl) {
        const cls = data.classification || {};
        const isPriv = cls.is_private ? `<span class="badge badge-warning" style="margin-left:4px;">Private</span>` : `<span class="badge badge-info" style="margin-left:4px;">Public</span>`;
        scopeEl.innerHTML = `<strong>Class ${cls.ip_class || "?"}</strong> &bull; ${cls.scope || "Internet"} ${isPriv}`;
    }

    // Binary bit breakdown
    renderBinaryBits(data);
}

function renderBinaryBits(data) {
    const box = document.getElementById("subnet-binary-breakdown");
    if (!box) return;

    const prefix = data.cidr_prefix;
    const ipBinRaw = (data.ip_binary || "").replace(/\./g, "");
    const maskBinRaw = (data.mask_binary || "").replace(/\./g, "");
    const wildBinRaw = (data.wildcard_binary || "").replace(/\./g, "");

    function formatBits(binStr, isMask = false) {
        let html = "";
        for (let i = 0; i < 32; i++) {
            if (i > 0 && i % 8 === 0) {
                html += `<span class="bit-dot">.</span>`;
            }
            const bit = binStr[i] || "0";
            const isNetBit = i < prefix;
            const cls = isNetBit ? "bit-net" : "bit-host";
            html += `<span class="${cls}">${bit}</span>`;
        }
        return html;
    }

    box.innerHTML = `
        <div class="binary-line">
            <span class="binary-title">IP Manzili:</span>
            <div class="binary-bits">${formatBits(ipBinRaw)}</div>
        </div>
        <div class="binary-line">
            <span class="binary-title">Subnet Mask:</span>
            <div class="binary-bits">${formatBits(maskBinRaw, true)}</div>
            <span style="font-size: 10px; color: var(--cyan); margin-left: 8px;">(Tarmoq bitlari: ${prefix}, Host bitlari: ${32 - prefix})</span>
        </div>
        <div class="binary-line">
            <span class="binary-title">Wildcard Mask:</span>
            <div class="binary-bits">${formatBits(wildBinRaw)}</div>
        </div>
    `;
}

async function handleValidateGatewayQuick() {
    const gwInput = document.getElementById("subnet-quick-gw");
    const resBox = document.getElementById("subnet-gw-result");
    if (!gwInput || !currentCalculatedSubnet) return;

    const gwIp = gwInput.value.trim();
    if (!gwIp) {
        gwInput.focus();
        return;
    }

    try {
        const res = await API.validateGateway(gwIp, currentCalculatedSubnet.cidr_notation);
        if (resBox) {
            resBox.style.display = "block";
            if (res.is_valid) {
                resBox.className = "alert-banner alert-success";
                resBox.innerHTML = `✅ Shlyuz IP <strong>${gwIp}</strong> to'g'ri: Ushbu ${currentCalculatedSubnet.cidr_notation} tarmog'ining yaroqli hostlar doirasida joylashgan.`;
            } else {
                resBox.className = "alert-banner alert-danger";
                resBox.innerHTML = `❌ Shlyuz IP <strong>${gwIp}</strong> yaroqsiz: ${res.error_message}`;
            }
        }
    } catch (e) {
        if (resBox) {
            resBox.style.display = "block";
            resBox.className = "alert-banner alert-danger";
            resBox.textContent = `Xatolik: ${e.message}`;
        }
    }
}

function setQuickSubnetPreset(ip) {
    const ipInput = document.getElementById("subnet-calc-ip");
    if (ipInput) ipInput.value = ip;
    runSubnetCalculation(ip);
}

// ============================================================================
// 2. Subnet Division & VLSM Planner
// ============================================================================

let divisionMode = "equal"; // "equal" or "vlsm"

function setDivisionMode(mode) {
    divisionMode = mode;
    const btnEqual = document.getElementById("btn-div-mode-equal");
    const btnVlsm = document.getElementById("btn-div-mode-vlsm");
    const panelEqual = document.getElementById("panel-div-equal");
    const panelVlsm = document.getElementById("panel-div-vlsm");

    if (btnEqual) btnEqual.classList.toggle("active", mode === "equal");
    if (btnVlsm) btnVlsm.classList.toggle("active", mode === "vlsm");
    if (panelEqual) panelEqual.style.display = mode === "equal" ? "block" : "none";
    if (panelVlsm) panelVlsm.style.display = mode === "vlsm" ? "block" : "none";
}

function addVlsmRequirementRow(name = "", hosts = 20) {
    const container = document.getElementById("vlsm-requirements-container");
    if (!container) return;

    const rowId = `vlsm-row-${Date.now()}-${Math.random().toString(36).substr(2, 4)}`;
    const row = document.createElement("div");
    row.id = rowId;
    row.className = "vlsm-input-row";
    row.innerHTML = `
        <input type="text" class="cyber-input vlsm-req-name" placeholder="Segment nomi (masalan: Nasosxona #1)" value="${name}" style="flex: 2;">
        <input type="number" class="cyber-input vlsm-req-hosts" placeholder="Kerakli hostlar" value="${hosts}" min="1" max="10000" style="flex: 1;">
        <button type="button" class="btn btn-xs btn-outline" onclick="removeVlsmRow('${rowId}')" title="O'chirish" style="color: #ef4444; border-color: rgba(239,68,68,0.4);">✕</button>
    `;
    container.appendChild(row);
}

function removeVlsmRow(rowId) {
    const row = document.getElementById(rowId);
    if (row) row.remove();
}

async function handleRunSubnetDivision() {
    const baseCidr = document.getElementById("subnet-div-base")?.value.trim() || "10.0.0.0/22";
    const errBox = document.getElementById("subnet-div-error");
    const resultsTbody = document.getElementById("subnet-div-tbody");
    const summaryBox = document.getElementById("subnet-div-summary");

    if (errBox) errBox.style.display = "none";
    if (summaryBox) summaryBox.style.display = "none";
    if (resultsTbody) resultsTbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:18px;"><div class="loading-spinner"></div></td></tr>`;

    try {
        let payload = { base_cidr: baseCidr };

        if (divisionMode === "equal") {
            const numSubs = parseInt(document.getElementById("subnet-div-count")?.value || "4");
            payload.num_subnets = numSubs;
        } else {
            const reqRows = document.querySelectorAll(".vlsm-input-row");
            const reqs = [];
            reqRows.forEach((r, idx) => {
                const name = r.querySelector(".vlsm-req-name")?.value.trim() || `Segment-${idx + 1}`;
                const hosts = parseInt(r.querySelector(".vlsm-req-hosts")?.value || "10");
                reqs.push({ name, hosts_needed: hosts });
            });
            if (reqs.length === 0) {
                throw new Error("Kamida bitta tarmoq talabi qo'shilishi kerak.");
            }
            payload.host_requirements = reqs;
        }

        const data = await API.divideSubnet(payload);

        if (summaryBox) {
            summaryBox.style.display = "block";
            if (data.mode === "equal_division") {
                summaryBox.innerHTML = `ℹ️ Asosiy tarmoq <strong>${data.base_network}</strong> muvaffaqiyatli <strong>${data.requested_subnets}</strong> ta <strong>/${data.new_prefix}</strong> quyi tarmoqlarga ajratildi. Har birida <strong>${data.subnets[0]?.usable_hosts}</strong> ta yaroqli host mavjud.`;
            } else {
                summaryBox.innerHTML = `ℹ️ VLSM rejalashtirildi: <strong>${data.allocated_subnets_count}</strong> ta segment ajratildi. Zaxiradagi bo'sh manzillar: <strong>${data.unallocated_addresses}</strong> ta.`;
            }
        }

        if (resultsTbody) {
            resultsTbody.innerHTML = (data.subnets || []).map(s => `
                <tr>
                    <td style="font-family: monospace; font-weight: 700;">#${s.subnet_index || 1}</td>
                    <td><strong>${s.subnet_name || "--"}</strong></td>
                    <td><span class="badge badge-info" style="font-family: monospace; font-size: 11.5px;">${s.cidr_notation}</span></td>
                    <td style="font-family: monospace;">${s.subnet_mask}</td>
                    <td style="font-family: monospace; color: var(--cyan);">${s.usable_range}</td>
                    <td style="font-family: monospace; font-weight: 700;">${Number(s.usable_hosts).toLocaleString()} ${s.hosts_requested ? `<span style="font-size:10px; color:var(--text-muted);">(Talab: ${s.hosts_requested})</span>` : ""}</td>
                    <td style="font-family: monospace;">${s.broadcast_address}</td>
                </tr>
            `).join("");
        }

    } catch (e) {
        if (errBox) {
            errBox.textContent = `Ajratishda xatolik: ${e.message}`;
            errBox.style.display = "block";
        }
        if (resultsTbody) {
            resultsTbody.innerHTML = `<tr><td colspan="7" class="empty-state-desc" style="text-align:center; color:#ef4444;">${e.message}</td></tr>`;
        }
    }
}

// ============================================================================
// 3. VLAN Management (IEEE 802.1Q)
// ============================================================================

let currentVlansList = [];

async function loadVlansTable() {
    const tbody = document.getElementById("vlans-tbody");
    if (!tbody) return;

    try {
        const vlans = await API.getVlans();
        currentVlansList = vlans || [];

        if (currentVlansList.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="empty-state-desc" style="text-align:center;">VLANlar mavjud emas</td></tr>`;
            return;
        }

        tbody.innerHTML = currentVlansList.map(v => `
            <tr>
                <td>
                    <span class="badge-vlan"><i class="fas fa-tag"></i> VLAN ${v.vlan_id}</span>
                </td>
                <td><strong>${v.name}</strong></td>
                <td style="font-size: 11px; color: var(--text-muted);">${v.description || "—"}</td>
                <td style="font-family: monospace; color: var(--cyan); font-weight: 600;">${v.subnet_cidr}</td>
                <td style="font-family: monospace;">${v.gateway_ip}</td>
                <td>
                    ${v.dhcp_enabled 
                        ? `<span class="badge badge-success"><i class="fas fa-check"></i> DHCP Faol</span>` 
                        : `<span class="badge badge-outline"><i class="fas fa-lock"></i> Faqat Statik</span>`}
                </td>
                <td style="text-align: right;">
                    <button class="btn btn-xs btn-outline" onclick="openEditVlanModal(${v.vlan_id})" title="Tahrirlash"><i class="fas fa-edit"></i></button>
                    ${v.vlan_id !== 1 ? `<button class="btn btn-xs btn-outline" onclick="handleDeleteVlan(${v.vlan_id})" title="O'chirish" style="color: #ef4444; border-color: rgba(239,68,68,0.4);"><i class="fas fa-trash"></i></button>` : ""}
                </td>
            </tr>
        `).join("");

        // Populate VLAN selector in DHCP modal
        populateVlanSelectOptions();
    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="7" style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</td></tr>`;
    }
}

function populateVlanSelectOptions() {
    const vlanSelects = ["modal-dhcp-vlan-id", "modal-port-vlan-id"];
    vlanSelects.forEach(selId => {
        const sel = document.getElementById(selId);
        if (sel) {
            sel.innerHTML = currentVlansList.map(v => `
                <option value="${v.vlan_id}">VLAN ${v.vlan_id} - ${v.name} (${v.subnet_cidr})</option>
            `).join("");
        }
    });
}

function openCreateVlanModal() {
    const form = document.getElementById("form-vlan-create");
    if (form) form.reset();
    const errBox = document.getElementById("vlan-modal-error");
    if (errBox) errBox.style.display = "none";
    document.getElementById("vlan-modal-title").textContent = "Yangi IEEE 802.1Q VLAN yaratish";
    document.getElementById("vlan-is-edit").value = "0";
    document.getElementById("vlan-field-id").disabled = false;

    if (window.openAuthModal) openAuthModal("modal-vlan-form");
}

function openEditVlanModal(vlanId) {
    const vlan = currentVlansList.find(v => v.vlan_id === vlanId);
    if (!vlan) return;

    const form = document.getElementById("form-vlan-create");
    if (form) form.reset();
    const errBox = document.getElementById("vlan-modal-error");
    if (errBox) errBox.style.display = "none";

    document.getElementById("vlan-modal-title").textContent = `VLAN ${vlanId} parametrlarini tahrirlash`;
    document.getElementById("vlan-is-edit").value = "1";
    const idInput = document.getElementById("vlan-field-id");
    idInput.value = vlan.vlan_id;
    idInput.disabled = true;

    document.getElementById("vlan-field-name").value = vlan.name;
    document.getElementById("vlan-field-desc").value = vlan.description || "";
    document.getElementById("vlan-field-cidr").value = vlan.subnet_cidr;
    document.getElementById("vlan-field-gw").value = vlan.gateway_ip;
    document.getElementById("vlan-field-dhcp").checked = vlan.dhcp_enabled;

    if (window.openAuthModal) openAuthModal("modal-vlan-form");
}

async function handleVlanFormSubmit(event) {
    event.preventDefault();
    const errBox = document.getElementById("vlan-modal-error");
    if (errBox) errBox.style.display = "none";

    const isEdit = document.getElementById("vlan-is-edit")?.value === "1";
    const vlanId = parseInt(document.getElementById("vlan-field-id")?.value);
    const name = document.getElementById("vlan-field-name")?.value.trim();
    const desc = document.getElementById("vlan-field-desc")?.value.trim();
    const cidr = document.getElementById("vlan-field-cidr")?.value.trim();
    const gw = document.getElementById("vlan-field-gw")?.value.trim();
    const dhcp = document.getElementById("vlan-field-dhcp")?.checked;

    try {
        if (isEdit) {
            await API.updateVlan(vlanId, {
                name: name,
                description: desc,
                subnet_cidr: cidr,
                gateway_ip: gw,
                dhcp_enabled: dhcp
            });
            if (window.showToast) showToast(`VLAN ${vlanId} yangilandi`);
        } else {
            await API.createVlan({
                vlan_id: vlanId,
                name: name,
                description: desc,
                subnet_cidr: cidr,
                gateway_ip: gw,
                dhcp_enabled: dhcp
            });
            if (window.showToast) showToast(`VLAN ${vlanId} muvaffaqiyatli yaratildi`);
        }

        if (window.closeAuthModal) closeAuthModal("modal-vlan-form");
        await loadVlansTable();
        if (window.loadSimulationEvents) window.loadSimulationEvents();
    } catch (e) {
        if (errBox) {
            errBox.textContent = `Xatolik: ${e.message}`;
            errBox.style.display = "block";
        }
    }
}

async function handleDeleteVlan(vlanId) {
    if (vlanId === 1) {
        alert("Boshqaruv VLAN 1 o'chirilmaydi!");
        return;
    }
    if (!confirm(`Haqiqatan ham VLAN ${vlanId} ni o'chirmoqchimisiz?`)) return;

    try {
        await API.deleteVlan(vlanId);
        if (window.showToast) showToast(`VLAN ${vlanId} o'chirildi`);
        await loadVlansTable();
        if (window.loadSimulationEvents) window.loadSimulationEvents();
    } catch (e) {
        alert(`O'chirishda xatolik: ${e.message}`);
    }
}

// -------------------------------------------------------------
// Switch Port VLAN Assignment
// -------------------------------------------------------------

function openAssignPortVlanModal() {
    const errBox = document.getElementById("port-vlan-error");
    if (errBox) errBox.style.display = "none";

    // Populate switch/router nodes
    const nodeSel = document.getElementById("port-vlan-node-id");
    const portSel = document.getElementById("port-vlan-port-id");

    if (nodeSel && window.netTopologyLab?.nodes) {
        const switchNodes = window.netTopologyLab.nodes.filter(n => ["switch", "router", "gateway"].includes(n.node_type));
        nodeSel.innerHTML = (switchNodes.length ? switchNodes : window.netTopologyLab.nodes).map(n => `
            <option value="${n.id}">${n.name} [${n.node_type.toUpperCase()}]</option>
        `).join("");
        updatePortSelectForNode();
    }

    populateVlanSelectOptions();
    if (window.openAuthModal) openAuthModal("modal-assign-port-vlan");
}

async function updatePortSelectForNode() {
    const nodeSel = document.getElementById("port-vlan-node-id");
    const portSel = document.getElementById("port-vlan-port-id");
    if (!nodeSel || !portSel) return;

    const nodeId = nodeSel.value;
    portSel.innerHTML = `<option value="">Yuklanmoqda...</option>`;

    try {
        const portsData = await API.getNodePorts(nodeId);
        const ports = portsData.ports || [];
        portSel.innerHTML = ports.map(p => `
            <option value="${p.port_id}">${p.port_id} (${p.name || p.port_id}) [${p.oper_state.toUpperCase()}]</option>
        `).join("");
    } catch (e) {
        portSel.innerHTML = `<option value="eth0">eth0 (Default)</option><option value="eth1">eth1</option>`;
    }
}

async function handleAssignPortVlanSubmit(event) {
    event.preventDefault();
    const errBox = document.getElementById("port-vlan-error");
    if (errBox) errBox.style.display = "none";

    const nodeId = document.getElementById("port-vlan-node-id")?.value;
    const portId = document.getElementById("port-vlan-port-id")?.value;
    const vlanId = parseInt(document.getElementById("modal-port-vlan-id")?.value);
    const mode = document.getElementById("port-vlan-mode")?.value || "access";

    if (!nodeId || !portId || !vlanId) return;

    try {
        const res = await API.assignPortVlan({
            node_id: nodeId,
            port_id: portId,
            vlan_id: vlanId,
            port_mode: mode
        });

        if (window.closeAuthModal) closeAuthModal("modal-assign-port-vlan");
        if (window.showToast) showToast(res.message);
        if (window.loadSimulationEvents) window.loadSimulationEvents();
    } catch (e) {
        if (errBox) {
            errBox.textContent = `Xatolik: ${e.message}`;
            errBox.style.display = "block";
        }
    }
}

// ============================================================================
// 4. DHCP Address Pool & Live Lease Simulation
// ============================================================================

let currentDhcpPools = [];

async function loadDhcpPoolsAndLeases() {
    await loadDhcpPools();
    await loadDhcpLeases();
}

async function loadDhcpPools() {
    const tbody = document.getElementById("dhcp-pools-tbody");
    if (!tbody) return;

    try {
        const pools = await API.getDhcpPools();
        currentDhcpPools = pools || [];

        if (currentDhcpPools.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="empty-state-desc" style="text-align:center;">DHCP hovuzlari mavjud emas</td></tr>`;
            return;
        }

        tbody.innerHTML = currentDhcpPools.map(p => `
            <tr>
                <td><strong>${p.name}</strong></td>
                <td>${p.vlan_id ? `<span class="badge-vlan">VLAN ${p.vlan_id}</span>` : `<span class="badge badge-outline">Global</span>`}</td>
                <td style="font-family: monospace; color: var(--cyan);">${p.subnet_cidr}</td>
                <td style="font-family: monospace;">${p.gateway_ip}</td>
                <td style="font-family: monospace; font-size: 11.5px;">${p.range_start} &rarr; ${p.range_end}</td>
                <td style="font-family: monospace; font-size: 11px;">${p.dns_servers}</td>
                <td>
                    <span class="badge badge-info" style="font-family: monospace;">
                        ${p.active_leases_count} ta faol
                    </span>
                </td>
            </tr>
        `).join("");

        // Populate simulation modal dropdown
        const poolSel = document.getElementById("sim-lease-pool-id");
        if (poolSel) {
            poolSel.innerHTML = currentDhcpPools.map(p => `
                <option value="${p.id}">${p.name} (${p.subnet_cidr})</option>
            `).join("");
        }
    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="7" style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</td></tr>`;
    }
}

async function loadDhcpLeases() {
    const tbody = document.getElementById("dhcp-leases-tbody");
    if (!tbody) return;

    try {
        const leases = await API.getDhcpLeases();
        if (!leases || leases.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="empty-state-desc" style="text-align:center;">Faol lizinglar mavjud emas. "Dinamik DHCP so'rovi" tugmasini bosing.</td></tr>`;
            return;
        }

        tbody.innerHTML = leases.map(l => `
            <tr>
                <td style="font-family: monospace; font-size: 11px;">${l.id}</td>
                <td style="font-family: monospace; font-weight: 700; color: var(--cyan);">${l.ip_address}</td>
                <td style="font-family: monospace; font-size: 11px;">${l.mac_address}</td>
                <td><strong>${l.client_hostname || l.device_id || "—"}</strong></td>
                <td style="font-size: 11px; color: var(--text-muted);">${formatDateTime(l.lease_start)}</td>
                <td>
                    ${l.status === "active" 
                        ? `<span class="badge-dhcp-active"><i class="fas fa-signal"></i> Active</span>` 
                        : `<span class="badge-dhcp-released"><i class="fas fa-history"></i> ${l.status}</span>`}
                </td>
                <td style="text-align: right;">
                    ${l.status === "active" ? `
                        <button class="btn btn-xs btn-outline" onclick="handleReleaseLease('${l.id}')" title="Ijarani ozod qilish (Release)" style="color: #f59e0b; border-color: rgba(245,158,11,0.4);">
                            Ozod qilish
                        </button>
                    ` : "—"}
                </td>
            </tr>
        `).join("");
    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="7" style="color:#ef4444; text-align:center;">Xatolik: ${e.message}</td></tr>`;
    }
}

function openCreateDhcpPoolModal() {
    const form = document.getElementById("form-create-dhcp-pool");
    if (form) form.reset();
    const errBox = document.getElementById("dhcp-pool-error");
    if (errBox) errBox.style.display = "none";

    populateVlanSelectOptions();
    if (window.openAuthModal) openAuthModal("modal-create-dhcp-pool");
}

async function handleCreateDhcpPoolSubmit(event) {
    event.preventDefault();
    const errBox = document.getElementById("dhcp-pool-error");
    if (errBox) errBox.style.display = "none";

    const name = document.getElementById("modal-dhcp-name")?.value.trim();
    const vlanIdVal = document.getElementById("modal-dhcp-vlan-id")?.value;
    const cidr = document.getElementById("modal-dhcp-cidr")?.value.trim();
    const gw = document.getElementById("modal-dhcp-gw")?.value.trim();
    const start = document.getElementById("modal-dhcp-start")?.value.trim();
    const end = document.getElementById("modal-dhcp-end")?.value.trim();
    const dns = document.getElementById("modal-dhcp-dns")?.value.trim() || "10.0.0.1,1.1.1.1";

    try {
        await API.createDhcpPool({
            name: name,
            vlan_id: vlanIdVal ? parseInt(vlanIdVal) : null,
            subnet_cidr: cidr,
            gateway_ip: gw,
            range_start: start,
            range_end: end,
            dns_servers: dns,
            lease_time_seconds: 86400
        });

        if (window.closeAuthModal) closeAuthModal("modal-create-dhcp-pool");
        if (window.showToast) showToast(`DHCP Hovuzi '${name}' yaratildi`);
        await loadDhcpPools();
    } catch (e) {
        if (errBox) {
            errBox.textContent = `Xatolik: ${e.message}`;
            errBox.style.display = "block";
        }
    }
}

// -------------------------------------------------------------
// Simulate Dynamic Device Lease Request
// -------------------------------------------------------------

function openSimulateLeaseModal() {
    const errBox = document.getElementById("sim-lease-error");
    if (errBox) errBox.style.display = "none";

    // Populate simulator nodes
    const nodeSel = document.getElementById("sim-lease-device-id");
    if (nodeSel && window.netTopologyLab?.nodes) {
        nodeSel.innerHTML = window.netTopologyLab.nodes.map(n => `
            <option value="${n.id}" data-mac="${n.mac_address || '52:54:00:10:00:01'}">${n.name} (${n.ip_address})</option>
        `).join("");
        handleLeaseDeviceSelectChange();
    }

    if (window.openAuthModal) openAuthModal("modal-simulate-dhcp-request");
}

function handleLeaseDeviceSelectChange() {
    const nodeSel = document.getElementById("sim-lease-device-id");
    const macInput = document.getElementById("sim-lease-mac");
    const hostInput = document.getElementById("sim-lease-hostname");
    if (!nodeSel || !macInput) return;

    const opt = nodeSel.options[nodeSel.selectedIndex];
    if (opt) {
        macInput.value = opt.getAttribute("data-mac") || `52:54:00:${Math.floor(Math.random()*89+10)}:${Math.floor(Math.random()*89+10)}:01`;
        if (hostInput) hostInput.value = `${opt.text.split(" ")[0]}-DHCP`;
    }
}

async function handleSimulateLeaseSubmit(event) {
    event.preventDefault();
    const errBox = document.getElementById("sim-lease-error");
    if (errBox) errBox.style.display = "none";

    const poolId = document.getElementById("sim-lease-pool-id")?.value;
    const deviceId = document.getElementById("sim-lease-device-id")?.value;
    const mac = document.getElementById("sim-lease-mac")?.value.trim();
    const hostname = document.getElementById("sim-lease-hostname")?.value.trim();

    if (!poolId || !mac) return;

    try {
        const res = await API.requestDhcpLease({
            pool_id: poolId,
            mac_address: mac,
            client_hostname: hostname,
            device_id: deviceId
        });

        if (window.closeAuthModal) closeAuthModal("modal-simulate-dhcp-request");
        if (window.showToast) {
            showToast(`DHCP Ijara berildi! Yangi IP: ${res.ip_address} (Gateway: ${res.gateway_ip})`);
        }
        await loadDhcpPoolsAndLeases();
        if (window.loadNetworkTopology) await window.loadNetworkTopology();
        if (window.loadSimulationEvents) window.loadSimulationEvents();
    } catch (e) {
        if (errBox) {
            errBox.textContent = `Xatolik: ${e.message}`;
            errBox.style.display = "block";
        }
    }
}

async function handleReleaseLease(leaseId) {
    if (!confirm(`Haqiqatan ham lizing '${leaseId}' ni ozod qilmoqchimisiz?`)) return;

    try {
        await API.releaseDhcpLease(leaseId);
        if (window.showToast) showToast(`Ijara '${leaseId}' ozod qilindi`);
        await loadDhcpPoolsAndLeases();
        if (window.loadSimulationEvents) window.loadSimulationEvents();
    } catch (e) {
        alert(`Xatolik: ${e.message}`);
    }
}

function formatDateTime(isoStr) {
    if (!isoStr) return "—";
    try {
        const d = new Date(isoStr);
        return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch (e) {
        return isoStr;
    }
}

// Global exports
window.initSubnetModule = initSubnetModule;
window.loadSubnetModuleView = loadSubnetModuleView;
window.runSubnetCalculation = runSubnetCalculation;
window.handleValidateGatewayQuick = handleValidateGatewayQuick;
window.setQuickSubnetPreset = setQuickSubnetPreset;
window.setDivisionMode = setDivisionMode;
window.addVlsmRequirementRow = addVlsmRequirementRow;
window.removeVlsmRow = removeVlsmRow;
window.handleRunSubnetDivision = handleRunSubnetDivision;
window.loadVlansTable = loadVlansTable;
window.openCreateVlanModal = openCreateVlanModal;
window.openEditVlanModal = openEditVlanModal;
window.handleVlanFormSubmit = handleVlanFormSubmit;
window.handleDeleteVlan = handleDeleteVlan;
window.openAssignPortVlanModal = openAssignPortVlanModal;
window.updatePortSelectForNode = updatePortSelectForNode;
window.handleAssignPortVlanSubmit = handleAssignPortVlanSubmit;
window.loadDhcpPoolsAndLeases = loadDhcpPoolsAndLeases;
window.openCreateDhcpPoolModal = openCreateDhcpPoolModal;
window.handleCreateDhcpPoolSubmit = handleCreateDhcpPoolSubmit;
window.openSimulateLeaseModal = openSimulateLeaseModal;
window.handleLeaseDeviceSelectChange = handleLeaseDeviceSelectChange;
window.handleSimulateLeaseSubmit = handleSimulateLeaseSubmit;
window.handleReleaseLease = handleReleaseLease;
