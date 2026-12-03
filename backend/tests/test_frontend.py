import pytest

def test_frontend_root_served(client):
    """Verifies that index.html is served successfully at root."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "NETWATER" in resp.text
    assert "cyber-dark.css" in resp.text
    assert "components.css" in resp.text
    assert "scada-canvas" in resp.text

def test_all_ten_views_present(client):
    """Verifies that all 10 navigation views are properly structured in the application shell."""
    resp = client.get("/")
    assert resp.status_code == 200
    content = resp.text

    expected_views = [
        "view-dashboard",
        "view-network-infra",
        "view-network-simulator",
        "view-subscribers",
        "view-buildings",
        "view-scada",
        "view-meters",
        "view-alerts",
        "view-reports",
        "view-settings"
    ]
    for view_id in expected_views:
        assert f'id="{view_id}"' in content, f"View {view_id} must be present in HTML"

def test_sidebar_navigation_items(client):
    """Verifies that the sidebar contains navigation items for all 10 modules."""
    resp = client.get("/")
    content = resp.text

    expected_tabs = [
        "dashboard",
        "scada",
        "meters",
        "network-infra",
        "network-simulator",
        "subscribers",
        "buildings",
        "alerts",
        "reports",
        "settings"
    ]
    for tab in expected_tabs:
        assert f'data-tab="{tab}"' in content, f"Sidebar must have tab {tab}"

def test_topbar_elements(client):
    """Verifies that top navigation bar contains search, KPIs, theme toggle, and language switchers."""
    resp = client.get("/")
    content = resp.text

    assert 'id="global-search-input"' in content
    assert 'id="ws-status-indicator"' in content
    assert 'id="sim-status-badge"' in content
    assert 'id="sim-clock"' in content
    assert 'id="btn-sim-playpause"' in content
    assert 'id="sim-speed-select"' in content
    assert 'id="btn-theme-toggle"' in content
    assert 'data-lang="uz"' in content
    assert 'data-lang="ru"' in content
    assert 'id="btn-mobile-menu-toggle"' in content

def test_modals_and_drawers_present(client):
    """Verifies that all interactive modals and drawers are present."""
    resp = client.get("/")
    content = resp.text

    assert 'id="device-drawer"' in content
    assert 'id="network-link-modal"' in content
    assert 'id="subscriber-modal"' in content
    assert 'id="meter-modal"' in content
    assert 'id="toast-container"' in content

def test_static_css_assets_accessible(client):
    """Verifies that CSS design system assets are served with proper cyber tokens."""
    css_resp = client.get("/static/css/cyber-dark.css")
    assert css_resp.status_code == 200
    assert "--cyan" in css_resp.text
    assert "--emerald" in css_resp.text
    assert "--amber" in css_resp.text
    assert "--crimson" in css_resp.text
    assert 'data-theme="light"' in css_resp.text
    assert "@media (max-width: 1024px)" in css_resp.text
    assert "@media (max-width: 768px)" in css_resp.text

    comp_resp = client.get("/static/css/components.css")
    assert comp_resp.status_code == 200
    assert ".loading-spinner" in comp_resp.text
    assert ".skeleton-box" in comp_resp.text
    assert ".empty-state" in comp_resp.text
    assert ".error-banner" in comp_resp.text
    assert ".cyber-table" in comp_resp.text
    assert ".cyber-modal" in comp_resp.text
    assert ".battery-gauge" in comp_resp.text

def test_static_js_assets_accessible(client):
    """Verifies that JavaScript modules and i18n dictionaries are available."""
    i18n_resp = client.get("/static/js/i18n.js")
    assert i18n_resp.status_code == 200
    assert "I18N_DICT" in i18n_resp.text
    assert "nav_dashboard" in i18n_resp.text
    assert "nav_network_infra" in i18n_resp.text
    assert "nav_network_simulator" in i18n_resp.text
    assert "nav_subscribers" in i18n_resp.text
    assert "nav_buildings" in i18n_resp.text
    assert "nav_scada" in i18n_resp.text
    assert "nav_meters" in i18n_resp.text
    assert "nav_alerts" in i18n_resp.text
    assert "nav_reports" in i18n_resp.text
    assert "nav_settings" in i18n_resp.text

    app_resp = client.get("/static/js/app.js")
    assert app_resp.status_code == 200
    assert "showSubscriberModal" in app_resp.text
    assert "showMeterAnalysisModal" in app_resp.text
    assert "applyTheme" in app_resp.text


def test_dashboard_frontend_elements(client):
    """Verifies that all dashboard DOM elements, KPI cards, and Chart.js containers are present."""
    resp = client.get("/")
    assert resp.status_code == 200
    content = resp.text

    # Script tag for Chart.js
    assert "chart.umd.min.js" in content

    # 8 Interactive KPI Cards (Elements displaying values from FastAPI)
    assert 'id="dash-val-net-total"' in content
    assert 'id="dash-val-dev-active"' in content
    assert 'id="dash-val-dev-inactive"' in content
    assert 'id="dash-val-subs-total"' in content
    assert 'id="dash-val-bld-total"' in content
    assert 'id="dash-val-apt-total"' in content
    assert 'id="dash-val-con-total"' in content
    assert 'id="dash-sub-con-flow"' in content
    assert 'id="dash-val-meters-active"' in content
    assert 'id="dash-val-meters-total"' in content
    assert 'id="dash-val-leak-count"' in content
    assert 'id="dash-card-leak"' in content

    # Chart period buttons & date filters
    assert 'id="btn-period-daily"' in content
    assert 'id="btn-period-weekly"' in content
    assert 'id="btn-period-monthly"' in content
    assert 'id="dash-chart-start-date"' in content
    assert 'id="dash-chart-end-date"' in content
    assert 'id="btn-apply-date-filter"' in content
    assert 'id="btn-reset-date-filter"' in content

    # Chart canvas and empty state container
    assert 'id="chartjs-dashboard-canvas"' in content
    assert 'id="chartjs-empty-state"' in content

    # Recent system events table
    assert 'id="dash-recent-events-tbody"' in content


def test_dashboard_chartjs_asset_served(client):
    """Verifies that Chart.js 4.x library is served locally offline."""
    resp = client.get("/static/js/chart.umd.min.js")
    assert resp.status_code == 200
    assert "Chart" in resp.text
    assert len(resp.content) > 100000  # Chart.js UMD bundle is ~200KB


def test_dashboard_i18n_keys(client):
    """Verifies that all dashboard metric and control keys are translated in Uzbek Latin and Russian."""
    resp = client.get("/static/js/i18n.js")
    assert resp.status_code == 200
    text = resp.text

    dashboard_keys = [
        "dash_stat_network_devices",
        "dash_stat_active_inactive",
        "dash_stat_subscribers",
        "dash_stat_buildings_apts",
        "dash_stat_water_consumption",
        "dash_stat_active_meters",
        "dash_stat_leak_warnings",
        "dash_stat_recent_events",
        "dash_chart_title",
        "dash_period_daily",
        "dash_period_weekly",
        "dash_period_monthly",
        "dash_filter_apply",
        "dash_filter_reset",
        "dash_chart_empty",
    ]
    for key in dashboard_keys:
        assert key in text, f"Key {key} must be in i18n.js"


def test_auth_frontend_elements(client):
    """Verifies that authentication UI elements, RBAC panels, and modals are rendered."""
    resp = client.get("/")
    assert resp.status_code == 200
    content = resp.text

    # Topbar User Pill
    assert 'id="topbar-user-pill"' in content
    assert 'id="topbar-user-name"' in content
    assert 'id="topbar-user-role-badge"' in content
    assert 'id="btn-topbar-change-pw"' in content
    assert 'id="btn-topbar-auth"' in content

    # Settings RBAC Card
    assert 'id="settings-rbac-card"' in content
    assert 'id="settings-users-tbody"' in content
    assert 'id="btn-open-create-user-modal"' in content

    # Authentication Modals
    assert 'id="modal-auth-login"' in content
    assert 'id="modal-auth-change-password"' in content
    assert 'id="modal-auth-user"' in content
    assert 'id="login-input-username"' in content
    assert 'id="login-input-password"' in content
    assert 'id="pw-input-current"' in content
    assert 'id="pw-input-new"' in content
    assert 'id="user-modal-role"' in content


def test_auth_i18n_keys(client):
    """Verifies that authentication and role keys are translated."""
    resp = client.get("/static/js/i18n.js")
    assert resp.status_code == 200
    text = resp.text

    auth_keys = [
        "role_super_admin",
        "role_admin",
        "role_network_operator",
        "role_water_operator",
        "role_viewer",
        "auth_login_title",
        "auth_btn_login",
        "auth_btn_logout",
        "auth_change_pw",
        "auth_user_mgmt_title",
        "auth_btn_add_user"
    ]
    for key in auth_keys:
        assert key in text, f"Key {key} must be in i18n.js"


def test_network_infra_frontend_elements(client):
    """Verifies that Network Infrastructure Management elements, modals, and tables are rendered."""
    resp = client.get("/")
    assert resp.status_code == 200
    content = resp.text

    # View Pane
    assert 'id="view-network-infra"' in content

    # KPI Summary Cards
    assert 'id="infra-kpi-total"' in content
    assert 'id="infra-kpi-routers-switches"' in content
    assert 'id="infra-kpi-servers-pcs"' in content
    assert 'id="infra-kpi-access-points"' in content

    # Search and Filter Toolbar
    assert 'id="net-infra-search-input"' in content
    assert 'id="net-infra-filter-type"' in content
    assert 'id="net-infra-filter-status"' in content
    assert 'id="btn-open-create-net-dev"' in content

    # Devices & Interconnects Tables
    assert 'id="net-infra-devices-tbody"' in content
    assert 'id="net-infra-conns-tbody"' in content

    # Modals
    assert 'id="modal-network-device"' in content
    assert 'id="form-network-device"' in content
    assert 'id="net-dev-modal-name"' in content
    assert 'id="net-dev-modal-type"' in content
    assert 'id="net-dev-modal-model"' in content
    assert 'id="net-dev-modal-ip"' in content
    assert 'id="net-dev-modal-mac"' in content
    assert 'id="net-dev-modal-ports"' in content
    assert 'id="net-dev-modal-status"' in content
    assert 'id="net-dev-modal-config"' in content

    assert 'id="modal-network-device-config"' in content
    assert 'id="net-config-modal-textarea"' in content
    assert 'id="btn-save-net-config"' in content

    assert 'id="modal-network-device-events"' in content
    assert 'id="net-events-modal-tbody"' in content


def test_network_infra_js_and_i18n(client):
    """Verifies Network Infrastructure controller functions in app.js and i18n translations."""
    app_resp = client.get("/static/js/app.js")
    assert app_resp.status_code == 200
    app_text = app_resp.text
    assert "loadNetworkInfraView" in app_text
    assert "openCreateNetworkDeviceModal" in app_text
    assert "openEditNetworkDeviceModal" in app_text
    assert "openDeviceConfigModal" in app_text
    assert "openDeviceEventsModal" in app_text
    assert "handleDeleteNetworkDevice" in app_text
    assert "saveDeviceConfiguration" in app_text

    i18n_resp = client.get("/static/js/i18n.js")
    assert i18n_resp.status_code == 200
    i18n_text = i18n_resp.text

    infra_keys = [
        "infra_title",
        "infra_subtitle",
        "infra_btn_add_device",
        "infra_type_router",
        "infra_type_switch",
        "infra_type_server",
        "infra_type_pc",
        "infra_type_access_point",
        "infra_status_online",
        "infra_status_offline",
        "infra_status_degraded",
        "infra_status_maintenance",
        "infra_modal_add_title",
        "infra_modal_edit_title",
        "infra_modal_config_title",
        "infra_modal_events_title",
        "infra_btn_save_config"
    ]
    for key in infra_keys:
        assert key in i18n_text, f"Key {key} must be in i18n.js"


def test_cytoscape_and_topology_laboratory_frontend(client):
    """Verifies that Cytoscape.js library, Laboratory DOM elements, HUD controls, and modals are present."""
    # 1. Cytoscape.js script asset served
    cy_resp = client.get("/static/js/cytoscape.min.js")
    assert cy_resp.status_code == 200
    assert len(cy_resp.text) > 100000

    # 2. Topology.js asset served
    topo_resp = client.get("/static/js/topology.js")
    assert topo_resp.status_code == 200
    assert "NetworkTopologyLaboratory" in topo_resp.text
    assert "initCytoscape" in topo_resp.text
    assert "handleDeviceDrop" in topo_resp.text

    # 3. Main DOM elements
    page_resp = client.get("/")
    assert page_resp.status_code == 200
    content = page_resp.text

    assert 'id="view-network-simulator"' in content
    assert 'id="cy-topology-container"' in content
    assert 'id="topo-inspector-card"' in content
    assert 'id="topo-inspector-body"' in content
    assert 'id="btn-mode-select"' in content
    assert 'id="btn-mode-connect"' in content
    assert 'id="btn-topo-presets"' in content
    assert 'id="btn-topo-save"' in content
    assert 'id="btn-repair-all-links"' in content

    # Palette devices
    assert 'onclick="quickAddDevice(\'router\')"' in content
    assert 'onclick="quickAddDevice(\'switch\')"' in content
    assert 'onclick="quickAddDevice(\'server\')"' in content
    assert 'onclick="quickAddDevice(\'pc\')"' in content
    assert 'onclick="quickAddDevice(\'access_point\')"' in content

    # Modals
    assert 'id="modal-topo-create-link"' in content
    assert 'id="modal-topo-save-preset"' in content
    assert 'id="modal-topo-load-presets"' in content
    assert 'id="modal-topo-edit-node"' in content


def test_network_simulation_engine_frontend_elements(client):
    """
    Verifies that the Software Network Simulation Engine Workbench,
    disclaimer watermark banner, ping terminal, and failure scenario controls are present.
    """
    page_resp = client.get("/")
    assert page_resp.status_code == 200
    content = page_resp.text

    # Disclaimer banner distinguishing simulated from real measurements
    assert "sim-disclaimer-banner" in content
    assert "VIRTUAL SIMULATION MODEL" in content
    assert "sim_banner_desc" in content

    # Workbench tabs & controls
    assert 'id="tab-btn-ping"' in content
    assert 'id="tab-btn-scenarios"' in content
    assert 'id="tab-btn-events"' in content
    assert 'id="sim-ping-source"' in content
    assert 'id="sim-ping-target"' in content
    assert 'id="btn-run-ping"' in content
    assert 'id="btn-run-traceroute"' in content
    assert 'id="sim-ping-terminal"' in content
    assert 'id="sim-hop-diagram"' in content
    assert 'id="sim-scenarios-grid"' in content
    assert 'id="sim-events-tbody"' in content

    # Virtual ports and IP config modals
    assert 'id="modal-topo-ports"' in content
    assert 'id="modal-topo-ip-config"' in content

    # CSS styles
    css_resp = client.get("/static/css/components.css")
    assert ".sim-disclaimer-banner" in css_resp.text
    assert ".sim-cyber-terminal" in css_resp.text
    assert ".scenario-card" in css_resp.text


def test_subnet_vlan_frontend_elements(client):
    """
    Verifies that the IP & Subnet Calculation, Division (VLSM), VLAN,
    and DHCP simulation frontend UI components and modals are properly rendered.
    """
    page_resp = client.get("/")
    assert page_resp.status_code == 200
    content = page_resp.text

    # Tab button & pane
    assert 'id="tab-btn-subnet"' in content
    assert 'id="sim-tab-content-subnet"' in content

    # Subnet Calculator elements
    assert 'id="subnet-calc-ip"' in content
    assert 'id="subnet-calc-prefix"' in content
    assert 'id="sub-kpi-net"' in content
    assert 'id="sub-kpi-broadcast"' in content
    assert 'id="sub-kpi-mask"' in content
    assert 'id="sub-kpi-range"' in content
    assert 'id="sub-kpi-hosts"' in content
    assert 'id="subnet-binary-breakdown"' in content
    assert 'id="subnet-quick-gw"' in content

    # Subnet Division & VLSM elements
    assert 'id="subnet-div-base"' in content
    assert 'id="subnet-div-count"' in content
    assert 'id="vlsm-requirements-container"' in content
    assert 'id="subnet-div-tbody"' in content

    # VLAN elements
    assert 'id="vlans-tbody"' in content
    assert 'id="modal-vlan-form"' in content
    assert 'id="modal-assign-port-vlan"' in content

    # DHCP elements
    assert 'id="dhcp-pools-tbody"' in content
    assert 'id="dhcp-leases-tbody"' in content
    assert 'id="modal-create-dhcp-pool"' in content
    assert 'id="modal-simulate-dhcp-request"' in content

    # Script inclusion
    assert 'src="/static/js/subnet.js"' in content

    # Verify static file is served
    js_resp = client.get("/static/js/subnet.js")
    assert js_resp.status_code == 200
    assert "initSubnetModule" in js_resp.text
    assert "runSubnetCalculation" in js_resp.text


def test_subscriber_access_frontend_elements(client):
    """
    Verifies that FTTH, GPON, OLT, ONU/ONT, ODN, Ethernet, and Wi-Fi access UI components,
    KPI badges, signal level indicators, and modals are rendered properly.
    """
    page_resp = client.get("/")
    assert page_resp.status_code == 200
    content = page_resp.text

    # Section 4 KPIs & gauges
    assert 'id="access-kpi-olts"' in content
    assert 'id="access-kpi-ports"' in content
    assert 'id="access-kpi-onus"' in content
    assert 'id="access-signal-distribution-bar"' in content

    # Sub-tab buttons
    assert 'id="access-tab-btn-ftth"' in content
    assert 'id="access-tab-btn-olts"' in content
    assert 'id="access-tab-btn-tree"' in content
    assert 'id="access-tab-btn-subscribers"' in content

    # Sub-tab panes
    assert 'id="access-pane-ftth"' in content
    assert 'id="access-pane-olts"' in content
    assert 'id="access-pane-tree"' in content
    assert 'id="access-pane-subscribers"' in content

    # Table bodies and containers
    assert 'id="access-onus-tbody"' in content
    assert 'id="access-olts-container"' in content
    assert 'id="access-odn-tree-container"' in content
    assert 'id="subscribers-tbody"' in content

    # Modals
    assert 'id="modal-create-olt"' in content
    assert 'id="modal-create-pon-port"' in content
    assert 'id="modal-register-onu"' in content
    assert 'id="modal-assign-subscriber"' in content
    assert 'id="modal-onu-detail"' in content

    # Script tag
    assert 'src="/static/js/subscriber_access.js"' in content

    # CSS styles
    css_resp = client.get("/static/css/components.css")
    assert ".signal-optimal" in css_resp.text
    assert ".signal-marginal" in css_resp.text
    assert ".signal-critical" in css_resp.text
    assert ".signal-los" in css_resp.text
    assert ".badge-wifi" in css_resp.text
    assert ".badge-eth" in css_resp.text
    assert ".odn-tree-container" in css_resp.text

    # JavaScript static file
    js_resp = client.get("/static/js/subscriber_access.js")
    assert js_resp.status_code == 200
    assert "initSubscriberAccess" in js_resp.text
    assert "handleSimulateDisconnect" in js_resp.text
    assert "handleSimulateReconnect" in js_resp.text
    assert "handleSimulateAttenuation" in js_resp.text
    assert "loadOpticalTopologyTree" in js_resp.text


def test_leak_detection_frontend_elements(client):
    """
    Verifies that the Intelligent Water Anomaly & Leak Detection UI components,
    sub-tabs, KPI cards, filters, cyber tables, rule config modal,
    and scenario laboratory modal are properly rendered.
    """
    page_resp = client.get("/")
    assert page_resp.status_code == 200
    content = page_resp.text

    # Sub-tabs & panes
    assert 'id="btn-subtab-leak-detection"' in content
    assert 'id="btn-subtab-scada-alarms"' in content
    assert 'id="pane-leak-detection"' in content
    assert 'id="pane-scada-alarms"' in content

    # KPI cards
    assert 'id="leak-kpi-total"' in content
    assert 'id="leak-kpi-suspected"' in content
    assert 'id="leak-kpi-critical"' in content
    assert 'id="leak-kpi-warning"' in content

    # Filter toolbar
    assert 'id="leak-filter-building"' in content
    assert 'id="leak-filter-floor"' in content
    assert 'id="leak-filter-severity"' in content
    assert 'id="leak-filter-anomaly-type"' in content
    assert 'id="leak-filter-status"' in content
    assert 'id="leak-filter-suspected-only"' in content

    # Action buttons
    assert 'id="btn-leak-scan-now"' in content
    assert 'id="btn-open-leak-rules"' in content
    assert 'id="btn-open-leak-scenarios"' in content

    # Table container
    assert 'id="leak-alerts-table-tbody"' in content

    # Modals
    assert 'id="modal-leak-rules"' in content
    assert 'id="modal-leak-scenarios"' in content
    assert 'id="modal-leak-detail"' in content

    # Rules modal input controls
    assert 'id="rule-cf-flow"' in content
    assert 'id="rule-nc-start"' in content
    assert 'id="rule-si-warn-surge"' in content
    assert 'id="rule-up-warn-mult"' in content
    assert 'id="rule-pd-nominal"' in content
    assert 'id="rule-comm-timeout"' in content
    assert 'id="btn-save-leak-rules"' in content
    assert 'id="btn-reset-leak-rules"' in content

    # Scenario modal controls
    assert 'id="leak-scenario-select"' in content
    assert 'id="btn-run-leak-scenario"' in content
    assert 'id="leak-scenario-output"' in content

    # Script inclusion
    assert 'src="/static/js/leak_detection.js"' in content

    # Verify static JavaScript is served
    js_resp = client.get("/static/js/leak_detection.js")
    assert js_resp.status_code == 200
    assert "LeakDetectionModule" in js_resp.text
    assert "scanNow" in js_resp.text
    assert "saveRules" in js_resp.text
    assert "runSelectedScenario" in js_resp.text








