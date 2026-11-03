#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""0 份模型的会话就是一个会话。

两份工程由产品自己写出来：一份有一份模型，一份一份模型都没有，两份带的是同一条镜头轨（镜头轨是场景的，
所以 0 份模型的那一份照样装得进它）。两处会话开在同一台没有界面层的宿主上，同一条命令序列，然后判三份读数。

一、state：0 份模型的那一份与带模型的那一份逐格同形——当前模型那一族（model_index / model_identity /
   model_path / motion_path / model_name / model_reference）缺席，其余每一格都在，且"与模型无关"的那几格
   逐格相同（帧、时间轴那几格、撤销栈、profile、from_project、渲染器、选择、候选姿态）。
二、row_model：两边的表都有一行镜头（identity camera:0，键帧就是盘上那条轨的帧），它是顶级行（level 0、
   parent 空）：0 份模型那一份只剩它一行，模型那一份的顶级行是它与模型那一行。结构视图那一行数与它同一份。
三、appearance：0 份模型的那一份照样是一帧（帧号、内容摘要、身份都在，装配由视口批次摘要那条读数点名），
   顶点与索引是 0。
四、反证从判据这一侧伪造：把工程那一行塞回 0 份模型的那份读数（镜头那一行跟着挂到它下面），第二条必红，
   并且红里点名镜头那一行。产品里没有为了让判据变红的开关。

判不了什么：一份模型自己的骨、形态、顶点那几格在 0 份模型时没有"值"（它们不存在，不是 0），所以第一、
第三条不比那些数；像素不判——空场景要画的是"什么都没有"，它在像素上与"有模型但没画出来"分不开，这里读的
是产品自报的那一帧。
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

import fixture_bytes as fb  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t285-a-session-with-no-model")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")

#: 当前模型那一族：它们说的是"哪一份模型"，0 份时缺席（不是报一个 0 或一个空串）。
CURRENT_MODEL_CELLS = ("model_index", "model_identity", "model_path", "motion_path", "model_name",
                       "model_reference")

#: 与模型无关的那几格：两处必须逐格相同（同一台宿主、同一条命令序列、同一条镜头轨）。
MODEL_FREE_CELLS = ("surface", "has_session", "frame", "world_frame", "start_frame", "end_frame", "load_end",
                    "undo_depth",
                    "undo_cursor", "from_project", "profile", "profile_origin", "substeps", "step_seconds",
                    "physics", "preview", "dirty", "render_device", "selected_bone",
                    "selected_bones", "selected_morphs", "selected_morph", "gesture_bones", "candidate_poses",
                    "gesture_morphs", "candidate_morphs")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def ran(answer, label):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused: %s" % (label, fold(text_of(answer))))
    data = answer.get("data")
    if isinstance(data, dict) and data.get("ok") is False:
        raise AssertionError("%s came out not ok: %s" % (label, fold(text_of(answer))))
    return answer


def text_of(answer):
    return str(answer.get("text") or "")


def fold(text, limit=800):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def cells_of(answer, label):
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("%s carries no data block at all: %s" % (label, fold(text_of(answer))))
    return data


def read_a_project(path, label, env=None):
    """开一台没有界面层的宿主、打开这一份工程、读三份读数、关掉它。"""
    port = PortOnAHostWithNoWindow(label=label, env=env or {})
    if port.port is None:
        raise AssertionError("the host %s opened no control port at all" % label)
    try:
        ran(ask(port, "open_project", path=path), "%s: open_project(%s)" % (label, path))
        state = cells_of(ask(port, "state"), "%s: state" % label)
        rows = cells_of(ask(port, "row_model"), "%s: row_model" % label)
        #   装配由门里那条装配的读数点名（视口批次摘要）：appearance 只答手里那一张。
        ran(ask(port, "digest", scope="viewport_batch", frame=None, start_frame=None, preview=None),
            "%s: digest(viewport_batch)" % label)
        shown = ask(port, "appearance")
        appearance = cells_of(shown, "%s: appearance" % label)
        log = text_of(ask(port, "log"))
    finally:
        port.close()
    return {"state": state, "rows": rows, "appearance": appearance, "answer": shown, "log": log}


def state_problems(model_state, empty_state):
    problems = []
    model_cells = set(model_state)
    empty_cells = set(empty_state)
    answered = sorted(cell for cell in CURRENT_MODEL_CELLS if cell in empty_cells)
    if answered:
        problems.append("the 0-model reading answers the current-model cell(s) %r: they name a model the scene"
                        " does not hold, so they are ABSENT and not an empty value: %r"
                        % (answered, dict((cell, empty_state[cell]) for cell in answered)))
    missing = sorted(model_cells - empty_cells - set(CURRENT_MODEL_CELLS))
    if missing:
        problems.append("the 0-model reading is missing %r: every cell that is not about which model is current"
                        " has to be there in both readings (with model: %r)"
                        % (missing, dict((cell, model_state[cell]) for cell in missing)))
    extra = sorted(empty_cells - model_cells)
    if extra:
        problems.append("the 0-model reading carries %r and the reading with a model does not: the two are the"
                        " same session, so neither may have a cell the other lacks"
                        % ([(cell, empty_state[cell]) for cell in extra],))
    for cell in MODEL_FREE_CELLS:
        if cell not in model_cells or cell not in empty_cells:
            problems.append("the cell %r is not in both readings (only-with-model=%r only-without=%r): it says"
                            " something about this session and not about a model"
                            % (cell, cell in model_cells, cell in empty_cells))
            continue
        if model_state[cell] != empty_state[cell]:
            problems.append("the model-independent cell %r reads %r with a model and %r without one: the same"
                            " command sequence on the same track has to answer the same number"
                            % (cell, model_state[cell], empty_state[cell]))
    return problems


def camera_rows(rows):
    return [row for row in rows.get("rows") or () if row.get("kind") == "camera"]


def row_problems(model_rows, empty_rows, track_frames):
    problems = []
    for label, rows in (("with a model", model_rows), ("without a model", empty_rows)):
        found = camera_rows(rows)
        if len(found) != 1:
            problems.append("the row model %s holds %d camera row(s) (%r): the camera lane is the scene's, so it"
                            " is in the table whether or not the scene holds a model"
                            % (label, len(found), [row.get("identity") for row in rows.get("rows") or ()]))
            continue
        camera = found[0]
        if camera.get("identity") != "camera:0":
            problems.append("the camera row %s is %r, not camera:0" % (label, camera.get("identity")))
        if list(camera.get("key_frames") or ()) != track_frames:
            problems.append("the camera row %s carries the key frames %r and the track on disk has %r"
                            % (label, list(camera.get("key_frames") or ()), track_frames))
        if camera.get("level") != 0 or (camera.get("parent") or ""):
            problems.append("the camera row %s has level=%r parent=%r, and it is a top-level row of the scene"
                            " (expected level 0, parent '')" % (label, camera.get("level"), camera.get("parent")))
    empty_identities = [row.get("identity") for row in empty_rows.get("rows") or ()]
    if empty_identities != ["camera:0"]:
        problems.append("the table without a model holds %r, not the scene's camera lane alone"
                        % (empty_identities,))
    if empty_rows.get("roots") != ["camera:0"]:
        problems.append("the top-level rows of the table without a model are %r, not the camera lane alone"
                        % (empty_rows.get("roots"),))
    model_identities = [row.get("identity") for row in model_rows.get("rows") or ()]
    if not model_identities or model_identities[0] != "camera:0":
        problems.append("the first row of the table with a model is %r, not the scene's camera lane camera:0"
                        % (model_identities[:1],))
    if model_rows.get("roots") != ["camera:0", "model:0"]:
        problems.append("the top-level rows of the table with a model are %r, not the camera lane beside model:0"
                        % (model_rows.get("roots"),))
    if empty_rows.get("has_model") is not False:
        problems.append("the row model without a model says has_model=%r" % (empty_rows.get("has_model"),))
    if model_rows.get("has_model") is not True:
        problems.append("the row model with a model says has_model=%r" % (model_rows.get("has_model"),))
    return problems


def appearance_problems(model_shown, empty_shown):
    problems = []
    for label, cells in (("with a model", model_shown), ("without a model", empty_shown)):
        frame = cells.get("upload_frame")
        if not isinstance(frame, int) or frame < 0:
            problems.append("the appearance %s reports the frame %r: a frame is still a frame even when nothing"
                            " is in it" % (label, frame))
        digest = str(cells.get("upload_batch_sha256") or "")
        if len(digest) != 64 or any(letter not in "0123456789abcdef" for letter in digest):
            problems.append("the appearance %s reports the content digest %r: without it 'a frame was produced'"
                            " is not said by the product" % (label, digest))
        if not isinstance(cells.get("upload_vertices"), int):
            problems.append("the appearance %s reports no vertex count (%r): the batch is a batch even when it is"
                            " empty" % (label, cells.get("upload_vertices")))
    if (empty_shown.get("upload_vertices") or 0) != 0:
        problems.append("the empty scene handed the viewport %r vertex/vertices"
                        % (empty_shown.get("upload_vertices"),))
    if (empty_shown.get("upload_indices") or 0) != 0:
        problems.append("the empty scene handed the viewport %r index/indices"
                        % (empty_shown.get("upload_indices"),))
    if (model_shown.get("upload_vertices") or 0) <= 0:
        problems.append("the premise is not there: the scene with a model handed the viewport %r vertex/vertices"
                        % (model_shown.get("upload_vertices"),))
    return problems


class ASessionWithNoModelIsASession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.camera = fb.vmd(read_bytes(CAMERA))
        cls.track_frames = sorted(int(frame) for frame in cls.camera["camera_keys"])
        cls.one_model = work("one-model.project.json")
        cls.no_model = work("no-model.project.json")
        maker = PortOnAHostWithNoWindow(label="t285-make")
        if maker.port is None:
            raise AssertionError("the host that writes the two projects opened no control port at all")
        try:
            for name, params in door(MODEL):
                ran(ask(maker, name, **params), "the door's %s call" % name)
            ran(ask(maker, "open_camera", path=CAMERA), "open_camera on the scene with one model")
            ran(ask(maker, "save_project", path=cls.one_model), "save_project (one model)")
            ran(ask(maker, "new_project"), "new_project")
            ran(ask(maker, "open_camera", path=CAMERA), "open_camera on the empty scene")
            ran(ask(maker, "save_project", path=cls.no_model), "save_project (no model)")
        finally:
            maker.close()
        cls.model = read_a_project(cls.one_model, "t285-one-model")
        cls.empty = read_a_project(cls.no_model, "t285-no-model")
        print("[T285] with a model: state=%s"
              % json.dumps(dict((name, cls.model["state"].get(name))
                                for name in ("instances", "has_model", "frame", "end_frame", "undo_depth",
                                             "from_project", "profile")), sort_keys=True))
        print("[T285] without one : state=%s"
              % json.dumps(dict((name, cls.empty["state"].get(name))
                                for name in ("instances", "has_model", "frame", "end_frame", "undo_depth",
                                             "from_project", "profile")), sort_keys=True))
        print("[T285] cells with a model: %r" % sorted(cls.model["state"]))
        print("[T285] cells without    : %r" % sorted(cls.empty["state"]))
        print("[T285] rows without a model: %r"
              % [(row.get("identity"), row.get("parent"), row.get("key_frames"))
                 for row in cls.empty["rows"].get("rows") or ()])
        print("[T285] appearance without a model: %r"
              % dict((name, cls.empty["appearance"].get(name))
                     for name in ("upload_frame", "upload_vertices", "upload_indices", "upload_batch_sha256")))

    def test_1_the_two_byte_facts_are_the_premise(self):
        one = read_json(self.one_model)
        none = read_json(self.no_model)
        self.assertEqual(len(one["scene"]["models"]), 1,
                         "the project written with a model holds %d model object(s)"
                         % len(one["scene"]["models"]))
        self.assertEqual(none["scene"]["models"], [],
                         "the project written with no model holds %r" % (none["scene"]["models"],))
        on_disk = sorted(int(key["frame"]) for key in none["scene"]["camera_keys"])
        self.assertEqual(on_disk, self.track_frames,
                         "the 0-model project carries the camera keys %r and the track on disk has %r: the premise"
                         " is that both sessions sample one track" % (on_disk, self.track_frames))
        self.assertEqual(sorted(int(key["frame"]) for key in one["scene"]["camera_keys"]), self.track_frames,
                         "the two projects do not carry the same camera track")

    def test_2_the_state_readings_have_the_same_shape(self):
        problems = state_problems(self.model["state"], self.empty["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_the_row_model_keeps_the_camera_lane(self):
        problems = row_problems(self.model["rows"], self.empty["rows"], self.track_frames)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_4_the_appearance_of_the_empty_session_is_a_frame(self):
        problems = appearance_problems(self.model["appearance"], self.empty["appearance"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_5_putting_the_project_row_back_makes_it_red(self):
        forged = json.loads(json.dumps(self.empty["rows"]))
        forged["roots"] = ["project:0", "camera:0"]
        forged["rows"].insert(0, {"identity": "project:0", "kind": "project", "level": 0, "parent": "",
                                  "key_frames": []})
        for row in forged["rows"][1:]:
            row["level"] = 1
            row["parent"] = "project:0"
        print("[T285] rows without a model, project row put back: %r"
              % [(row.get("identity"), row.get("parent")) for row in forged["rows"]])
        problems = row_problems(self.model["rows"], forged, self.track_frames)
        self.assertTrue(problems, "the project-only table is back in the row model and the shape criterion is still"
                                  " green: it spins on nothing (%r)" % (forged["rows"],))
        joined = "\n".join(problems)
        self.assertIn("camera row", joined,
                      "the shape criterion went red without naming the row that moved: %r" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
