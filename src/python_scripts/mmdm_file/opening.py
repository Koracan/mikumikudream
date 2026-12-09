import mmdm
from mmdm_file import project_files

MODEL_EXTENSION = '.pmx'
MOTION_EXTENSION = '.vmd'
MODEL_FILTER = ('dialog.filter.model', '*' + MODEL_EXTENSION)
MOTION_FILTER = ('dialog.filter.vmd', '*' + MOTION_EXTENSION)


def kind_of(path):
    """Which door this window opens a path by: 'model', 'motion', 'project', or None."""
    name = path.lower()
    if name.endswith(MODEL_EXTENSION):
        return 'model'
    if name.endswith(MOTION_EXTENSION):
        return 'motion'
    return 'project' if project_files.is_a_project(name) else None


def open_a_path(path):
    """Open one path the way this window opens it: the door it took, and that door's answer data."""
    kind = kind_of(path)
    if kind is None:
        raise ValueError('there is no door in this window for %s' % path)
    if kind == 'model':
        return 'add_model', mmdm.invoke_operator('add_model', path=path)['data']
    if kind == 'project':
        return 'open_project', mmdm.invoke_operator('open_project', path=path)['data']
    camera = mmdm.invoke_operator('state')['data']['selected_camera']
    door = 'open_camera' if camera else 'open_motion'
    return door, mmdm.invoke_operator(door, path=path)['data']
