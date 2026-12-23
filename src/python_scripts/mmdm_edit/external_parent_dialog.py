import mmdm
from mmdm import window
from mmdm import i18n
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

BIND = 'bind'
UNBIND = 'unbind'
DELETE = 'delete'


def state_of(cell):
    """The sentence over the choices, and the two cells it names: where the node hangs on at this frame."""
    if not cell.get('bound'):
        return 'dialog.external-parent.state.unbound', ()
    where = (cell.get('target_model') or '', cell.get('target_bone') or '')
    return ('dialog.external-parent.state.bound' if cell.get('alive')
            else 'dialog.external-parent.state.dead'), where


def _would_close_a_ring(cell, model, bone):
    """Whether that target already stands on this node: one more binding would close the ring."""
    for one in cell.get('models') or []:
        if (one.get('model') or '') == model:
            return bone in (one.get('ring') or [])
    return False


def plan(cell, model=None, bone=None, action=BIND):
    """The one operator call one click asks for, and the key that says why it asks for none.

    Nothing here writes: the call is the caller's, so one click is one step of the history. A deletion names no target
    (it takes the frame's record out whole) and an unbind names none either (it writes the record that ends a binding).
    """
    if not cell.get('selected'):
        return None, 'dialog.external-parent.problem.no-node'
    call = {'node': cell.get('node') or '', 'frame': cell.get('frame') or 0}
    if cell.get('model'):
        call['model'] = cell['model']
    if action == DELETE:
        if not cell.get('has_record'):
            return None, 'dialog.external-parent.problem.no-record'
        call['delete'] = True
        return call, None
    if action == UNBIND:
        if not cell.get('bound'):
            return None, 'dialog.external-parent.problem.not-bound'
        return call, None
    if not model or not bone:
        return None, 'dialog.external-parent.problem.no-target'
    if _would_close_a_ring(cell, model, bone):
        return None, 'dialog.external-parent.problem.ring'
    call['target_model'] = model
    call['target_bone'] = bone
    return call, None


def bones_of(models):
    """The bones of every model the cell offers, read before the box opens: a skeleton does not follow the action."""
    out = {}
    for one in models or []:
        identity = one.get('model') or ''
        if not identity:
            continue
        out[identity] = mmdm.ops._external_parent_targets(model=identity)['bones']
    return out


def _no_window():
    """A box stands on an application: a run that has none refuses by name instead of aborting."""
    if QGuiApplication.instance() is not None:
        return False
    print('nothing was written: this run has no window, so no external parent dialog can stand on one; nothing was done')
    return True


def _sentence(key, cells=()):
    text = i18n.tr(key)
    return text % cells if cells else text


class ExternalParentDialog(QDialog):
    """One node's external parent: where it hangs on, the model and bone it could hang on, and the three writes."""

    def __init__(self, cell, bones, parent=None):
        super().__init__(parent)
        self._cell = cell
        self._bones = bones
        self._decision = None
        self.setWindowTitle(i18n.tr('dialog.external-parent.caption'))
        self.resize(440, 260)
        page = QVBoxLayout(self)
        key, where = state_of(cell)
        self._state = QLabel(_sentence(key, where))
        self._state.setWordWrap(True)
        page.addWidget(self._state)
        page.addWidget(self._chooser())
        page.addLayout(self._buttons())
        self._reason = QLabel()
        self._reason.setWordWrap(True)
        self._reason.setMinimumHeight(20)
        page.addWidget(self._reason)
        closing = QDialogButtonBox(QDialogButtonBox.Close, parent=self)
        closing.button(QDialogButtonBox.Close).setText(i18n.tr('dialog.external-parent.close'))
        closing.rejected.connect(self.reject)
        page.addWidget(closing)
        self._model.currentIndexChanged.connect(lambda _index: self._refill())
        self._refill()

    def _chooser(self):
        group = QGroupBox(i18n.tr('dialog.external-parent.target'))
        rows = QGridLayout(group)
        self._model = QComboBox(group)
        for one in self._cell.get('models') or []:
            self._model.addItem(one.get('label') or one.get('model') or '', one.get('model') or '')
        rows.addWidget(QLabel(i18n.tr('dialog.external-parent.model')), 0, 0)
        rows.addWidget(self._model, 0, 1)
        self._bone = QComboBox(group)
        rows.addWidget(QLabel(i18n.tr('dialog.external-parent.bone')), 1, 0)
        rows.addWidget(self._bone, 1, 1)
        rows.setColumnStretch(1, 1)
        return group

    def _buttons(self):
        row = QHBoxLayout()
        self._bind = QPushButton(i18n.tr('dialog.external-parent.bind'))
        self._bind.clicked.connect(lambda: self._choose(BIND))
        self._unbind = QPushButton(i18n.tr('dialog.external-parent.unbind'))
        self._unbind.clicked.connect(lambda: self._choose(UNBIND))
        self._delete = QPushButton(i18n.tr('dialog.external-parent.delete'))
        self._delete.clicked.connect(lambda: self._choose(DELETE))
        for button in (self._bind, self._unbind, self._delete):
            row.addWidget(button)
        return row

    def _chosen(self):
        return self._model.currentData() or '', self._bone.currentData() or ''

    def _refill(self):
        model = self._model.currentData() or ''
        self._bone.clear()
        for bone in self._bones.get(model) or []:
            self._bone.addItem(bone, bone)
        self._refresh()

    def _refresh(self):
        model, bone = self._chosen()
        asks = {}
        for action in (BIND, UNBIND, DELETE):
            asks[action] = plan(self._cell, model, bone, action)
        self._bind.setEnabled(asks[BIND][0] is not None)
        self._unbind.setEnabled(asks[UNBIND][0] is not None)
        self._delete.setEnabled(asks[DELETE][0] is not None)
        reason = next((problem for _call, problem in asks.values() if problem), None)
        self._reason.setText('' if reason is None else i18n.tr(reason))

    def _choose(self, action):
        model, bone = self._chosen()
        call, problem = plan(self._cell, model, bone, action)
        if call is None:
            self._reason.setText(i18n.tr(problem))
            return
        self._decision = call
        self.accept()

    def decision(self):
        return self._decision


def ask():
    """What the person decided, as the arguments of one external_parent call, or None when nobody answered."""
    if _no_window() or window._nobody_can_answer('external parent'):
        return None
    reading = mmdm.ops.properties()
    cell = dict(reading['external_parent'])
    cell['frame'] = reading['frame']
    if not cell.get('selected'):
        print('nothing was written: %s' % (cell.get('problem') or 'no node of this model can carry a record'))
        return None
    dialog = ExternalParentDialog(cell, bones_of(cell.get('models')))
    window._stand_over_the_main_window(dialog)
    if dialog.exec() != QDialog.Accepted:
        return None
    return dialog.decision()
