# -*- coding: utf-8 -*-
"""大模型调用线程（AI 模块）。

遵循 .trae/rules/llm-module-rules.md：
- 使用 openai Python 库（OpenAI SDK 兼容格式，接入 DeepSeek）
- 网络请求只在本 QThread 内执行，主线程零阻塞
- 结果通过 pyqtSignal(str) 抛回主线程
- 与 MQTT 完全解耦：只接收字符串、返回字符串，不 import 任何 MQTT 代码
- API Key 从环境变量 DEEPSEEK_API_KEY 读取，不硬编码
- 【新增】支持 DeepSeek 官方 Search API 联网搜索，带异常降级保护
"""
import os
import datetime
import requests
from openai import OpenAI
from PyQt5.QtCore import QThread, pyqtSignal

BASE_URL = "https://api.deepseek.com"  # DeepSeek 的 OpenAI 兼容端点
MODEL_NAME = "deepseek-flash"         # 建议使用 v4-pro
SEARCH_URL = "https://api.deepseek.com/v1/tools/search" # 官方搜索接口

SYSTEM_PROMPT = """你是一只高智商的智能机器小狗，名字叫小智。
【核心规则】
1. 使用简短的中文回答，适当调整语气，符合你的角色特征。
2. 如果回答涉及动作，必须在回答的最后加上英文半角中括号[]，动作写在括号内，例如：好的主人！[forward]
3. 如果用户只是单纯问问题，不需要动作，就不要加任何中括号。
4. 当用户让你做动作时，要先回应，再加上动作。 
5. 可用动作：forward(前进), back(后退), left(左转), right(右转), sit(蹲下), stand(直立), down(趴下), relax(放松趴下), tail(摇尾巴), hello(打招呼), stretch(伸懒腰), jump_forward(向前跳)。
6. 【非常重要】如果下方提供了【上位机实时信息】（含真实天气），必须直接依据其中的温度、天气和穿衣提示回答，绝对不可以说气温还没同步、查不到，也不要推荐用户去用其他天气App。"""


class LlmWorker(QThread):
    # 大模型返回的完整文本（主线程负责显示与后续处理）
    result_ready = pyqtSignal(str)
    sig_error = pyqtSignal(str)  # 请求失败时的错误描述

    # ===== 【新增】在参数列表中加入 history=None =====
    def __init__(self, prompt, history=None, api_key=None, parent=None, extra_context=""):
        """prompt: 用户输入文本；api_key 为空时读环境变量 DEEPSEEK_API_KEY。"""
        super().__init__(parent)
        self.prompt = prompt
        self.api_key = api_key or os.getenv("DEEPSEEK_API_KEY", "")
        # ===== 【新增】接收历史记录 =====
        self.history = history or []
        self.extra_context = extra_context or ""

    def _need_search(self, text):
        """简单判断是否需要联网搜索，避免闲聊浪费额度"""
        keywords = ["今天", "现在", "新闻", "最新", "天气", "日期", "时间", "热点", "查一下", "搜索", "明天", "昨天"]
        return any(kw in text for kw in keywords)

    def _get_web_search_context(self, query):
        """调用 DeepSeek 官方搜索接口获取网页摘要"""
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "query": query,
                "count": 3,             # 返回最多3条结果
                "need_content": True    # 需要正文内容
            }
            
            # 发送 POST 请求
            response = requests.post(SEARCH_URL, headers=headers, json=payload, timeout=8)
            
            # 如果 HTTP 状态码不是 200，抛出异常
            response.raise_for_status()
            
            data = response.json()
            results = data.get("results", [])
            
            if not results:
                return "【未搜索到相关最新信息】"
            
            context = "【实时联网搜索结果】\n"
            for idx, res in enumerate(results, 1):
                title = res.get("title", "")
                # 优先取 content，如果没有则取 summary
                content = res.get("content", "") or res.get("summary", "")
                context += f"{idx}. {title}\n{content}\n"
            return context
            
        except requests.exceptions.Timeout:
            print("搜索接口调用超时")
            return "" # 超时就不加搜索内容，直接让模型用本地知识回答
        except Exception as e:
            print(f"搜索接口调用失败 (静默处理): {e}")
            return "" # 发生任何报错，返回空字符串，不干扰后续对话

    def run(self):
        if not self.api_key:
            self.sig_error.emit("未配置 API Key：请设置环境变量 DEEPSEEK_API_KEY，或在顶部输入框填写")
            return
        
        try:
            # 1. 获取当前本地时间
            current_time = datetime.datetime.now().strftime("%Y年%m月%d日 %H:%M")
            
            # 2. 判断是否需要联网搜索
            search_context = ""
            # 已有上位机实时天气时不再联网搜索，避免搜索失败提示干扰模型
            weather_words = ("天气", "气温", "温度", "穿什么", "冷不冷", "热不热", "下雨")
            has_weather = bool(self.extra_context) and "℃" in self.extra_context
            if self._need_search(self.prompt) and not (
                    has_weather and any(w in self.prompt for w in weather_words)):
                search_context = self._get_web_search_context(self.prompt)
            
            # 3. 拼接给大模型的上下文
            time_info = f"\n【当前系统时间】：{current_time}"
            if self.extra_context:
                time_info += f"\n【上位机实时信息】：{self.extra_context}"
            if search_context:
                time_info += f"\n{search_context}"
            elif not self.extra_context:
                time_info += "\n【提示】：未获取到联网搜索数据。"
            
            # 4. 构造最终 Prompt
            final_system_prompt = SYSTEM_PROMPT + time_info
            
            # ===== 【新增】将历史记录加入 messages 列表 =====
            messages = [{"role": "system", "content": final_system_prompt}]
            
            # 遍历历史对话，全部塞进去
            for msg in self.history:
                messages.append(msg)
                
            # 最后加入用户当前的新问题
            messages.append({"role": "user", "content": self.prompt})
            # ===== 【新增结束】 =====

            # 5. 调用大模型
            client = OpenAI(api_key=self.api_key, base_url=BASE_URL)
            resp = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                temperature=0.7,
            )
            
            # 6. 返回结果
            reply = resp.choices[0].message.content.strip()
            self.result_ready.emit(reply)
            
        except Exception as e:
            self.sig_error.emit("大模型请求失败: %s" % e)