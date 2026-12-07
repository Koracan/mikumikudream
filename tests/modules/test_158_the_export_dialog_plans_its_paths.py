#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出对话框的两件事实：名从哪来（干净的前缀 + 模型名 + 位置，单份那一路补上扩展名），以及场景的模型名与身份从哪读。

三臂都不开窗口：命名是纯函数，模型清单是 state 那一格，落盘那一步走的是算子。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                          # noqa: E402
from control_port_support import run_cli                                 # noqa: E402

TMP = tmp_root.tmp_dir("t158-the-export-dialog-plans-its-paths")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = ("collision-pair", "collision-pair.b")
ONE_MODEL = os.path.join(FIXTURES, "collision-pair.pmx")
MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
WITHOUT_AN_EXTENSION = os.path.join(TMP, "the-product-with-no-extension")
MARK = "[T158] "

DRIVER = """
import json
import os

import mmdm
from mmdm_file import export_dialog


def a_model(name, position):
    return {'position': position, 'identity': '#%d' % (position + 1), 'name': name}


def planned(prefix, models, first=None, last=None, start=0, default_last=120):
    paths, problem = export_dialog.plan(prefix, models, first, last, start, default_last)
    return {'paths': paths, 'problem': None if problem is None else problem[0]}


mmdm.invoke_operator('new_project')
for path in __MODELS__:
    mmdm.invoke_operator('add_model', path=path)
the_scene = mmdm.invoke_operator('state')['data']

mmdm.invoke_operator('new_project')
mmdm.invoke_operator('add_model', path=__ONE_MODEL__)
mmdm.invoke_operator('select_row', row='model:0')
mmdm.invoke_operator('open_motion', path=__MOTION__)
one = mmdm.invoke_operator('state')['data']
paths, problem = export_dialog.plan(__WITHOUT_AN_EXTENSION__, one['models'], None, None, one['start_frame'],
                                         one['max_key_frame'])
mmdm.invoke_operator('export_baked_vmd', models=[one['models'][0]['identity']], paths=paths)
progress = {}
for _ in range(200000):
    progress = mmdm.invoke_operator('export_progress')['data']
    if progress.get('finished'):
        break

out = {
    'state_models': the_scene['models'],
    'state_carries_the_old_list': 'model_order' in the_scene,
    'state_index': the_scene.get('model_index'),
    'state_identity': the_scene.get('model_identity'),
    'state_name': the_scene.get('model_name'),
    'the_example': planned('/some/path/bake', [a_model('Miku', 0), a_model('Rin', 1)]),
    'an_upper_suffix': planned('/some/path/bake.VMD', [a_model('Miku', 0), a_model('Rin', 1)]),
    'names_the_system_refuses': planned('/some/path/bake', [a_model('a/b:c?d*e', 0), a_model('', 1)]),
    'one_model_named_with_its_extension': planned('/some/path/bake.vmd', [a_model('Miku', 0)]),
    'one_model_named_without_an_extension': planned('/some/path/bake', [a_model('Miku', 0)]),
    'one_model_named_with_another_extension': planned('/some/path/bake.txt', [a_model('Miku', 0)]),
    'no_prefix': planned('   ', [a_model('Miku', 0)]),
    'first_frame_before_the_start': planned('/some/path/bake', [a_model('Miku', 0)], first=2, start=5),
    'last_frame_before_the_first': planned('/some/path/bake', [a_model('Miku', 0)], first=10, last=4),
    'the_defaults_hold': planned('/some/path/bake', [a_model('Miku', 0)], start=3, default_last=40),
    'no_model_ticked': planned('/some/path/bake', []),
    'the_landed_arm': {
        'paths': paths,
        'problem': None if problem is None else problem[0],
        'ok': progress.get('ok'),
        'the_reason': progress.get('problem'),
        'products': [one_product['path'] for one_product in (progress.get('products') or [])],
        'the_name_as_the_person_wrote_it': os.path.isfile(__WITHOUT_AN_EXTENSION__),
        'the_name_with_the_extension': os.path.isfile(__WITHOUT_AN_EXTENSION__ + '.vmd'),
    },
}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def _driver():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-plan-and-the-models.py")
    text = DRIVER.replace("__MODELS__", repr([os.path.join(FIXTURES, stem + ".pmx") for stem in PAIR]))
    text = text.replace("__ONE_MODEL__", repr(ONE_MODEL)).replace("__MOTION__", repr(MOTION))
    text = text.replace("__WITHOUT_AN_EXTENSION__", repr(WITHOUT_AN_EXTENSION))
    text = text.replace("__MARK__", repr(MARK))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def _clear():
    for stale in (WITHOUT_AN_EXTENSION, WITHOUT_AN_EXTENSION + ".vmd"):
        if os.path.isfile(stale):
            os.remove(stale)
    manifest = os.path.splitext(WITHOUT_AN_EXTENSION + ".vmd")[0] + ".manifest.json"
    if os.path.isfile(manifest):
        os.remove(manifest)


_READING = {}


def the_reading():
    if not _READING:
        _clear()
        proc = run_cli("python", _driver(), env=dict(os.environ))
        if proc.returncode != 0:
            raise AssertionError("the driver ended on %r: %s"
                                 % (proc.returncode, (proc.stderr or proc.stdout or "")[-1600:]))
        for line in (proc.stdout or "").splitlines():
            if line.startswith(MARK):
                _READING.update(json.loads(line[len(MARK):]))
        if not _READING:
            raise AssertionError("the driver printed no reading line: %s" % ((proc.stdout or "")[-1600:],))
    return _READING


class ThePathRuleTest(unittest.TestCase):

    def test_a_prefix_and_a_model_become_one_file_per_model(self):
        reading = the_reading()
        self.assertEqual(reading["the_example"],
                         {"paths": ["/some/path/bake-Miku-1.vmd", "/some/path/bake-Rin-2.vmd"], "problem": None},
                         "the user's own example does not become one file per model: %r"
                         % (reading["the_example"],))
        self.assertEqual(reading["an_upper_suffix"]["paths"],
                         ["/some/path/bake-Miku-1.vmd", "/some/path/bake-Rin-2.vmd"],
                         "an upper case .VMD was not stripped off the prefix: %r" % (reading["an_upper_suffix"],))

    def test_a_name_the_system_refuses_is_written_with_underscores_and_an_unnamed_model_is_called_model(self):
        reading = the_reading()
        self.assertEqual(reading["names_the_system_refuses"]["paths"],
                         ["/some/path/bake-a_b_c_d_e-1.vmd", "/some/path/bake-model-2.vmd"],
                         "a name the file system refuses, or an empty one, did not become a legal name: %r"
                         % (reading["names_the_system_refuses"],))

    def test_one_ticked_model_writes_the_file_the_person_named_and_carries_the_vmd_extension(self):
        reading = the_reading()
        self.assertEqual(reading["one_model_named_with_its_extension"],
                         {"paths": ["/some/path/bake.vmd"], "problem": None},
                         "a single-model export was given a generated name: %r"
                         % (reading["one_model_named_with_its_extension"],))
        self.assertEqual(reading["one_model_named_without_an_extension"],
                         {"paths": ["/some/path/bake.vmd"], "problem": None},
                         "a path with no extension did not get one: %r"
                         % (reading["one_model_named_without_an_extension"],))
        self.assertEqual(reading["one_model_named_with_another_extension"],
                         {"paths": ["/some/path/bake.txt"], "problem": None},
                         "a path carrying its own extension was not left as the person wrote it: %r"
                         % (reading["one_model_named_with_another_extension"],))

    def test_the_extension_the_dialog_adds_is_the_file_that_lands(self):
        arm = the_reading()["the_landed_arm"]
        self.assertIsNone(arm["problem"], "the one-model decision was refused: %r" % (arm,))
        self.assertEqual(arm["paths"], [WITHOUT_AN_EXTENSION + ".vmd"],
                         "the decision named %r for a path the person wrote without an extension" % (arm["paths"],))
        self.assertTrue(arm["ok"], "the one-model export landed nothing: %r" % (arm["the_reason"],))
        self.assertEqual(arm["products"], [WITHOUT_AN_EXTENSION + ".vmd"],
                         "the export landed %r" % (arm["products"],))
        self.assertFalse(arm["the_name_as_the_person_wrote_it"],
                         "the export wrote the extensionless name %r" % (WITHOUT_AN_EXTENSION,))
        self.assertTrue(arm["the_name_with_the_extension"],
                        "no product landed at %r" % (WITHOUT_AN_EXTENSION + ".vmd",))
        print("%s no extension: %r -> %r" % (MARK, WITHOUT_AN_EXTENSION, arm["products"]))

    def test_a_call_the_dialog_knows_will_be_refused_is_named_before_it_is_made(self):
        reading = the_reading()
        self.assertEqual(reading["no_prefix"],
                         {"paths": [], "problem": "dialog.export-baked-vmd.problem.no-prefix"},
                         "an empty prefix was accepted: %r" % (reading["no_prefix"],))
        self.assertEqual(reading["no_model_ticked"],
                         {"paths": [], "problem": "dialog.export-baked-vmd.problem.no-model"},
                         "a call naming no model was accepted: %r" % (reading["no_model_ticked"],))
        self.assertEqual(reading["first_frame_before_the_start"],
                         {"paths": [], "problem": "dialog.export-baked-vmd.problem.first-before-start"},
                         "a first frame before the start frame was accepted: %r"
                         % (reading["first_frame_before_the_start"],))
        self.assertEqual(reading["last_frame_before_the_first"],
                         {"paths": [], "problem": "dialog.export-baked-vmd.problem.last-before-first"},
                         "a last frame before the first was accepted: %r" % (reading["last_frame_before_the_first"],))
        self.assertIsNone(reading["the_defaults_hold"]["problem"],
                          "the defaults were refused: %r" % (reading["the_defaults_hold"],))


class TheSceneModelsCellTest(unittest.TestCase):

    def test_every_model_of_the_scene_carries_its_position_identity_and_name(self):
        reading = the_reading()
        models = reading["state_models"]
        self.assertFalse(reading["state_carries_the_old_list"],
                         "the state still carries the bare identity list beside the models: one fact, one source")
        self.assertEqual([one["position"] for one in models], [0, 1],
                         "the two models of the scene stand at %r" % ([one["position"] for one in models],))
        self.assertEqual([one["identity"] for one in models], ["#1", "#2"],
                         "the two models carry the identities %r" % ([one["identity"] for one in models],))
        self.assertTrue(all(one["name"] for one in models),
                        "a model of this scene carries no name: %r" % (models,))
        self.assertEqual(models[reading["state_index"]]["identity"], reading["state_identity"],
                         "the row at model_index does not carry the identity the state reports: %r / %r"
                         % (models, reading["state_identity"]))
        self.assertEqual(models[reading["state_index"]]["name"], reading["state_name"],
                         "the row at model_index does not carry the name the state reports: %r / %r"
                         % (models, reading["state_name"]))
        print("%s models cell: %r" % (MARK, models))


if __name__ == "__main__":
    unittest.main(verbosity=2)
