import os
import sys

from mmdm import i18n
from mmdm import window
from mmdm_file import opening


def _stderr(text):
    print(text, file=sys.stderr, flush=True)


def _no_door(name):
    _stderr('the dropped path %s is not one this window opens' % name)
    window.toast(i18n.tr('toast.problem.drop_unknown') % name, 'failure')


def _why(failure):
    #   算子自己的那句判词就在异常带着的 answer 里，比 str(failure) 少一层「operator 'x' failed:」的包装。
    answer = getattr(failure, 'result', None)
    return answer['error'] if isinstance(answer, dict) and answer.get('error') else str(failure)


def _refused(path, failure):
    why = _why(failure)
    _stderr('the dropped file %s could not be opened: %s' % (path, why))
    window.toast(i18n.tr('toast.problem.drop_failed') % (path, why), 'failure')


def _landed(door, path, data):
    """What one dropped file that landed says: the door that took it, and the counts that door counted."""
    name = os.path.basename(path)
    if door == 'add_model':
        window.toast(i18n.tr('toast.drop.model') % (name, data['bones']))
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
        window.toast(i18n.tr('toast.drop.project') % (name, data['instances']))


def open_dropped(urls):
    """Open every file of one drop, one after the other: what fails is said, and the files after it still land."""
    for one in urls:
        path = one.toLocalFile()
        if not path or opening.kind_of(path) is None:
            _no_door(path or one.toString())
            continue
        try:
            door, data = opening.open_a_path(path)
        except RuntimeError as failure:
            _refused(path, failure)
            continue
        _landed(door, path, data)
