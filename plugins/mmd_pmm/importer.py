import os
import shutil
import tempfile

import mmdm

import pmm
import vmd

#   MMD has no flag that names a model's centre bone: the bone it places a model by is the one with this name.
_CENTRE_BONE = '\u30bb\u30f3\u30bf\u30fc'
_PMD = '.pmd'

REPLACE_BUTTONS = (('save', 'plugin.mmd_pmm.save'),
                   ('discard', 'plugin.mmd_pmm.discard'),
                   ('cancel', 'plugin.mmd_pmm.cancel'))


class Imported:
    __slots__ = ('identity', 'bone_keys', 'morph_keys', 'ik_keys', 'bone_names_over')

    def __init__(self):
        self.identity = ''
        self.bone_keys = 0
        self.morph_keys = 0
        self.ik_keys = 0
        self.bone_names_over = 0


def _call(name, **params):
    return mmdm.invoke_operator(name, **params)['data']


def _state():
    return _call('state')


def _one_line(text):
    return ' '.join(str(text).split())


def _say(say, line):
    if say is None:
        print(line)
    else:
        say(line)


def _quaternion(one, other):
    x1, y1, z1, w1 = one
    x2, y2, z2, w2 = other
    return (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
            w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)


def _conjugate(quaternion):
    return (-quaternion[0], -quaternion[1], -quaternion[2], quaternion[3])


def _track_of(everything, key, initial_count):
    #   A track is the chain of previous-key links back to one of the per-bone initial keys; the rule is the one the
    #   reference reader walks, including its answer for a chain that does not reach one.
    index = key.previous
    if index > 0:
        total = len(everything)
        last = 0
        while 0 < index < total and index != last:
            holder = everything[index]
            last = index
            index = holder.previous
        return last if last < initial_count else 0
    return key.index if 0 <= key.index < initial_count else 0


def _bone_tracks(model):
    everything = model.initial_bone_keys + model.bone_keys
    tracks = [[model.initial_bone_keys[index], []] for index in range(len(model.bone_names))]
    for key in model.bone_keys:
        tracks[_track_of(everything, key, len(model.initial_bone_keys))][1].append(key)
    return tracks


def _morph_tracks(model):
    everything = model.initial_morph_keys + model.morph_keys
    tracks = [[model.initial_morph_keys[index], []] for index in range(len(model.morph_names))]
    for key in model.morph_keys:
        tracks[_track_of(everything, key, len(model.initial_morph_keys))][1].append(key)
    return tracks


def _placement(model):
    index = model.bone_index(_CENTRE_BONE)
    if index < 0:
        return None
    key = model.initial_bone_keys[index]
    return index, key.translation, key.rotation


def _bone_key_rows(model):
    placement = _placement(model)
    centre = -1 if placement is None else placement[0]
    anchor_translation = (0.0, 0.0, 0.0) if placement is None else placement[1]
    anchor_rotation = (0.0, 0.0, 0.0, 1.0) if placement is None else placement[2]
    rows = []
    for index, (initial, regular) in enumerate(_bone_tracks(model)):
        for key in [initial] + sorted(regular, key=lambda one: one.frame):
            translation = key.translation
            rotation = key.rotation
            if index == centre:
                if key is initial:
                    translation = (0.0, 0.0, 0.0)
                    rotation = (0.0, 0.0, 0.0, 1.0)
                else:
                    translation = tuple(value - anchor for value, anchor in zip(translation, anchor_translation))
                    rotation = _quaternion(_conjugate(anchor_rotation), rotation)
            rows.append((model.bone_names[index], key.frame, translation, rotation, key.curves))
    return rows


def _morph_key_rows(model):
    rows = []
    for index, (initial, regular) in enumerate(_morph_tracks(model)):
        for key in [initial] + sorted(regular, key=lambda one: one.frame):
            rows.append((model.morph_names[index], key.frame, key.weight))
    return rows


def _ik_key_rows(model):
    rows = []
    for key in [model.initial_model_key] + model.model_keys:
        entries = []
        for position, enabled in enumerate(key.constraints):
            if position >= len(model.constraint_bones):
                break
            bone = model.constraint_bones[position]
            if 0 <= bone < len(model.bone_names):
                entries.append((model.bone_names[bone], enabled))
        if entries:
            rows.append((key.frame, key.visible, entries))
    return rows


def _resolved_path(raw, directory):
    if not raw:
        return None
    if os.path.isabs(raw) and os.path.isfile(raw):
        return raw
    joined = os.path.join(directory, raw)
    if os.path.isfile(joined):
        return os.path.normpath(joined)
    return None


def _motion_file(model, directory, index):
    bone_keys = _bone_key_rows(model)
    morph_keys = _morph_key_rows(model)
    ik_keys = _ik_key_rows(model)
    if not bone_keys and not morph_keys and not ik_keys:
        return None, bone_keys, morph_keys, ik_keys
    path = os.path.join(directory, 'model-%d.vmd' % index)
    with open(path, 'wb') as handle:
        handle.write(vmd.motion(model.name_ja, bone_keys, morph_keys, ik_keys))
    return path, bone_keys, morph_keys, ik_keys


def _camera_file(project, directory):
    rows = [(key.frame, key.distance, key.look_at, key.angle, key.curves, key.fov, key.perspective)
            for key in project.camera_keys]
    path = os.path.join(directory, 'camera.vmd')
    with open(path, 'wb') as handle:
        handle.write(vmd.camera(rows))
    return path


def _may_replace(say):
    if not _state()['dirty']:
        return True
    import mmdm_dialogs
    answer = mmdm_dialogs.choice('plugin.mmd_pmm.replace.title', 'plugin.mmd_pmm.replace.question',
                                 REPLACE_BUTTONS)
    if answer == 'save':
        import commands
        commands.the_commands.save_project()
        return not _state()['dirty']
    return answer == 'discard'


def _import_model(model, directory, work, index, notes, say):
    path = model.path
    if path.lower().endswith(_PMD):
        notes.append('%s (.pmd)' % (_resolved_path(path, directory) or path))
        return None
    resolved = _resolved_path(path, directory)
    if resolved is None:
        notes.append('%s (no such file)' % path)
        return None
    try:
        added = _call('add_model', path=resolved)
    except Exception as failure:
        notes.append('%s (cannot be read: %s)' % (resolved, _one_line(failure)))
        return None
    identity = added['identity']
    placement = _placement(model)
    if placement is not None:
        try:
            _call('set_model_transform', identity=identity, translation=list(placement[1]),
                  rotation=list(placement[2]))
        except Exception as failure:
            notes.append('%s (its transform was refused: %s)' % (resolved, _one_line(failure)))
            try:
                _call('delete_model', model=identity)
            except Exception:
                pass
            return None
    _call('set_frame', frame=0)
    _call('select_model')
    imported = Imported()
    imported.identity = identity
    imported.bone_names_over = vmd.names_over(model.bone_names, vmd.NAME_BYTES)
    if imported.bone_names_over:
        _say(say, '%s: %d bone name(s) are over %d CP932 bytes and are cut in the VMD'
             % (resolved, imported.bone_names_over, vmd.NAME_BYTES))
    motion_path, bone_keys, morph_keys, ik_keys = _motion_file(model, work, index)
    if motion_path is not None:
        landed = _call('open_motion', path=motion_path)
        imported.bone_keys = landed['bone_keys']
        imported.morph_keys = landed['morph_keys']
        imported.ik_keys = landed['ik_keys']
    return imported


def _not_imported(project, notes):
    phrases = []
    if project.accessories:
        phrases.append('%d accessory(ies)' % len(project.accessories))
    if project.light_keys:
        phrases.append('light keys %d' % len(project.light_keys))
    if project.background_video_path or project.background_video_enabled:
        phrases.append('background video %s (%s)' % (project.background_video_path or '-',
                                                     'enabled' if project.background_video_enabled else 'disabled'))
    if project.background_image_path or project.background_image_enabled:
        phrases.append('background image %s (%s)' % (project.background_image_path or '-',
                                                     'enabled' if project.background_image_enabled else 'disabled'))
    display = sum(len(model.model_keys) for model in project.models)
    if display:
        phrases.append('model display keyframes %d' % display)
    return phrases + notes


def import_project(path, say=None):
    project = pmm.load(path)
    if not _may_replace(say):
        _say(say, 'nothing was imported: the project that was open was kept as it was')
        return False
    aspect = project.camera_aspect
    if aspect is None:
        _call('new_project')
    else:
        _call('new_project', camera_aspect=aspect)
    directory = os.path.dirname(os.path.abspath(path))
    notes = []
    imported = 0
    bone_keys = 0
    morph_keys = 0
    ik_keys = 0
    camera_keys = 0
    work = tempfile.mkdtemp(prefix='mmdm-pmm-')
    try:
        for index, model in enumerate(project.models):
            landed = _import_model(model, directory, work, index, notes, say)
            if landed is None:
                continue
            imported += 1
            bone_keys += landed.bone_keys
            morph_keys += landed.morph_keys
            ik_keys += landed.ik_keys
        if project.camera_keys:
            _call('open_camera', path=_camera_file(project, work))
            camera_keys = len(project.camera_keys)
        _call('switch_physics', on=project.physics_on)
        _call('set_frame', frame=0)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    left_out = _not_imported(project, notes)
    if left_out:
        _say(say, 'imported %d model(s): %d bone key(s), %d morph key(s), %d ik key(s), %d camera key(s);'
                  ' not imported: %s' % (imported, bone_keys, morph_keys, ik_keys, camera_keys, ', '.join(left_out)))
    return True
