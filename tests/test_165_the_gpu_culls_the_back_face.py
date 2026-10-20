#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 背面剔除是 gpu 那一份的事实（这一版有没有 gpu 是链接期事实），而它只能由一台真窗口
#   画出来的像素回答：一个窗口、一个会话，两个视角各画一张 gpu 与一张 cpu。离屏窗口建不出图形后端，
#   也就没有像素可判。
"""gpu 默认剔除背面，声明禁用剔除的那一块两面都画，cpu 那一份仍然两面都画。

判的是外部行为：控制端口那几条答案、盘上四张 PNG 的像素、以及产品自己报出来的相机。期望值不是"我事先
知道哪一块会在"，而是**按每一块声明的法线算出来的**：产品报出相机的 eye / look_at（viewport_dump 的
camera 那一段，与画这张图的那台相机逐字同一个 camera_matrix_sha256），判据在 PMX 字节里读出每一块的
法线、中心与"声明禁用剔除"那一位，于是"法线朝着相机的那一块在前视角看得见、背离的那一块看不见"是一条
字面判据——约定写反时它当场红，而不是被自造样机兜住。

样机 two-facing-quads 把三块并排、互不重叠、颜色各按一个通道占优的方块排在同一行，每块的声明法线都在
它被看见的那一面：一块朝 +z、一块朝 -z、一块朝 -z 并声明了禁用剔除（PMX 的 draw_flag 位 0x01）。相机
是产品自己的默认相机；第二个视角是把相机绕到这一排的另一边。

一、前提：产品自报的 eye / look_at 读得出来，而且它就是画前视角那张图的相机（两个 camera_matrix_sha256
    相同）；按法线算，两块里正好一块朝着这台相机、另一块背着它，两块都不是恰好侧对。
二、前视角、gpu：法线朝着相机的那一块在（够满），背着相机的那一块的像素数等于 0。
三、后视角、gpu：两者对调（前提是产品自己报的 yaw 过了四分之一圈，而且画这张图的相机已经不是前视角那台）。
四、两个视角下声明禁用剔除的那一块都在。
五、cpu 臂：两个视角下三块都在（三组分开的竖条），而且那两张图里没有一个像素带色相（灰模）。

射程：它判的是"按声明的法线，该在的那一块在、该被剔除的那一块一个像素都不留"。它不判哪一边算正面是怎么
定下来的（那是产品里一处具名常量），不判逐点像素，不判光照公式，也不判贴图与半透明（这份样机没有贴图、
不透明度都是 1）。

成对交付：每条判据旁边都有一条把坏读数喂进同一个判定函数的反证（背着相机的那块还在、该在的那块不在、
禁用剔除的那块消失、只有两组竖条的 cpu 图、一帧带色相、读不到相机的 eye、相机不是画这张图的那台、两块
都朝着相机、正好侧对、yaw 没过四分之一圈），外加一次产品侧真注入：把绘制用的管线固定成不剔除之后第二条
判据当场红（背着相机的那一块该消失却还在）。

# WINDOW-MODULE 的理由就在上面那三行：gpu 只在链了界面层的那个程序里，而它的真出图只有一台真窗口
#   画得出来。这一条起一个窗口、一个会话，四张图都是它自己的请求；相机那一段是命令行程序的读数，
#   那个程序不链 Qt，一个窗口都不起。
"""
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402
#   颜色分簇那一份口径只有一处：哪一块占了哪个通道，两个模块判的是同一件事。
from test_163_the_gpu_draws_once_per_material import partition  # noqa: E402
#   PMX 的字节读法只有一处：材质表、可空索引与文本那几段都借它。
from test_162_the_material_segments_of_an_instance import (  # noqa: E402
    read_nullable_index,
    read_pmx_material_facts,
    read_text,
)
from test_164_the_eight_cell_stream_and_the_grey_cpu import grey_problems  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t165-back-face-culling")
CLI_ENV = "MMDM_CLI_EXE"
MODEL = "two-facing-quads"
FRAME = 0

GPU = "gpu"
CPU = "cpu"

PLUS_Z = "facing-plus-z"
MINUS_Z = "facing-minus-z"
UNCULLED = "facing-minus-z-unculled"

#: 相机绕到另一边的那个数：轨道是每一像素 0.01 弧度，绕到平面的另一边要 pi。
ORBIT_TO_THE_BACK = "314"

#: 产品的答案里那两格（相机的身份，与画这张图的是同一台）。
CAMERA_SHA = re.compile(r"camera_matrix_sha256=([0-9a-f]+)")
PICTURE_SIZE = re.compile(r"width=(\d+) height=(\d+)")
ORBIT_YAW = re.compile(r"yaw (-?[0-9.]+) -> (-?[0-9.]+)")

#: 显示声明那一份背景色（以画面上量得到的为准）。
BACKGROUND = (63, 63, 63)
#: 一块方块在这个视口里是上万个像素：这道门槛判的是"这一块真的画出来了"。
MIN_GROUP_PIXELS = 500
#: 一块方块被剔除时一个像素都不许留下。
CULLED_PIXELS = 0
#: 一个像素属于哪一块：那个通道要压过另外两个这么多倍。
DOMINANCE = 1.5
#: 样机把三块并排、互不重叠地摆在同一行上。
BLOCKS = 3
#: 法线与"相机到这一块"的夹角离直角这么近，就算侧对：那时这一块该不该在都说不清，前提作废。
EDGE_ON = 0.05


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def cli_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if not os.path.isfile(explicit):
            raise AssertionError("$%s was given explicitly but it is not a file: %s" % (CLI_ENV, explicit))
        return explicit
    path = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(path):
        raise AssertionError("%s is not there: the program that reports the camera is the product of mise run"
                             " build (a missing criterion is red, not a skip)" % path)
    return path


def read_pmx_blocks(path):
    """每一块材质占的那几个顶点 -> 它的中心、它声明的法线与"禁用剔除"那一位，全从资产字节读。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    bone_index_size = data[14]
    off = 9 + setting_count
    for _ in range(4):
        _value, off = read_text(data, off, encoding)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    positions = []
    normals = []
    for _ in range(vertex_count):
        px, py, pz, nx, ny, nz = struct.unpack_from("<6f", data, off)
        positions.append((px, py, pz))
        normals.append((nx, ny, nz))
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type == 2:
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    indices = []
    for _ in range(index_count):
        raw = int.from_bytes(data[off:off + vertex_index_size], "little",
                             signed=vertex_index_size == 4)
        if vertex_index_size == 2 and raw == 0xffff:
            raw = -1
        elif vertex_index_size == 1 and raw == 0xff:
            raw = -1
        indices.append(raw)
        off += vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = read_text(data, off, encoding)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    blocks = []
    at = 0
    for _ in range(material_count):
        name, off = read_text(data, off, encoding)
        _name_en, off = read_text(data, off, encoding)
        off += 16 + 12 + 4 + 12
        draw_flag = data[off]
        off += 1
        off += 16 + 4
        _diffuse_texture, off = read_nullable_index(data, off, data[12])
        _sphere_texture, off = read_nullable_index(data, off, data[12])
        off += 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else data[12]
        _memo, off = read_text(data, off, encoding)
        count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        slots = sorted(set(indices[at:at + count]))
        at += count
        centre = [sum(positions[slot][axis] for slot in slots) / float(len(slots)) for axis in range(3)]
        shared = {normals[slot] for slot in slots}
        if len(shared) != 1:
            raise AssertionError("%s: the vertices of the block %r do not agree on one normal (%s), so which"
                                 " side it faces cannot be read" % (path, name, sorted(shared)))
        normal = list(shared.pop())
        length = sum(value * value for value in normal) ** 0.5
        blocks.append({"name": name,
                       "culling_disabled": bool(draw_flag & 0x01),
                       "centre": centre,
                       "normal": [value / length for value in normal] if length > 0.0 else normal,
                       "vertices": len(slots)})
    return blocks


def facing_of(block, eye):
    """这一块声明的法线是不是朝着相机：> 0 朝着，< 0 背着。"""
    return sum(block["normal"][axis] * (eye[axis] - block["centre"][axis]) for axis in range(3))


def facing_text(blocks, eye):
    return ", ".join("%s: dot(normal, eye - centre) = %.3f" % (block["name"], facing_of(block, eye))
                     for block in blocks)


def camera_premise_problems(label, camera, blocks):
    """产品自报的 eye / look_at 能不能定出这一排方块的哪一侧 -> [问题]。"""
    problems = []
    eye = camera.get("eye")
    look_at = camera.get("look_at")
    if not eye or not look_at or len(eye) != 3 or len(look_at) != 3:
        return ["%s: the product reported no camera eye / look_at (%r / %r), so which side of the blocks this"
                " camera stands on cannot be read, and nothing here may be judged"
                % (label, eye, look_at)]
    culled = [block for block in blocks if not block["culling_disabled"]]
    values = [(block["name"], facing_of(block, eye)) for block in culled]
    for name, value in values:
        if abs(value) <= EDGE_ON:
            problems.append("%s: the block %r is seen edge-on (dot(normal, eye - centre) = %.3f, and this"
                            " judgement needs it clearly on one side): the camera stands at the eye %s looking at"
                            " %s, so whether that block belongs in the picture cannot be read" % (label, name, value, eye,
                                                                                                 look_at))
    toward = [name for name, value in values if value > 0]
    away = [name for name, value in values if value <= 0]
    if len(culled) != 2 or len(toward) != 1 or len(away) != 1:
        problems.append("%s: the sample's %d culling-enabled block(s) do not split into one whose normal faces"
                        " this camera and one whose normal points away (%s): the pair cannot decide which side"
                        " is the front" % (label, len(culled), facing_text(culled, eye)))
    return problems


def camera_identity_problems(label, drawn_sha, reading_sha):
    """画这张图的那台相机与报出 eye / look_at 的那台是不是同一台 -> [问题]。"""
    if not drawn_sha:
        return ["%s: the answer of the frame that was drawn names no camera at all, so the eye / look_at read"
                " elsewhere cannot be tied to this picture" % label]
    if not reading_sha:
        return ["%s: the camera reading names no camera at all (camera_matrix_sha256 is empty)" % label]
    if drawn_sha != reading_sha:
        return ["%s: the camera that drew this frame is %s and the camera whose eye / look_at were read is %s:"
                " they are two different cameras, so the normals below would be compared against the wrong eye"
                % (label, drawn_sha, reading_sha)]
    return []


def front_expectations(blocks, eye):
    """按声明的法线与产品报出的相机算：这一块在这个视角下该不该在。"""
    expected = {}
    for block in blocks:
        expected[block["name"]] = True if block["culling_disabled"] else facing_of(block, eye) > 0
    return expected


def mirrored(expectations, blocks):
    """另一个视角的期望值：除了声明禁用剔除的那一块，其余的取舍整体对调。"""
    kept = {block["name"] for block in blocks if block["culling_disabled"]}
    return {name: (True if name in kept else not want) for name, want in expectations.items()}


def counts_by_material(picture, materials):
    """每一块材质在这个画面里占了多少像素（按通道占优分簇）+ 背景色。"""
    families, _strangers, background = partition(picture, materials)
    return {materials[slot]["name"]: len(pixels) for slot, pixels in enumerate(families)}, background


def visibility_problems(view, counts, expected, floor=MIN_GROUP_PIXELS):
    """每一块在这个视角下应该在 / 不应该在 -> [问题]；红里点名是哪一块、哪个视角、期望与实际各是多少。"""
    problems = []
    for name in sorted(expected):
        want = expected[name]
        if name not in counts:
            problems.append("%s: the asset has no material named %r, so this judgement cannot be read at all"
                            " (it carries %s)" % (view, name, ", ".join(repr(other) for other in sorted(counts))))
            continue
        got = counts[name]
        if want and got < floor:
            problems.append("%s: the block %r is drawn on %d pixel(s) and at least %d are needed: its normal"
                            " faces this camera, so this view has to keep its triangle" % (view, name, got, floor))
        if not want and got != CULLED_PIXELS:
            problems.append("%s: the block %r is drawn on %d pixel(s) and it has to be %d: its normal points"
                            " away from this camera, so back-face culling has to throw that triangle away"
                            % (view, name, got, CULLED_PIXELS))
    return problems


def drawn_columns(picture, background=BACKGROUND):
    """画出来的像素按列分组：每一组是 [第一列, 最后一列, 像素数]（背景不算画出来的）。"""
    width, height, channels, data = picture
    per_column = [0] * width
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if tuple(data[at:at + 3]) != background:
                per_column[x] += 1
    groups = []
    for x, count in enumerate(per_column):
        if count == 0:
            continue
        if groups and groups[-1][1] == x - 1:
            groups[-1][1] = x
            groups[-1][2] += count
        else:
            groups.append([x, x, count])
    return [tuple(group) for group in groups]


def block_count_problems(view, picture, blocks=BLOCKS, floor=MIN_GROUP_PIXELS, background=BACKGROUND):
    """这个视角下并排的那几块都在、各自分开、每一块都够满 -> [问题]。"""
    groups = drawn_columns(picture, background)
    problems = []
    if len(groups) != blocks:
        problems.append("%s: this %dx%d picture shows %d group(s) of drawn columns where this sample has %d"
                        " block(s) side by side (%s): the cpu arm draws both sides of every triangle, so not one"
                        " block may be missing from it"
                        % (view, picture[0], picture[1], len(groups), blocks,
                           ", ".join("columns %d..%d: %d pixel(s)" % group for group in groups)
                           or "nothing is drawn at all"))
    for group in groups:
        if group[2] < floor:
            problems.append("%s: the group of drawn columns %d..%d holds %d pixel(s) and at least %d are needed"
                            " for one block" % (view, group[0], group[1], group[2], floor))
    return problems, groups


def yaw_of(answer):
    """绕行那一条答案里报的 yaw（前, 后）；没有那一行就是 (None, None)。"""
    found = ORBIT_YAW.search(str((answer or {}).get("text") or ""))
    if not found:
        return None, None
    return float(found.group(1)), float(found.group(2))


def behind_problems(answer, quarter_turn=1.5707963267948966):
    """相机真的绕到了这一排方块的背后（|yaw| 过了四分之一圈）-> [问题]。"""
    before, after = yaw_of(answer)
    if after is None:
        return ["the orbit answered no yaw at all, so 'the camera stands on the other side of the blocks'"
                " cannot be read: %s" % fold(json.dumps(answer), 600)]
    if abs(after) <= quarter_turn:
        return ["the orbit left the camera at yaw %s (from %s) which is still on the same side of the blocks"
                " as the default camera (it has to pass a quarter turn, %s): the second view below would be the"
                " first view again" % (after, before, quarter_turn)]
    return []


def camera_of(answer):
    """那一条答案里报的相机身份（"" = 这一条答案没报它）。"""
    found = CAMERA_SHA.search(str((answer or {}).get("text") or ""))
    return found.group(1) if found else ""


def picture_size_of(answer):
    found = PICTURE_SIZE.search(str((answer or {}).get("text") or ""))
    return (int(found.group(1)), int(found.group(2))) if found else None


def read_camera_dump(size):
    """产品自报的相机：命令行程序那一路的视口读数（它不链 Qt，一个窗口都不起），画面那一对像素与
    被画的那一帧相同，相机摘要因此可以逐字对起来。"""
    path = out_path("the-camera.json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "viewport_dump", "--model", fixture(MODEL), "--motion", fixture(MODEL, ".vmd"),
                           "--frame", str(FRAME), "--start", str(FRAME), "--viewport-size", "%dx%d" % size,
                           "--print-vertices", "0", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    blob = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the camera reading did not come out: rc=%r, %s" % (proc.returncode, fold(blob, 900)))
    with open(path, "r", encoding="utf-8") as handle:
        document = json.load(handle)
    return {"camera": document.get("camera") or {}, "sha": document.get("camera_matrix_sha256") or "",
            "path": path, "blob": blob}


class TheGpuCullsTheBackFaceTest(unittest.TestCase):
    """一个窗口、一个会话：两个视角各一张 gpu 与一张 cpu，四张图。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.blocks = read_pmx_blocks(fixture(MODEL))
        cls.materials = read_pmx_material_facts(fixture(MODEL))["materials"]
        cls.port = Port(label="t165-back-face", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.loaded = cls.script("mmdm.invoke_operator('open_model', path=%r)\n"
                                "mmdm.invoke_operator('open_motion', path=%r)\n"
                                "mmdm.invoke_operator('set_frame', frame=%d)\n"
                                % (fixture(MODEL), fixture(MODEL, ".vmd"), FRAME))
        if not (cls.loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(json.dumps(cls.loaded)))
        #   三个叠加层开关关掉：画面里除了模型就只剩背景，通道占优与三组竖条才说得清。
        cls.turned = cls.op("render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (cls.turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so every picture below"
                                 " would carry the grid and the axes: %s" % fold(json.dumps(cls.turned), 700))
        cls.front = {device: cls.render("front-%s.png" % device, device) for device in (GPU, CPU)}
        size = picture_size_of(cls.front[GPU]["answer"])
        if size is None:
            raise AssertionError("the front view's answer names no picture size (%s), so the camera reading"
                                 " cannot be taken at the same aspect: %s"
                                 % (None, fold(json.dumps(cls.front[GPU]["answer"]), 700)))
        cls.camera = read_camera_dump(size)
        cls.orbit = cls.op("move_camera", {"gesture": "orbit", "dx": ORBIT_TO_THE_BACK, "dy": "0"})
        cls.back = {device: cls.render("back-%s.png" % device, device) for device in (GPU, CPU)}

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def op(cls, name, params):
        return cls.port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                                  "params": dict(params)})

    @classmethod
    def render(cls, name, device):
        path = out_path(name)
        if os.path.isfile(path):
            os.remove(path)
        answer = cls.op("render_frame", {"output": path, "device": device})
        return {"answer": answer, "path": path}

    def picture(self, view, device):
        arm = (self.front if view == "front" else self.back)[device]
        answer, path = arm["answer"], arm["path"]
        self.assertEqual((answer or {}).get("exit_code"), 0,
                         "the %s arm of the %s view did not draw at all: %s"
                         % (device, view, fold(json.dumps(answer), 700)))
        self.assertTrue(os.path.isfile(path), "the %s arm of the %s view left no picture at %s: %s"
                        % (device, view, path, fold(json.dumps(answer), 700)))
        return png_pixels(path)

    def eye(self):
        """产品自报的那台相机的 eye；读不到就红（这一条判据没有它就没有期望值）。"""
        camera = self.camera["camera"]
        eye = camera.get("eye")
        if not eye or len(eye) != 3:
            self.fail("the product reported no camera eye at all (%r), so which side of the blocks the camera"
                      " stands on cannot be read: %s" % (eye, fold(json.dumps(self.camera["camera"]), 500)))
        return eye

    def reading(self, view):
        picture = self.picture(view, GPU)
        counts, background = counts_by_material(picture, self.materials)
        print("[T165-%s] gpu %dx%d background=%s %s"
              % (view, picture[0], picture[1], tuple(background),
                 " | ".join("%s: %d pixel(s)" % (name, counts.get(name, 0)) for name in sorted(counts))))
        return counts

    def test_01_the_camera_the_product_reports_is_the_one_that_drew_the_front_view(self):
        camera = self.camera["camera"]
        print("[T165-camera] eye=%s look_at=%s camera_matrix_sha256=%s"
              % (camera.get("eye"), camera.get("look_at"), self.camera["sha"]))
        eye = camera.get("eye")
        if eye and len(eye) == 3:
            print("[T165-facing] front view, by the declared normals: %s" % facing_text(self.blocks, eye))
        problems = camera_premise_problems("the front view", camera, self.blocks)
        problems += camera_identity_problems("the front view", camera_of(self.front[GPU]["answer"]),
                                            self.camera["sha"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_the_front_view_draws_the_block_whose_normal_faces_the_camera(self):
        counts = self.reading("front")
        expected = front_expectations(self.blocks, self.eye())
        print("[T165-front-expected] %s"
              % " | ".join("%s: %s" % (name, "in" if want else "culled") for name, want in sorted(expected.items())))
        problems = visibility_problems("the front view (the default camera)", counts, expected)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_03_the_back_view_swaps_the_two_sides(self):
        counts = self.reading("back")
        problems = behind_problems(self.orbit)
        before, after = yaw_of(self.orbit)
        front_sha = camera_of(self.front[GPU]["answer"])
        back_sha = camera_of(self.back[GPU]["answer"])
        print("[T165-orbit] yaw %s -> %s (gesture=orbit dx=%s dy=0), camera %s -> %s"
              % (before, after, ORBIT_TO_THE_BACK, front_sha[:12], back_sha[:12]))
        if back_sha and front_sha and back_sha == front_sha:
            problems.append("the back view was drawn by the same camera as the front view (%s): that is the"
                            " front view again, and the normals would have to say the same thing twice" % back_sha)
        expected = mirrored(front_expectations(self.blocks, self.eye()), self.blocks)
        print("[T165-back-expected] %s"
              % " | ".join("%s: %s" % (name, "in" if want else "culled") for name, want in sorted(expected.items())))
        problems += visibility_problems("the back view (the camera orbited to the other side)", counts, expected)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_the_block_that_disables_culling_is_drawn_in_both_views(self):
        problems = []
        for view in ("front", "back"):
            counts = self.reading(view)
            problems += visibility_problems("the %s view" % view, counts, {UNCULLED: True})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_05_the_cpu_arm_draws_all_three_blocks_in_both_views(self):
        problems = []
        for view in ("front", "back"):
            picture = self.picture(view, CPU)
            found, groups = block_count_problems("the cpu arm, the %s view" % view, picture)
            width, height, channels, data = picture
            hues = sum(1 for at in range(0, width * height * channels, channels)
                       if not (data[at] == data[at + 1] == data[at + 2]))
            print("[T165-cpu-%s] %dx%d %d group(s): %s; %d pixel(s) with a hue"
                  % (view, width, height, len(groups),
                     ", ".join("columns %d..%d: %d pixel(s)" % group for group in groups), hues))
            problems += found
            problems += grey_problems("the cpu arm, the %s view" % view, picture,
                                      floor=BLOCKS * MIN_GROUP_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """反证：把坏读数喂进同一个判定函数，它们必须红并点名是哪一块、哪个视角，或者点名前提没成立。"""

    #: 一台站在这一排方块前面（-z 那一边）的相机；样机的两块各自朝一边。
    CAMERA = {"eye": [0.0, 10.0, -45.0], "look_at": [0.0, 10.0, 0.0]}
    BLOCKS = [{"name": PLUS_Z, "normal": [0.0, 0.0, 1.0], "centre": [-9.0, 9.5, 0.0], "culling_disabled": False,
               "vertices": 4},
              {"name": MINUS_Z, "normal": [0.0, 0.0, -1.0], "centre": [0.0, 9.5, 0.0], "culling_disabled": False,
               "vertices": 4},
              {"name": UNCULLED, "normal": [0.0, 0.0, -1.0], "centre": [9.0, 9.5, 0.0], "culling_disabled": True,
               "vertices": 4}]

    def counts(self):
        expected = front_expectations(self.BLOCKS, self.CAMERA["eye"])
        return expected, {name: (11000 if want else 0) for name, want in expected.items()}

    def test_a_block_whose_normal_points_away_turns_the_front_view_red_and_names_it(self):
        expected, counts = self.counts()
        self.assertEqual(visibility_problems("the control arm", counts, expected), [],
                         "the control arm is red to begin with, so the counter-proof below proves nothing")
        doctored = dict(counts)
        doctored[PLUS_Z] = 11000
        problems = visibility_problems("the front view", doctored, expected)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a front view where the block whose normal points away survived went green:"
                                  " the culling criterion spins on nothing")
        self.assertIn(PLUS_Z, joined)
        self.assertIn("the front view", joined)
        print("[T165-reverse-away] %s" % problems[0])

    def test_the_block_whose_normal_faces_the_camera_missing_turns_it_red(self):
        expected, counts = self.counts()
        doctored = dict(counts)
        doctored[MINUS_Z] = 0
        problems = visibility_problems("the front view", doctored, expected)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a front view with nothing drawn for the block that faces the camera went"
                                  " green")
        self.assertIn(MINUS_Z, joined)
        self.assertIn("at least %d" % MIN_GROUP_PIXELS, joined)
        print("[T165-reverse-toward] %s" % problems[0])

    def test_a_culling_disabled_block_that_vanished_turns_red_and_names_it(self):
        _expected, counts = self.counts()
        doctored = dict(counts)
        doctored[UNCULLED] = 0
        problems = visibility_problems("the back view", doctored, {UNCULLED: True})
        self.assertTrue(problems, "a block whose material disables culling disappeared from the back view and"
                                  " the criterion stayed green")
        self.assertIn(UNCULLED, "\n".join(problems))
        print("[T165-reverse-unculled] %s" % problems[0])

    def test_the_expectations_follow_the_normals_not_a_hand_written_table(self):
        flipped = [dict(block, normal=[-value for value in block["normal"]]) for block in self.BLOCKS]
        here = front_expectations(self.BLOCKS, self.CAMERA["eye"])
        there = front_expectations(flipped, self.CAMERA["eye"])
        self.assertNotEqual(here, there, "turning every declared normal around left the expectations as they"
                                         " were: they do not follow the normals at all")
        self.assertEqual(mirrored(here, self.BLOCKS), there,
                         "the mirror of this view's expectations is not what the other side of the same normals"
                         " gives, so the two views are not judges of one another")
        self.assertTrue(here[UNCULLED] and there[UNCULLED],
                        "turning a declared normal around moved the block whose material disables culling:"
                        " that block's expectation may never depend on the normals")
        print("[T165-reverse-normals] front view: %s | normals turned around: %s"
              % (sorted(here.items()), sorted(there.items())))

    def test_a_camera_whose_eye_cannot_be_read_turns_the_premise_red(self):
        problems = camera_premise_problems("the front view", {}, self.BLOCKS)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a camera reading with no eye or look_at went green: the premise spins on"
                                  " nothing")
        self.assertIn("eye", joined)
        self.assertIn("look_at", joined)
        print("[T165-reverse-no-eye] %s" % problems[0])

    def test_a_camera_that_is_not_the_one_that_drew_the_frame_turns_the_premise_red(self):
        self.assertEqual(camera_identity_problems("the control arm", "aaaa", "aaaa"), [],
                         "the control arm is red to begin with")
        problems = camera_identity_problems("the front view", "aaaa", "bbbb")
        self.assertTrue(problems, "two different camera identities for the same picture went green")
        self.assertIn("aaaa", "\n".join(problems))
        self.assertIn("bbbb", "\n".join(problems))
        print("[T165-reverse-identity] %s" % problems[0])
        self.assertTrue(camera_identity_problems("no camera named", "", "bbbb"),
                        "a frame that names no camera at all went green")

    def test_a_pair_of_blocks_that_both_face_the_camera_turns_the_premise_red(self):
        both = [dict(block, normal=[0.0, 0.0, -1.0]) for block in self.BLOCKS]
        self.assertEqual(camera_premise_problems("the control arm", self.CAMERA, self.BLOCKS), [],
                         "the control arm is red to begin with")
        problems = camera_premise_problems("the front view", self.CAMERA, both)
        self.assertTrue(problems, "a sample whose two blocks both face the camera went green")
        self.assertIn("cannot decide which side is the front", "\n".join(problems))
        print("[T165-reverse-pair] %s" % problems[0].replace("\n", " "))

    def test_a_block_seen_edge_on_turns_the_premise_red(self):
        edge = [dict(block, normal=[1.0, 0.0, 0.0]) for block in self.BLOCKS]
        problems = camera_premise_problems("the front view", self.CAMERA, edge)
        self.assertTrue(problems, "a camera looking straight down the blocks' plane went green")
        self.assertIn("edge-on", "\n".join(problems))
        print("[T165-reverse-edge-on] %s" % problems[0].replace("\n", " "))

    def test_a_camera_that_stayed_on_the_same_side_turns_red(self):
        answer = {"text": "view navigation (orbit, middle button): yaw 0.000000 -> 0.400000, pitch 0.000000"
                          " -> 0.000000"}
        problems = behind_problems(answer)
        self.assertTrue(problems, "an orbit that left the camera in front of the blocks went green")
        self.assertIn("0.4", "\n".join(problems))
        self.assertEqual(behind_problems({"text": "yaw 0.000000 -> 3.140000, pitch 0.000000 -> 0.000000"}), [],
                         "the orbit that really went to the other side is red to begin with")

    def test_two_groups_of_columns_turn_the_cpu_block_count_red(self):
        picture = self.picture_of(((85, 85, 85), None, (85, 85, 85)))
        problems, _groups = block_count_problems("the cpu arm, the control arm", picture, blocks=2, floor=4)
        self.assertEqual(problems, [], "the control arm is red to begin with")
        problems, _groups = block_count_problems("the cpu arm, a doctored frame", picture, blocks=BLOCKS, floor=4)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a cpu picture with two blocks where the sample has three went green")
        self.assertIn("3 block(s)", joined)
        print("[T165-reverse-cpu-count] %s" % problems[0].replace("\n", " "))

    def test_a_hued_cpu_picture_turns_the_grey_criterion_red(self):
        control = self.picture_of(((85, 85, 85), (85, 85, 85), (85, 85, 85)))
        self.assertEqual(grey_problems("the control arm", control, floor=4, background=BACKGROUND), [],
                         "the control arm is red to begin with")
        doctored = self.picture_of(((85, 85, 85), (200, 40, 40), (85, 85, 85)))
        problems = grey_problems("the cpu arm, a doctored frame", doctored, floor=4, background=BACKGROUND)
        self.assertTrue(problems, "a cpu frame with a coloured pixel went green")
        self.assertIn("(200, 40, 40)", "\n".join(problems))
        print("[T165-reverse-cpu-grey] %s" % problems[0])

    @staticmethod
    def picture_of(bands, width=300, height=60, background=BACKGROUND):
        """中间一半是几条竖条，其余是背景（None = 那一条也是背景）。"""
        step = width // len(bands)
        data = bytearray()
        for y in range(height):
            for x in range(width):
                inside = height // 4 <= y < height - height // 4
                colour = background
                if inside:
                    colour = bands[min(x // step, len(bands) - 1)] or background
                data += bytes(colour) + b"\x00"
        return (width, height, 4, bytes(data))


if __name__ == "__main__":
    unittest.main(verbosity=2)
