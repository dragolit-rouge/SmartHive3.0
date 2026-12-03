from PySide6.QtWidgets import QTabWidget, QMessageBox
import sqlite3
from table_config import TableConfig  # (таблица)
from connect_variant import ConnectVariant  # (текст + кнопка)
from mqtt_services import MqttServices
from connect_devices import Devices


class TabConstruct(QTabWidget):
    def __init__(self, db_name, table_a, name_table, key_column, parent=None):
        super().__init__(parent)
        self.db_name = db_name
        self.name_table = name_table
        self.key_column = key_column
        self.table_a = table_a

        self.mqtt = MqttServices(host="127.0.0.1", port=1883)
        self.mqtt.start()

        self.tab_connect = ConnectVariant(
            label_text="Введите ваш ключ:",
            btn_text="Подключиться",
            picture="C:\\Users\\DragoLit\\Downloads\\pasek.jpg",
        )

        self.tab_database = TableConfig(db_name, column_name="*", table_name="uley")
        self.tab_database2 = TableConfig(
            db_name, column_name="name, rtime, date, units", table_name="sensor"
        )

        self.addTab(self.tab_connect, "Подключение")  # 0
        self.addTab(self.tab_database, "Доступные ульи")  # 1
        self.addTab(self.tab_database2, "Доступные датчики")  # 2

        self.setTabEnabled(1, False)
        self.setTabEnabled(2, False)

        self.tab_connect.sign.connect(self.unlocker)
        self.tab_database.scan_devices.connect(self.open_devices_dialog)

        def open_devices_dialog(self):
            dialog = Devices(self.mqtt, self)
            if dialog.exec():  # пользователь нажал "Добавить улей"
                device_id = dialog.selected_device_id
                print(f"Выбрано устройство для добавления: {device_id}")

            # добавляем новый улей
            try:
                conn = sqlite3.connect(self.tab_database.db_name)
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO uley (id_pasek) VALUES (?)",
                    (self.tab_connect.current_paseka_id,),
                )
                conn.commit()
                conn.close()

                self.tab_database.load_data()  # reload
            except Exception as e:
                print("Ошибка записи в БД:", e)

    def checker(self, key):
        try:
            conn = sqlite3.connect(self.db_name)
            cur = conn.cursor()

            q = f"SELECT {self.name_table} FROM {self.table_a} WHERE {self.key_column} = ?"
            cur.execute(q, (key,))
            result = cur.fetchone()
            conn.close()

            if result:
                return result[0]  # Возвращаем чистый текст
            return None

        except sqlite3.Error as e:
            QMessageBox.critical(
                self, "Ошибка БД", f"Не удалось проверить данные в БД:\n{e}"
            )
            return False

    def unlocker(self, resp):
        if not self.checker(resp):
            QMessageBox.warning(
                self, "Ошибка доступа", "Значение не найдено в базе данных!"
            )
            self.setTabEnabled(1, False)
            self.setTabEnabled(2, False)
            return

        self.setTabEnabled(1, True)
        self.setTabEnabled(2, True)
        success_message = f"Вы успешно подключились к {self.checker(resp)}!"

        self.tab_connect.status_label.setText(
            success_message
        )  # Меняем пустой текст на нужный
        self.tab_connect.status_label.show()

        self.tab_database.load_data(resp)
        self.tab_database2.load_data(resp=resp)
