# -*- coding: utf-8 -*-
"""聊天气泡组件：按角色渲染不同颜色与对齐方式。

角色约定：
- USER   绿色气泡，靠右：用户下发的指令
- PET    白色气泡，靠左：桌宠状态上报
- SYSTEM 灰色气泡，居中：系统日志
"""
from datetime import datetime

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


class ChatBubble(QWidget):
    USER = "user"
    PET = "pet"
    SYSTEM = "system"

    _STYLES = {
        USER: ("background:#95EC69; color:#000; border-radius:10px;"
               "padding:8px 12px; font-size:14px;"),
        PET: ("background:#FFFFFF; color:#000; border:1px solid #DDD;"
              "border-radius:10px; padding:8px 12px; font-size:14px;"),
        SYSTEM: ("background:#E8E8E8; color:#666; border-radius:10px;"
                 "padding:5px 10px; font-size:12px;"),
    }

    def __init__(self, text, role=SYSTEM, timestamp=None, parent=None):
        super().__init__(parent)
        ts = timestamp or datetime.now().strftime("%H:%M:%S")

        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setMaximumWidth(420)
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bubble.setStyleSheet(self._STYLES[role])
        self.label = bubble  # 供外部动态更新文字（如"思考中"省略号）

        time_label = QLabel(ts)
        time_label.setStyleSheet("color:#999; font-size:11px;")

        box = QVBoxLayout()
        box.setSpacing(2)
        box.setContentsMargins(0, 0, 0, 0)

        outer = QHBoxLayout()
        outer.setContentsMargins(8, 4, 8, 4)

        if role == self.USER:
            box.addWidget(bubble, 0, Qt.AlignRight)
            box.addWidget(time_label, 0, Qt.AlignRight)
            outer.addStretch(1)
            outer.addLayout(box)
        elif role == self.PET:
            box.addWidget(bubble, 0, Qt.AlignLeft)
            box.addWidget(time_label, 0, Qt.AlignLeft)
            outer.addLayout(box)
            outer.addStretch(1)
        else:  # SYSTEM 居中
            box.addWidget(bubble, 0, Qt.AlignHCenter)
            box.addWidget(time_label, 0, Qt.AlignHCenter)
            outer.addStretch(1)
            outer.addLayout(box)
            outer.addStretch(1)

        self.setLayout(outer)

    def set_text(self, text):
        """动态更新气泡文字。"""
        self.label.setText(text)
