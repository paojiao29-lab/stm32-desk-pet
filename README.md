# STM32 智能桌面宠物（STM32 Desk Pet）

一只会听话、会动、能上网的桌面小宠物：本地离线语音唤醒与识别、5 路舵机动作、OLED 表情显示，并通过 ESP-01 接入 Wi-Fi / MQTT，与 PyQt5 上位机和大模型联动——在上位机里跟它聊天，它会回复并做出相应动作，语音识别结果也会实时回传。

> 本项目为六人课程项目，在立创开源桌面宠物方案基础上复刻并改进：保留 STM32F103C8T6、SU-03T1 离线语音、5 路 SG90 与 OLED 表情，移除原蓝牙模块，改用 ESP-01 经 Wi-Fi 接入 MQTT，新增 PyQt5 操作台 + 浮动桌宠上位机并接入 DeepSeek。本人担任组长，负责统筹、方案整合与接口对齐。

## 系统架构

```mermaid
flowchart LR
  V[SU-03T1 离线语音] -->|USART1 9600 单字节码| S[STM32F103C8T6]
  S --> SV[5 路 SG90 舵机]
  S --> O[OLED 表情]
  S <-->|USART3 115200 文本行协议| E[ESP-01 Wi-Fi/MQTT 桥]
  E <-->|MQTT cmd/status/asr_text/ai_reply| B[Broker]
  B <--> U[PyQt5 操作台 + 浮动桌宠]
  U <--> L[DeepSeek 动作标签解析]
```

## 功能

- **本地语音**：SU-03T1 离线唤醒与命令词识别，识别结果经 MQTT 回传上位机
- **动作与表情**：5 路 SG90 实现前进、坐下、打招呼等动作，OLED 同步切换表情；表情方向采用显存软件旋转，短间隔断电再上电不依赖 OLED 控制器方向命令
- **Wi-Fi / MQTT 联网**：ESP-01 自写 Arduino MQTT 桥固件（不用 AT 指令），断线重连、遗嘱消息、状态回传
- **大模型联动**：上位机接入 DeepSeek，自然语言回复中解析动作标签并做白名单校验后下发，桌宠边回复边动作
- **上位机**：PyQt5 操作台（在线状态、天气卡、快捷动作、专注计时）+ 浮在桌面上的小熊桌宠，指令/动作/语音时头顶出现对话框并切换姿势

## 仓库结构

| 目录 | 内容 |
|---|---|
| `firmware/stm32/` | STM32F103C8T6 固件源码（Keil 工程） |
| `firmware/DeskPet_ESP01_STM32.hex` | 已编译 STM32 固件，可直接用 STM32CubeProgrammer 下载 |
| `firmware/esp01/DeskPetESP/` | ESP-01 Wi-Fi/MQTT 桥固件（Arduino） |
| `upper-computer/` | PyQt5 操作台 + 浮动桌宠 |
| `docs/` | ESP-01 串口日志判读说明 |

## 快速开始

1. **STM32 固件**：用 STM32CubeProgrammer 下载 `firmware/DeskPet_ESP01_STM32.hex`（BOOT0=1 单独烧录，刷完 BOOT0 回 0），或用 Keil 打开 `firmware/stm32/Project.uvprojx` 自行编译。
2. **ESP-01 固件**：在 `firmware/esp01/DeskPetESP/config.h` 填自己的 2.4 GHz Wi-Fi 名称与密码，用 Arduino IDE（esp8266 开发板包 + PubSubClient）刷入。
3. **接线要点**：ESP-01 转接板 TX → 底板蓝牙座 RX 孔、转接板 RX → 蓝牙座 TX 孔（信号线对调）；转接板 VCC 接共用烧录口 5V、GND 接 GND，不要用蓝牙座 3V3 给转接板供电。
4. **上位机**：`pip install -r upper-computer/requirements.txt` 后运行 `upper-computer/main.py`，填写 Broker（默认 broker.emqx.io）、设备 ID（pet001）和自己的 DeepSeek API Key，点击“连接桌宠”。

## 说明与边界

- MQTT 主题：`deskpet/pet001/cmd|status|asr_text|tts_text|ai_reply`。`cmd` 只接受 forward、hello、sit 等英文动作词；中文自然语言请发到上位机聊天框。
- 公共 Broker 仅适合课程演示，长期部署应换带账号鉴权的私有 Broker。
- SU-03T1 只能播放预置固定提示语，任意文本语音播报为后续改进方向（CI-03T 或独立 TTS 模块）。
- 仓库不含任何真实 Wi-Fi 密码与 API Key，`config.h` 仅保留占位符。
