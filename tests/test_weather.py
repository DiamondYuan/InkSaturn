import json
import unittest

from preview_boards import boards, weather_examples
from board_schema import validate


class WeatherTest(unittest.TestCase):
    def test_distinct_icons(self):
        icons = set()
        for name, _ in weather_examples():
            raw = json.dumps(dict(type="weather", condition=name, temperature=0)).encode()
            screen = boards.decode(raw)
            self.assertEqual(screen.size, (250,122))
            self.assertEqual(screen.mode, "1")
            icon = screen.crop((0,0,108,122))
            self.assertEqual(len(icon.getcolors()),2)
            icons.add(icon.tobytes())
        self.assertEqual(len(icons),9)

    def test_aliases_and_temperature(self):
        for name, alias in [("阴天","overcast"), ("雨天","Rain"), ("雷阵雨","thunderstorm"),
                            ("晴夜","clear-night"), ("多云","partly cloudy")]:
            data = dict(type="weather", condition=name, temperature=-12.5, low=-18, high=0,
                        location="哈尔滨", time="00:00", humidity=0)
            before = data.copy()
            pixels = boards.render(data).tobytes()
            self.assertEqual(data, before)
            self.assertEqual(pixels, boards.render(dict(data, condition=alias)).tobytes())
            self.assertNotEqual(pixels, boards.render(dict(data, temperature=-11)).tobytes())

    def test_temperature_change_keeps_art(self):
        data = dict(type="weather", condition="雷雨", location="内蒙古自治区呼和浩特市",
                    time="23:59", humidity=100, low=-98.9, high=98.9)
        images = [boards.render(dict(data, temperature=v)) for v in (-98.9, 0, 23.4, 98.9)]
        self.assertEqual(len({im.crop((0,0,108,122)).tobytes() for im in images}), 1)
        self.assertEqual(len({im.tobytes() for im in images}), len(images))

    def test_mini_weather(self):
        from preview_boards import token_examples
        budget = next(token_examples())[1]
        metric = dict(type="metric", title="今日 Token", value="501K", percent=50, caption="目标 1M")
        for spec in (budget, metric):
            icons = set()
            for condition, _ in weather_examples():
                weather = dict(condition=condition, temperature=18)
                screen = boards.render(dict(spec, weather=weather))
                icons.add(screen.tobytes())
                cold = boards.render(dict(spec, weather=dict(weather,temperature=-12.5)))
                self.assertEqual(screen.crop((0,0,182,122)).tobytes(), cold.crop((0,0,182,122)).tobytes())
                self.assertNotEqual(screen.tobytes(), cold.tobytes())
            self.assertEqual(len(icons), 9)
            for bad in (None, "阴天", {"condition":"晴"}, {"condition":"雨","temperature":True}):
                with self.assertRaises(ValueError):
                    boards.render(dict(spec, weather=bad))

    def test_invalid(self):
        for edits in [dict(condition="未知"), dict(condition=[]), dict(temperature=True),
                      dict(temperature="18°C"), dict(temperature=None), dict(temperature=float("nan")),
                      dict(temperature=100), dict(time="24:00"), dict(time="08:60"), dict(low=2),
                      dict(high=1,low=2), dict(humidity=101), dict(humidity=False), dict(location=" ")]:
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                validate(dict({"type":"weather","condition":"晴","temperature":18},**edits))
