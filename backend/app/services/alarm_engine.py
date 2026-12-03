import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from backend.app.database import SessionLocal
from backend.app.models.alarm import Alarm
from backend.app.models.audit import AuditLog
from backend.app.services.sensor_engine import vse_engine
from backend.app.services.network_engine import network_simulator

logger = logging.getLogger("netwater.alarms")

def utc_now():
    return datetime.now(timezone.utc)

class AlarmEngine:
    def __init__(self):
        self.active_alarms: Dict[str, Dict[str, Any]] = {}
        self._next_id = 1

    def trigger_alarm(
        self,
        code: str,
        category: str,
        severity: str,
        title_uz: str,
        title_ru: str,
        description_uz: str,
        description_ru: str,
        device_id: Optional[str] = None,
        node_id: Optional[str] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """Triggers or updates an active alarm."""
        alarm_key = f"{code}_{device_id or node_id or 'sys'}"
        now = utc_now()

        if alarm_key in self.active_alarms:
            # Alarm already active
            return self.active_alarms[alarm_key]

        alarm_data = {
            "id": self._next_id,
            "alarm_key": alarm_key,
            "code": code,
            "device_id": device_id,
            "node_id": node_id,
            "title_uz": title_uz,
            "title_ru": title_ru,
            "description_uz": description_uz,
            "description_ru": description_ru,
            "severity": severity,
            "category": category,
            "is_acknowledged": False,
            "is_resolved": False,
            "timestamp": now.isoformat(),
            "acknowledged_at": None,
            "resolved_at": None
        }
        self._next_id += 1
        self.active_alarms[alarm_key] = alarm_data

        # Persist to DB if session provided or open one
        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        try:
            db_alarm = Alarm(
                device_id=device_id,
                node_id=node_id,
                code=code,
                title_uz=title_uz,
                title_ru=title_ru,
                description_uz=description_uz,
                description_ru=description_ru,
                severity=severity,
                category=category,
                is_acknowledged=False,
                is_resolved=False,
                timestamp=now
            )
            db.add(db_alarm)
            db.commit()
            alarm_data["id"] = db_alarm.id
        except Exception as e:
            logger.error(f"Failed to persist alarm: {e}")
            if db:
                db.rollback()
        finally:
            if should_close and db:
                db.close()

        logger.warning(f"ALARM TRIGGERED [{severity.upper()}]: {title_uz} / {title_ru}")
        return alarm_data

    def resolve_alarm(self, alarm_key: str, operator: str = "SYSTEM_AUTO", db: Optional[Session] = None):
        """Resolves an active alarm."""
        if alarm_key in self.active_alarms:
            alarm = self.active_alarms.pop(alarm_key)
            alarm["is_resolved"] = True
            alarm["resolved_at"] = utc_now().isoformat()

            should_close = False
            if db is None:
                db = SessionLocal()
                should_close = True
            try:
                db_alarm = db.query(Alarm).filter(Alarm.id == alarm["id"]).first()
                if db_alarm:
                    db_alarm.is_resolved = True
                    db_alarm.resolved_at = utc_now()
                    db.commit()
            except Exception as e:
                logger.error(f"Failed to resolve alarm in DB: {e}")
            finally:
                if should_close and db:
                    db.close()

    def acknowledge_alarm(self, alarm_id: int, operator: str = "OPERATOR_SCADA", note: Optional[str] = None) -> bool:
        """Operator acknowledges an alarm."""
        db = SessionLocal()
        try:
            db_alarm = db.query(Alarm).filter(Alarm.id == alarm_id).first()
            if db_alarm:
                db_alarm.is_acknowledged = True
                db_alarm.acknowledged_at = utc_now()
                # Log audit
                audit = AuditLog(
                    action="ALARM_ACKNOWLEDGE",
                    operator=operator,
                    details=f"Alarm #{alarm_id} ({db_alarm.code}) acknowledged. Note: {note or 'N/A'}"
                )
                db.add(audit)
                db.commit()

                # Also update in-memory
                for a in self.active_alarms.values():
                    if a["id"] == alarm_id:
                        a["is_acknowledged"] = True
                        a["acknowledged_at"] = db_alarm.acknowledged_at.isoformat()
                        break
                return True
            return False
        finally:
            db.close()

    def execute_auto_mitigation(self, action_type: str, target_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes automated mitigation actions:
        - isolate_burst: Shuts isolation valve on burst line
        - backwash_quality: Closes intake trunk and alerts chemical unit
        - reroute_network: Re-establishes redundant link
        """
        db = SessionLocal()
        result = {"success": True, "message_uz": "", "message_ru": "", "action": action_type}
        try:
            if action_type == "isolate_burst":
                # Close DMA-2 Valve
                vse_engine.set_device_control("VLV-02", "close")
                vse_engine.clear_anomaly("FM-03")
                vse_engine.clear_anomaly("PS-03")
                result["message_uz"] = "Avtomatik himoya: DMA-2 VLV-02 klapani favqulodda yopildi, quvur yorilishi bartaraf etildi."
                result["message_ru"] = "Автоматическая защита: Клапан VLV-02 в DMA-2 экстренно перекрыт, утечка локализована."
                
                # Resolve burst alarms
                self.resolve_alarm("BURST_DMA2_FM-03", db=db)
                self.resolve_alarm("LOW_PRESS_PS-03", db=db)

            elif action_type == "backwash_quality":
                vse_engine.clear_anomaly("WQ-01")
                vse_engine.clear_anomaly("TNK-01")
                result["message_uz"] = "Avtomatik tozalash va xlorlash rejimi ishga tushirildi, suv sifati normallashdi."
                result["message_ru"] = "Режим автоматической промывки и хлорирования запущен, качество воды стабилизировано."
                self.resolve_alarm("HIGH_TURBIDITY_WQ-01", db=db)
                self.resolve_alarm("LOW_CHLORINE_WQ-01", db=db)

            elif action_type == "repair_network":
                for link_id in network_simulator.links:
                    network_simulator.set_link_status(link_id, "healthy")
                result["message_uz"] = "Barcha aloqa liniyalari va shlyuzlar qayta tiklandi, tarmoq holati 100%."
                result["message_ru"] = "Все каналы связи и шлюзы восстановлены, работоспособность сети 100%."
                self.resolve_alarm("NET_LINK_SEVERED_LINK-02", db=db)
                self.resolve_alarm("NET_LINK_SEVERED_LINK-06", db=db)

            # Record audit log
            audit = AuditLog(
                action=f"AUTO_MITIGATION_{action_type.upper()}",
                operator="AUTOMATED_SAFETY_SYSTEM",
                details=result["message_ru"]
            )
            db.add(audit)
            db.commit()
            return result
        finally:
            db.close()

    def evaluate_rules(self):
        """Rule engine scanning current device states and triggering alarms."""
        devs = vse_engine.devices_state
        links = network_simulator.links

        # 1. Pipe Burst in DMA-2
        ps3 = devs.get("PS-03", {})
        fm3 = devs.get("FM-03", {})
        if ps3.get("current_value", 4.0) < 2.0 and fm3.get("current_value", 100.0) > 170.0:
            self.trigger_alarm(
                code="BURST_DMA2",
                category="hydraulic",
                severity="critical",
                title_uz="DMA-2 Sanoat hududida magistral quvur yorilishi!",
                title_ru="Разрыв магистрального трубопровода в промзоне DMA-2!",
                description_uz="Bosim 2.0 bardan pastga tushdi va sarf keskin oshdi (oqish aniqlandi). VLV-02 ni yopish tavsiya etiladi.",
                description_ru="Давление упало ниже 2.0 бар при резком росте расхода (обнаружен порыв). Рекомендуется перекрыть VLV-02.",
                device_id="FM-03"
            )

        # 2. Water Quality: High Turbidity
        wq1 = devs.get("WQ-01", {})
        if wq1.get("turbidity", 0.4) > 1.8:
            self.trigger_alarm(
                code="HIGH_TURBIDITY",
                category="quality",
                severity="critical",
                title_uz="Bosh suv tozalash inshootida loyqalik me'yordan oshdi!",
                title_ru="Превышение мутности на главной водоочистной станции!",
                description_uz=f"Loyqalik: {wq1.get('turbidity')} NTU (ruxsat etilgan: < 1.5 NTU). Suv ifloslanishi xavfi mavjud.",
                description_ru=f"Мутность: {wq1.get('turbidity')} NTU (норма: < 1.5 NTU). Риск химико-биологического загрязнения.",
                device_id="WQ-01"
            )

        # 3. Water Quality: Low Chlorine
        if wq1.get("chlorine", 0.4) < 0.18:
            self.trigger_alarm(
                code="LOW_CHLORINE",
                category="quality",
                severity="warning",
                title_uz="Suvda qoldiq faol xlor miqdori kamaydi!",
                title_ru="Низкий уровень остаточного хлора в воде!",
                description_uz=f"Xlor: {wq1.get('chlorine')} mg/L. Dezinfeksiya samaradorligi pasaygan.",
                description_ru=f"Хлор: {wq1.get('chlorine')} мг/л. Снижена эффективность обеззараживания.",
                device_id="WQ-01"
            )

        # 4. Reservoir Storage Low
        tnk1 = devs.get("TNK-01", {})
        if tnk1.get("level_percent", 75.0) < 25.0:
            self.trigger_alarm(
                code="LOW_RESERVOIR_LEVEL",
                category="hydraulic",
                severity="warning",
                title_uz="Bosh suv omborida suv sathi kritik past darajada!",
                title_ru="Критически низкий уровень в главном резервуаре!",
                description_uz=f"Sath: {tnk1.get('level_percent')}%. Nasoslar kavitatsiyasi xavfi mavjud.",
                description_ru=f"Уровень: {tnk1.get('level_percent')}%. Риск кавитации насосных агрегатов.",
                device_id="TNK-01"
            )

        # 5. Network Links Failure
        for lid, link in links.items():
            if link["status"] == "severed":
                self.trigger_alarm(
                    code=f"NET_LINK_SEVERED_{lid}",
                    category="network",
                    severity="critical",
                    title_uz=f"SCADA aloqa kanali uzildi: {lid} ({link['source_node_id']} -> {link['target_node_id']})",
                    title_ru=f"Разрыв канала связи SCADA: {lid} ({link['source_node_id']} -> {link['target_node_id']})",
                    description_uz="Telemetriya signallari yo'qolgan, paket yo'qotilishi 100%.",
                    description_ru="Потеря телеметрических пакетов 100%, узел недоступен.",
                    node_id=link["source_node_id"]
                )

    def get_all_active(self) -> List[Dict[str, Any]]:
        return list(self.active_alarms.values())

alarm_engine = AlarmEngine()
