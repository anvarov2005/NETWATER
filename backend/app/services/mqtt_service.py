import asyncio
import json
import logging
from typing import Dict, Any, List, Optional, Callable
from backend.app.config import settings

logger = logging.getLogger("netwater.mqtt")

class SoftwareMQTTBroker:
    """
    Virtual in-memory MQTT Simulation Broker & Bridge.
    Allows zero-external-dependency local simulation of MQTT publish/subscribe,
    with an optional real bridge to external Mosquitto/EMQX if configured.
    """

    def __init__(self):
        self.enabled = settings.MQTT_ENABLED
        self.broker_host = settings.MQTT_BROKER_HOST
        self.broker_port = settings.MQTT_BROKER_PORT
        self.client_id = settings.MQTT_CLIENT_ID
        self.prefix = settings.MQTT_TOPIC_PREFIX

        self.in_memory_subscribers: Dict[str, List[Callable[[str, Dict[str, Any]], None]]] = {}
        self.recent_messages: List[Dict[str, Any]] = []
        self._max_recent = 50
        self.real_client = None
        self.is_connected_to_real_broker = False

    def subscribe(self, topic_filter: str, callback: Callable[[str, Dict[str, Any]], None]):
        """Subscribes an internal callback to a simulated topic."""
        if topic_filter not in self.in_memory_subscribers:
            self.in_memory_subscribers[topic_filter] = []
        self.in_memory_subscribers[topic_filter].append(callback)

    def publish(self, sub_topic: str, payload: Dict[str, Any], qos: int = 0, retain: bool = False):
        """Publishes a message to the virtual MQTT engine and optionally to external broker."""
        full_topic = f"{self.prefix}/{sub_topic.lstrip('/')}"
        msg_entry = {
            "topic": full_topic,
            "payload": payload,
            "qos": qos,
            "retain": retain,
            "timestamp": payload.get("timestamp") or "now"
        }

        # Store in recent messages log
        self.recent_messages.append(msg_entry)
        if len(self.recent_messages) > self._max_recent:
            self.recent_messages.pop(0)

        # Notify in-memory subscribers
        for pattern, callbacks in self.in_memory_subscribers.items():
            if pattern == "#" or pattern == full_topic or full_topic.startswith(pattern.rstrip("#")):
                for cb in callbacks:
                    try:
                        cb(full_topic, payload)
                    except Exception as e:
                        logger.error(f"Error in MQTT subscriber callback: {e}")

        # If real client is connected, publish to socket
        if self.real_client and self.is_connected_to_real_broker:
            try:
                self.real_client.publish(full_topic, json.dumps(payload), qos=qos, retain=retain)
            except Exception as e:
                logger.debug(f"Failed to publish to real MQTT broker: {e}")

    def get_recent_messages(self, limit: int = 30) -> List[Dict[str, Any]]:
        return self.recent_messages[-limit:]

    def try_connect_real_broker(self) -> bool:
        """Attempts optional non-blocking connection to a real local or remote broker."""
        try:
            import paho.mqtt.client as mqtt
            self.real_client = mqtt.Client(client_id=self.client_id)
            self.real_client.connect_async(self.broker_host, self.broker_port, keepalive=60)
            self.real_client.loop_start()
            self.is_connected_to_real_broker = True
            logger.info(f"Connected to optional real MQTT broker at {self.broker_host}:{self.broker_port}")
            return True
        except Exception as e:
            self.is_connected_to_real_broker = False
            logger.info(f"External MQTT broker not reachable ({e}). Running in pure software-simulated mode.")
            return False

mqtt_simulator = SoftwareMQTTBroker()
