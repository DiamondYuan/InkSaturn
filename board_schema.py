"""Validate untrusted board JSON before drawing. No paths, code or style expressions."""


def _text(value, allow_empty=False):
    if not isinstance(value, str) or not (value.strip() or (allow_empty and value == "")):
        raise ValueError("需要非空文字")


def _array(values, low, high):
    if not isinstance(values, list) or not low <= len(values) <= high:
        raise ValueError(f"需要 {low}–{high} 个元素")
    return values


def _number(value, maximum=100):
    if type(value) not in (int, float) or not 0 <= value <= maximum:
        raise ValueError(f"需要 0–{maximum} 的数值")


_WEATHER = {
    "晴": ("晴天", "sunny", "clear"),
    "多云": ("少云", "晴间多云", "partly_cloudy", "cloudy"),
    "阴": ("阴天", "overcast"),
    "雨": ("雨天", "小雨", "中雨", "大雨", "暴雨", "阵雨", "rain", "rainy"),
    "雷雨": ("雷阵雨", "雷暴", "thunderstorm"),
    "雪": ("下雪", "小雪", "中雪", "大雪", "阵雪", "snow", "snowy"),
    "雾": ("有雾", "大雾", "薄雾", "fog", "foggy"),
    "大风": ("风", "有风", "wind", "windy"),
    "晴夜": ("夜晴", "clear_night", "night"),
}
_CONDITIONS = {word: key for key, aliases in _WEATHER.items() for word in (key, *aliases)}


def weather_condition(value):
    _text(value)
    key = value.strip().lower().replace("-", "_").replace(" ", "_")
    if key not in _CONDITIONS:
        raise ValueError("天气支持 " + "、".join(_WEATHER))
    return _CONDITIONS[key]


def _weather(data):
    weather_condition(data.get("condition"))
    if ("low" in data) != ("high" in data):
        raise ValueError("最低温和最高温需要同时提供")
    for key in ("temperature", "low", "high"):
        if key != "temperature" and key not in data:
            continue
        value = data.get(key)
        if type(value) not in (float, int) or not -99 <= value <= 99:
            raise ValueError(f"{key} 需要 -99 到 99 的摄氏度数值")
    if "low" in data and data["low"] > data["high"]:
        raise ValueError("最低温不能高于最高温")
    if "humidity" in data:
        if type(data["humidity"]) is not int or not 0 <= data["humidity"] <= 100:
            raise ValueError("湿度需要 0 到 100 的整数")
    if "location" in data:
        _text(data["location"])
    if "time" in data:
        import re
        _text(data["time"])
        if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", data["time"]):
            raise ValueError("天气时间使用 24 小时制 HH:MM")


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("看板需要 JSON 对象")
    if "title" in data:
        _text(data["title"])
    if "header" in data and type(data["header"]) is not bool:
        raise ValueError("header 必须为布尔值")
    if "badge" in data:
        _text(data["badge"])
    kind = data.get("type")
    if kind in ("budget", "metric") and "weather" in data:
        if not isinstance(data["weather"], dict):
            raise ValueError("weather 需要包含天气和温度的对象")
        _weather(data["weather"])
    if kind == "weather":
        return _weather(data)
    if kind in ("tiles", "agenda", "quotas"):
        if kind == "agenda":
            for key in ("label", "value", "caption"):
                _text(data.get(key))
        if kind == "quotas":
            for column in _array(data.get("columns"), 3, 3):
                _text(column)
        for item in _array(data.get("items"), 4 if kind == "tiles" else 3, 4):
            if not isinstance(item, dict):
                raise ValueError("需要对象")
            _text(item.get("label"))
            if kind == "quotas":
                for v in _array(item.get("values"), 2, 2):
                    if v is not None:
                        _number(v)
            else:
                _text(item.get("value"))
                if kind == "tiles":
                    for v in _array(item.get("values"), 2, 48):
                        _number(v, 10**18)
        return
    if kind == "metric":
        _text(data.get("value"))
        _text(data.get("caption"))
        _number(data.get("percent"))
    elif kind == "list":
        for item in _array(data.get("items"), 1, 4):
            _text(item)
    elif kind == "table":
        columns = _array(data.get("columns"), 2, 4)
        for name in columns:
            _text(name)
        for row in _array(data.get("rows"), 1, 5 if not data.get("title") or data.get("header") is False else 4):
            for cell in _array(row, len(columns), len(columns)):
                _text(cell)
    elif kind not in ("progress", "bars", "report", "budget"):
        raise ValueError("未知看板类型")
    if kind == "budget":
        _number(data.get("percent"))
        for key in ("label", "remaining", "caption"):
            _text(data.get(key))
    if kind in ("bars", "report", "budget"):
        if kind == "bars" and "unit" in data:
            _text(data["unit"])
        if "caption" in data:
            _text(data["caption"])
        _text(data.get("value"))
        values = _array(data.get("values"), 1, 31)
        for number in values:
            if number is not None:
                _number(number, 10**18)
        if kind == "bars" or "labels" in data:
            for label in _array(data.get("labels"), len(values), len(values)):
                _text(label, allow_empty=True)
    if kind in ("progress", "report"):
        low, high = (1, 4) if kind == "progress" else (2, 3)
        for item in _array(data.get("items"), low, high):
            if not isinstance(item, dict):
                raise ValueError("每一项需要一个对象")
            _text(item.get("label"))
            if kind == "report":
                _text(item.get("value"))
            elif "percent" not in item or item["percent"] is not None:
                _number(item.get("percent"))
