import os

import key_actions
import key_keys
import mmdm_dialogs
import mmdm_i18n
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox

_HERE = os.path.dirname(os.path.abspath(__file__))
_ANCHOR = 'edit_start_frame'
_ANY_INTEGER = 2 ** 31 - 1
_OVERWRITE = 'overwrite'
_OFFSCREEN = 'offscreen'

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


def _asked_to_overwrite(count):
    #   A modal box on the offscreen platform is never shown and waits forever, so that run is told nobody answered.
    if QGuiApplication.platformName() == _OFFSCREEN:
        print('no answer for the question dialog: this run draws on the offscreen platform, where a modal box is never'
              ' shown and would wait forever, so nobody could answer it; nothing was done')
        return None
    box = QMessageBox()
    box.setWindowTitle(mmdm_i18n.tr('plugin.keyedit.move.title'))
    box.setText(mmdm_i18n.tr('plugin.keyedit.move.overwrite') % count)
    overwrite = box.addButton(mmdm_i18n.tr('plugin.keyedit.overwrite'), QMessageBox.AcceptRole)
    cancel = box.addButton(mmdm_i18n.tr('plugin.keyedit.cancel'), QMessageBox.RejectRole)
    box.setEscapeButton(cancel)
    box.exec()
    return _OVERWRITE if box.clickedButton() is overwrite else None


def move_keys_in_time():
    delta = mmdm_dialogs.integer('plugin.keyedit.move.title', 'plugin.keyedit.move.label', 0,
                                 -_ANY_INTEGER, _ANY_INTEGER)
    if delta is None:
        print('the keys were not moved: nobody answered')
        return
    try:
        reading = key_actions.move_keys(delta, overwrite=False)
    except key_keys.Collision as collision:
        if _asked_to_overwrite(collision.count) != _OVERWRITE:
            raise
        reading = key_actions.move_keys(delta, overwrite=True)
    _say('plugin.keyedit.move.done', 'moved %d key(s) by %d frame(s)' % (reading['keys'], reading['delta']),
         reading['keys'], reading['delta'])


def scale_keys_in_time():
    percent = mmdm_dialogs.integer('plugin.keyedit.scale.title', 'plugin.keyedit.scale.label', 100, 1,
                                   _ANY_INTEGER)
    if percent is None:
        print('the keys were not scaled: nobody answered')
        return
    reading = key_actions.scale_keys(percent)
    _say('plugin.keyedit.scale.done', 'scaled %d key(s) to %d percent' % (reading['keys'], reading['percent']),
         reading['keys'], reading['percent'])


def reverse_keys_in_time():
    reading = key_actions.reverse_keys()
    _say('plugin.keyedit.reverse.done', 'reversed %d key(s) in time' % reading['keys'], reading['keys'])


def sample_keys_in_time():
    step = mmdm_dialogs.integer('plugin.keyedit.sample.title', 'plugin.keyedit.sample.label', 5, 1,
                                _ANY_INTEGER)
    if step is None:
        print('the keys were not sampled: nobody answered')
        return
    reading = key_actions.sample_keys(step)
    first, last = reading['frames']
    _say('plugin.keyedit.sample.done',
         'sampled %d key(s) on %d row(s) over frames %d to %d at a step of %d; the row selection stays on the rows that'
         ' were sampled' % (reading['keys'], reading['rows'], first, last, reading['step']),
         reading['keys'], reading['rows'], first, last, reading['step'])


def fold_repeated_records():
    reading = key_actions.fold_records()
    if reading.get('no_op'):
        _say('plugin.keyedit.fold.none', 'no frame held more than one record, so there was nothing to fold')
        return
    _say('plugin.keyedit.fold.done', 'folded %d record(s) away' % reading['records_removed'],
         reading['records_removed'])


def mirror_keys():
    reading = key_actions.mirror_keys()
    _say('plugin.keyedit.mirror.done',
         'mirrored %d key(s) onto their counterpart bones, turned %d in place and left %d morph, camera or'
         ' controller key(s) alone' % (reading['mirrored'], reading['in_place'], reading['untouched']),
         reading['mirrored'], reading['in_place'], reading['untouched'])


_ROWS = (
    ('move', 'plugin.keyedit.move', move_keys_in_time),
    ('scale', 'plugin.keyedit.scale', scale_keys_in_time),
    ('reverse', 'plugin.keyedit.reverse', reverse_keys_in_time),
    ('sample', 'plugin.keyedit.sample', sample_keys_in_time),
    ('mirror', 'plugin.keyedit.mirror', mirror_keys),
    ('fold', 'plugin.keyedit.fold', fold_repeated_records),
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
