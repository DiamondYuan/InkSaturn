import unittest
from preview_boards import boards, examples
from board_schema import validate


class BoardUI(unittest.TestCase):
    def check_screen(self, spec):
        image = boards.render(spec)
        self.assertEqual(image.mode, "1")
        self.assertEqual(image.size, (250, 122))
        self.assertEqual(len(image.getcolors()), 2)
        return image.tobytes()

    def test_gallery(self):
        screens = set()
        for name, spec in examples():
            with self.subTest(name=name):
                validate(spec)
                screens.add(self.check_screen(spec))
        self.assertEqual(len(screens), 9)

    def test_missing_is_not_zero(self):
        def progress(percent):
            return self.check_screen(dict(type="progress", title="测试",
                                          items=[dict(label="A", percent=percent)]))
        self.assertEqual(len({progress(v) for v in [None, 0, 50, 100]}), 4)

    def test_extremes(self):
        for n in [1, 7, 24, 28, 29, 30, 31]:
            for value in [None, 0, 5e-324, 1234]:
                with self.subTest(n=n, value=value):
                    self.check_screen(dict(type="bars", title="每小时", value="—",
                                           values=[value]*n, labels=[""]*n))
        self.check_screen(dict(type="table", title="四列", columns=["列"]*4,
                               rows=[["很长的文字"*20]*4]*4))
        self.check_screen(dict(type="progress", title="四行", items=[
            dict(label="很长的文字"*20, percent=v) for v in (0, None, 99.9, 100)]))
        self.check_screen(dict(type="report", title="汇总", value="—", values=[None]*31,
                               items=[dict(label="暂无", value="—")]*2))

    def test_invalid_board(self):
        for spec in [
            dict(type="progress", items=[dict(label="A",percent=p)])
            for p in (-1, 101, True, float("nan"), "25%")
        ] + [
            dict(type="table", columns=["A","B"], rows=[["x"]]),
            dict(type="bars", value="0", values=[-1], labels=[""]),
            dict(type="bars", value="0", values=[0]*32, labels=[""]*32),
            dict(type="bars", value="0", values=[0], labels=[]),
            dict(type="bars", value="0", values=[float("inf")], labels=[""]),
            dict(type="report", value="0", values=[0], items=[]),
            dict(type="report", value="0", values=[0], labels=["a","b"], items=[dict(label="A",value="1")]*2),
            dict(type="progress",items=[dict(label="A")]),
            dict(type="image", path="/etc/passwd"),
        ]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                boards.render(dict(title="测试", **spec))

    def test_compact_layouts(self):
        from preview_boards import compact_examples
        for name, spec in [*examples(), *compact_examples()]:
            with self.subTest(name=name):
                no_title = {k:v for k,v in spec.items() if k not in ("title","badge")}
                screen = self.check_screen(no_title)
                self.assertEqual(screen, self.check_screen(dict(spec, header=False)))
                if len(spec.get("rows", [])) < 5:
                    self.assertNotEqual(screen, self.check_screen(dict(spec, title="测试")))

    def test_compact_validation(self):
        for spec in [
            dict(type="tiles", items=[dict(label="A", value="2", values=[2])]*4),
            dict(type="agenda", label="月", value="1", caption="日", items=[]),
            dict(type="quotas", columns=["A","B","C"], items=[dict(label="A",values=[1,101])]*3),
            dict(type="list", items=["A"], header="false"),
            dict(type="table", title="测试", columns=["A","B"], rows=[["A","1"]]*5),
        ]:
            with self.assertRaises(ValueError):
                boards.render(spec)
