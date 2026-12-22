# -*- coding: utf-8 -*-
"""Cute companion dashboard for the STM32 desk pet.

Only the upper-computer program changes: STM32 firmware, ESP-01 firmware
and the MQTT topics stay exactly as they are.
"""
import random
import re
from datetime import datetime

from PyQt5.QtCore import QSettings, Qt, QTimer
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                             QLineEdit, QMainWindow, QProgressBar, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget)

from chat_bubble import ChatBubble
from desktop_pet import DesktopPet
from llm_worker import LlmWorker
from mqtt_worker import MqttWorker
from weather_worker import WeatherWorker

DEFAULT_BROKER = "broker.emqx.io"
DEFAULT_PORT = 1883
DEFAULT_DEVICE = "pet001"

ACTION_CN = {
    "relax": "放松趴下", "sit": "蹲下", "stand": "直立", "down": "趴下",
    "forward": "前进", "back": "后退", "left": "左转", "right": "右转",
    "swing": "摇摆", "speed_up": "移动加速", "swing_up": "摇摆加速",
    "tail": "摇尾巴", "jump_forward": "向前跳", "jump_back": "向后跳",
    "hello": "打招呼", "led_on": "开灯", "led_off": "关灯",
    "breath_on": "开呼吸灯", "breath_off": "关呼吸灯",
    "stretch": "伸懒腰", "leg_stretch": "后腿拉伸",
}
ACTION_FACE = {
    "hello": "( ^▽^ )ﾉ", "forward": "( •̀ᴗ•́ )و", "back": "( •̀ᴗ•́ )و",
    "sit": "( ᴗ_ᴗ )", "down": "( -_-) zZ", "relax": "( -_-) zZ",
    "tail": "(≧▽≦)", "stretch": "(¬‿¬)", "jump_forward": "(☆▽☆)",
}
QUICK_ACTIONS = [("打招呼", "hello"), ("前进", "forward"), ("蹲下", "sit"),
                 ("摇尾巴", "tail"), ("伸懒腰", "stretch"), ("趴下休息", "relax")]
PET_LINES = ["今天也要一起加油呀。", "摸摸头，心情会变好。", "坐久啦，陪我伸个懒腰吧。",
             "我在这里陪你。", "要不要看看今天的天气？"]


def card(title):
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 10, 14, 10)
    layout.setSpacing(6)
    label = QLabel(title)
    label.setObjectName("cardTitle")
    layout.addWidget(label)
    return frame, layout


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("小智 · 智能桌宠操作台")
        self.resize(1020, 760)
        self.setMinimumSize(900, 660)
        self.worker = None
        self.llm = None
        self.weather_worker = None
        self.chat_history = []
        self.current_prompt = ""
        self.weather_text = ""
        self.settings = QSettings("DeskPet", "UpperComputer")
        self.friendship = int(self.settings.value("friendship", 35))
        self.energy = int(self.settings.value("energy", 80))
        self.mood = int(self.settings.value("mood", 75))
        self.pomodoro_left = 0

        self._typing_bubble = None
        self._typing_dots = 0
        self._typing_timer = QTimer(self)
        self._typing_timer.timeout.connect(self._tick_typing)
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start(1000)
        self._pomodoro_timer = QTimer(self)
        self._pomodoro_timer.timeout.connect(self._tick_pomodoro)

        central = QWidget()
        central.setObjectName("root")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)
        root.addLayout(self._build_header())
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_left_panel(), stretch=0)
        body.addWidget(self._build_chat_panel(), stretch=1)
        root.addLayout(body, stretch=1)
        self.setCentralWidget(central)
        self._apply_style()
        self._set_controls_enabled(False)
        self._refresh_pet_stats()
        self._tick_clock()
        self.refresh_weather()
        self.desktop_pet = DesktopPet()
        self.desktop_pet.action_requested.connect(self.send_action)
        self.desktop_pet.toggle_console_requested.connect(self._toggle_console)
        self.desktop_pet.clicked.connect(self._on_pet_clicked)
        self.desktop_pet.show()
        self.desktop_pet.say("你好呀，我是小智。操作台在旁边，我就住在桌面上陪你。",
                             pose="hello", duration_ms=5200)
        self.add_bubble("你好呀，我是小智。连接后就可以聊天、点动作，或者对我说“前进”。",
                        ChatBubble.PET)

    # ---------- layout ----------
    def _build_header(self):
        row = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("小智的陪伴小屋")
        title.setObjectName("title")
        self.subtitle = QLabel("STM32 智能桌宠 · DeepSeek 对话 · MQTT 状态")
        self.subtitle.setObjectName("muted")
        title_box.addWidget(title)
        title_box.addWidget(self.subtitle)
        row.addLayout(title_box)
        row.addStretch(1)
        self.clock_label = QLabel("--:--")
        self.clock_label.setObjectName("clock")
        row.addWidget(self.clock_label)
        self.pet_toggle_btn = QPushButton("显示 / 隐藏桌宠")
        self.pet_toggle_btn.clicked.connect(self._toggle_desktop_pet)
        row.addWidget(self.pet_toggle_btn)
        return row

    def _build_left_panel(self):
        panel = QWidget()
        panel.setFixedWidth(310)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        pet_card, pet = card("我的桌宠")
        self.face_label = QLabel("( •ᴗ• )")
        self.face_label.setAlignment(Qt.AlignCenter)
        self.face_label.setObjectName("face")
        pet.addWidget(self.face_label)
        self.pet_line = QLabel(random.choice(PET_LINES))
        self.pet_line.setAlignment(Qt.AlignCenter)
        self.pet_line.setWordWrap(True)
        self.pet_line.setObjectName("petLine")
        pet.addWidget(self.pet_line)
        self.online_label = QLabel("● 未连接")
        self.online_label.setAlignment(Qt.AlignCenter)
        self.online_label.setObjectName("offline")
        pet.addWidget(self.online_label)
        self.action_label = QLabel("当前状态：等待连接")
        self.action_label.setAlignment(Qt.AlignCenter)
        pet.addWidget(self.action_label)
        self.asr_label = QLabel("最近语音：暂无")
        self.asr_label.setAlignment(Qt.AlignCenter)
        self.asr_label.setObjectName("muted")
        pet.addWidget(self.asr_label)
        self.stat_bars = {}
        for key, name in [("mood", "心情"), ("energy", "精力"), ("friendship", "亲密度")]:
            line = QHBoxLayout()
            line.addWidget(QLabel(name))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            line.addWidget(bar, stretch=1)
            value = QLabel("0")
            value.setFixedWidth(28)
            line.addWidget(value)
            pet.addLayout(line)
            self.stat_bars[key] = (bar, value)
        layout.addWidget(pet_card)

        weather_card, weather = card("今日天气")
        city_row = QHBoxLayout()
        self.city_edit = QLineEdit(self.settings.value("city", "天津"))
        self.city_edit.setPlaceholderText("城市，如 天津")
        self.city_edit.returnPressed.connect(self.refresh_weather)
        refresh = QPushButton("刷新")
        refresh.clicked.connect(self.refresh_weather)
        city_row.addWidget(self.city_edit, stretch=1)
        city_row.addWidget(refresh)
        weather.addLayout(city_row)
        self.weather_label = QLabel("正在获取天气…")
        self.weather_label.setWordWrap(True)
        self.weather_label.setObjectName("weather")
        weather.addWidget(self.weather_label)
        self.weather_tip = QLabel("")
        self.weather_tip.setWordWrap(True)
        self.weather_tip.setObjectName("muted")
        weather.addWidget(self.weather_tip)
        layout.addWidget(weather_card)

        action_card, actions = card("快捷动作")
        grid = QGridLayout()
        self.action_buttons = []
        for i, (name, action) in enumerate(QUICK_ACTIONS):
            btn = QPushButton(name)
            btn.clicked.connect(lambda _checked=False, a=action: self.send_action(a))
            grid.addWidget(btn, i // 3, i % 3)
            self.action_buttons.append(btn)
        actions.addLayout(grid)
        layout.addWidget(action_card)

        focus_card, focus = card("陪伴小工具")
        self.pomodoro_label = QLabel("专注陪伴：未开始")
        self.pomodoro_label.setAlignment(Qt.AlignCenter)
        focus.addWidget(self.pomodoro_label)
        row = QHBoxLayout()
        start = QPushButton("开始 25 分钟")
        start.clicked.connect(self.start_pomodoro)
        stop = QPushButton("停止")
        stop.clicked.connect(self.stop_pomodoro)
        row.addWidget(start)
        row.addWidget(stop)
        focus.addLayout(row)
        layout.addWidget(focus_card)
        layout.addStretch(1)
        return panel

    def _build_chat_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        settings_card, settings = card("连接设置")
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Broker"))
        self.broker_edit = QLineEdit(DEFAULT_BROKER)
        row1.addWidget(self.broker_edit, stretch=2)
        row1.addWidget(QLabel("设备 ID"))
        self.device_edit = QLineEdit(DEFAULT_DEVICE)
        self.device_edit.setMaximumWidth(100)
        row1.addWidget(self.device_edit)
        self.connect_btn = QPushButton("连接桌宠")
        self.connect_btn.setObjectName("primary")
        self.connect_btn.clicked.connect(self.on_connect_clicked)
        row1.addWidget(self.connect_btn)
        settings.addLayout(row1)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("DeepSeek API Key"))
        self.apikey_edit = QLineEdit()
        self.apikey_edit.setEchoMode(QLineEdit.Password)
        self.apikey_edit.setPlaceholderText("sk- 开头，只保存在本次运行的输入框里")
        row2.addWidget(self.apikey_edit, stretch=1)
        settings.addLayout(row2)
        layout.addWidget(settings_card)

        chat_card, chat = card("和小智聊天")
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setObjectName("chatScroll")
        container = QWidget()
        self.chat_layout = QVBoxLayout(container)
        self.chat_layout.setSpacing(4)
        self.chat_layout.addStretch(1)
        self.scroll.setWidget(container)
        chat.addWidget(self.scroll, stretch=1)
        layout.addWidget(chat_card, stretch=1)

        bottom = QHBoxLayout()
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("和 小智 说点什么… 比如：今天适合穿什么？向前走两步")
        self.input_edit.returnPressed.connect(self.on_input_send)
        self.send_btn = QPushButton("发送")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self.on_input_send)
        bottom.addWidget(self.input_edit, stretch=1)
        bottom.addWidget(self.send_btn)
        layout.addLayout(bottom)
        return panel

    def _apply_style(self):
        self.setStyleSheet("""
        #root { background:#FFF7ED; font-family:"Microsoft YaHei UI","Microsoft YaHei",sans-serif; color:#3F3A36; }
        #title { font-size:26px; font-weight:700; color:#7C4A2D; }
        #clock { font-size:22px; font-weight:700; color:#D97706; }
        #card { background:#FFFFFF; border:1px solid #F3D9BE; border-radius:18px; }
        #cardTitle { font-size:15px; font-weight:700; color:#9A5B2E; }
        #face { font-size:34px; font-weight:700; color:#EA8C3C; padding:2px; }
        #petLine { color:#8A6D5A; font-size:13px; }
        #online { color:#16A34A; font-weight:700; }
        #offline { color:#A8A29E; font-weight:700; }
        #muted { color:#8A7A6D; font-size:12px; }
        #weather { font-size:16px; font-weight:600; color:#57534E; }
        #chatScroll { background:#FFFDF9; border:none; }
        QLineEdit { background:#FFFDF9; border:1px solid #E7C9A9; border-radius:10px; padding:8px 10px; }
        QLineEdit:focus { border:1px solid #F59E0B; }
        QPushButton { background:#FFEDD5; border:1px solid #FDBA74; border-radius:10px; padding:8px 12px; color:#7C4A2D; }
        QPushButton:hover { background:#FED7AA; }
        QPushButton:disabled { background:#F5F5F4; color:#A8A29E; border-color:#E7E5E4; }
        #primary { background:#F59E0B; color:white; border:none; font-weight:700; padding:9px 16px; }
        #primary:hover { background:#D97706; }
        QProgressBar { background:#F5E6D3; border:none; border-radius:5px; }
        QProgressBar::chunk { background:#FB923C; border-radius:5px; }
        """)

    # ---------- companion state ----------
    def _refresh_pet_stats(self):
        values = {"mood": self.mood, "energy": self.energy, "friendship": self.friendship}
        for key, value in values.items():
            value = max(0, min(100, int(value)))
            bar, label = self.stat_bars[key]
            bar.setValue(value)
            label.setText(str(value))
        self.settings.setValue("mood", self.mood)
        self.settings.setValue("energy", self.energy)
        self.settings.setValue("friendship", self.friendship)

    def _bump_stats(self, mood=0, energy=0, friendship=0):
        self.mood = max(0, min(100, self.mood + mood))
        self.energy = max(0, min(100, self.energy + energy))
        self.friendship = max(0, min(100, self.friendship + friendship))
        self._refresh_pet_stats()

    def _set_pet_state(self, text, face=None):
        self.action_label.setText("当前状态：%s" % text)
        if face:
            self.face_label.setText(face)

    def _toggle_desktop_pet(self):
        pet = getattr(self, "desktop_pet", None)
        if pet is None:
            return
        if pet.isVisible():
            pet.hide()
        else:
            pet.show()
            pet.raise_()
            pet.say("我回来啦。", pose="hello", duration_ms=2600)

    def _toggle_console(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def _on_pet_clicked(self):
        self._bump_stats(mood=1, friendship=1)
        self._pet_click_count = getattr(self, "_pet_click_count", 0) + 1
        if self.weather_text and self._pet_click_count % 2 == 0:
            self.desktop_pet.say(self.weather_text, pose="happy")
            self.pet_line.setText(self.weather_text[:42])

    def _tick_clock(self):
        now = datetime.now()
        self.clock_label.setText(now.strftime("%H:%M"))
        hour = now.hour
        greeting = "早上好" if hour < 11 else "中午好" if hour < 14 else "下午好" if hour < 19 else "晚上好"
        self.subtitle.setText("%s · %s · STM32 智能桌宠陪伴台" %
                              (greeting, now.strftime("%Y年%m月%d日")))

    def start_pomodoro(self):
        self.pomodoro_left = 25 * 60
        self._pomodoro_timer.start(1000)
        self._tick_pomodoro()
        self.add_bubble("好，我陪你专注 25 分钟。结束时我会伸个懒腰提醒你休息。", ChatBubble.PET)
        self.desktop_pet.set_pose("sit")

    def stop_pomodoro(self):
        self._pomodoro_timer.stop()
        self.pomodoro_left = 0
        self.pomodoro_label.setText("专注陪伴：未开始")

    def _tick_pomodoro(self):
        if self.pomodoro_left <= 0:
            self.stop_pomodoro()
            self.add_bubble("专注时间到啦，站起来活动一下，喝口水吧。", ChatBubble.PET)
            if self.worker is not None:
                self.send_action("stretch")
            return
        minutes, seconds = divmod(self.pomodoro_left, 60)
        self.pomodoro_label.setText("专注陪伴：%02d:%02d" % (minutes, seconds))
        self.pomodoro_left -= 1

    # ---------- weather ----------
    def refresh_weather(self):
        if self.weather_worker is not None:
            return
        city = self.city_edit.text().strip() or "天津"
        self.settings.setValue("city", city)
        self.weather_label.setText("正在获取 %s 的天气…" % city)
        self.weather_worker = WeatherWorker(city, self)
        self.weather_worker.result_ready.connect(self.on_weather_ready)
        self.weather_worker.sig_error.connect(self.on_weather_error)
        self.weather_worker.finished.connect(self._weather_finished)
        self.weather_worker.start()

    def _weather_finished(self):
        if self.weather_worker is not None:
            self.weather_worker.deleteLater()
            self.weather_worker = None

    def on_weather_error(self, message):
        self.weather_label.setText(message)
        self.weather_tip.setText("天气来自 Open-Meteo，不需要额外 API Key。")

    def on_weather_ready(self, data):
        temp, feels = data.get("temp"), data.get("feels")
        self.weather_label.setText("%s · %s  %s℃" % (data["city"], data["weather"], temp))
        self.weather_tip.setText("体感 %s℃ · 今日 %s~%s℃ · 湿度 %s%% · 风速 %s km/h · 降水概率 %s%%" %
                                 (feels, data.get("low"), data.get("high"), data.get("humidity"),
                                  data.get("wind"), data.get("rain")))
        if temp is not None and temp <= 5:
            tip = "很冷，记得穿厚外套。"
        elif temp is not None and temp <= 15:
            tip = "有点凉，适合外套加长裤。"
        elif temp is not None and temp >= 30:
            tip = "比较热，注意防晒和补水。"
        else:
            tip = "温度比较舒服。"
        if (data.get("rain") or 0) >= 50:
            tip += " 降水概率较高，记得带伞。"
        self.weather_text = "%s当前%s，%s℃，体感%s℃，今日%s~%s℃，湿度%s%%，降水概率%s%%。%s" % (
            data["city"], data["weather"], temp, feels, data.get("low"), data.get("high"),
            data.get("humidity"), data.get("rain"), tip)
        self.pet_line.setText(tip)

    # ---------- chat ----------
    def add_bubble(self, text, role):
        bubble = ChatBubble(text, role)
        pet = getattr(self, "desktop_pet", None)
        if pet is not None and role == ChatBubble.PET and not text.startswith("桌宠正在") and text.strip() not in (".", "..", "..."):
            pet.say(text)
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
        QTimer.singleShot(50, self._scroll_to_bottom)

    def _scroll_to_bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _show_typing(self):
        self._hide_typing()
        self._typing_dots = 0
        self._typing_bubble = ChatBubble(".", ChatBubble.PET)
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, self._typing_bubble)
        QTimer.singleShot(50, self._scroll_to_bottom)
        self._typing_timer.start(400)
        self._set_pet_state("正在思考", "( •_• ) …")
        self.desktop_pet.show_thinking()

    def _tick_typing(self):
        if self._typing_bubble is None:
            return
        self._typing_dots = (self._typing_dots + 1) % 3
        self._typing_bubble.set_text("." * (self._typing_dots + 1))

    def _hide_typing(self):
        self._typing_timer.stop()
        if self._typing_bubble is not None:
            self._typing_bubble.setParent(None)
            self._typing_bubble.deleteLater()
            self._typing_bubble = None

    # ---------- MQTT ----------
    def on_connect_clicked(self):
        if self.worker is not None:
            self._disconnect()
            return
        broker = self.broker_edit.text().strip() or DEFAULT_BROKER
        device = self.device_edit.text().strip() or DEFAULT_DEVICE
        self.worker = MqttWorker(self)
        self.worker.configure(
            broker, DEFAULT_PORT, "deskpet_upper_%s" % device,
            "deskpet/%s/cmd" % device, "deskpet/%s/status" % device,
            "deskpet/%s/asr_text" % device, "deskpet/%s/tts_text" % device,
            "deskpet/%s/ai_reply" % device)
        self.worker.sig_connected.connect(self.on_mqtt_connected)
        self.worker.sig_disconnected.connect(self.on_mqtt_disconnected)
        self.worker.sig_status.connect(self.on_status_message)
        self.worker.sig_asr_text.connect(self.on_asr_text)
        self.worker.sig_log.connect(lambda msg: self.add_bubble(msg, ChatBubble.SYSTEM))
        self.worker.start()
        self.connect_btn.setText("连接中…")
        self.connect_btn.setEnabled(False)
        self._set_pet_state("正在连接", "( •_• )")
        self.desktop_pet.say("正在连接桌宠本体…", pose="thinking", duration_ms=8000)

    def _disconnect(self):
        self._manual_disconnect = True
        self.connect_btn.setEnabled(False)
        if self.worker is not None:
            self.worker.stop()
        self._teardown_worker("已手动断开")

    def _teardown_worker(self, reason=None):
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        self.connect_btn.setText("连接桌宠")
        self.connect_btn.setEnabled(True)
        self.broker_edit.setEnabled(True)
        self.device_edit.setEnabled(True)
        self._set_controls_enabled(False)
        self.online_label.setText("● 未连接")
        self.online_label.setObjectName("offline")
        self.online_label.style().unpolish(self.online_label)
        self.online_label.style().polish(self.online_label)
        self._set_pet_state("等待连接", "( •ᴗ• )")
        pet = getattr(self, "desktop_pet", None)
        if pet is not None:
            pet.set_pose("idle")
        if reason:
            self.add_bubble(reason, ChatBubble.SYSTEM)

    def _set_controls_enabled(self, enabled):
        self.input_edit.setEnabled(enabled)
        self.send_btn.setEnabled(enabled)
        for btn in self.action_buttons:
            btn.setEnabled(enabled)

    def on_mqtt_connected(self):
        self.connect_btn.setText("断开")
        self.connect_btn.setEnabled(True)
        self.broker_edit.setEnabled(False)
        self.device_edit.setEnabled(False)
        self._set_controls_enabled(True)
        self.online_label.setText("● 已连接，等待桌宠上线")
        self.online_label.setObjectName("online")
        self.online_label.style().unpolish(self.online_label)
        self.online_label.style().polish(self.online_label)
        self.desktop_pet.say("操作台连上啦，等桌宠本体上线。", pose="thinking",
                             duration_ms=5000)

    def on_mqtt_disconnected(self, reason):
        if getattr(self, "_manual_disconnect", False):
            self._manual_disconnect = False
            return  # 手动断开已提示，避免重复气泡
        if self.worker is None:
            return
        self._teardown_worker("连接已断开（%s）" % reason)

    def on_status_message(self, payload):
        payload = str(payload).strip()
        lower = payload.lower()
        if lower == "offline":
            self.online_label.setText("● 桌宠离线")
            self._set_pet_state("离线", "( -_-)")
            self.desktop_pet.show_offline()
            self.add_bubble("设备已离线", ChatBubble.SYSTEM)
            return
        if lower == "online":
            self.online_label.setText("● 桌宠在线")
            self._set_pet_state("在线待命", "( •ᴗ• )")
            self.desktop_pet.show_online()
            self.add_bubble("设备已上线", ChatBubble.SYSTEM)
            return
        action = payload.split(",")[0].strip()
        if action not in ACTION_CN:
            self.desktop_pet.say("这个指令我没听懂，换个说法试试？", pose="sad",
                                 duration_ms=4200)
            self.add_bubble("设备状态：%s" % payload, ChatBubble.SYSTEM)
            return
        action_cn = ACTION_CN[action]
        self._set_pet_state(action_cn, ACTION_FACE.get(action, "(≧▽≦)"))
        self.desktop_pet.show_action(action)
        self.add_bubble("桌宠正在%s" % action_cn, ChatBubble.PET)
        self._bump_stats(mood=1, energy=-1 if action in ("forward", "jump_forward") else 0,
                         friendship=1)

    def send_action(self, action):
        if self.worker is None:
            self.add_bubble("先连接桌宠，再点动作哦。", ChatBubble.SYSTEM)
            self.desktop_pet.say("先在操作台点“连接桌宠”哦。", pose="thinking",
                                 duration_ms=3600)
            return
        self.desktop_pet.show_action(action)
        self.worker.publish_cmd(action)
        self._set_pet_state(ACTION_CN.get(action, action), ACTION_FACE.get(action, "(≧▽≦)"))
        self._bump_stats(mood=2, friendship=1)

    # ---------- DeepSeek ----------
    def on_input_send(self):
        text = self.input_edit.text().strip()
        if not text:
            return
        self.input_edit.clear()
        self.add_bubble(text, ChatBubble.USER)
        self._start_llm(text)

    def _start_llm(self, text):
        if self.llm is not None:
            self.add_bubble("上一次 AI 请求尚未完成，请稍候", ChatBubble.SYSTEM)
            return
        self.current_prompt = text
        self._show_typing()
        context = self.weather_text or "天气暂未获取成功"
        self.llm = LlmWorker(text, self.chat_history,
                             self.apikey_edit.text().strip() or None, self,
                             extra_context=context)
        self.llm.result_ready.connect(self.on_ai_result)
        self.llm.sig_error.connect(self._on_llm_error)
        self.llm.finished.connect(self._on_llm_finished)
        self.llm.start()

    def _on_llm_error(self, err):
        self._hide_typing()
        self._set_pet_state("在线待命", "( •ᴗ• )")
        self.desktop_pet.say("哎呀，这次没想出来，再试一次吧。", pose="sad",
                             duration_ms=4200)
        self.add_bubble(err, ChatBubble.SYSTEM)

    def _on_llm_finished(self):
        self._hide_typing()
        worker = self.sender()
        if worker is not None:
            worker.wait()
            worker.deleteLater()
        if self.llm is worker:
            self.llm = None

    def on_asr_text(self, text):
        text = text.strip()
        if not text:
            return
        self.asr_label.setText("最近语音：%s" % text)
        self.desktop_pet.say("听到了：%s" % text, pose="thinking", duration_ms=4200)
        self.add_bubble("语音识别：%s" % text, ChatBubble.USER)
        self._bump_stats(friendship=1)
        if text not in ACTION_CN.values():
            self._start_llm(text)

    def on_ai_result(self, reply):
        self._hide_typing()
        if not reply:
            self.add_bubble("AI 返回了空内容", ChatBubble.SYSTEM)
            return
        match = re.search(r"\[([a-zA-Z_]+)\]", reply)
        action = match.group(1) if match else ""
        clean_text = re.sub(r"\[.*?\]", "", reply).strip()
        if clean_text:
            self.add_bubble(clean_text, ChatBubble.PET)
            self.pet_line.setText(clean_text[:42])
        if self.worker is not None:
            try:
                if action and action in ACTION_CN:
                    self.desktop_pet.show_action(action, line=clean_text or None)
                    self.worker.publish_cmd(action)
                    self._set_pet_state(ACTION_CN[action], ACTION_FACE.get(action, "(≧▽≦)"))
                elif clean_text:
                    # SU-03T1 cannot speak arbitrary text; STM32 treats TTS
                    # as a hello wave, so only use it when there is no action.
                    self.worker.publish_tts(clean_text)
                self.worker.publish_reply(clean_text or action)
            except Exception as e:
                self.add_bubble("下发指令失败: %s" % e, ChatBubble.SYSTEM)
        self._bump_stats(mood=2, friendship=2)
        self.chat_history.append({"role": "user", "content": self.current_prompt})
        self.chat_history.append({"role": "assistant", "content": reply})
        self.chat_history = self.chat_history[-6:]

    def closeEvent(self, event):
        pet = getattr(self, "desktop_pet", None)
        if pet is not None:
            pet.close()
        self._typing_timer.stop()
        self._clock_timer.stop()
        self._pomodoro_timer.stop()
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        if self.llm is not None:
            self.llm.quit()
            self.llm.wait(2000)
            self.llm = None
        if self.weather_worker is not None:
            self.weather_worker.quit()
            self.weather_worker.wait(2000)
            self.weather_worker = None
        event.accept()
