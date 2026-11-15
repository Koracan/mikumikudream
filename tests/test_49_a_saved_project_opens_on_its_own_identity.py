#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 26：存盘再打开，身份要回到原处。

一份工程存下去再打开，编辑数据的身份必须是存盘前那一刻的那一个（ADR 0058：同一份内容同一份字节，
解析回来是同一份内容）。这一条从算子调用口进，判四件事：

一、存盘本身不动身份：建出来的那一份，存盘前后两次问，逐字节相同。
二、存盘再打开回到原处：另起一个宿主打开那一份工程，身份与存盘前逐字节相同。四种内容各判一次：
   绝对路径拼出来的、相对路径拼出来的、带一条镜头轨的、带一张约束图的。
三、回来的确实是同一份内容：打开之后行表、姿态落盘与那张图与建出来的那一份逐字节相同（否则
   "身份相同"可能是两份空读数）。
四、不进身份的那几格改了也不动身份：工程文件的格式串、模型的 reference 拼法、动作的 source、
   约束图的 source、以及工程文件站在哪个目录（镜头轨的 source 由它拼出来）。反面是同一台机器上的
   对照，证明这条判据不是空转：动作里一个键的数值、重力、模型号、静态变换各改一处，身份必须变。

反证（只在判据这一侧伪造读数）：把打开那一份的身份换成别处的、把一格内容改坏而身份不动、整份少一个
形状、把一格"不该动"的说成动了、把一格"该动"的说成没动 —— 每一条都红并点名那一格。

判不了什么

- 不判窗口那一侧：这里问的是编辑数据的身份与三格字节，控件拿到的图不在这一条里。
- 不判会话自己那几格历时读数（changes / dirty / undo_depth / project_path）：它们不是这把键的函数。
- 不判"同一份内容两次存盘写出同一份字节"：那是写出口自己的判据；这里只判身份。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing                                            # noqa: E402
import tmp_root                                           # noqa: E402
from control_port_support import run_code                 # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
TMP = tmp_root.tmp_dir("t427-a-saved-project-identity")
FRAME = 12
HEX64 = 64
#   画布是调用者的事：render_frame 画在调用者点名的那个像素对上（1280x800 正是票 02 之前无窗口那一跑
#   站着的那一对，于是两张图的尺寸与那一趟逐字节一致）。
CONTENT_CELLS = ("rows", "bones", "picture")
SHAPES = (
    {"label": "absolute spellings", "slug": "absolute-spellings", "model": MODEL, "motion": MOTION,
     "camera": None, "graph": False},
    {"label": "relative spellings", "slug": "relative-spellings", "model": os.path.relpath(MODEL, ROOT),
     "motion": os.path.relpath(MOTION, ROOT), "camera": None, "graph": False},
    {"label": "a camera track", "slug": "a-camera-track", "model": MODEL, "motion": None, "camera": CAMERA,
     "graph": False},
    {"label": "a constraint graph", "slug": "a-constraint-graph", "model": LEG_MODEL, "motion": LEG_MOTION,
     "camera": None, "graph": True},
)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


PREAMBLE = '''
import mmdm


def call(operator, **params):
    return mmdm.invoke_operator(operator, **params)


def identity():
    return call("digest", scope="edit_data", frame=None, start_frame=None, preview=None)["data"]["value"]


def look(tag):
    state = call("state")["data"]
    doc = {"identity": identity(),
           "model_path": state.get("model_path"),
           "motion_path": state.get("motion_path"),
           "from_project": state.get("from_project"),
           "save": {"point": state.get("save_point"), "dirty": state.get("dirty"),
                    "path": state.get("project_path")},
           "rows": call("row_model")["data"],
           "bones": __OUT__ % ("bones-" + tag),
           "picture": __OUT__ % ("picture-" + tag)}
    call("dump_bones", output=doc["bones"])
    call("render_frame", output=doc["picture"], device="cpu", width=1280, height=800)
    return doc


def build(model, motion, camera, graph):
    call("new_project")
    call("add_model", path=model)
    call("select_row", row="model:0")
    if graph:
        call("build_ik_graph", force="on", model="#1")
    if motion is not None:
        call("open_motion", path=motion)
    if camera is not None:
        call("open_camera", path=camera)
    call("switch_physics", on=True)
    call("set_preview", name="export")
    call("set_frame", frame=__FRAME__)


def open_the_project(path):
    call("open_project", path=path)
    call("select_row", row="model:0")
    call("set_preview", name="export")
    call("set_frame", frame=__FRAME__)
'''

THE_BUILD = '''
result = {"shapes": []}
for label, slug, model, motion, camera, graph, project in __SHAPES__:
    build(model, motion, camera, graph)
    before = look("built-" + slug)
    call("save_project", path=project)
    after = look("saved-" + slug)
    result["shapes"].append({"shape": label, "project": project, "built": before, "saved": after})
'''

THE_OPEN = '''
result = {"shapes": []}
for label, project in __SHAPES__:
    open_the_project(project)
    result["shapes"].append({"shape": label, "opened": look("opened-" + label.replace(" ", "-"))})
'''

THE_PROBES = '''
result = {"probes": []}
for name, path in __PROBES__:
    open_the_project(path)
    result["probes"].append({"name": name, "identity": identity()})
'''

_RUN = []


def the_script(text, tag, **tokens):
    script = PREAMBLE.replace("__OUT__", repr(os.path.join(TMP, tag + "-%s"))).replace("__FRAME__", str(FRAME))
    script += text.replace("__FRAME__", str(FRAME))
    for name, value in tokens.items():
        script = script.replace("__" + name + "__", repr(value))
    return script


def run_on(port, text, what):
    answer = run_code(port.port, "import mmdm\n" + text)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer["result"]


def on_one_host(label, scripts):
    port = PortOnAHostWithNoWindow(label=label)
    try:
        return [run_on(port, text, "%s, script %d" % (label, number + 1)) for number, text in enumerate(scripts)]
    finally:
        port.close()


def project_path(slug):
    return os.path.join(TMP, slug + ".mmmproject")


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, doc):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, ensure_ascii=False, indent=1)
        handle.write("\n")


def the_model(doc):
    return doc["scene"]["models"][0]


def a_probe(probes, name, path, baseline=None, shape=None, same=True):
    probes.append({"name": name, "path": path, "baseline": baseline, "shape": shape, "same": same})


def a_probe_set(saved):
    """每一份探针工程只差一处：一条"不该动身份"的改动，或一条"该动"的对照。"""
    by_shape = dict((one["shape"], one["project"]) for one in saved)
    plain = read_json(by_shape["absolute spellings"])
    graph = read_json(by_shape["a constraint graph"])
    camera = read_json(by_shape["a camera track"])
    probes = []

    def write(name, slug, doc, baseline=None, shape=None, same=True):
        path = os.path.join(TMP, slug + ".mmmproject")
        write_json(path, doc)
        a_probe(probes, name, path, baseline, shape, same)

    write("the file unchanged", "the-file-unchanged", plain, shape="absolute spellings")

    rewritten = json.loads(json.dumps(plain))
    rewritten["format"] = "mmdm.project/03"
    write("the format tag rewritten", "the-format-tag-rewritten", rewritten, "the file unchanged")

    spelled_out = json.loads(json.dumps(plain))
    the_model(spelled_out)["reference"] = os.path.abspath(MODEL)
    write("the reference spelled absolutely", "the-reference-spelled-absolutely", spelled_out, "the file unchanged")

    erased = json.loads(json.dumps(plain))
    the_model(erased)["motion_source"] = ""
    write("the motion source erased", "the-motion-source-erased", erased, "the file unchanged")

    key_rewritten = json.loads(json.dumps(plain))
    the_model(key_rewritten)["motion"]["bone_tracks"][0]["keys"][1]["translation"] = [0, -1, 0.75]
    write("a motion key rewritten", "a-motion-key-rewritten", key_rewritten, "the file unchanged", same=False)

    gravity_rewritten = json.loads(json.dumps(plain))
    gravity_rewritten["scene"]["physics"]["gravity"] = [0, -9.8, 0]
    write("the gravity rewritten", "the-gravity-rewritten", gravity_rewritten, "the file unchanged", same=False)

    renumbered = json.loads(json.dumps(plain))
    the_model(renumbered)["identity"] = 7
    write("the model number rewritten", "the-model-number-rewritten", renumbered, "the file unchanged", same=False)

    turned = json.loads(json.dumps(plain))
    the_model(turned)["transform"]["rotation"] = [0, 0.258819044, 0, 0.965925813]
    write("the static transform rewritten", "the-static-transform-rewritten", turned, "the file unchanged", same=False)

    elsewhere = json.loads(json.dumps(graph))
    the_model(elsewhere)["ik_graph"]["source"] = "somebody-elses-graph.txt"
    write("the graph source named otherwise", "the-graph-source-named-otherwise", elsewhere,
          "the graph project unchanged")

    graph_plain = json.loads(json.dumps(graph))
    write("the graph project unchanged", "the-graph-project-unchanged", graph_plain, shape="a constraint graph")

    camera_named = json.loads(json.dumps(camera))
    the_model(camera_named)["reference"] = os.path.abspath(MODEL)
    write("the camera project unchanged", "the-camera-project-unchanged", camera_named, shape="a camera track")
    a_probe(probes, "the camera project in another directory",
            os.path.join(TMP, "another-directory", "the-camera-project.mmmproject"),
            "the camera project unchanged")
    write_json(probes[-1]["path"], camera_named)
    return probes


def the_run():
    if _RUN:
        return _RUN[0]
    os.makedirs(TMP, exist_ok=True)
    saved, = on_one_host("t427-the-builder",
                         (the_script(THE_BUILD, "builder",
                                     SHAPES=[(one["label"], one["slug"], one["model"], one["motion"],
                                              one["camera"], one["graph"], project_path(one["slug"]))
                                             for one in SHAPES]),))
    probes = a_probe_set(saved["shapes"])
    opened, = on_one_host("t427-the-opener",
                          (the_script(THE_OPEN, "opener",
                                      SHAPES=[(one["shape"], one["project"]) for one in saved["shapes"]]),))
    answered, = on_one_host("t427-the-probe-set",
                            (the_script(THE_PROBES, "probe",
                                        PROBES=[(one["name"], one["path"]) for one in probes]),))
    arm = {"built": saved["shapes"], "opened": opened["shapes"], "probes": probes,
           "probe_identities": answered["probes"]}
    _RUN.append(arm)
    return arm


def hex64(value):
    return isinstance(value, str) and len(value) == HEX64 and all(c in "0123456789abcdef" for c in value)


def json_of(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def the_reading(doc):
    """一条读数里与"内容"有关的那几格：身份、行表，以及盘上那两个产物各算一个摘要。"""
    if not isinstance(doc, dict):
        return None
    out = {"identity": doc.get("identity"), "rows": doc.get("rows")}
    for name in ("bones", "picture"):
        path = doc.get(name)
        out[name] = hashing.sha256_file(path) if isinstance(path, str) and os.path.isfile(path) else None
    return out


def reading_problems(label, doc):
    """一条读数自己得站得住：身份是 64 位十六进制、行表里真有行、两个产物真写了。"""
    problems = []
    if not hex64((doc or {}).get("identity")):
        problems.append("%r: the identity came back as %r, which is not a 64 digit hex string: there is no value"
                        " here to compare" % (label, (doc or {}).get("identity")))
    rows = (doc or {}).get("rows")
    if not isinstance(rows, dict) or not rows.get("rows"):
        problems.append("%r: the row model came back as %r: a reading with no rows cannot tell this criterion"
                        " anything about the content" % (label, type(rows).__name__))
    for name in ("bones", "picture"):
        if not isinstance((doc or {}).get(name), str) or not os.path.isfile(doc[name]):
            problems.append("%r: the %s this reading was about was not written to disk: the content cannot be"
                            " judged" % (label, name))
    return problems


def save_problems(arm):
    problems = []
    for one in arm["built"]:
        before = the_reading(one["built"])
        after = the_reading(one["saved"])
        problems += reading_problems("%r before the save" % (one["shape"],), one["built"])
        problems += reading_problems("%r after the save" % (one["shape"],), one["saved"])
        if before and after and before["identity"] != after["identity"]:
            problems.append("%r: the identity was %s before the save and %s after it: a save writes the document"
                            " out, it does not edit it" % (one["shape"], before["identity"], after["identity"]))
        problems += save_point_problems("%r before the save" % (one["shape"],), one["built"])
        problems += saved_point_problems("%r after the save" % (one["shape"],), one["saved"], one["project"])
    return problems


def save_point_problems(label, doc):
    """保存之前：这一份值还没站在任何一次保存上，于是它比那枚保存点新。"""
    problems = []
    save = (doc or {}).get("save") or {}
    if save.get("dirty") is not True:
        problems.append("%r: the state answers dirty=%r where nothing has saved this value yet"
                        % (label, save.get("dirty")))
    if save.get("point") == (doc or {}).get("identity"):
        problems.append("%r: the save point already is this value's identity (%r) where no save has happened"
                        % (label, str(save.get("point"))[:16]))
    return problems


def saved_point_problems(label, doc, project):
    """保存之后：这一份值站在刚刚写下那一枚保存点上，而那枚保存点只在这一处。"""
    problems = []
    save = (doc or {}).get("save") or {}
    if save.get("dirty") is not False:
        problems.append("%r: after the save the state answers dirty=%r where the value stands at the save point"
                        % (label, save.get("dirty")))
    if save.get("point") != (doc or {}).get("identity"):
        problems.append("%r: the save point is %r where the value the save wrote answers %r"
                        % (label, str(save.get("point"))[:16], str((doc or {}).get("identity"))[:16]))
    if save.get("path") != project:
        problems.append("%r: the state names %r as the session's project path where this run saved %r"
                        % (label, save.get("path"), project))
    return problems


def identity_problems(arm):
    problems = []
    opened = dict((one["shape"], one["opened"]) for one in arm["opened"])
    for one in arm["built"]:
        label = one["shape"]
        if label not in opened:
            problems.append("%r: this shape was built and saved, and no reading of it opened came back: a shape"
                            " that never opened and a shape that agreed look the same here" % (label,))
            continue
        before = the_reading(one["built"])
        after = the_reading(opened[label])
        if not before or not after:
            problems.append("%r: there is no reading to compare" % (label,))
            continue
        if before["identity"] != after["identity"]:
            problems.append("%r: opening the file it was saved to answered identity=%s where the value that was"
                            " saved answers %s: the same content answered as another value after a save and an"
                            " open (the file was %s)" % (label, after["identity"], before["identity"], one["project"]))
        problems += saved_point_problems("%r opened" % (label,), opened[label], one["project"])
    return problems


def content_problems(arm):
    problems = []
    opened = dict((one["shape"], one["opened"]) for one in arm["opened"])
    for one in arm["built"]:
        label = one["shape"]
        if label not in opened:
            problems.append("%r: this shape was built and saved, and no reading of it opened came back" % (label,))
            continue
        before = the_reading(one["built"])
        after = the_reading(opened[label])
        if not before or not after:
            continue
        for name in CONTENT_CELLS:
            if json_of(before[name]) != json_of(after[name]):
                problems.append("%r: %s came back as %s where the value that was saved answers %s: the identity"
                                " may be the same while the content is not"
                                % (label, name, json_of(after[name])[:80], json_of(before[name])[:80]))
    return problems


def probe_problems(arm):
    problems = []
    opened = dict((one["shape"], the_reading(one["opened"])) for one in arm["opened"])
    answered = dict((one["name"], one["identity"]) for one in arm["probe_identities"])
    for probe in arm["probes"]:
        name = probe["name"]
        got = answered.get(name)
        if not hex64(got):
            problems.append("%r: this probe answered %r, which is not a 64 digit hex string: a probe that never"
                            " ran and a probe that agreed look the same here" % (name, got))
            continue
        if probe["baseline"] is None:
            want = (opened.get(probe["shape"]) or {}).get("identity")
            if not hex64(want):
                problems.append("%r: this probe stands for the shape %r, and that shape's opened reading is %r:"
                                " there is nothing to compare it with" % (name, probe["shape"], want))
                continue
        else:
            want = answered.get(probe["baseline"])
            if not hex64(want):
                problems.append("%r: the probe %r it is compared with answered %r: there is nothing to compare it"
                                " with" % (name, probe["baseline"], want))
                continue
        if probe["same"] and got != want:
            problems.append("%r: this cell is not content, and rewriting it moved the identity from %s to %s: the"
                            " same project answered as another value because a spelling of where something came"
                            " from changed" % (name, want, got))
        if not probe["same"] and got == want:
            problems.append("%r: this cell IS content, and rewriting it left the identity at %s: with a reading"
                            " like this one, 'the spellings stay out' cannot be told apart from 'nothing is in the"
                            " identity at all'" % (name, got))
    return problems


class ASavedProjectOpensOnItsOwnIdentityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_run()

    def test_the_save_moved_nothing(self):
        problems = save_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        for one in self.arm["built"]:
            print("[T427] saved   %-20s edit=%s" % (one["shape"], one["built"]["identity"][:12]))
        for one in self.arm["opened"]:
            print("[T427] opened  %-20s edit=%s" % (one["shape"], one["opened"]["identity"][:12]))
        doctored = json.loads(json.dumps(self.arm))
        doctored["built"][0]["saved"]["save"]["dirty"] = True
        red = save_problems(doctored)
        self.assertTrue(red, "a saved reading whose state says the value moved was accepted")
        self.assertIn("dirty", " ".join(red))
        doctored = json.loads(json.dumps(self.arm))
        doctored["built"][0]["saved"]["save"]["point"] = "0" * 64
        red = save_problems(doctored)
        self.assertTrue(red, "a saved reading whose save point is another value was accepted")
        self.assertIn("save point", " ".join(red))

    def test_the_identity_came_back(self):
        problems = save_problems(self.arm) + identity_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_content_came_back(self):
        problems = content_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = json.loads(json.dumps(self.arm))
        doctored["opened"][0]["opened"]["save"]["path"] = os.path.join(TMP, "another-project.mmmproject")
        red = identity_problems(doctored)
        self.assertTrue(red, "an opened reading naming another file as the project path was accepted")
        self.assertIn("project path", " ".join(red))

    def test_the_cells_that_stay_out_of_the_identity_do_not_move_it(self):
        problems = probe_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只在判据这一侧伪造读数，每一条都必须红并点名。"""

    def setUp(self):
        self.arm = json.loads(json.dumps(the_run()))
        self.assertEqual(save_problems(self.arm) + identity_problems(self.arm) + content_problems(self.arm)
                         + probe_problems(self.arm), [],
                         "the control arm is not green: %r" % (identity_problems(self.arm),))

    def test_an_identity_that_differs_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["opened"][0]["opened"]["identity"] = arm["opened"][2]["opened"]["identity"]
        problems = identity_problems(arm)
        self.assertTrue(problems, "an opened project answering another value's identity was accepted")
        self.assertIn(arm["built"][0]["shape"], " ".join(problems))
        print("[T427] an identity that differs: %s" % problems[0][:260])

    def test_a_content_cell_that_differs_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        rows = arm["opened"][0]["opened"]["rows"]
        rows["rows"][0]["name"] = rows["rows"][0]["name"] + " "
        problems = content_problems(arm)
        self.assertTrue(problems, "an opened project with one more byte in its rows was accepted")
        self.assertIn("rows", " ".join(problems))
        print("[T427] a content cell that differs: %s" % problems[0][:260])

    def test_a_missing_shape_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["opened"] = arm["opened"][1:]
        problems = identity_problems(arm) + content_problems(arm)
        self.assertTrue(problems, "a run that lost a whole shape was accepted")
        self.assertIn(arm["built"][0]["shape"], " ".join(problems))
        print("[T427] a missing shape: %s" % problems[0][:260])

    def test_a_probe_that_moved_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["probe_identities"][0]["identity"] = "0" * HEX64
        problems = probe_problems(arm)
        self.assertTrue(problems, "a spelling of provenance that moved the identity was accepted")
        self.assertIn(arm["probes"][0]["name"], " ".join(problems))
        print("[T427] a probe that moved: %s" % problems[0][:260])

    def test_a_control_that_did_not_move_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        baseline = arm["probe_identities"][0]["identity"]
        for probe in arm["probes"]:
            if probe["same"] is False:
                for answered in arm["probe_identities"]:
                    if answered["name"] == probe["name"]:
                        answered["identity"] = baseline
                break
        problems = probe_problems(arm)
        self.assertTrue(problems, "a control that left the identity alone was accepted")
        print("[T427] a control that did not move: %s" % problems[0][:260])


if __name__ == "__main__":
    unittest.main(verbosity=2)
