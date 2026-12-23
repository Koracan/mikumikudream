import os
import sys

import mmdm
from mmdm import i18n
from mmdm import window
from mmdm_file import opening


def _stderr(text):
    print(text, file=sys.stderr, flush=True)


def _no_door(name):
    _stderr('the path %s is not one this window opens' % name)
    window.toast(i18n.tr('toast.problem.drop_unknown') % name, 'failure')


def _refused(path, failure):
    why = str(failure)
    _stderr('the file %s could not be opened: %s' % (path, why))
    window.toast(i18n.tr('toast.problem.drop_failed') % (path, why), 'failure')


def _landed(door, path, data):
    """What one dropped file that landed says: the door that took it, and the counts that door counted."""
    name = os.path.basename(path)
    if door == 'add_model':
        model = mmdm.ops.state()['model']
        window.toast(i18n.tr('toast.drop.model') % (name, model['bones'] if model is not None else 0))
    elif door == 'open_motion' and data['skipped_camera_keys']:
        left_out = (name, data['bone_keys'], data['morph_keys'], data['skipped_camera_keys'])
        window.toast(i18n.tr('toast.drop.motion_left_out') % left_out)
    elif door == 'open_motion':
        window.toast(i18n.tr('toast.drop.motion') % (name, data['bone_keys'], data['morph_keys']))
    elif door == 'open_camera' and (data['skipped_bone_keys'] or data['skipped_morph_keys']):
        left_out = (name, data['camera_keys'], data['skipped_bone_keys'], data['skipped_morph_keys'])
        window.toast(i18n.tr('toast.drop.camera_left_out') % left_out)
    elif door == 'open_camera':
        window.toast(i18n.tr('toast.drop.camera') % (name, data['camera_keys']))
    else:
        window.toast(i18n.tr('toast.drop.project') % (name, len(mmdm.ops.state()['models'])))


def open_path(path):
    if not path or opening.kind_of(path) is None:
        _no_door(path)
        return
    try:
        door, data = opening.open_a_path(path)
    except RuntimeError as failure:
        _refused(path, failure)
        return
    _landed(door, path, data)


def open_paths(paths):
    """Open every path named, one after the other: what fails is said, and the paths after it still land."""
    for path in paths:
        open_path(path)


def open_dropped(urls):
    """Open every file of one drop, one after the other: what fails is said, and the files after it still land."""
    open_paths([one.toLocalFile() or one.toString() for one in urls])
