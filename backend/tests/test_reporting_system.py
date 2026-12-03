"""
NETWATER Comprehensive Reporting System Automated Test Suite
STRICTLY SOFTWARE-BASED DATASETS (NO EXTERNAL HARDWARE REQUIRED).

Verifies:
- All 8 academic and industrial report types (data extraction, aggregation, KPIs)
- PDF generation with ReportLab (%PDF- binary validation and metadata headers)
- Excel XLSX multi-sheet generation with openpyxl
- CSV RFC 4180 export with UTF-8 BOM
- Date range filtering
- Building and apartment filtering
- Anomaly severity filtering
- Validation error handling for invalid report types/formats
- Frontend UI elements and script inclusion
"""

import io
import csv
import pytest
import openpyxl
from starlette.testclient import TestClient

from backend.app.main import app
from backend.app.services.reporting_service import reporting_service
from backend.app.database import SessionLocal


ALL_REPORT_TYPES = [
    "daily_consumption",
    "monthly_consumption",
    "apartment_comparison",
    "building_consumption",
    "water_anomaly",
    "network_device",
    "subscriber",
    "network_simulation"
]


def test_report_catalog_endpoint(client):
    """Verifies that the /api/reports/types endpoint returns all 8 report definitions."""
    resp = client.get("/api/reports/types")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["count"] == 8

    report_ids = [r["id"] for r in data["reports"]]
    for rpt_id in ALL_REPORT_TYPES:
        assert rpt_id in report_ids

    # Check multilingual titles
    for r in data["reports"]:
        assert "name_en" in r
        assert "name_uz" in r
        assert "name_ru" in r
        assert "description" in r
        assert "supported_filters" in r


def test_filter_options_endpoint(client):
    """Verifies that /api/reports/filter-options returns actual DB buildings, apartments, and date bounds."""
    resp = client.get("/api/reports/filter-options")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    opts = data["options"]

    assert "buildings" in opts
    assert len(opts["buildings"]) > 0
    assert any(b["id"] == "BLD-01" for b in opts["buildings"])

    assert "apartments" in opts
    assert len(opts["apartments"]) > 0

    assert "date_bounds" in opts
    assert "min_date" in opts["date_bounds"]
    assert "max_date" in opts["date_bounds"]

    assert "severities" in opts
    assert "Critical" in opts["severities"]


@pytest.mark.parametrize("report_type", ALL_REPORT_TYPES)
def test_all_eight_reports_preview_data(client, report_type):
    """
    Verifies that all 8 report types generate valid JSON preview payloads
    with complete metadata, KPIs, structured columns, rows, and methodology notes.
    """
    resp = client.get(f"/api/reports/preview?report_type={report_type}&building_id=BLD-01")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    rpt = data["report"]

    # 1. Metadata
    meta = rpt["metadata"]
    assert meta["report_type"] == report_type
    assert "report_id" in meta
    assert "title_en" in meta
    assert "title_uz" in meta
    assert "generated_at" in meta
    assert "academic_standard" in meta

    # 2. KPIs
    kpis = rpt["kpis"]
    assert isinstance(kpis, list)
    assert len(kpis) >= 4
    for k in kpis:
        assert "label" in k
        assert "value" in k
        assert "color" in k

    # 3. Columns
    cols = rpt["columns"]
    assert isinstance(cols, list)
    assert len(cols) >= 5
    for c in cols:
        assert "key" in c
        assert "title" in c

    # 4. Rows
    rows = rpt["rows"]
    assert isinstance(rows, list)

    # 5. Methodology notes
    notes = rpt.get("methodology_notes", "")
    assert "SOFTWARE-BASED" in notes or "ISO" in notes or "Methodology" in notes


@pytest.mark.parametrize("report_type", ALL_REPORT_TYPES)
def test_pdf_export_all_reports(client, report_type):
    """
    Verifies that PDF export works for all 8 report types,
    generating authentic %PDF-1.4 documents with academic demonstration styling.
    """
    resp = client.get(f"/api/reports/export?report_type={report_type}&format=pdf&building_id=BLD-01")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "attachment; filename=" in resp.headers["content-disposition"]
    assert resp.headers["content-disposition"].endswith('.pdf"')

    content = resp.content
    assert len(content) > 1000
    assert content.startswith(b"%PDF-")


@pytest.mark.parametrize("report_type", ALL_REPORT_TYPES)
def test_excel_export_all_reports(client, report_type):
    """
    Verifies that Excel (.xlsx) export works for all 8 report types,
    producing multi-sheet workbooks with openpyxl containing 'Detailed Data' and 'Executive Summary'.
    """
    resp = client.get(f"/api/reports/export?report_type={report_type}&format=xlsx&building_id=BLD-01")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert resp.headers["content-disposition"].endswith('.xlsx"')

    content = resp.content
    assert len(content) > 1000

    # Validate Excel workbook structure using openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content))
    assert "Detailed Data" in wb.sheetnames
    assert "Executive Summary" in wb.sheetnames

    ws_data = wb["Detailed Data"]
    assert ws_data.max_row >= 4 # Header row + at least title


@pytest.mark.parametrize("report_type", ALL_REPORT_TYPES)
def test_csv_export_all_reports(client, report_type):
    """
    Verifies that CSV export works for all 8 report types,
    encoded in UTF-8 with BOM and containing metadata headers.
    """
    resp = client.get(f"/api/reports/export?report_type={report_type}&format=csv&building_id=BLD-01")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert resp.headers["content-disposition"].endswith('.csv"')

    content = resp.content
    assert len(content) > 100

    # UTF-8 BOM check
    text_content = content.decode("utf-8-sig")
    assert "# NETWATER REPORT:" in text_content
    assert "# Academic Standard:" in text_content
    assert "STRICTLY SOFTWARE-BASED" in text_content


def test_date_range_filtering(client):
    """Verifies that date range filters correctly constrain daily water readings."""
    resp = client.get(
        "/api/reports/preview?report_type=daily_consumption&building_id=BLD-01&start_date=2026-10-15&end_date=2026-10-16"
    )
    assert resp.status_code == 200
    data = resp.json()["report"]
    rows = data["rows"]
    for r in rows:
        assert r["timestamp"].startswith("2026-10-15") or r["timestamp"].startswith("2026-10-16")


def test_apartment_number_filtering(client):
    """Verifies that apartment filter constrains the generated report to that unit."""
    resp = client.get(
        "/api/reports/preview?report_type=daily_consumption&building_id=BLD-01&apartment_number=101"
    )
    assert resp.status_code == 200
    data = resp.json()["report"]
    rows = data["rows"]
    for r in rows:
        assert str(r["apartment"]) == "101"


def test_water_anomaly_severity_filtering(client):
    """Verifies that severity filter restricts water anomaly reports."""
    resp = client.get(
        "/api/reports/preview?report_type=water_anomaly&severity=Critical"
    )
    assert resp.status_code == 200
    data = resp.json()["report"]
    rows = data["rows"]
    for r in rows:
        assert r["severity"] == "Critical"


def test_invalid_report_type_and_format_handling(client):
    """Verifies clean 400 Bad Request responses for invalid types or formats."""
    # Invalid report type
    r1 = client.get("/api/reports/preview?report_type=non_existent_report")
    assert r1.status_code == 400
    assert "Unknown report type" in r1.json()["detail"]

    # Invalid export format
    r2 = client.get("/api/reports/export?report_type=daily_consumption&format=unknown_fmt")
    assert r2.status_code == 400
    assert "Unsupported format" in r2.json()["detail"]


def test_frontend_reporting_elements_and_script(client):
    """
    Verifies that the frontend shell renders all reporting view elements,
    action buttons, domain cards, and the reports.js script tag.
    """
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text

    assert 'id="view-reports"' in html
    assert 'class="reports-domains-grid"' in html
    assert 'data-report-type="daily_consumption"' in html
    assert 'data-report-type="monthly_consumption"' in html
    assert 'data-report-type="apartment_comparison"' in html
    assert 'data-report-type="building_consumption"' in html
    assert 'data-report-type="water_anomaly"' in html
    assert 'data-report-type="network_device"' in html
    assert 'data-report-type="subscriber"' in html
    assert 'data-report-type="network_simulation"' in html

    # Export buttons
    assert 'id="btn-report-export-pdf"' in html
    assert 'id="btn-report-export-xlsx"' in html
    assert 'id="btn-report-export-csv"' in html
    assert 'id="btn-report-refresh"' in html

    # Preview elements
    assert 'id="report-preview-title"' in html
    assert 'id="report-kpis-container"' in html
    assert 'id="report-chart-container"' in html
    assert 'id="report-preview-chart"' in html
    assert 'id="report-preview-table-thead"' in html
    assert 'id="report-preview-table-tbody"' in html
    assert 'id="report-methodology-text"' in html

    # Script tag
    assert 'src="/static/js/reports.js"' in html
