# -*- coding: utf-8 -*-
"""Floating desktop pet for the STM32 desk-pet console.

The console window stays as the operation panel.  This separate, frameless,
always-on-top window is the little companion that lives on the desktop:
it changes pose/expression with the hardware action and shows a speech
bubble above its head whenever there is a command, a status update, a
voice-recognition result or an AI reply.

The bear is drawn with QPainter (no image assets needed), so the whole
upper computer still runs from plain .py files.
"""
import math
import random

from PyQt5.QtCore import QPoint, QRectF, QSettings, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QAction, QApplication, QMenu, QWidget

# action -> (pose, default line shown in the bubble)
ACTION_POSE = {
    "hello": ("hello", "你好呀！"),
    "forward": ("walk", "向前走啦~"),
    "back": ("walk", "往后退一点点"),
    "left": ("walk", "向左转！"),
    "right": ("walk", "向右转！"),
    "sit": ("sit", "坐好啦"),
    "stand": ("idle", "站起来了"),
    "down": ("sleep", "趴下休息一会儿"),
    "relax": ("sleep", "好舒服，想睡一会儿…"),
    "tail": ("happy", "尾巴摇起来啦！"),
    "swing": ("happy", "摇一摇~"),
    "swing_up": ("happy", "摇快一点！"),
    "speed_up": ("walk", "加速前进！"),
    "jump_forward": ("jump", "跳！"),
    "jump_back": ("jump", "往后跳！"),
    "stretch": ("stretch", "伸个懒腰~"),
    "leg_stretch": ("stretch", "拉伸一下腿腿"),
    "led_on": ("happy", "灯亮啦"),
    "led_off": ("idle", "灯关啦"),
    "breath_on": ("happy", "呼吸灯开启"),
    "breath_off": ("idle", "呼吸灯关闭"),
}

IDLE_LINES = ["我在这里陪你。", "摸摸头，心情会变好。", "今天也要一起加油呀。",
              "坐久啦，陪我伸个懒腰吧。", "点右键可以让我打招呼哦。"]


class DesktopPet(QWidget):
    """Transparent, draggable, always-on-top companion window."""

    clicked = pyqtSignal()
    action_requested = pyqtSignal(str)
    toggle_console_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(None)
        self.setWindowTitle("小智桌宠")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.resize(280, 330)
        self.setMinimumSize(280, 330)
        self.setMaximumSize(280, 330)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("拖动我换位置 · 单击摸摸头 · 右键菜单")

        self.pose = "idle"
        self.bubble_text = ""
        self._phase = 0.0
        self._drag_offset = None
        self._moved = False
        self._settings = QSettings("DeskPet", "UpperComputer")

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(50)

        self._bubble_timer = QTimer(self)
        self._bubble_timer.setSingleShot(True)
        self._bubble_timer.timeout.connect(self._hide_bubble)

        self._pose_timer = QTimer(self)
        self._pose_timer.setSingleShot(True)
        self._pose_timer.timeout.connect(lambda: self.set_pose("idle"))

        self._restore_position()

    # ---------- public API used by the console ----------
    def say(self, text, pose=None, duration_ms=None):
        text = " ".join(str(text or "").split())
        if not text:
            return
        if len(text) > 90:
            text = text[:88] + "…"
        self.bubble_text = text
        if pose:
            self.set_pose(pose)
        if duration_ms is None:
            duration_ms = max(2600, min(9000, 1400 + len(text) * 160))
        self._bubble_timer.start(int(duration_ms))
        self.update()

    def set_pose(self, pose, hold_ms=4200):
        self.pose = pose or "idle"
        if self.pose not in ("idle", "sleep", "offline"):
            self._pose_timer.start(int(hold_ms))
        else:
            self._pose_timer.stop()
        self.update()

    def show_action(self, action, line=None):
        pose, default_line = ACTION_POSE.get(action, ("happy", "收到指令啦！"))
        self.say(line or default_line, pose=pose)

    def show_thinking(self):
        self.say("让我想想…", pose="thinking", duration_ms=12000)

    def show_online(self):
        self.say("我上线啦，今天也陪着你。", pose="hello")

    def show_offline(self):
        self.say("我先休息一下，连接恢复了再叫我。", pose="offline",
                 duration_ms=6000)

    # ---------- window behaviour ----------
    def _restore_position(self):
        pos = self._settings.value("desktop_pet_pos")
        if pos is not None:
            try:
                screen = QApplication.primaryScreen()
                if screen is not None:
                    geo = screen.availableGeometry()
                    x = max(geo.left(), min(pos.x(), geo.right() - self.width()))
                    y = max(geo.top(), min(pos.y(), geo.bottom() - self.height()))
                    self.move(x, y)
                else:
                    self.move(pos)
                return
            except Exception:
                pass
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 24,
                      geo.bottom() - self.height() - 12)

    def _save_position(self):
        self._settings.setValue("desktop_pet_pos", self.pos())

    def _tick(self):
        self._phase += 0.16
        if self._phase > math.pi * 200:
            self._phase = 0.0
        self.update()

    def _hide_bubble(self):
        self.bubble_text = ""
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self._moved = False
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            new_pos = event.globalPos() - self._drag_offset
            if (new_pos - self.pos()).manhattanLength() > 4:
                self._moved = True
            self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
            self._save_position()
            if not self._moved:
                self.say(random.choice(IDLE_LINES), pose="happy",
                         duration_ms=2600)
                self.clicked.emit()
            event.accept()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#FFFDF9;border:1px solid #F3D9BE;border-radius:10px;"
            "padding:6px;font-family:'Microsoft YaHei UI','Microsoft YaHei';}"
            "QMenu::item{padding:7px 18px;border-radius:8px;color:#7C4A2D;}"
            "QMenu::item:selected{background:#FFEDD5;}")
        for label, action in [("打招呼", "hello"), ("前进", "forward"),
                              ("摇尾巴", "tail"), ("伸懒腰", "stretch"),
                              ("趴下休息", "relax")]:
            item = QAction(label, self)
            item.triggered.connect(
                lambda _checked=False, a=action: self.action_requested.emit(a))
            menu.addAction(item)
        menu.addSeparator()
        console_item = QAction("显示 / 隐藏操作台", self)
        console_item.triggered.connect(self.toggle_console_requested.emit)
        menu.addAction(console_item)
        hide_item = QAction("先把桌宠藏起来", self)
        hide_item.triggered.connect(self.hide)
        menu.addAction(hide_item)
        menu.exec_(event.globalPos())

    # ---------- drawing ----------
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        if self.bubble_text:
            self._draw_bubble(painter)
        self._draw_bear(painter)
        painter.end()

    def _draw_bubble(self, painter):
        # bubble grows upward with longer dialogue, bottom stays above head
        lines = max(1, -(-len(self.bubble_text) // 13))
        height = min(104, 46 + lines * 22)
        rect = QRectF(18, 102 - height, 244, height)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        # little tail pointing down to the bear's head
        tail = QPainterPath()
        tail.moveTo(124, 100)
        tail.lineTo(140, 120)
        tail.lineTo(156, 100)
        tail.closeSubpath()
        painter.setPen(QPen(QColor("#E8B98A"), 2))
        painter.setBrush(QColor(255, 253, 249, 246))
        painter.drawPath(path)
        painter.setPen(Qt.NoPen)
        painter.drawPath(tail)
        painter.setPen(QPen(QColor("#E8B98A"), 2))
        painter.drawLine(124, 101, 140, 120)
        painter.drawLine(140, 120, 156, 101)

        painter.setPen(QColor("#6B4A2F"))
        font = QFont("Microsoft YaHei UI", 11)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect.adjusted(14, 9, -14, -9),
                         Qt.AlignCenter | Qt.TextWordWrap, self.bubble_text)

    def _draw_bear(self, painter):
        pose = self.pose
        t = self._phase
        bounce = 0.0
        sway = 0.0
        if pose in ("walk", "jump"):
            bounce = -abs(math.sin(t * 1.6)) * (16 if pose == "jump" else 7)
        elif pose == "hello":
            bounce = -abs(math.sin(t * 1.2)) * 4
        elif pose == "happy":
            sway = math.sin(t * 1.4) * 4
        elif pose in ("idle", "thinking", "sit"):
            bounce = math.sin(t * 0.55) * 2.5
        elif pose in ("sleep", "offline", "sad"):
            bounce = math.sin(t * 0.35) * 1.5

        cx = 140 + sway
        top = 118 + bounce
        offline = pose == "offline"
        fur = QColor("#B8A89A" if offline else "#C68B59")
        fur_dark = QColor("#8A7A6D" if offline else "#9A6238")
        cream = QColor("#FFF3DF")
        inner_ear = QColor("#FFE3A3")
        ink = QColor("#4A3423")

        # soft shadow
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(124, 74, 45, 42))
        painter.drawEllipse(QRectF(cx - 62, 306, 124, 16))

        # tail (wags for happy/tail poses)
        tail_dx = math.sin(t * 2.4) * 8 if pose == "happy" else 0
        painter.setBrush(fur_dark)
        painter.drawEllipse(QRectF(cx + 52 + tail_dx, top + 128, 34, 30))

        # feet
        step = math.sin(t * 1.6) * 9 if pose == "walk" else 0
        painter.setBrush(fur)
        painter.setPen(QPen(fur_dark, 2.5))
        painter.drawEllipse(QRectF(cx - 52 - step, top + 158, 42, 26))
        painter.drawEllipse(QRectF(cx + 10 + step, top + 158, 42, 26))
        painter.setPen(Qt.NoPen)
        painter.setBrush(inner_ear)
        painter.drawEllipse(QRectF(cx - 40 - step, top + 166, 18, 11))
        painter.drawEllipse(QRectF(cx + 22 + step, top + 166, 18, 11))

        # body + belly
        painter.setBrush(fur)
        painter.setPen(QPen(fur_dark, 2.5))
        painter.drawEllipse(QRectF(cx - 56, top + 92, 112, 88))
        painter.setPen(Qt.NoPen)
        painter.setBrush(cream)
        painter.drawEllipse(QRectF(cx - 30, top + 112, 60, 56))

        # arms by pose
        painter.setBrush(fur)
        painter.setPen(QPen(fur_dark, 2.5))
        if pose == "hello":
            wave = math.sin(t * 2.2) * 12
            painter.save()
            painter.translate(cx + 52, top + 104)
            painter.rotate(52 + wave)
            painter.drawEllipse(QRectF(-13, -58, 27, 62))
            painter.restore()
            painter.drawEllipse(QRectF(cx - 72, top + 104, 27, 56))
        elif pose == "stretch":
            painter.save()
            painter.translate(cx - 46, top + 104)
            painter.rotate(-38)
            painter.drawEllipse(QRectF(-13, -62, 27, 66))
            painter.restore()
            painter.save()
            painter.translate(cx + 46, top + 104)
            painter.rotate(38)
            painter.drawEllipse(QRectF(-13, -62, 27, 66))
            painter.restore()
        elif pose in ("sleep", "offline", "sit", "sad"):
            painter.drawEllipse(QRectF(cx - 66, top + 122, 26, 44))
            painter.drawEllipse(QRectF(cx + 40, top + 122, 26, 44))
        else:
            swing = math.sin(t * 1.6) * 8 if pose == "walk" else 0
            painter.drawEllipse(QRectF(cx - 72, top + 102 + swing, 27, 58))
            painter.drawEllipse(QRectF(cx + 45, top + 102 - swing, 27, 58))

        # ears
        painter.setBrush(fur)
        painter.setPen(QPen(fur_dark, 2.5))
        painter.drawEllipse(QRectF(cx - 66, top - 6, 42, 42))
        painter.drawEllipse(QRectF(cx + 24, top - 6, 42, 42))
        painter.setPen(Qt.NoPen)
        painter.setBrush(inner_ear)
        painter.drawEllipse(QRectF(cx - 55, top + 5, 20, 20))
        painter.drawEllipse(QRectF(cx + 35, top + 5, 20, 20))

        # head
        painter.setBrush(fur)
        painter.setPen(QPen(fur_dark, 2.5))
        painter.drawEllipse(QRectF(cx - 62, top + 8, 124, 104))

        if pose == "hello":
            wave = math.sin(t * 2.2) * 14
            painter.setBrush(fur)
            painter.setPen(QPen(fur_dark, 2.5))
            painter.save()
            painter.translate(cx + 58, top + 96)
            painter.rotate(42 + wave)
            painter.drawEllipse(QRectF(-13, -64, 27, 68))
            painter.restore()

        # blush
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 170, 165, 150))
        painter.drawEllipse(QRectF(cx - 52, top + 62, 24, 13))
        painter.drawEllipse(QRectF(cx + 28, top + 62, 24, 13))

        # muzzle, nose, mouth
        painter.setBrush(cream)
        painter.drawEllipse(QRectF(cx - 24, top + 58, 48, 36))
        painter.setBrush(ink)
        painter.drawEllipse(QRectF(cx - 7, top + 64, 14, 10))
        painter.setPen(QPen(ink, 2.4, Qt.SolidLine, Qt.RoundCap))
        painter.setBrush(Qt.NoBrush)
        if pose in ("happy", "hello", "jump"):
            painter.drawArc(QRectF(cx - 13, top + 70, 26, 18), 200 * 16, 140 * 16)
        elif pose in ("sleep", "offline", "sad"):
            painter.drawLine(QPoint(int(cx - 6), int(top + 84)),
                             QPoint(int(cx + 6), int(top + 84)))
        else:
            painter.drawArc(QRectF(cx - 10, top + 70, 20, 14), 210 * 16, 120 * 16)

        # eyes by pose
        painter.setPen(QPen(ink, 3.2, Qt.SolidLine, Qt.RoundCap))
        if pose in ("sleep", "offline", "sit", "sad"):
            painter.drawArc(QRectF(cx - 38, top + 42, 20, 14), 20 * 16, 140 * 16)
            painter.drawArc(QRectF(cx + 18, top + 42, 20, 14), 20 * 16, 140 * 16)
        elif pose in ("happy", "hello", "stretch"):
            painter.drawArc(QRectF(cx - 38, top + 46, 20, 14), 20 * 16, 140 * 16)
            painter.drawArc(QRectF(cx + 18, top + 46, 20, 14), 20 * 16, 140 * 16)
            # flip the arcs upward by drawing happy closed-eye curves
            painter.setPen(QPen(fur, 4))
            painter.drawLine(QPoint(int(cx - 38), int(top + 54)),
                             QPoint(int(cx - 18), int(top + 54)))
            painter.drawLine(QPoint(int(cx + 18), int(top + 54)),
                             QPoint(int(cx + 38), int(top + 54)))
            painter.setPen(QPen(ink, 3.2, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(QRectF(cx - 38, top + 40, 20, 16), 25 * 16, 130 * 16)
            painter.drawArc(QRectF(cx + 18, top + 40, 20, 16), 25 * 16, 130 * 16)
        else:
            look = -3 if pose == "thinking" else 0
            painter.setPen(Qt.NoPen)
            painter.setBrush(ink)
            painter.drawEllipse(QRectF(cx - 34, top + 44 + look, 11, 13))
            painter.drawEllipse(QRectF(cx + 23, top + 44 + look, 11, 13))
            painter.setBrush(QColor("white"))
            painter.drawEllipse(QRectF(cx - 31, top + 46 + look, 4, 4))
            painter.drawEllipse(QRectF(cx + 26, top + 46 + look, 4, 4))

        # sleepy Zzz / thinking dots / sparkle
        painter.setPen(QColor("#D97706"))
        if pose in ("sleep", "offline"):
            font = QFont("Microsoft YaHei UI", 15)
            font.setBold(True)
            painter.setFont(font)
            drift = (t * 6) % 18
            painter.drawText(QPoint(int(cx + 58), int(top + 34 - drift)), "Z")
            font.setPointSize(11)
            painter.setFont(font)
            painter.drawText(QPoint(int(cx + 74), int(top + 18 - drift)), "z")
        elif pose == "thinking":
            font = QFont("Microsoft YaHei UI", 16)
            font.setBold(True)
            painter.setFont(font)
            dots = "." * (1 + int(t) % 3)
            painter.drawText(QPoint(int(cx + 56), int(top + 30)), dots)
        elif pose in ("hello", "happy", "jump"):
            font = QFont("Microsoft YaHei UI", 14)
            painter.setFont(font)
            painter.drawText(QPoint(int(cx - 82), int(top + 26)), "✦")
            painter.drawText(QPoint(int(cx + 70), int(top + 52)), "✦")
