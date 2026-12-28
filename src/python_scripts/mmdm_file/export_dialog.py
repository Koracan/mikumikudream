import os

import mmdm
from mmdm import window
from mmdm import i18n
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QGroupBox, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout)

FRAME_MAX = 2 ** 31 - 1
UNTAKEN = '<>:"/\\|?*'
FORMATS = ('vmd', 'alembic')
EXTENSIONS = {'vmd': '.vmd', 'alembic': '.abc'}
FALLBACK_NAME = 'model'
TICKED = Qt.Checked


def _taken_name(name):
    kept = [character if character not in UNTAKEN and ord(character) > 31 else '_' for character in name]
    return ''.join(kept) or FALLBACK_NAME


def _generated(prefix, model, extension):
    lower = prefix.lower()
    stem = prefix
    for known in EXTENSIONS.values():
        if lower.endswith(known):
            stem = prefix[:-len(known)]
            break
    return '%s-%s-%d%s' % (stem, _taken_name(model['name']), model['position'] + 1, extension)


def plan(prefix, models, first_frame, last_frame, start_frame, default_last_frame, format='vmd'):
    """The final path of every product, and why there is none.

    prefix is the file itself when one model is ticked and the name every product is built from when several are.
    first_frame and last_frame are what the person set, or None where the default stands.
    format picks the extension every product takes.
    """
    extension = EXTENSIONS[format]
    if not models:
        return [], ('dialog.export-baked-motion.problem.no-model', ())
    if not prefix.strip():
        return [], ('dialog.export-baked-motion.problem.no-prefix', ())
    first = start_frame if first_frame is None else first_frame
    last = default_last_frame if last_frame is None else last_frame
    if first < start_frame:
        return [], ('dialog.export-baked-motion.problem.first-before-start', (first, start_frame))
    if last < first:
        return [], ('dialog.export-baked-motion.problem.last-before-first', (last, first))
    if len(models) == 1:
        return [prefix if os.path.splitext(prefix)[1] else prefix + extension], None
    return [_generated(prefix, model, extension) for model in models], None


class ExportBakedMotionDialog(QDialog):
    """The decisions one export asks for: which models, the write window, the format and where the products land."""

    def __init__(self, models, current_position, start_frame, default_last_frame, parent=None):
        super().__init__(parent)
        self._models = list(models)
        self._start_frame = start_frame
        self._default_last_frame = default_last_frame
        self.setWindowTitle(i18n.tr('dialog.export-baked-motion.caption'))
        self.resize(660, 600)
        page = QVBoxLayout(self)
        page.addWidget(self._model_group(current_position), 1)
        page.addWidget(self._window_group())
        page.addLayout(self._format_row())
        self._include_physics = QCheckBox(i18n.tr('dialog.export-baked-motion.include-physics'))
        self._include_physics.setChecked(True)
        page.addWidget(self._include_physics)
        page.addWidget(self._target_group(), 1)
        self._reason = QLabel()
        self._reason.setWordWrap(True)
        self._reason.setMinimumHeight(20)
        page.addWidget(self._reason)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=self)
        self._accept = buttons.button(QDialogButtonBox.Ok)
        self._accept.setText(i18n.tr('dialog.export-baked-motion.accept'))
        buttons.button(QDialogButtonBox.Cancel).setText(i18n.tr('dialog.export-baked-motion.dismiss'))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        page.addWidget(buttons)
        self._refresh()

    def _model_group(self, current_position):
        group = QGroupBox(i18n.tr('dialog.export-baked-motion.models'))
        column = QVBoxLayout(group)
        self._list = QListWidget(group)
        for model in self._models:
            words = '%s %s' % (model['identity'], model['name']) if model['name'] else model['identity']
            item = QListWidgetItem(words)
            item.setData(Qt.UserRole, model)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            stands_there = current_position is not None and model['position'] == current_position
            item.setCheckState(TICKED if stands_there or len(self._models) == 1 else Qt.Unchecked)
            self._list.addItem(item)
        self._list.setMinimumHeight(90)
        self._list.itemChanged.connect(lambda _item: self._refresh())
        column.addWidget(self._list)
        return group

    def _window_group(self):
        group = QGroupBox(i18n.tr('dialog.export-baked-motion.frames'))
        rows = QGridLayout(group)
        self._first = self._a_frame_row(rows, 0, 'dialog.export-baked-motion.first-frame', self._start_frame)
        self._last = self._a_frame_row(rows, 1, 'dialog.export-baked-motion.last-frame', self._default_last_frame)
        rows.setColumnStretch(3, 1)
        return group

    def _a_frame_row(self, rows, row, label_key, default):
        rows.addWidget(QLabel(i18n.tr(label_key)), row, 0)
        box = QSpinBox()
        box.setRange(0, FRAME_MAX)
        box.setValue(default)
        box.valueChanged.connect(lambda _value: self._refresh())
        rows.addWidget(box, row, 1)
        use_default = QCheckBox(i18n.tr('dialog.export-baked-motion.use-default') % default)
        use_default.setChecked(True)
        use_default.stateChanged.connect(lambda _state: self._refresh())
        rows.addWidget(use_default, row, 2)
        return box, use_default

    def _format_row(self):
        row = QGridLayout()
        row.addWidget(QLabel(i18n.tr('dialog.export-baked-motion.format')), 0, 0)
        self._format = QComboBox()
        self._format.addItem(i18n.tr('dialog.export-baked-motion.format-vmd'), 'vmd')
        self._format.addItem(i18n.tr('dialog.export-baked-motion.format-alembic'), 'alembic')
        self._format.currentIndexChanged.connect(lambda _index: self._format_changed())
        row.addWidget(self._format, 0, 1)
        row.setColumnStretch(1, 1)
        return row

    def _target_group(self):
        group = QGroupBox(i18n.tr('dialog.export-baked-motion.target'))
        column = QVBoxLayout(group)
        row = QGridLayout()
        self._where = QLabel(i18n.tr('dialog.export-baked-motion.path'))
        row.addWidget(self._where, 0, 0)
        self._path = QLineEdit(group)
        self._path.textChanged.connect(lambda _text: self._refresh())
        row.addWidget(self._path, 0, 1)
        browse = QPushButton(i18n.tr('dialog.export-baked-motion.browse'), group)
        browse.clicked.connect(self._browse)
        row.addWidget(browse, 0, 2)
        row.setColumnStretch(1, 1)
        column.addLayout(row)
        self._hint = QLabel(i18n.tr('dialog.export-baked-motion.generated') % EXTENSIONS['vmd'])
        self._hint.setWordWrap(True)
        column.addWidget(self._hint)
        self._preview = QListWidget(group)
        self._preview.setSelectionMode(QListWidget.NoSelection)
        self._preview.setMinimumHeight(90)
        column.addWidget(self._preview)
        return group

    def _chosen_format(self):
        return self._format.currentData()

    def _format_changed(self):
        path = self._path.text()
        lower = path.lower()
        for old, extension in EXTENSIONS.items():
            if not lower.endswith(extension):
                continue
            self._path.setText(path[:-len(extension)] + EXTENSIONS[self._chosen_format()])
            break
        self._refresh()

    def _browse(self):
        if self._chosen_format() == 'alembic':
            filters = [('dialog.filter.alembic', '*.abc')]
        else:
            filters = [('dialog.filter.motion', '*.vmd')]
        chosen = window.save_path('dialog.export-baked-motion.caption', filters)
        if chosen is not None:
            self._path.setText(chosen)

    def ticked(self):
        items = (self._list.item(row) for row in range(self._list.count()))
        return [item.data(Qt.UserRole) for item in items if item.checkState() == TICKED]

    def frames(self):
        first = None if self._first[1].isChecked() else self._first[0].value()
        last = None if self._last[1].isChecked() else self._last[0].value()
        return first, last

    def _refresh(self):
        first, last = self.frames()
        self._first[0].setEnabled(first is not None)
        self._last[0].setEnabled(last is not None)
        ticked = self.ticked()
        chosen_format = self._chosen_format()
        paths, problem = plan(self._path.text(), ticked, first, last, self._start_frame,
                              self._default_last_frame, chosen_format)
        several = len(ticked) > 1
        self._where.setText(i18n.tr('dialog.export-baked-motion.prefix' if several
                                         else 'dialog.export-baked-motion.path'))
        self._hint.setVisible(several)
        self._hint.setText(i18n.tr('dialog.export-baked-motion.generated') % EXTENSIONS[chosen_format])
        self._preview.setVisible(several)
        self._preview.clear()
        for one in paths:
            self._preview.addItem(one)
        self._reason.setText('' if problem is None else i18n.tr(problem[0]) % problem[1])
        self._accept.setEnabled(problem is None)

    def decision(self):
        first, last = self.frames()
        ticked = self.ticked()
        chosen_format = self._chosen_format()
        paths, _problem = plan(self._path.text(), ticked, first, last, self._start_frame,
                               self._default_last_frame, chosen_format)
        chosen = {'models': [model['identity'] for model in ticked], 'paths': paths, 'format': chosen_format,
                  'include_physics': self._include_physics.isChecked()}
        if first is not None:
            chosen['first_frame'] = first
        if last is not None:
            chosen['last_frame'] = last
        return chosen


def ask():
    """What the person decided, as the arguments of one export call, or None when nobody answered."""
    if window._nobody_can_answer('export'):
        return None
    state = mmdm.ops.state()
    timeline = mmdm.ops.timeline()
    model = state['model']
    dialog = ExportBakedMotionDialog(state['models'], model['index'] if model is not None else None,
                                     timeline['start_frame'],
                                     timeline['max_key_frame'])
    window._stand_over_the_main_window(dialog)
    if dialog.exec() != QDialog.Accepted:
        return None
    return dialog.decision()

