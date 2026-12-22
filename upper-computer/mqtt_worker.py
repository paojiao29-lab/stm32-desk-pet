# -*- coding: utf-8 -*-
"""MQTT 通信线程。

网络收发全部运行在此 QThread 中（loop_forever 阻塞于 run()），
回调里通过 pyqtSignal 把事件抛回主线程更新 UI，主线程不做任何阻塞 IO。
"""
import paho.mqtt.client as mqtt
from PyQt5.QtCore import QThread, pyqtSignal


class MqttWorker(QThread):
    sig_connected = pyqtSignal()        # 连接并订阅成功
    sig_disconnected = pyqtSignal(str)  # 完全断开（携带原因）
    sig_status = pyqtSignal(str)        # 收到 status 主题 payload
    sig_asr_text = pyqtSignal(str)      # 收到 asr_text 主题 payload（语音识别文本）
    sig_log = pyqtSignal(str)           # 系统日志

    def __init__(self, parent=None):
        super().__init__(parent)
        self._client = None
        self._broker = ""
        self._port = 1883
        self._client_id = ""
        self._cmd_topic = ""
        self._status_topic = ""
        self._asr_topic = ""
        self._tts_topic = ""
        self._reply_topic = ""
        self._running = False

    def configure(self, broker, port, client_id, cmd_topic, status_topic,
                  asr_topic, tts_topic, reply_topic):
        self._broker = broker
        self._port = port
        self._client_id = client_id
        self._cmd_topic = cmd_topic
        self._status_topic = status_topic
        self._asr_topic = asr_topic
        self._tts_topic = tts_topic
        self._reply_topic = reply_topic

    # ---- 主线程调用 ----

    def publish_cmd(self, text):
        """向 cmd 主题下发指令字符串。"""
        if self._client is not None and self._running:
            self._client.publish(self._cmd_topic, text, qos=1)

    def publish_tts(self, text):
        """向 tts_text 主题下发要语音播报的中文文本。"""
        if self._client is not None and self._running:
            self._client.publish(self._tts_topic, text, qos=1)

    def publish_reply(self, text):
        """向 ai_reply 主题发布 AI 的完整回复，供 MQTTX 等客户端观察。"""
        if self._client is not None and self._running:
            self._client.publish(self._reply_topic, text, qos=1)

    def stop(self):
        """主动断开并结束线程，主线程退出前必须调用。"""
        self._running = False
        if self._client is not None:
            try:
                self._client.disconnect()  # loop_forever 检测到断开后自动返回
            except Exception:
                pass
        self.wait(3000)

    # ---- QThread 入口 ----

    def run(self):
        try:
            # paho-mqtt >= 2.0 必须显式指定回调 API 版本
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1,
                                       client_id=self._client_id)
        except (AttributeError, TypeError):
            # 兼容 paho-mqtt 1.x
            self._client = mqtt.Client(client_id=self._client_id)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._running = True

        try:
            self._client.connect(self._broker, self._port, keepalive=60)
            self._client.loop_forever()  # 阻塞在本线程，直到 disconnect
        except Exception as e:
            self._running = False
            self.sig_disconnected.emit("连接失败: %s" % e)
            return
        self._running = False

    # ---- paho 回调（运行于本 QThread） ----

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            client.subscribe(self._status_topic, qos=1)
            client.subscribe(self._asr_topic, qos=1)
            self.sig_log.emit("已连接 %s:%d，订阅 %s / %s"
                              % (self._broker, self._port,
                                 self._status_topic, self._asr_topic))
            self.sig_connected.emit()
        else:
            self._running = False
            self.sig_disconnected.emit("连接被 Broker 拒绝，rc=%d" % rc)
            client.disconnect()

    def _on_disconnect(self, client, userdata, rc):
        if self._running and rc != 0:
            # 意外断线：loop_forever 内部会自动重连，只记日志
            self.sig_log.emit("连接中断 rc=%d，自动重连中…" % rc)
        else:
            self.sig_disconnected.emit("已断开")

    def _on_message(self, client, userdata, msg):
        if msg.topic == self._status_topic:
            payload = msg.payload.decode("utf-8", errors="ignore").strip()
            self.sig_status.emit(payload)
        elif msg.topic == self._asr_topic:
            payload = msg.payload.decode("utf-8", errors="ignore").strip()
            if payload:
                self.sig_asr_text.emit(payload)
