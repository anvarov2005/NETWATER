import logging
from typing import Dict, Any, List, Optional
from backend.app.services.sensor_engine import vse_engine
from backend.app.services.network_engine import network_simulator
from backend.app.database import SessionLocal
from backend.app.models.audit import AuditLog

logger = logging.getLogger("netwater.scenarios")

class ScenarioManager:
    SCENARIOS = {
        "normal": {
            "id": "normal",
            "name_uz": "Oddiy shahar suv taqsimoti (Me'yor)",
            "name_ru": "Штатное городское водоснабжение (Норма)",
            "description_uz": "Barcha nasoslar, klapanlar va aloqa tarmoqlari me'yoriy parametrlar asosida ishlaydi. Sutkalik suv sarfi grafik bo'yicha tebranadi.",
            "description_ru": "Все насосы, клапаны и каналы связи функционируют в штатном режиме. Суточный график потребления меняется плавно.",
            "category": "operational",
            "difficulty": "Easy"
        },
        "pipe_burst_dma2": {
            "id": "pipe_burst_dma2",
            "name_uz": "Favqulodda: DMA-2 Sanoat zonasida magistral yorilishi",
            "name_ru": "Авария: Разрыв магистрали в промзоне DMA-2",
            "description_uz": "Sanoat zonasiga olib boruvchi magistralda kuchli suv sizib chiqishi (soatiga 80 m3 qo'shimcha yo'qotish). Bosim keskin pasayadi.",
            "description_ru": "Крупная авария на трубопроводе в промзоне с потерей 80 м³/ч воды. Давление в районе падает до критических отметок.",
            "category": "hydraulic",
            "difficulty": "Medium"
        },
        "water_contamination": {
            "id": "water_contamination",
            "name_uz": "Sanitariya xavfi: Suv tozalash inshootida ifloslanish",
            "name_ru": "Санитарная угроза: Загрязнение на водозаборе",
            "description_uz": "Loyqalik 4.8 NTU gacha ko'tariladi, qoldiq xlor esa 0.08 mg/L gacha tushib ketadi. Aholi salomatligi uchun jiddiy xavf.",
            "description_ru": "Резкий скачок мутности до 4.8 NTU и вымывание остаточного хлора до 0.08 мг/л. Угроза биохимического заражения сети.",
            "category": "quality",
            "difficulty": "Hard"
        },
        "cyber_network_blackout": {
            "id": "cyber_network_blackout",
            "name_uz": "Kiber hodisa: 2-podstansiya aloqa liniyasining uzilishi",
            "name_ru": "Кибер-инцидент: Обрыв связи подстанции №2",
            "description_uz": "GW-CORE va RTR-SUB02 o'rtasidagi optik tolali magistral uziladi, LoRaWAN shlyuzida kuchli shovqin hosil qilinadi.",
            "description_ru": "Перерезание оптического кабеля между GW-CORE и RTR-SUB02, генерация помех в радиоканале LoRaWAN.",
            "category": "network",
            "difficulty": "Hard"
        },
        "pump_trip_peak": {
            "id": "pump_trip_peak",
            "name_uz": "Energetik avariya: Kechki tig'iz vaqtda bosh nasos to'xtashi",
            "name_ru": "Энергоавария: Остановка главного насоса в вечерний пик",
            "description_uz": "PUMP-01 to'satdan elektr ta'minotidan uziladi. Shahar bo'ylab bosim 1.2 bargacha pasayadi, suv uzilishi xavfi paydo bo'ladi.",
            "description_ru": "Внезапное обесточивание агрегата PUMP-01 в пик разбора воды. Падение давления до 1.2 бар по всей сети.",
            "category": "equipment",
            "difficulty": "Medium"
        }
    }

    def __init__(self):
        self.active_scenario_id = "normal"

    def get_all_scenarios(self) -> List[Dict[str, Any]]:
        result = []
        for s in self.SCENARIOS.values():
            item = dict(s)
            item["is_active"] = (item["id"] == self.active_scenario_id)
            result.append(item)
        return result

    def activate_scenario(self, scenario_id: str, operator: str = "OPERATOR_SCADA") -> Dict[str, Any]:
        """Activates a predefined scenario affecting the virtual engines."""
        if scenario_id not in self.SCENARIOS:
            raise ValueError(f"Scenario '{scenario_id}' not found.")

        # First reset baseline
        vse_engine.clear_all_anomalies()
        for lid in network_simulator.links:
            network_simulator.set_link_status(lid, "healthy")

        self.active_scenario_id = scenario_id
        vse_engine.active_scenario = scenario_id
        scenario_meta = self.SCENARIOS[scenario_id]

        if scenario_id == "pipe_burst_dma2":
            vse_engine.inject_anomaly("pipe_burst", "FM-03", intensity=1.5, duration_seconds=600)
            vse_engine.inject_anomaly("low_pressure", "PS-03", intensity=1.5, duration_seconds=600)

        elif scenario_id == "water_contamination":
            vse_engine.inject_anomaly("contamination_turbidity", "WQ-01", intensity=2.0, duration_seconds=600)
            vse_engine.inject_anomaly("contamination_turbidity", "TNK-01", intensity=2.0, duration_seconds=600)

        elif scenario_id == "cyber_network_blackout":
            network_simulator.set_link_status("LINK-02", "severed")
            network_simulator.set_link_status("LINK-07", "degraded", latency_ms=450.0, packet_loss_pct=65.0)

        elif scenario_id == "pump_trip_peak":
            vse_engine.inject_anomaly("pump_trip", "PUMP-01", intensity=1.0, duration_seconds=600)

        # Log audit
        db = SessionLocal()
        try:
            audit = AuditLog(
                action=f"ACTIVATE_SCENARIO_{scenario_id.upper()}",
                operator=operator,
                details=f"Scenario '{scenario_meta['name_ru']}' activated."
            )
            db.add(audit)
            db.commit()
        finally:
            db.close()

        logger.info(f"Scenario activated: {scenario_id}")
        return scenario_meta

scenario_manager = ScenarioManager()
