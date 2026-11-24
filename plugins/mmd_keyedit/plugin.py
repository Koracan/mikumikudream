import os

import mmdm_dialogs
import mmdm_i18n
import mmdm_keys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ANCHOR = 'edit_start_frame'
_ANY_INTEGER = 2 ** 31 - 1
_OVERWRITE = 'overwrite'
_CANCEL = 'cancel'

_HOST = None


def _told(key, english, *values):
    #   A run that never read this plugin's catalog has no translated line, and then its English one is the sentence.
    template = mmdm_i18n.tr(key)
    return english if template == key else template % values


def _say(key, english, *values):
    #   The stdout copy is the log an unattended run reads and stays English; the sentence a person reads is the toast.
    print(english)
    if _HOST is not None:
        _HOST.say(_told(key, english, *values))


def move_keys_in_time():
    delta = mmdm_dialogs.integer('plugin.mmd_keyedit.move.title', 'plugin.mmd_keyedit.move.label', 0,
                                 -_ANY_INTEGER, _ANY_INTEGER)
    if delta is None:
        print('the keys were not moved: nobody answered')
        return
    try:
        reading = mmdm_keys.move_keys(delta, overwrite=False)
    except mmdm_keys.Collision as collision:
        answer = mmdm_dialogs.choice('plugin.mmd_keyedit.move.title', 'plugin.mmd_keyedit.move.overwrite',
                                     ((_OVERWRITE, 'plugin.mmd_keyedit.overwrite'),
                                      (_CANCEL, 'plugin.mmd_keyedit.cancel')), (collision.count,))
        if answer != _OVERWRITE:
            raise
        reading = mmdm_keys.move_keys(delta, overwrite=True)
    _say('plugin.mmd_keyedit.move.done', 'moved %d key(s) by %d frame(s)' % (reading['keys'], reading['delta']),
         reading['keys'], reading['delta'])


def scale_keys_in_time():
    percent = mmdm_dialogs.integer('plugin.mmd_keyedit.scale.title', 'plugin.mmd_keyedit.scale.label', 100, 1,
                                   _ANY_INTEGER)
    if percent is None:
        print('the keys were not scaled: nobody answered')
        return
    reading = mmdm_keys.scale_keys(percent)
    _say('plugin.mmd_keyedit.scale.done', 'scaled %d key(s) to %d percent' % (reading['keys'], reading['percent']),
         reading['keys'], reading['percent'])


def reverse_keys_in_time():
    reading = mmdm_keys.reverse_keys()
    _say('plugin.mmd_keyedit.reverse.done', 'reversed %d key(s) in time' % reading['keys'], reading['keys'])


def sample_keys_in_time():
    step = mmdm_dialogs.integer('plugin.mmd_keyedit.sample.title', 'plugin.mmd_keyedit.sample.label', 5, 1,
                                _ANY_INTEGER)
    if step is None:
        print('the keys were not sampled: nobody answered')
        return
    reading = mmdm_keys.sample_keys(step)
    first, last = reading['frames']
    _say('plugin.mmd_keyedit.sample.done',
         'sampled %d key(s) on %d row(s) over frames %d to %d at a step of %d; the row selection stays on the rows that'
         ' were sampled' % (reading['keys'], reading['rows'], first, last, reading['step']),
         reading['keys'], reading['rows'], first, last, reading['step'])


def fold_repeated_records():
    reading = mmdm_keys.fold_records()
    if reading.get('no_op'):
        _say('plugin.mmd_keyedit.fold.none', 'no frame held more than one record, so there was nothing to fold')
        return
    _say('plugin.mmd_keyedit.fold.done', 'folded %d record(s) away' % reading['records_removed'],
         reading['records_removed'])


def mirror_keys():
    reading = mmdm_keys.mirror_keys()
    _say('plugin.mmd_keyedit.mirror.done',
         'mirrored %d key(s) onto their counterpart bones, turned %d in place and left %d morph or camera key(s)'
         ' alone' % (reading['mirrored'], reading['in_place'], reading['untouched']),
         reading['mirrored'], reading['in_place'], reading['untouched'])


_ROWS = (
    ('move', 'plugin.mmd_keyedit.move', move_keys_in_time),
    ('scale', 'plugin.mmd_keyedit.scale', scale_keys_in_time),
    ('reverse', 'plugin.mmd_keyedit.reverse', reverse_keys_in_time),
    ('sample', 'plugin.mmd_keyedit.sample', sample_keys_in_time),
    ('mirror', 'plugin.mmd_keyedit.mirror', mirror_keys),
    ('fold', 'plugin.mmd_keyedit.fold', fold_repeated_records),
)


def register(host):
    global _HOST
    _HOST = host
    host.add_catalog(os.path.join(_HERE, 'catalog.tsv'))
    #   Every row anchors on the one window row this menu keeps, and an insert lands right after its anchor: the group
    #   therefore reads in the reverse of the order it is added, and the separator rides on the row added last.
    for index in range(len(_ROWS) - 1, -1, -1):
        name, label, run = _ROWS[index]
        host.add_menu_row(menu='edit', after=_ANCHOR, name=name, label=label, run=run, separator=index == 0)
