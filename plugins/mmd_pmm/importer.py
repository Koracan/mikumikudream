import os
import shutil
import tempfile

import mmdm
import mmdm_i18n

import pmm
import tracks
import vmd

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


def _say(say, line, told):
    #   The stdout copy is the log a driver reads and stays English; the row is the sentence this plugin's own
    #   catalog gives, translated here because this importer is one of the speakers.
    print(line)
    if say is not None:
        say(told)


def _told(key, english, *values):
    #   A run with no host registered this plugin's catalog (the importer alone, as the harness runs it): then the plugin
    #   has no translated line to hand over and speaks its English one.
    template = mmdm_i18n.tr(key)
    return english if template == key else template % values


def _note(notes, english, key, *values):
    notes.append((english, _told(key, english, *values)))


def _existing(path, directory):
    if os.path.isabs(path) and os.path.isfile(path):
        return path
    joined = os.path.join(directory, path)
    return os.path.normpath(joined) if os.path.isfile(joined) else None


def _resolved_path(raw, directory):
    if not raw:
        return None
    for reading in pmm.path_readings(raw):
        found = _existing(reading, directory)
        if found is not None:
            return found
    return None


def _named_by_the_model(model, position):
    #   A project's name table is a copy this project made of the model's own names, written out of a Shift-JIS
    #   buffer: a name that buffer cannot hold comes back as another code page's bytes. The model file is where
    #   the names live, and a bone index is what both MMD and this project joins a key to, so a table of the same
    #   length is that same table.
    rows = _call('row_model')['rows']
    prefix = '' if position == 0 else 'model:%d/' % position
    for kind, attribute in (('bone', 'bone_names'), ('morph', 'morph_names')):
        head = kind + ':'
        names = {}
        for row in rows:
            identity = row['identity']
            if row['kind'] == kind and identity.startswith(prefix + head):
                names[int(identity[len(prefix) + len(head):])] = row['name']
        table = getattr(model, attribute)
        if len(names) != len(table):
            continue
        for index, name in names.items():
            table[index] = name


def _motion_file(model, directory, index):
    bone_keys = tracks.bone_key_rows(model)
    morph_keys = tracks.morph_key_rows(model)
    ik_keys = tracks.ik_key_rows(model)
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
        shown = _resolved_path(path, directory) or path
        _note(notes, '%s (.pmd)' % shown, 'plugin.mmd_pmm.note.pmd', shown)
        return None
    resolved = _resolved_path(path, directory)
    if resolved is None:
        _note(notes, '%s (no such file)' % path, 'plugin.mmd_pmm.note.missing', path)
        return None
    try:
        added = _call('add_model', path=resolved)
    except Exception as failure:
        reason = _one_line(failure)
        _note(notes, '%s (cannot be read: %s)' % (resolved, reason), 'plugin.mmd_pmm.note.unreadable', resolved,
              reason)
        return None
    imported = Imported()
    imported.identity = added['identity']
    _named_by_the_model(model, added['model'])
    _call('set_frame', frame=0)
    _call('select_model')
    imported.bone_names_over = tracks.names_over(model)
    if imported.bone_names_over:
        english = ('%s: %d bone name(s) are over %d CP932 bytes and are cut in the VMD'
                   % (resolved, imported.bone_names_over, vmd.NAME_BYTES))
        _say(say, english, _told('plugin.mmd_pmm.note.bone_names_over', english, resolved,
                                 imported.bone_names_over, vmd.NAME_BYTES))
    motion_path, bone_keys, morph_keys, ik_keys = _motion_file(model, work, index)
    if motion_path is not None:
        landed = _call('open_motion', path=motion_path)
        imported.bone_keys = landed['bone_keys']
        imported.morph_keys = landed['morph_keys']
        imported.ik_keys = landed['ik_keys']
    return imported


def _state_word(enabled):
    english = 'enabled' if enabled else 'disabled'
    return english, _told('plugin.mmd_pmm.note.enabled' if enabled else 'plugin.mmd_pmm.note.disabled', english)


def _not_imported(project, notes):
    phrases = []
    told = []

    def note(english, key, *values):
        phrases.append(english)
        told.append(_told(key, english, *values))

    if project.accessories:
        count = len(project.accessories)
        note('%d accessory(ies)' % count, 'plugin.mmd_pmm.note.accessories', count)
    if project.light_keys:
        count = len(project.light_keys)
        note('light keys %d' % count, 'plugin.mmd_pmm.note.light_keys', count)
    if project.background_video_path or project.background_video_enabled:
        state, told_state = _state_word(project.background_video_enabled)
        note('background video %s (%s)' % (project.background_video_path or '-', state),
             'plugin.mmd_pmm.note.background_video', project.background_video_path or '-', told_state)
    if project.background_image_path or project.background_image_enabled:
        state, told_state = _state_word(project.background_image_enabled)
        note('background image %s (%s)' % (project.background_image_path or '-', state),
             'plugin.mmd_pmm.note.background_image', project.background_image_path or '-', told_state)
    display = sum(len(model.model_keys) for model in project.models)
    if display:
        note('model display keyframes %d' % display, 'plugin.mmd_pmm.note.display_keys', display)
    for english, sentence in notes:
        phrases.append(english)
        told.append(sentence)
    return phrases, told


def import_project(path, say=None):
    project = pmm.load(path)
    if not _may_replace(say):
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
    left_out, left_out_told = _not_imported(project, notes)
    if left_out:
        english = ('imported %d model(s): %d bone key(s), %d morph key(s), %d ik key(s), %d camera key(s);'
                   ' not imported: %s' % (imported, bone_keys, morph_keys, ik_keys, camera_keys, ', '.join(left_out)))
        _say(say, english,
             _told('plugin.mmd_pmm.summary', english, imported, bone_keys, morph_keys, ik_keys, camera_keys,
                   ', '.join(left_out_told)))
    return True
