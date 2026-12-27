#include <WiFi.h>
#include <PubSubClient.h>
#include <Preferences.h>
#include <esp_task_wdt.h>
#include <secrets.h>

#define LED_PIN 2
#define BAT_PIN 34
#define WDT_TIMEOUT 15

const unsigned long CALIB_INTERVAL = 4UL * 60UL * 60UL * 1000UL;

enum ErrorCode
{
    STATUS_OK = 0,
    ERR_WIFI = 1,
    ERR_BROKER_FIREWALL = 2,
    ERR_MQTT_AUTH = 3,
    ERR_LOW_BATTERY = 4
};

ErrorCode currentStatus = ERR_WIFI;

WiFiClient espClient;
PubSubClient mqtt(espClient);
Preferences prefs;

float tempOffset = 0.0;
float weightTare = 0.0;

unsigned long lastMqttReconnect = 0;
unsigned long lastCalibCheck = 0;

void updateLed()
{
    static unsigned long lastMillis = 0;
    static int blinkStep = 0;
    static bool ledState = false;
    unsigned long now = millis();

    if (currentStatus == STATUS_OK)
    {
        if (ledState)
        {
            ledState = false;
            digitalWrite(LED_PIN, LOW);
        }
        blinkStep = 0;
        return;
    }

    if (currentStatus == ERR_LOW_BATTERY)
    {
        if (now - lastMillis >= 100)
        {
            ledState = !ledState;
            digitalWrite(LED_PIN, ledState);
            lastMillis = now;
        }
        return;
    }

    int targetBlinks = (int)currentStatus;
    if (blinkStep < targetBlinks * 2)
    {
        if (now - lastMillis >= 200)
        {
            ledState = !ledState;
            digitalWrite(LED_PIN, ledState);
            blinkStep++;
            lastMillis = now;
        }
    }
    else
    {
        digitalWrite(LED_PIN, LOW);
        ledState = false;
        if (now - lastMillis >= 2000)
        {
            blinkStep = 0;
            lastMillis = now;
        }
    }
}

bool checkBattery()
{
    int raw = analogRead(BAT_PIN);
    float voltage = (raw / 4095.0) * 3.3 * 2.0;
    if (voltage > 1.0 && voltage < 3.3)
    {
        currentStatus = ERR_LOW_BATTERY;
        return false;
    }
    return true;
}

void loadCalibration()
{
    prefs.begin("calib", true);
    tempOffset = prefs.getFloat("t_off", 0.0);
    weightTare = prefs.getFloat("w_tare", 0.0);
    prefs.end();
}

void mqttCallback(char *topic, byte *payload, unsigned int length)
{
    String msg;
    for (unsigned int i = 0; i < length; i++)
    {
        msg += (char)payload[i];
    }

    String t = String(topic);
    String cfgTopic = String("uley/") + DEVICE_ID + "/config/calib";

    if (t == cfgTopic)
    {
        int sep = msg.indexOf(';');
        if (sep > 0)
        {
            float newTempOffset = msg.substring(0, sep).toFloat();
            float newWeightTare = msg.substring(sep + 1).toFloat();

            if (newTempOffset != tempOffset || newWeightTare != weightTare)
            {
                tempOffset = newTempOffset;
                weightTare = newWeightTare;

                prefs.begin("calib", false);
                prefs.putFloat("t_off", tempOffset);
                prefs.putFloat("w_tare", weightTare);
                prefs.end();
            }
        }
    }
}

bool reconnectMqtt()
{
    bool ok = false;
    if (strlen(MQTT_USER) > 0)
    {
        ok = mqtt.connect(DEVICE_ID, MQTT_USER, MQTT_PASS);
    }
    else
    {
        ok = mqtt.connect(DEVICE_ID);
    }

    if (ok)
    {
        String statusTopic = String("uley/") + DEVICE_ID + "/status";
        String cfgTopic = String("uley/") + DEVICE_ID + "/config/calib";
        mqtt.publish(statusTopic.c_str(), "online", true);
        mqtt.subscribe(cfgTopic.c_str());
    }
    return ok;
}

void checkCalibrationWindow()
{
    unsigned long now = millis();
    if (now - lastCalibCheck >= CALIB_INTERVAL)
    {
        lastCalibCheck = now;
        if (mqtt.connected())
        {
            String hbTopic = String("uley/") + DEVICE_ID + "/heartbeat";
            String cfgTopic = String("uley/") + DEVICE_ID + "/config/calib";
            mqtt.publish(hbTopic.c_str(), "alive");
            mqtt.unsubscribe(cfgTopic.c_str());
            mqtt.subscribe(cfgTopic.c_str());
        }
    }
}

void sendTestNumbers()
{
    static unsigned long lastTestSend = 0;
    static int counter = 1;
    unsigned long now = millis();

    if (now - lastTestSend >= 5000)
    {
        lastTestSend = now;
        String testTopic = String("uley/") + DEVICE_ID + "/test";
        mqtt.publish(testTopic.c_str(), String(counter).c_str());
        counter++;
    }
}

void setup()
{
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    esp_task_wdt_init(WDT_TIMEOUT, true);
    esp_task_wdt_add(NULL);

    loadCalibration();

    WiFi.mode(WIFI_STA);
    WiFi.setTxPower(WIFI_POWER_8_5dBm);

    mqtt.setServer(MQTT_HOST, MQTT_PORT);
    mqtt.setSocketTimeout(2);
    mqtt.setCallback(mqttCallback);
}

void loop()
{
    esp_task_wdt_reset();

    static unsigned long lastWifiTry = 0;
    if (WiFi.status() != WL_CONNECTED)
    {
        currentStatus = ERR_WIFI;
        updateLed();
        if (millis() - lastWifiTry >= 10000)
        {
            lastWifiTry = millis();
            WiFi.disconnect();
            WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
        }
        return;
    }

    static unsigned long lastMqttTry = 0;
    if (!mqtt.connected())
    {
        int state = mqtt.state();
        currentStatus = (state == 4 || state == 5) ? ERR_MQTT_AUTH : ERR_BROKER_FIREWALL;
        updateLed();
        if (millis() - lastMqttTry >= 5000)
        {
            lastMqttTry = millis();
            mqtt.connect(DEVICE_ID);
        }
        return;
    }

    if (!checkBattery())
    {
        updateLed();
        return;
    }

    if (WiFi.status() != WL_CONNECTED)
    {
        currentStatus = ERR_WIFI;
        updateLed();
        return;
    }

    if (!mqtt.connected())
    {
        int state = mqtt.state();
        if (state == 4 || state == 5)
        {
            currentStatus = ERR_MQTT_AUTH;
        }
        else
        {
            currentStatus = ERR_BROKER_FIREWALL;
        }
        updateLed();

        unsigned long now = millis();
        if (now - lastMqttReconnect >= 5000)
        {
            lastMqttReconnect = now;
            if (reconnectMqtt())
            {
                currentStatus = STATUS_OK;
            }
        }
        return;
    }

    currentStatus = STATUS_OK;
    updateLed();
    mqtt.loop();
    checkCalibrationWindow();
    sendTestNumbers();
}
