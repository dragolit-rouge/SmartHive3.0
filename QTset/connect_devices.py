from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QHBoxLayout,
    QMessageBox,
)
from PySide6.QtCore import Slot


class DevicesDialog(QDialog):
    def __init__(self, mqtt_service, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Подключаемые устройства (MQTT)")
        self.resize(420, 320)

        self.mqtt = mqtt_service
        self.found_devices = {}
        self.selected_device_id = None

        self.init_ui()

        self.mqtt.device_message.connect(self.on_mqtt_message)
        self.mqtt.error_occurred.connect(self.on_mqtt_error)

    def init_ui(self):
        layout = QVBoxLayout(self)

        self.info_label = QLabel(
            f"Поиск в Mosquitto ({self.mqtt.host}:{self.mqtt.port})..."
        )
        layout.addWidget(self.info_label)

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        self.btn_select = QPushButton("Добавить выбранный улей")
        self.btn_close = QPushButton("Закрыть")

        btn_layout.addWidget(self.btn_select)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

        self.btn_select.clicked.connect(self.accept_selection)
        self.btn_close.clicked.connect(self.close)

    @Slot(str, str, str)
    def on_mqtt_message(self, device_id, topic, payload):
        display_text = f"{device_id}  |  [{topic}]: {payload}"

        if device_id not in self.found_devices:
            item = QListWidgetItem(display_text)
            item.setData(100, device_id)
            self.list_widget.addItem(item)
            self.found_devices[device_id] = item
        else:
            self.found_devices[device_id].setText(display_text)

        self.info_label.setText(f"Обнаружено устройств: {len(self.found_devices)}")

    @Slot(str)
    def on_mqtt_error(self, err_text):
        self.info_label.setText(f"Ошибка: {err_text}")

    def accept_selection(self):
        current_item = self.list_widget.currentItem()
        if not current_item:
            QMessageBox.information(self, "Выбор", "Выберите устройство из списка")
            return
        self.selected_device_id = current_item.data(100)
        self.accept()

    def closeEvent(self, event):
        self.mqtt.device_message.disconnect(self.on_mqtt_message)
        self.mqtt.error_occurred.disconnect(self.on_mqtt_error)
        super().closeEvent(event)
