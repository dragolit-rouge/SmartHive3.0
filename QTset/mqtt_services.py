import paho.mqtt.client as mqtt
from PySide6.QtCore import QObject, Signal, Slot


class MqttService(QObject):
    connected = Signal()
    error_occurred = Signal(str)
    device_message = Signal(str, str, str)

    def __init__(self, host="127.0.0.1", port=1883, parent=None):
        super().__init__(parent)
        self.host = host
        self.port = port

        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_connect_fail = self._on_connect_fail

    @Slot()
    def start(self):
        try:
            self.client.connect_async(self.host, self.port, keepalive=60)
            self.client.loop_start()
        except Exception as e:
            self.error_occurred.emit(str(e))

    @Slot()
    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe("#")
            self.connected.emit()
        else:
            self.error_occurred.emit(f"Ошибка подключения: {reason_code}")

    def _on_connect_fail(self, client, userdata):
        self.error_occurred.emit("Нет связи с Mosquitto")

    def _on_message(self, client, userdata, msg):
        topic = msg.topic
        payload = msg.payload.decode("utf-8", errors="replace")
        parts = topic.split("/")
        device_id = parts[1] if len(parts) >= 2 else parts[0]
        self.device_message.emit(device_id, topic, payload)
