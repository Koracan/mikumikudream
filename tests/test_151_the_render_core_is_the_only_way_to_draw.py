#!/usr/bin/env python3
"""界面层里画那一帧的地方只有一处。

判什么：画法抽成渲染到纹理核心之后，窗口那一条路与无头那一条路都从 src/gui/render_core.cpp 画。
每一格画法（着色器文本、把文本编译成着色器的键、管线、顶点布局的绑定与属性、uniform 的缓冲与绑定、
开 pass、那次索引绘制）只许在这一份文件里出现：别处出现一次就是第二份画法，窗口画的与渲染一帧画的
就能各走各的。

不判「某一格在这份文件里出现几次」：同一种画法在一份文件里可能今天一份、明天三份（多一条线管线、
多一段线段着色器），那是这份文件内部的事，行为一个字节没变。这一层只判两件外部看不出来的事：这一份
是不是唯一的一份（第二份出现就红，并点名 文件:行），以及这一份还在不在（一格都不在了，这条判据在那儿
什么也没判，同样红）。

另有一条：核心不持有颜色字面量，清屏色是调用方交进来的那一格。

扫描面是 src/gui 下每一份 *.cpp / *.h。注释先剥掉（注释里提到一个记号不等于那里真的画了它），
字符串与裸字符串原样留着（着色器就是字面量）。

红臂都在内存副本上做，不动工作树：控件里再放一段着色器字面量、再建一条管线、某格画法整段离开核心、
核心里写一个颜色字面量、空扫面。
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 画法的家。
HOME = "src/gui/render_core.cpp"
GUI_PREFIX = "src/gui/"
SOURCE_SUFFIXES = (".cpp", ".h")

#: 记号, 为什么它只许在这一份文件里（不写「这里应当有几处」：那是这份文件内部的事）。
SIGNS = (
    ("the shader literal", 'R"Hlsl(',
     "着色器文本只许在一份文件里：第二份一出现，窗口画的与渲染一帧画的就能各走各的"),
    ("the shader key that compiles it", "QShaderKey(QShader::HlslShader",
     "把文本编译成着色器的那个键只许一处"),
    ("the graphics pipeline", "newGraphicsPipeline(",
     "管线只许建在这一份里：第二条画法一旦落在别处，两条路就走两条管线"),
    ("the vertex input binding", "QRhiVertexInputBinding(",
     "顶点布局的绑定只许一处，stride 读的是 cpu_render 那一份声明"),
    ("the vertex input attributes", "QRhiVertexInputAttribute::Float3",
     "交错顶点怎么拆成属性只在这里说"),
    ("the uniform buffer", "QRhiBuffer::UniformBuffer",
     "uniform 的缓冲只许在这里建"),
    ("the uniform binding", "QRhiShaderResourceBinding::uniformBuffer(",
     "一格 uniform 怎么绑上去也只许在这里说"),
    ("the clear and the pass", "cb->beginPass(",
     "清屏（颜色由调用方交进来）与开 pass 只许一处"),
    ("the indexed draw", "cb->drawIndexed(",
     "真的把这一批画出去的那一次调用只许一处"),
)

#: 核心不持有颜色：清屏色是调用方交进来的那一格。
COLOUR_LITERAL = "QColor::fromRgbF("

#: 这条判据真的读了东西的下限（src/gui 今天有几十份源码）。
MIN_SCAN_SURFACE = 30

_RAW_OPEN = re.compile(r'R"(?P<delim>[^()\\\s]{0,16})\(')


def strip_comments(text):
    """注释换成空白、行数不动；字符串与裸字符串原样留着。"""
    out = []
    i, n = 0, len(text)
    while i < n:
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("".join("\n" if c == "\n" else " " for c in text[i:end]))
            i = end
            continue
        if text.startswith('R"', i):
            match = _RAW_OPEN.match(text, i)
            if match is not None:
                closing = ")" + match.group("delim") + '"'
                end = text.find(closing, match.end())
                end = n if end < 0 else end + len(closing)
                out.append(text[i:end])
                i = end
                continue
        char = text[i]
        if char in "\"'":
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == char:
                    j += 1
                    break
                j += 1
            out.append(text[i:j])
            i = j
            continue
        out.append(char)
        i += 1
    return "".join(out)


def gui_sources(root=ROOT):
    """扫面：src/gui 下每一份 *.cpp / *.h，返回 {相对路径: 正文}。"""
    found = {}
    base_dir = os.path.join(root, "src", "gui")
    for base, _dirs, names in os.walk(base_dir):
        for name in sorted(names):
            if not name.endswith(SOURCE_SUFFIXES):
                continue
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            with open(path, encoding="utf-8", errors="replace", newline="") as handle:
                found[rel] = handle.read()
    return found


def code_lines(text):
    for number, line in enumerate(strip_comments(text).split("\n"), 1):
        if line.strip():
            yield number, line


def observed_marks(sources, signs=SIGNS):
    """{记号: [(相对路径, 行号, 那一行)]}"""
    found = {}
    marks = [sign[1] for sign in signs]
    for rel in sorted(sources):
        for number, line in code_lines(sources[rel]):
            for mark in marks:
                if mark in line:
                    found.setdefault(mark, []).append((rel, number, line.strip()))
    return found


def carriers(observed):
    """带着任何一格画法的那些文件。"""
    return sorted({rel for hits in observed.values() for rel, _number, _line in hits})


def problems(sources, signs=SIGNS, home=HOME):
    """两向判：别处 0 处，这一份里至少 1 处。返回问题列表（空 = 一处画法）。"""
    out = []
    if len(sources) < MIN_SCAN_SURFACE:
        out.append("only %d source file(s) under %s were read (the criterion expects at least %d): the scan"
                   " surface moved, and this criterion would then judge nothing"
                   % (len(sources), GUI_PREFIX, MIN_SCAN_SURFACE))
    if home not in sources:
        out.append("%s is not on the scan surface: the single home of the way to draw is gone" % home)
    observed = observed_marks(sources, signs)
    for label, mark, why in signs:
        hits = observed.get(mark, [])
        for rel, number, line in hits:
            if rel != home:
                out.append("%s:%d carries %r (%s): the way to draw lives in %s alone -- %s -- %s"
                           % (rel, number, mark, label, home, why, line))
        if not [hit for hit in hits if hit[0] == home]:
            out.append("not one place in %s carries %r (%s): that sign was renamed or moved, so this"
                       " criterion judges nothing about it any more" % (home, mark, label))
    seen_carriers = carriers(observed_marks(sources, signs))
    if seen_carriers:
        for rel in seen_carriers:
            if rel != home:
                out.append("%s carries part of the way to draw: the carriers of these signs must be exactly"
                           " %s (they are %s)" % (rel, home, seen_carriers))
    return out


def colour_literal_problems(sources, home=HOME, literal=COLOUR_LITERAL):
    """核心不持有颜色字面量：清屏色是调用方交进来的那一格。"""
    if home not in sources:
        return ["%s is not on the scan surface: this criterion judges nothing" % home]
    out = []
    for number, line in code_lines(sources[home]):
        if literal in line:
            out.append("%s:%d spells a colour (%s): the clear colour is the caller's cell, not the core's -- %s"
                       % (home, number, literal, line))
    return out


def without_a_sign(sources, mark, home=HOME):
    """把带着这一格的那些行从核心那一份里整段去掉（红臂就这样做，不锚在某一行的写法上）。"""
    doctored = dict(sources)
    doctored[home] = "".join(line for line in sources[home].splitlines(True) if mark not in line)
    return doctored


class TheWayToDrawLivesInOnePlaceTest(unittest.TestCase):
    """界面层里画那一帧的每一格都只在 src/gui/render_core.cpp 里。"""

    @classmethod
    def setUpClass(cls):
        cls.sources = gui_sources()
        cls.observed = observed_marks(cls.sources)
        cls.hits = sum(len(hits) for hits in cls.observed.values())
        print("[T151] the way to draw: %d sign(s) over %d place(s) in %s"
              % (len(SIGNS), cls.hits, carriers(cls.observed)))

    def test_the_scan_surface_is_not_empty(self):
        self.assertGreaterEqual(len(self.sources), MIN_SCAN_SURFACE,
                                "only %d gui source(s) were read: the scan surface moved" % len(self.sources))
        self.assertGreaterEqual(self.hits, len(SIGNS),
                                "only %d sign occurrence(s) were found for %d sign(s): the marks no longer"
                                " match, and this criterion would be green on anything"
                                % (self.hits, len(SIGNS)))

    def test_the_way_to_draw_lives_in_exactly_one_file(self):
        found = problems(self.sources)
        self.assertEqual(found, [], "\n".join(found))

    def test_the_carriers_are_exactly_the_core(self):
        self.assertEqual(carriers(self.observed), [HOME],
                         "the way to draw is carried by %s, not by %s alone"
                         % (carriers(self.observed), HOME))

    def test_the_core_spells_no_colour(self):
        found = colour_literal_problems(self.sources)
        self.assertEqual(found, [], "\n".join(found))

    def test_a_second_shader_literal_in_the_widget_is_red_and_names_that_place(self):
        self.assertEqual(problems(self.sources), [], "the control group is red to begin with")
        victim = "src/gui/viewport.cpp"
        shader = next(sign for name, sign, _why in SIGNS if name == "the shader literal")
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim] + (
            "\nconst char *const kSecondShader = " + shader + "\n"
            "float4 main() : SV_Target0 { return float4(0.1, 0.1, 0.1, 1.0); }\n"
            ')");\n')
        found = problems(doctored)
        named = "\n".join(found)
        self.assertTrue(found, "a second shader literal in the widget is still green")
        self.assertIn("%s:" % victim, named, named)
        self.assertIn(shader, named, named)

    def test_a_second_pipeline_in_the_widget_is_red_and_names_that_place(self):
        victim = "src/gui/viewport.cpp"
        pipeline = next(sign for name, sign, _why in SIGNS if name == "the graphics pipeline")
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim] + (
            "\nvoid build_a_second_pipeline(QRhi *graphics) {\n"
            "    QRhiGraphicsPipeline *second = graphics->" + pipeline + ");\n"
            "    (void)second;\n"
            "}\n")
        found = problems(doctored)
        named = "\n".join(found)
        self.assertTrue(found, "a second pipeline in the widget is still green")
        self.assertIn("%s:" % victim, named, named)
        self.assertIn(pipeline, named, named)

    def test_every_sign_that_leaves_the_core_is_red_and_named(self):
        self.assertEqual(problems(self.sources), [], "the control group is red to begin with")
        for name, mark, _why in SIGNS:
            with self.subTest(sign=name):
                found = problems(without_a_sign(self.sources, mark))
                named = "\n".join(found)
                self.assertTrue(found, "%s vanished from the core and it is still green" % name)
                self.assertIn(mark, named, named)
                self.assertIn("judges nothing", named, named)

    def test_the_core_that_spells_a_colour_is_red_and_named(self):
        self.assertEqual(colour_literal_problems(self.sources), [], "the control group is red to begin with")
        doctored = dict(self.sources)
        doctored[HOME] = doctored[HOME] + (
            "\nQColor background() { return " + COLOUR_LITERAL + "0.09f, 0.10f, 0.12f, 1.0f); }\n")
        found = colour_literal_problems(doctored)
        named = "\n".join(found)
        self.assertTrue(found, "a colour literal inside the core is still green")
        self.assertIn("%s:" % HOME, named, named)
        self.assertIn(COLOUR_LITERAL, named, named)

    def test_an_empty_scan_is_red(self):
        self.assertTrue(problems({}), "an empty scan went green: then it judged nothing")
        self.assertTrue(problems({HOME: self.sources[HOME]}),
                        "a scan holding only the core went green: then nothing judges the second copy")
        self.assertTrue(colour_literal_problems({}), "an empty scan went green")


if __name__ == "__main__":
    unittest.main(verbosity=2)
