# -*- coding: utf-8 -*-
"""Weather lookup via Open-Meteo (no API key required)."""
import requests
from PyQt5.QtCore import QThread, pyqtSignal

WEATHER_CN = {
    0: "晴", 1: "晴间多云", 2: "多云", 3: "阴", 45: "雾", 48: "雾凇",
    51: "小毛毛雨", 53: "毛毛雨", 55: "大毛毛雨", 61: "小雨", 63: "中雨",
    65: "大雨", 71: "小雪", 73: "中雪", 75: "大雪", 80: "阵雨", 81: "阵雨",
    82: "暴雨", 95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷阵雨伴冰雹",
}

class WeatherWorker(QThread):
    result_ready = pyqtSignal(dict)
    sig_error = pyqtSignal(str)

    def __init__(self, city, parent=None):
        super().__init__(parent)
        self.city = city.strip() or "天津"

    def run(self):
        try:
            geo = requests.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": self.city, "count": 1, "language": "zh", "format": "json"},
                timeout=8,
            )
            geo.raise_for_status()
            results = geo.json().get("results") or []
            if not results:
                self.sig_error.emit("没有找到城市：%s" % self.city)
                return
            place = results[0]
            resp = requests.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": place["latitude"], "longitude": place["longitude"],
                    "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": "auto", "forecast_days": 1,
                }, timeout=8)
            resp.raise_for_status()
            data = resp.json(); cur = data.get("current", {}); daily = data.get("daily", {})
            code = int(cur.get("weather_code", -1))
            self.result_ready.emit({
                "city": place.get("name", self.city),
                "temp": cur.get("temperature_2m"), "feels": cur.get("apparent_temperature"),
                "humidity": cur.get("relative_humidity_2m"), "wind": cur.get("wind_speed_10m"),
                "weather": WEATHER_CN.get(code, "天气代码 %s" % code),
                "high": (daily.get("temperature_2m_max") or [None])[0],
                "low": (daily.get("temperature_2m_min") or [None])[0],
                "rain": (daily.get("precipitation_probability_max") or [None])[0],
            })
        except Exception as e:
            self.sig_error.emit("天气获取失败：%s" % e)
