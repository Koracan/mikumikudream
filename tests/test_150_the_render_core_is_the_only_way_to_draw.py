#!/usr/bin/env python3
"""界面层里画那一帧的地方**只有一处**（票 05 的形状判据）。

判什么
------
把视口控件那份画法抽成「渲染到纹理」核心之后，「窗口里画的」与「渲染一帧画的」共用同一份画法。
这条判据判的就是那句话的可判形式：**画法的每一格只在一份文件里**，那一份是 src/gui/render_core.cpp。

判的是**记号**（源码文本形状），不是措辞：着色器那两段字面量、把它编译成着色器的那个键、管线、
顶点布局的绑定与那三条属性、相机那一格 uniform 的缓冲与绑定、清屏开 pass 那一步、逐实例那次
索引绘制 —— 每一格都写着"它必须住在哪一份文件、那一份里有几处"。多一处（在控件里又抄一份着色器、
又建一条管线 ⇒ 两份画法可以各走各的）就红并点名 文件:行；少一处（那一格被搬走或改名，这条判据
在那儿就什么也没判）同样红。另有一条：核心**不持有颜色字面量**（清屏色是调用方交进来的那一格，
把窗口背景改成中灰 63,63,63 是票 06 的事，那一票改的是调用方）。

扫描面是 src/gui 下每一份 *.cpp / *.h。注释先剥掉（注释里提到一个记号不等于那里真的画了它），
但**字符串/裸字符串原样留着** —— 着色器就是字面量，把字面量的内容抹掉就等于不判它。

红臂（都在内存副本上做，不动工作树）
-----------------------------------
* 往 src/gui/viewport.cpp 里再放一段着色器字面量 -> 红并点名那一份文件的第几行；
* 往 src/gui/viewport.cpp 里再建一条管线 -> 红并点名那一份文件的第几行；
* 把核心那次 drawIndexed 删掉 -> 红（那一格在界面层里没了，这条判据在那儿什么也没判）；
* 空扫面 -> 红；
* 往核心里写一个 QColor::fromRgbF(...) -> 红并点名那一行。
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 画法的家：界面层里唯一那份「渲染到纹理」核心。
HOME = "src/gui/render_core.cpp"
GUI_PREFIX = "src/gui/"
SOURCE_SUFFIXES = (".cpp", ".h")

#: 一处画法的每一格：(它是什么, 那一行的记号, 它必须住在哪一份文件, 那一份里应当有几处, 为什么)。
#: 期望值是**这一票**的手写口径，不是被测实现自己报的：多一处 / 少一处都红。
SIGNS = (
    ("the shader literal (vertex + fragment)", 'R"Hlsl(', HOME, 2,
     "那两段着色器文本只许在一份文件里：第二份一出现，窗口画的与渲染一帧画的就能各走各的"),
    ("the shader key that compiles it", "QShaderKey(QShader::HlslShader", HOME, 1,
     "把文本编译成着色器的那个键只许一处（放在别处就是另一份画法的入口）"),
    ("the graphics pipeline", "newGraphicsPipeline(", HOME, 1,
     "管线只许建一条：第二条就是第二份画法"),
    ("the vertex input binding", "QRhiVertexInputBinding(", HOME, 1,
     "顶点布局的绑定只许一处（stride 读的是 cpu_render::kViewportVertexStride 那一份声明）"),
    ("the vertex input attributes", "QRhiVertexInputAttribute::Float3", HOME, 3,
     "九格交错顶点拆成三条属性，三条，且只在这里"),
    ("the camera uniform buffer", "QRhiBuffer::UniformBuffer", HOME, 1,
     "相机那一格 uniform 的缓冲只许一处"),
    ("the camera uniform binding", "QRhiShaderResourceBinding::uniformBuffer(", HOME, 1,
     "相机那一格怎么绑上去也只许一处"),
    ("the clear and the pass", "cb->beginPass(", HOME, 1,
     "清屏（颜色由调用方交进来）与开 pass 只许一处"),
    ("the indexed draw", "cb->drawIndexed(", HOME, 1,
     "真的把这一批画出去的那一次调用只许一处"),
)

#: 核心不持有颜色：清屏色是**调用方**交进来的那一格。
COLOUR_LITERAL = "QColor::fromRgbF("

#: 判"这条判据真的读了东西"的下限（src/gui 今天有几十份源码）。
MIN_SCAN_SURFACE = 30

_RAW_OPEN = re.compile(r'R"(?P<delim>[^()\\\s]{0,16})\(')


def strip_comments(text):
    """注释换成空白（行数不动），**字符串与裸字符串原样留着**。

    注释里写着一个记号，不等于那里真的画了它；而着色器本身就是一份字面量，所以
    字面量的内容必须原样保留（否则这一条判的是一张空白）。
    """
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
    """扫面：src/gui 下每一份 *.cpp / *.h。-> {相对路径: 正文}"""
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
    """-> {记号: [(相对路径, 行号, 那一行)]}（顺序按扫面顺序，判词里点名用）。"""
    found = {}
    marks = [sign[1] for sign in signs]
    for rel in sorted(sources):
        for number, line in code_lines(sources[rel]):
            for mark in marks:
                if mark in line:
                    found.setdefault(mark, []).append((rel, number, line.strip()))
    return found


def carriers(observed):
    """带着任何一格画法的那些文件（排序、去重）。"""
    return sorted({rel for hits in observed.values() for rel, _number, _line in hits})


def problems(sources, signs=SIGNS, home=HOME):
    """照那一张表两向对账。-> [问题]（空 = 一处画法）。

    * **多一处**：某一格出现在 home 之外 —— 点名 文件:行 与那一格；
    * **计数漂了**：home 里某一格不是表里那个数（多抄一遍 / 被拆成两份都算）；
    * **少一处**：某一格在界面层里根本找不到了 —— 那时这条判据在那儿什么都没判；
    * **空扫面**／**home 不在扫面上**：同样是什么都没判，不是"没问题"。
    """
    out = []
    if len(sources) < MIN_SCAN_SURFACE:
        out.append("only %d source file(s) under %s were read (the criterion expects at least %d): the scan"
                   " surface moved, and this criterion would then judge nothing"
                   % (len(sources), GUI_PREFIX, MIN_SCAN_SURFACE))
    if home not in sources:
        out.append("%s is not on the scan surface: the single home of the way to draw is gone"
                   % home)
    for name, mark, expected_home, expected_count, _why in signs:
        hits = observed_marks(sources, (("name", mark, expected_home, expected_count, ""),)).get(mark, [])
        for rel, number, line in hits:
            if rel != expected_home:
                out.append("%s:%d carries %r (%s): the way to draw lives in %s alone, and a second copy"
                           " is a second way to draw -- %s"
                           % (rel, number, mark, name, expected_home, line))
        in_home = [hit for hit in hits if hit[0] == expected_home]
        if not hits:
            out.append("not one place in %s carries %r (%s): that sign was renamed or moved, so this"
                       " criterion judges nothing about it any more" % (GUI_PREFIX, mark, name))
        elif len(in_home) != expected_count:
            out.append("%s: the table says %d occurrence(s) of %r (%s), the source has %d (lines %s)"
                       % (home, expected_count, mark, name, len(in_home),
                          [number for _rel, number, _line in in_home]))
    seen_carriers = carriers(observed_marks(sources, signs))
    for rel in seen_carriers:
        if rel != home:
            out.append("%s carries part of the way to draw: the carriers of these signs must be exactly"
                       " %s (they are %s)" % (rel, home, seen_carriers))
    return out


def colour_literal_problems(sources, home=HOME, literal=COLOUR_LITERAL):
    """核心**不持有颜色字面量**：清屏色是调用方交进来的那一格。-> [问题]"""
    out = []
    if home not in sources:
        return ["%s is not on the scan surface: this criterion judges nothing" % home]
    for number, line in code_lines(sources[home]):
        if literal in line:
            out.append("%s:%d spells a colour (%s): the clear colour is the caller's cell, not the core's -- %s"
                       % (home, number, literal, line))
    return out


class TheWayToDrawLivesInOnePlaceTest(unittest.TestCase):
    """界面层里画那一帧的每一格都只在 src/gui/render_core.cpp 里。"""

    @classmethod
    def setUpClass(cls):
        cls.sources = gui_sources()
        cls.observed = observed_marks(cls.sources)
        cls.hits = sum(len(hits) for hits in cls.observed.values())
        print("[T150] the way to draw: %d sign(s) over %d place(s) in %s"
              % (len(SIGNS), cls.hits, carriers(cls.observed)))

    def test_the_scan_surface_is_not_empty(self):
        #   先证明这条判据真的读到了东西（否则下面那句"只有一处"是空转的）。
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
        #   汇总那一句（每一个记号都在，而且只在一个文件里）。
        self.assertEqual(carriers(self.observed), [HOME],
                         "the way to draw is carried by %s, not by %s alone"
                         % (carriers(self.observed), HOME))

    def test_the_core_spells_no_colour(self):
        found = colour_literal_problems(self.sources)
        self.assertEqual(found, [], "\n".join(found))

    def test_a_second_shader_literal_in_the_widget_is_red_and_names_that_place(self):
        """反证（方向一）：在控件里再留一份着色器字面量 ⇒ 红，点名文件 + 行 + 那一格。"""
        self.assertEqual(problems(self.sources), [], "the control group is red to begin with")
        victim = "src/gui/viewport.cpp"
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim] + (
            "\nconst char *const kSecondShaderHlsl = R\"Hlsl(\n"
            "float4 main() : SV_Target0 { return float4(0.1, 0.1, 0.1, 1.0); }\n"
            ")Hlsl\";\n")
        found = problems(doctored)
        named = "\n".join(found)
        self.assertTrue(found, "a second shader literal in the widget is still green")
        self.assertIn("%s:" % victim, named, named)
        self.assertIn('R"Hlsl(', named, named)
        self.assertIn("the way to draw lives in %s alone" % HOME, named, named)

    def test_a_second_pipeline_in_the_widget_is_red_and_names_that_place(self):
        """反证（方向二）：在控件里再建一条管线 ⇒ 红，点名文件 + 行 + 那一格。"""
        victim = "src/gui/viewport.cpp"
        doctored = dict(self.sources)
        doctored[victim] = doctored[victim] + (
            "\nvoid build_a_second_pipeline(QRhi *graphics) {\n"
            "    QRhiGraphicsPipeline *second = graphics->newGraphicsPipeline();\n"
            "    (void)second;\n"
            "}\n")
        found = problems(doctored)
        named = "\n".join(found)
        self.assertTrue(found, "a second pipeline in the widget is still green")
        self.assertIn("%s:" % victim, named, named)
        self.assertIn("newGraphicsPipeline(", named, named)

    def test_a_sign_that_left_the_core_is_red(self):
        """反证（另一个方向）：核心那一格被删掉/搬走 ⇒ 红（那时这条判据在那儿什么都没判）。"""
        doctored = dict(self.sources)
        doctored[HOME] = doctored[HOME].replace("cb->drawIndexed(index_counts_[i]);",
                                                "// the draw went somewhere else")
        found = problems(doctored)
        named = "\n".join(found)
        self.assertTrue(found, "the draw call vanished from the core and it is still green")
        self.assertIn("cb->drawIndexed(", named, named)
        self.assertIn("judges nothing", named, named)

    def test_the_core_that_spells_a_colour_is_red_and_named(self):
        """反证（第三条）：核心里写一个颜色字面量 ⇒ 红（清屏色是调用方的格子）。"""
        self.assertEqual(colour_literal_problems(self.sources), [], "the control group is red to begin with")
        doctored = dict(self.sources)
        doctored[HOME] = doctored[HOME].replace(
            "    cb->beginPass(target_, display_.clear_colour, {1.0f, 0});",
            "    display_.clear_colour = QColor::fromRgbF(0.09f, 0.10f, 0.12f, 1.0f);\n"
            "    cb->beginPass(target_, display_.clear_colour, {1.0f, 0});")
        found = colour_literal_problems(doctored)
        self.assertTrue(found, "a colour literal inside the core is still green")
        self.assertIn("%s:" % HOME, "\n".join(found), "\n".join(found))
        self.assertIn(COLOUR_LITERAL, "\n".join(found), "\n".join(found))

    def test_an_empty_scan_is_red(self):
        self.assertTrue(problems({}), "an empty scan went green: then it judged nothing")
        self.assertTrue(problems({HOME: self.sources[HOME]}),
                        "a scan holding only the core went green: then nothing judges the second copy")
        self.assertTrue(colour_literal_problems({}), "an empty scan went green")


if __name__ == "__main__":
    unittest.main(verbosity=2)
