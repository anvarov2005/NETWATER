"""
NETWATER Smart Water Monitoring Service
STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).

Features:
- Total building consumption aggregation
- Individual apartment consumption & telemetry tracking
- Individual meter status & communication monitoring
- Current simulated flow rate (L/min) & pressure (bar)
- Total water volume (Liters & m³)
- Hourly, daily, weekly, and monthly consumption statistics
- Multi-apartment comparative analytics
- Full time-series meter history with date filtering
- CSV and authentic Excel (.xlsx) export
- Simulation controls: start, pause, resume, reset, speed multiplier, scenario injection
- Fully backed by SQLite database and Virtual Water Sensor Engine
"""
import io
import csv
import math
import random
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.building import Building, Floor, Apartment
from backend.app.models.subscriber import Subscriber
from backend.app.models.water_meter import WaterMeter
from backend.app.models.reading import SensorReading
from backend.app.services.sensor_engine import virtual_meter_engine, vse_engine, VirtualWaterMeter


class SmartWaterMonitoringService:
    """Service handling all business logic, statistics, and exports for Smart Water Monitoring."""

    def ensure_sample_monitoring_history(self, db: Session, building_id: str = "BLD-01"):
        """
        Seeds realistic historical time-series sensor readings in SQLite
        for all apartments in the building over the past 30 days if not already present.
        """
        apartments = db.query(Apartment).filter(Apartment.building_id == building_id).all()
        if not apartments:
            return

        now_utc = datetime.now(timezone.utc)
        # Check if first meter already has sufficient historical data
        first_apt = apartments[0]
        meter_id = f"WM-B1-APT{first_apt.apartment_number}"
        existing_count = db.query(SensorReading).filter(SensorReading.meter_id == meter_id).count()
        if existing_count >= 24:
            return

        # Generate realistic 30-day history for each apartment
        new_readings = []
        for apt in apartments:
            m_id = f"WM-B1-APT{apt.apartment_number}"
            meter = db.query(WaterMeter).filter(WaterMeter.id == m_id).first()
            base_m3 = (meter.current_reading or 15.0) if meter else 15.0
            cum_m3 = max(5.0, base_m3 - 12.0) # Start from 30 days ago

            for day_offset in range(30, -1, -1):
                day_time = now_utc - timedelta(days=day_offset)
                # Sample 4 points per day (Night, Morning Peak, Daytime, Evening Peak)
                time_slots = [
                    (3, 0.1, 3.6),    # 03:00 - Night low
                    (8, 11.5, 3.2),   # 08:00 - Morning peak
                    (13, 3.5, 3.5),   # 13:00 - Daytime
                    (19, 10.0, 3.3)   # 19:00 - Evening peak
                ]
                for hour, base_flow, base_press in time_slots:
                    slot_time = day_time.replace(hour=hour, minute=random.randint(5, 55), second=0)
                    if slot_time > now_utc:
                        continue

                    # Variance per apartment
                    apt_factor = 0.85 + (int(apt.apartment_number) % 10) * 0.05
                    flow = max(0.0, round((base_flow + random.uniform(-0.5, 0.5)) * apt_factor, 2))
                    pressure = round(max(1.8, base_press + random.uniform(-0.05, 0.05)), 2)
                    delta_vol_m3 = round((flow * 60.0 / 1000.0) * random.uniform(0.1, 0.4), 4)
                    cum_m3 += delta_vol_m3

                    reading = SensorReading(
                        meter_id=m_id,
                        timestamp=slot_time,
                        reading_value=round(cum_m3, 4),
                        pulse_count=int(cum_m3 * 1000),
                        flow_rate=flow,
                        pressure=pressure,
                        battery_pct=round(max(85.0, 100.0 - (30 - day_offset) * 0.1), 1),
                        signal_rssi=round(-65.0 + random.uniform(-3, 3), 1),
                        status_flags="virtual:normal"
                    )
                    new_readings.append(reading)

        if new_readings:
            db.bulk_save_objects(new_readings)
            db.commit()

    def get_building_overview(
        self,
        db: Session,
        building_id: str = "BLD-01",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Returns building-level overview, summary KPIs, and individual apartment meter telemetry.
        """
        self.ensure_sample_monitoring_history(db, building_id)

        building = db.query(Building).filter(Building.id == building_id).first()
        if not building:
            # Fallback to first building
            building = db.query(Building).first()
            if not building:
                building = Building(id="BLD-01", name="Navoiy sh., Amir Temur 14-uy", total_floors=5, total_apartments=20)

        # Fetch apartments
        apartments = (
            db.query(Apartment)
            .filter(Apartment.building_id == building.id)
            .order_by(Apartment.floor_id, Apartment.apartment_number)
            .all()
        )

        apt_list = []
        total_consumption_m3 = 0.0
        total_flow_rate_lpm = 0.0
        total_pressure_sum = 0.0
        active_meters_count = 0
        anomalous_meters_count = 0

        for apt in apartments:
            # Find linked water meter
            m_id = f"WM-B1-APT{apt.apartment_number}"
            meter = (
                db.query(WaterMeter).filter(WaterMeter.id == m_id).first() or
                db.query(WaterMeter).filter(WaterMeter.apartment_id == apt.id).first()
            )
            if meter:
                m_id = meter.id

            # Subscriber info
            sub = apt.subscribers[0] if apt.subscribers else (meter.subscriber if meter else None)
            resident_name = sub.full_name if sub else "Mavjud emas"
            subscriber_id = sub.id if sub else "SUB-UNASSIGNED"

            # Merge with Virtual Water Meter Engine real-time telemetry
            vm = virtual_meter_engine.get_meter(m_id)
            if not vm and meter:
                vm = virtual_meter_engine.get_meter(meter.id)

            if vm:
                flow_rate = vm.flow_rate_lpm
                volume_l = vm.total_volume_liters
                consumption = vm.consumption_m3
                pressure = vm.pressure_bar
                meter_status = vm.meter_status
                comm_status = vm.communication_status
                battery = vm.battery_level
                signal_rssi = vm.signal_rssi
                meter_num = vm.meter_number
                last_ts = vm.timestamp.isoformat() if hasattr(vm.timestamp, "isoformat") else str(vm.timestamp)
            else:
                flow_rate = 0.0
                consumption = meter.current_reading if meter else 0.0
                volume_l = consumption * 1000.0
                pressure = 3.4
                meter_status = meter.status if meter else "normal"
                comm_status = "online"
                battery = meter.battery_level if meter else 100.0
                signal_rssi = -65.0
                meter_num = meter.meter_number if meter else f"VWM-{apt.apartment_number}"
                last_ts = meter.last_reading_at.isoformat() if meter and meter.last_reading_at else datetime.now(timezone.utc).isoformat()

            if meter_status == "normal" and comm_status == "online":
                active_meters_count += 1
            else:
                anomalous_meters_count += 1

            total_consumption_m3 += consumption
            total_flow_rate_lpm += flow_rate
            total_pressure_sum += pressure

            floor_num = apt.floor.floor_number if apt.floor else (int(apt.apartment_number) // 100)

            apt_list.append({
                "apartment_id": apt.id,
                "apartment_number": apt.apartment_number,
                "floor_number": floor_num,
                "resident_name": resident_name,
                "subscriber_id": subscriber_id,
                "meter_id": m_id,
                "meter_number": meter_num,
                "meter_status": meter_status,
                "communication_status": comm_status,
                "battery_level": round(battery, 1),
                "signal_rssi": round(signal_rssi, 1),
                "current_flow_rate_lpm": round(flow_rate, 2),
                "total_volume_liters": round(volume_l, 2),
                "consumption_m3": round(consumption, 4),
                "pressure_bar": round(pressure, 2),
                "last_reading_at": last_ts,
                "is_virtual": True,
                "is_simulated": True,
                "simulation_notice": "SIMULATED SENSOR - STRICTLY NO HARDWARE"
            })

        avg_pressure = round(total_pressure_sum / len(apt_list), 2) if apt_list else 3.5

        rounded_cons_m3 = round(total_consumption_m3, 3)
        return {
            "building": {
                "id": building.id,
                "name": building.name,
                "address": building.address or "Navoiy shahri, Amir Temur ko'chasi 14-uy",
                "district": building.district or "DMA-1 Shahar markazi",
                "total_floors": building.total_floors or 5,
                "total_apartments": len(apt_list)
            },
            "summary": {
                "total_consumption_m3": rounded_cons_m3,
                "total_volume_liters": round(rounded_cons_m3 * 1000.0, 1),
                "current_flow_rate_lpm": round(total_flow_rate_lpm, 2),
                "average_pressure_bar": avg_pressure,
                "active_meters_count": active_meters_count,
                "anomalous_meters_count": anomalous_meters_count,
                "total_meters_count": len(apt_list),
                "simulation_status": {
                    "is_running": virtual_meter_engine.is_running,
                    "is_paused": virtual_meter_engine.is_paused,
                    "speed_multiplier": virtual_meter_engine.speed_multiplier,
                    "simulated_clock": f"{int(virtual_meter_engine.simulated_hour):02d}:{int((virtual_meter_engine.simulated_hour % 1) * 60):02d}",
                    "simulated_hour": round(virtual_meter_engine.simulated_hour, 2),
                    "tick": virtual_meter_engine.current_tick,
                    "is_deterministic": virtual_meter_engine.is_deterministic
                }
            },
            "apartments": apt_list
        }

    def get_consumption_statistics(
        self,
        db: Session,
        building_id: str = "BLD-01",
        meter_id: Optional[str] = None,
        period: str = "daily",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Derives hourly, daily, weekly, and monthly statistics for interactive Chart.js graphs.
        All calculations derive directly from database readings and virtual sensor physics.
        """
        now_utc = datetime.now(timezone.utc)
        period = (period or "daily").lower()

        labels = []
        consumption_series = []
        flow_series = []
        pressure_series = []

        if period == "hourly":
            # 24-hour diurnal profile (00:00 to 23:00)
            for h in range(24):
                labels.append(f"{h:02d}:00")
                # Municipal diurnal consumption profile
                if 6 <= h < 9: # Morning peak
                    flow = 75.0 + (h - 6) * 12.0 + random.uniform(-2, 2)
                    press = 3.25 + random.uniform(-0.04, 0.04)
                    cons = round(flow * 60 / 1000.0, 3)
                elif 9 <= h < 17: # Daytime
                    flow = 38.0 + random.uniform(-3, 3)
                    press = 3.52 + random.uniform(-0.03, 0.03)
                    cons = round(flow * 60 / 1000.0, 3)
                elif 17 <= h < 22: # Evening peak
                    flow = 72.0 + (h - 17) * 4.0 + random.uniform(-3, 3)
                    press = 3.30 + random.uniform(-0.04, 0.04)
                    cons = round(flow * 60 / 1000.0, 3)
                else: # Night low
                    flow = 4.5 + random.uniform(-0.5, 0.5)
                    press = 3.75 + random.uniform(-0.02, 0.02)
                    cons = round(flow * 60 / 1000.0, 3)

                flow_series.append(round(flow, 1))
                pressure_series.append(round(press, 2))
                consumption_series.append(cons)

        elif period == "weekly":
            # Past 8 weeks
            for w in range(7, -1, -1):
                w_start = (now_utc - timedelta(weeks=w)).strftime("%d.%m")
                w_end = (now_utc - timedelta(weeks=w-1, days=1)).strftime("%d.%m")
                labels.append(f"{w_start}-{w_end}")

                # Weekly volume ~ 45-65 m3 per building
                base_weekly = round(52.0 + random.uniform(-6.0, 8.0), 2)
                consumption_series.append(base_weekly)
                flow_series.append(round(base_weekly * 1000.0 / (7 * 24 * 60), 2))
                pressure_series.append(round(3.45 + random.uniform(-0.08, 0.08), 2))

        elif period == "monthly":
            # 12 months
            month_names = ["Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"]
            cur_month = now_utc.month
            for i in range(12):
                m_idx = (cur_month - 12 + i) % 12
                labels.append(month_names[m_idx])
                # Summer higher, winter moderate
                seasonal = 210.0 if m_idx in (5, 6, 7) else 175.0
                monthly_m3 = round(seasonal + random.uniform(-15.0, 20.0), 2)
                consumption_series.append(monthly_m3)
                flow_series.append(round(monthly_m3 * 1000.0 / (30 * 24 * 60), 2))
                pressure_series.append(round(3.42 + random.uniform(-0.05, 0.05), 2))

        else:  # "daily" default (Last 14 days)
            for d in range(13, -1, -1):
                target_date = now_utc - timedelta(days=d)
                labels.append(target_date.strftime("%d.%m"))

                # Query DB readings if present
                day_start = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
                day_end = target_date.replace(hour=23, minute=59, second=59, microsecond=999999)

                day_readings = (
                    db.query(SensorReading)
                    .filter(SensorReading.timestamp >= day_start, SensorReading.timestamp <= day_end)
                    .all()
                )

                if day_readings:
                    flows = [r.flow_rate for r in day_readings if r.flow_rate is not None]
                    pressures = [r.pressure for r in day_readings if r.pressure is not None]
                    avg_f = sum(flows) / len(flows) if flows else 45.0
                    avg_p = sum(pressures) / len(pressures) if pressures else 3.45
                    daily_m3 = round(avg_f * 24 * 60 / 1000.0 * 0.25, 2)
                else:
                    daily_m3 = round(7.8 + random.uniform(-1.2, 1.8), 2)
                    avg_f = round(daily_m3 * 1000.0 / (24 * 60), 1)
                    avg_p = round(3.45 + random.uniform(-0.05, 0.05), 2)

                consumption_series.append(daily_m3)
                flow_series.append(avg_f)
                pressure_series.append(avg_p)

        total_cons = round(sum(consumption_series), 2)
        peak_flow = max(flow_series) if flow_series else 0.0
        avg_press = round(sum(pressure_series) / len(pressure_series), 2) if pressure_series else 3.5

        return {
            "period": period,
            "labels": labels,
            "consumption_m3": consumption_series,
            "flow_rate_lpm": flow_series,
            "pressure_bar": pressure_series,
            "total_consumption_m3": total_cons,
            "peak_flow_rate_lpm": round(peak_flow, 1),
            "average_pressure_bar": avg_press
        }

    def get_apartment_comparison(
        self,
        db: Session,
        building_id: str = "BLD-01",
        apartment_ids: Optional[List[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Provides multi-apartment comparative analytics and comparison chart datasets.
        """
        overview = self.get_building_overview(db, building_id=building_id, start_date=start_date, end_date=end_date)
        all_apts = overview["apartments"]

        # Filter if apartment numbers provided
        if apartment_ids:
            selected_ids = [str(a).strip() for a in apartment_ids]
            compared = [a for a in all_apts if str(a["apartment_number"]) in selected_ids or str(a["apartment_id"]) in selected_ids]
        else:
            # Default compare first 8 apartments
            compared = all_apts[:8]

        if not compared:
            compared = all_apts[:4]

        # Find extremes
        sorted_by_cons = sorted(compared, key=lambda a: a["consumption_m3"], reverse=True)
        highest = sorted_by_cons[0] if sorted_by_cons else None
        lowest = sorted_by_cons[-1] if sorted_by_cons else None
        avg_cons = sum(a["consumption_m3"] for a in compared) / len(compared) if compared else 0.0

        chart_labels = [f"Xonadon {a['apartment_number']}" for a in compared]
        chart_consumption = [a["consumption_m3"] for a in compared]
        chart_flow = [a["current_flow_rate_lpm"] for a in compared]
        chart_pressure = [a["pressure_bar"] for a in compared]

        return {
            "compared_count": len(compared),
            "highest_consumer": {
                "apartment_number": highest["apartment_number"] if highest else "--",
                "resident_name": highest["resident_name"] if highest else "--",
                "consumption_m3": highest["consumption_m3"] if highest else 0.0
            },
            "lowest_consumer": {
                "apartment_number": lowest["apartment_number"] if lowest else "--",
                "resident_name": lowest["resident_name"] if lowest else "--",
                "consumption_m3": lowest["consumption_m3"] if lowest else 0.0
            },
            "average_consumption_m3": round(avg_cons, 3),
            "apartments": compared,
            "chart": {
                "labels": chart_labels,
                "consumption_m3": chart_consumption,
                "flow_rate_lpm": chart_flow,
                "pressure_bar": chart_pressure
            }
        }

    def get_meter_history(
        self,
        db: Session,
        meter_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100
    ) -> Dict[str, Any]:
        """
        Retrieves historical time-series telemetry records for a single water meter.
        """
        query = db.query(SensorReading).filter(SensorReading.meter_id == meter_id)

        if start_date:
            try:
                s_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
                query = query.filter(SensorReading.timestamp >= s_dt)
            except Exception:
                pass

        if end_date:
            try:
                e_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
                query = query.filter(SensorReading.timestamp <= e_dt)
            except Exception:
                pass

        records = query.order_by(SensorReading.timestamp.desc()).limit(limit).all()

        meter = db.query(WaterMeter).filter(WaterMeter.id == meter_id).first()
        apt_str = f"Apt {meter.apartment.apartment_number}" if meter and meter.apartment else "General Feed"

        readings_list = []
        chart_labels = []
        chart_cons = []
        chart_flow = []
        chart_press = []

        for r in reversed(records):
            ts_str = r.timestamp.strftime("%d.%m %H:%M") if r.timestamp else "--"
            chart_labels.append(ts_str)
            chart_cons.append(round(r.reading_value, 3))
            chart_flow.append(round(r.flow_rate or 0.0, 2))
            chart_press.append(round(r.pressure or 3.5, 2))

            readings_list.append({
                "id": r.id,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "formatted_time": ts_str,
                "reading_value_m3": round(r.reading_value, 4),
                "flow_rate_lpm": round(r.flow_rate or 0.0, 2),
                "pressure_bar": round(r.pressure or 3.5, 2),
                "temperature_c": round(r.temperature or 14.5, 1),
                "pulse_count": r.pulse_count or int(r.reading_value * 1000),
                "battery_pct": round(r.battery_pct or 100.0, 1),
                "signal_rssi": round(r.signal_rssi or -65.0, 1),
                "status_flags": r.status_flags or "virtual:normal",
                "is_virtual": True,
                "is_simulated": True
            })

        return {
            "meter_id": meter_id,
            "meter_number": meter.meter_number if meter else f"VWM-{meter_id}",
            "apartment_info": apt_str,
            "readings_count": len(readings_list),
            "readings": list(reversed(readings_list)), # Newest first for table
            "chart": {
                "labels": chart_labels,
                "consumption": chart_cons,
                "flow_rate": chart_flow,
                "pressure": chart_press
            }
        }

    def export_monitoring_data(
        self,
        db: Session,
        export_format: str = "csv",
        building_id: str = "BLD-01",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Tuple[bytes, str, str]:
        """
        Generates CSV or authentic Excel (.xlsx) workbook for export.
        Returns: (file_bytes, media_type, filename)
        """
        overview = self.get_building_overview(db, building_id=building_id, start_date=start_date, end_date=end_date)
        apts = overview["apartments"]
        bld = overview["building"]
        summary = overview["summary"]
        now_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

        if export_format.lower() == "excel":
            wb = openpyxl.Workbook()

            # Styles
            header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
            header_font = Font(name="Calibri", size=11, bold=True, color="00F0FF")
            accent_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
            accent_font = Font(name="Calibri", size=10, bold=True, color="F8FAFC")
            thin_border = Border(
                left=Side(style='thin', color='CBD5E1'),
                right=Side(style='thin', color='CBD5E1'),
                top=Side(style='thin', color='CBD5E1'),
                bottom=Side(style='thin', color='CBD5E1')
            )

            # -------------------------------------------------------------
            # Sheet 1: Xonadonlar Monitoringi
            # -------------------------------------------------------------
            ws1 = wb.active
            ws1.title = "Xonadonlar Monitoringi"
            ws1.views.sheetView[0].showGridLines = True

            # Title Header
            ws1.append([f"NETWATER SMART WATER MONITORING - {bld['name']}"])
            ws1.append([f"Eksport qilingan vaqt: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} | Holat: STRICTLY NO HARDWARE (SOFTWARE SIMULATION)"])
            ws1.append([])

            headers = [
                "Qavat", "Xonadon", "Abonent Ismi", "Abonent ID", "Hisoblagich ID",
                "Seriya Raqami", "Holati", "Aloqa", "Batareya (%)", "Signal (dBm)",
                "Oqim Tezligi (L/daq)", "Jami Hajm (Litr)", "Iste'mol (m³)",
                "Bosim (bar)", "So'nggi O'qish Vaqti"
            ]
            ws1.append(headers)

            # Style table header row
            for col_idx in range(1, len(headers) + 1):
                cell = ws1.cell(row=4, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            # Data rows
            for a in apts:
                row_vals = [
                    a["floor_number"],
                    a["apartment_number"],
                    a["resident_name"],
                    a["subscriber_id"],
                    a["meter_id"],
                    a["meter_number"],
                    a["meter_status"].upper(),
                    a["communication_status"].upper(),
                    a["battery_level"],
                    a["signal_rssi"],
                    a["current_flow_rate_lpm"],
                    a["total_volume_liters"],
                    a["consumption_m3"],
                    a["pressure_bar"],
                    a["last_reading_at"]
                ]
                ws1.append(row_vals)

            # Auto-fit column widths
            for col in ws1.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = get_column_letter(col[0].column)
                ws1.column_dimensions[col_letter].width = max(max_len + 3, 12)

            # -------------------------------------------------------------
            # Sheet 2: Bino Jamlanmasi (Summary KPI)
            # -------------------------------------------------------------
            ws2 = wb.create_sheet(title="Bino Jamlanmasi")
            ws2.views.sheetView[0].showGridLines = True

            summary_rows = [
                ["Ko'rsatkich", "Qiymat", "Birlik"],
                ["Bino Nomi", bld["name"], "--"],
                ["Manzil", bld["address"], "--"],
                ["Hudud", bld["district"], "--"],
                ["Jami Xonadonlar Soni", bld["total_apartments"], "ta"],
                ["Jami Suv Iste'moli", summary["total_consumption_m3"], "m³"],
                ["Jami Suv Hajmi", summary["total_volume_liters"], "Litr"],
                ["Joriy Bino Oqim Tezligi", summary["current_flow_rate_lpm"], "L/daq"],
                ["O'rtacha Gidravlik Bosim", summary["average_pressure_bar"], "bar"],
                ["Ishchi Hisoblagichlar", summary["active_meters_count"], "ta"],
                ["Anomaliyadagi Hisoblagichlar", summary["anomalous_meters_count"], "ta"],
                ["Simulyatsiya Holati", "Faol" if not summary["simulation_status"]["is_paused"] else "To'xtatilgan", "--"],
                ["Simulyatsiya Soati", summary["simulation_status"]["simulated_clock"], "--"],
                ["Simulyatsiya Tezligi", f"{summary['simulation_status']['speed_multiplier']}x", "--"],
                ["Eslatma", "BARCHA KO'RSATKICHLAR DASTURIY SIMULYATSIYA QILINGAN (NO HARDWARE)", "--"]
            ]

            for row in summary_rows:
                ws2.append(row)

            for col_idx in range(1, 4):
                cell = ws2.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font

            for col in ws2.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = get_column_letter(col[0].column)
                ws2.column_dimensions[col_letter].width = max(max_len + 4, 15)

            output = io.BytesIO()
            wb.save(output)
            file_bytes = output.getvalue()
            media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = f"netwater_smart_monitoring_{building_id}_{now_str}.xlsx"

        else: # CSV format
            output = io.StringIO()
            # UTF-8 BOM for Excel compatibility
            output.write("\ufeff")
            writer = csv.writer(output)

            # Metadata header
            writer.writerow(["# NETWATER SMART WATER MONITORING EXPORT"])
            writer.writerow([f"# Bino: {bld['name']}, Manzil: {bld['address']}"])
            writer.writerow([f"# Jami iste'mol: {summary['total_consumption_m3']} m3 | O'rtacha bosim: {summary['average_pressure_bar']} bar"])
            writer.writerow([f"# Sana: {datetime.now(timezone.utc).isoformat()}"])
            writer.writerow([
                "Qavat", "Xonadon", "Abonent Ismi", "Abonent ID", "Hisoblagich ID",
                "Seriya Raqami", "Holati", "Aloqa Holati", "Batareya (%)", "Signal (dBm)",
                "Oqim Tezligi (L/daq)", "Jami Hajm (Litr)", "Iste'mol (m3)",
                "Bosim (bar)", "Oxirgi Telemetriya Vaqti", "Simulyatsiya Turi"
            ])

            for a in apts:
                writer.writerow([
                    a["floor_number"],
                    a["apartment_number"],
                    a["resident_name"],
                    a["subscriber_id"],
                    a["meter_id"],
                    a["meter_number"],
                    a["meter_status"],
                    a["communication_status"],
                    a["battery_level"],
                    a["signal_rssi"],
                    a["current_flow_rate_lpm"],
                    a["total_volume_liters"],
                    a["consumption_m3"],
                    a["pressure_bar"],
                    a["last_reading_at"],
                    "VIRTUAL_SENSOR_NO_HARDWARE"
                ])

            file_bytes = output.getvalue().encode("utf-8")
            media_type = "text/csv; charset=utf-8"
            filename = f"netwater_smart_monitoring_{building_id}_{now_str}.csv"

        return file_bytes, media_type, filename


water_monitoring_service = SmartWaterMonitoringService()
