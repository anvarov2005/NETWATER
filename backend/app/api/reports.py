"""
NETWATER Reporting REST API Router
Exposes endpoints for catalog discovery, filter choices, live data preview,
and multi-format export (PDF, Excel XLSX, CSV) across all 8 reporting domains.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, Query, HTTPException, Response
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.services.reporting_service import reporting_service

router = APIRouter(prefix="/api/reports", tags=["Academic & Industrial Reports"])


@router.get("/types")
def get_report_types():
    """Returns catalog of all 8 supported NETWATER report types."""
    return {
        "success": True,
        "count": len(reporting_service.get_report_types()),
        "reports": reporting_service.get_report_types()
    }


@router.get("/filter-options")
def get_filter_options(db: Session = Depends(get_db)):
    """Returns available buildings, apartments, date bounds, and categories from actual DB records."""
    options = reporting_service.get_filter_options(db)
    return {
        "success": True,
        "options": options
    }


@router.get("/data")
@router.get("/preview")
def get_report_data(
    report_type: str = Query("daily_consumption", description="Report domain identifier"),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    building_id: Optional[str] = Query(None, description="Building ID filter (e.g. BLD-01)"),
    apartment_id: Optional[int] = Query(None, description="Apartment primary key ID"),
    apartment_number: Optional[str] = Query(None, description="Apartment unit number (e.g. 101)"),
    severity: Optional[str] = Query(None, description="Alert severity filter"),
    device_type: Optional[str] = Query(None, description="Network device type"),
    status: Optional[str] = Query(None, description="Operational status filter"),
    db: Session = Depends(get_db)
):
    """
    Returns structured report payload with metadata, KPIs, column headers,
    data rows, and methodology notes for live interactive preview.
    """
    try:
        report_data = reporting_service.generate_report_data(
            db=db,
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
            building_id=building_id,
            apartment_id=apartment_id,
            apartment_number=apartment_number,
            severity=severity,
            device_type=device_type,
            status=status
        )
        return {
            "success": True,
            "report": report_data
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate report data: {str(e)}")


@router.get("/export")
def export_report(
    report_type: str = Query("daily_consumption", description="Report domain identifier"),
    format: str = Query("pdf", description="Export format: pdf, xlsx, excel, or csv"),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    building_id: Optional[str] = Query(None, description="Building ID filter"),
    apartment_id: Optional[int] = Query(None, description="Apartment ID"),
    apartment_number: Optional[str] = Query(None, description="Apartment unit number"),
    severity: Optional[str] = Query(None, description="Alert severity"),
    device_type: Optional[str] = Query(None, description="Network device type"),
    status: Optional[str] = Query(None, description="Operational status"),
    db: Session = Depends(get_db)
):
    """
    Downloads the compiled report in the requested format (PDF, Excel XLSX, or CSV).
    Includes actual database records and academic demonstration formatting.
    """
    try:
        report_data = reporting_service.generate_report_data(
            db=db,
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
            building_id=building_id,
            apartment_id=apartment_id,
            apartment_number=apartment_number,
            severity=severity,
            device_type=device_type,
            status=status
        )

        fmt = format.lower().strip()
        if fmt == "pdf":
            file_bytes, media_type, filename = reporting_service.export_pdf(report_data)
        elif fmt in ("xlsx", "excel"):
            file_bytes, media_type, filename = reporting_service.export_excel(report_data)
        elif fmt == "csv":
            file_bytes, media_type, filename = reporting_service.export_csv(report_data)
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported format '{format}'. Supported formats: pdf, xlsx, csv."
            )

        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition"
        }

        return Response(content=file_bytes, media_type=media_type, headers=headers)

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate export file: {str(e)}")
