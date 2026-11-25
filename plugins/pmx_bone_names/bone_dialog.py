import os

import bone_names
import bone_plan
import mmdm_i18n
import pmx_reader
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

_OFFSCREEN = 'offscreen'
_HERE = os.path.dirname(os.path.abspath(__file__))
_GLOSSARY = os.path.join(_HERE, 'glossary.tsv')
_FILTER = 'plugin.pmx_bone_names.filter'
_HEADERS = ('plugin.pmx_bone_names.column.take',
            'plugin.pmx_bone_names.column.names',
            'plugin.pmx_bone_names.column.bones',
            'plugin.pmx_bone_names.column.rigid',
            'plugin.pmx_bone_names.column.stem',
            'plugin.pmx_bone_names.column.becomes')
_TAKE, _NAMES, _BONES, _RIGID, _STEM, _BECOMES = range(len(_HEADERS))
_DIRECTORY = os.path.expanduser('~')
_REASONS = {'duplicate': ('plugin.pmx_bone_names.reason.duplicate', 'another bone would carry this name'),
            'empty': ('plugin.pmx_bone_names.reason.empty', 'the name is empty'),
            'not-ascii': ('plugin.pmx_bone_names.reason.not-ascii', 'a character outside ASCII'),
            'too-long': ('plugin.pmx_bone_names.reason.too-long',
                         'more than the %d bytes a VMD name holds' % bone_names.VMD_NAME_BYTES)}


def _told(key, english, *values):
    #   A run whose catalog was never added (the plugin alone, as a probe runs it) has no translated line, and its
    #   English one is then the sentence.
    template = mmdm_i18n.tr(key)
    return english if template == key else template % values


def _reason(token):
    key, english = _REASONS[token]
    return _told(key, english)


def _sample_tail(row):
    return max((bone_names.tail_of(name) for _, name in row.members), key=len, default='')


def _may_write_over(path):
    #   A modal box on the offscreen platform is never shown and waits forever, so that run is told nobody answered.
    if QGuiApplication.platformName() == _OFFSCREEN:
        print('nothing was written: this run draws on the offscreen platform, where the question about the file at %s'
              ' would never be shown and would wait forever, so nobody could answer it' % path)
        return False
    box = QMessageBox()
    box.setWindowTitle(mmdm_i18n.tr('plugin.pmx_bone_names.overwrite.title'))
    box.setText(_told('plugin.pmx_bone_names.overwrite.question', '%s already stands there. Write over it?' % path,
                      path))
    write = box.addButton(mmdm_i18n.tr('plugin.pmx_bone_names.write'), QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(mmdm_i18n.tr('plugin.pmx_bone_names.close'), QMessageBox.ButtonRole.RejectRole)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is write


def _default_output(path):
    return os.path.splitext(path)[0] + '_ascii' + os.path.splitext(path)[1]


class NamesDialog(QDialog):
    def __init__(self, say=None):
        super().__init__()
        self._say = say
        self._glossary = bone_names.read_glossary(_GLOSSARY)
        self._document = None
        self._rows = ()
        self._taken = ()
        self._changes = {}
        self._source = ''
        self._filling = False
        self.setWindowTitle(mmdm_i18n.tr('plugin.pmx_bone_names.title'))
        self.resize(1040, 620)
        self._build()
        self._over_the_scene()
        self._review()

    def _build(self):
        note = QLabel(mmdm_i18n.tr('plugin.pmx_bone_names.note'))
        note.setWordWrap(True)

        self._source_edit = QLineEdit()
        self._source_edit.setReadOnly(True)
        self._source_button = QPushButton(mmdm_i18n.tr('plugin.pmx_bone_names.browse'))
        self._source_button.clicked.connect(self._choose_source)
        source_row = QHBoxLayout()
        source_row.addWidget(QLabel(mmdm_i18n.tr('plugin.pmx_bone_names.source')))
        source_row.addWidget(self._source_edit, 1)
        source_row.addWidget(self._source_button)

        self._summary = QLabel()
        self._summary.setWordWrap(True)

        self._table = QTableWidget(0, len(_HEADERS))
        self._table.setHorizontalHeaderLabels([mmdm_i18n.tr(key) for key in _HEADERS])
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                    | QAbstractItemView.EditTrigger.EditKeyPressed)
        header = self._table.horizontalHeader()
        for column in range(len(_HEADERS)):
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.Stretch if column == _NAMES
                else QHeaderView.ResizeMode.ResizeToContents)
        self._table.itemChanged.connect(self._on_item_changed)

        self._in_place = QCheckBox(mmdm_i18n.tr('plugin.pmx_bone_names.in_place'))
        self._in_place.toggled.connect(self._on_in_place)

        self._output_edit = QLineEdit()
        self._output_button = QPushButton(mmdm_i18n.tr('plugin.pmx_bone_names.browse'))
        self._output_button.clicked.connect(self._choose_output)
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel(mmdm_i18n.tr('plugin.pmx_bone_names.output')))
        output_row.addWidget(self._output_edit, 1)
        output_row.addWidget(self._output_button)

        self._state = QLabel()
        self._state.setWordWrap(True)

        self._write_button = QPushButton(mmdm_i18n.tr('plugin.pmx_bone_names.write'))
        self._write_button.setDefault(True)
        self._write_button.setEnabled(False)
        self._write_button.clicked.connect(self._write)
        self._close_button = QPushButton(mmdm_i18n.tr('plugin.pmx_bone_names.close'))
        self._close_button.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._write_button)
        buttons.addWidget(self._close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(note)
        layout.addLayout(source_row)
        layout.addWidget(self._summary)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._in_place)
        layout.addLayout(output_row)
        layout.addWidget(self._state)
        layout.addLayout(buttons)

    def _over_the_scene(self):
        #   The shell is a QML scene with no QWidget of its own, so this window is stood over the scene's native handle
        #   rather than over a parent widget: otherwise it can land behind the window that asked for it.
        main = QGuiApplication.focusWindow()
        if main is None:
            windows = QGuiApplication.topLevelWindows()
            main = windows[0] if windows else None
        if main is None:
            return
        self.winId()
        handle = self.windowHandle()
        if handle is not None:
            handle.setTransientParent(main)

    def _choose_source(self):
        global _DIRECTORY
        path, _chosen_filter = QFileDialog.getOpenFileName(
            self, mmdm_i18n.tr('plugin.pmx_bone_names.open.caption'), _DIRECTORY,
            mmdm_i18n.tr(_FILTER))
        if not path:
            print('no PMX was read: the file dialog was dismissed')
            return
        _DIRECTORY = os.path.dirname(path)
        self._read(path)

    def _choose_output(self):
        chosen, _chosen_filter = QFileDialog.getSaveFileName(
            self, mmdm_i18n.tr('plugin.pmx_bone_names.save.caption'),
            self._output_edit.text() or _default_output(self._source), mmdm_i18n.tr(_FILTER))
        if chosen:
            self._output_edit.setText(chosen)

    def _read(self, path):
        try:
            document = pmx_reader.read(path)
        except (pmx_reader.PmxError, OSError) as failure:
            self._document = None
            self._rows = ()
            self._taken = ()
            self._changes = {}
            self._filling = True
            self._table.setRowCount(0)
            self._filling = False
            self._summary.setText('')
            self._write_button.setEnabled(False)
            self._state.setText(_told('plugin.pmx_bone_names.read_failed', 'no PMX was read: %s' % failure,
                                      failure))
            print('no PMX was read: %s' % failure)
            return
        self._source = path
        self._source_edit.setText(path)
        self._document = document
        self._rows = bone_plan.survey(document, self._glossary)
        self._taken = [True] * len(self._rows)
        self._output_edit.setText(_default_output(path))
        self._in_place.setChecked(False)
        self._on_in_place(False)
        self._fill()
        self._review()

    def _fill(self):
        self._filling = True
        self._table.setRowCount(len(self._rows))
        for row in self._rows:
            take = QTableWidgetItem()
            take.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            take.setCheckState(Qt.CheckState.Checked)
            self._table.setItem(row.position, _TAKE, take)
            names = ', '.join(name for _, name in row.members[:3])
            if len(row.members) > 3:
                names += ', ...'
            for column, text in ((_NAMES, names), (_BONES, str(len(row.members))),
                                 (_RIGID, str(row.rigid)), (_BECOMES, row.chosen + _sample_tail(row))):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self._table.setItem(row.position, column, item)
            stem = QTableWidgetItem(row.chosen)
            stem.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsEditable)
            if row.invented:
                stem.setToolTip(mmdm_i18n.tr('plugin.pmx_bone_names.invented'))
            self._table.setItem(row.position, _STEM, stem)
        self._filling = False

    def _taken_rows(self):
        return [row for row in self._rows if self._taken[row.position]]

    def _on_item_changed(self, item):
        if self._filling or self._document is None:
            return
        if item.column() == _TAKE:
            self._taken[item.row()] = item.checkState() == Qt.CheckState.Checked
        elif item.column() == _STEM:
            row = self._rows[item.row()]
            row.chosen = item.text().strip()
            self._filling = True
            self._table.item(item.row(), _BECOMES).setText(row.chosen + _sample_tail(row))
            self._filling = False
        self._review()

    def _on_in_place(self, checked):
        self._output_edit.setEnabled(not checked)
        self._output_button.setEnabled(not checked)

    def _review(self):
        if self._document is None:
            self._write_button.setEnabled(False)
            return
        model = self._document.model
        rows = self._taken_rows()
        self._changes, problems = bone_plan.review(model, rows)
        unsafe = [index for index, name in enumerate(model.bone_names) if bone_names.problems(name)]
        rigid = [index for index in unsafe if index in model.rigid_bones]
        lines = []
        if unsafe:
            lines.append(_told('plugin.pmx_bone_names.counts',
                               '%d bones, %d names cannot pass VMD, %d of them sit on a rigid body'
                               % (len(model.bone_names), len(unsafe), len(rigid)),
                               len(model.bone_names), len(unsafe), len(rigid)))
        else:
            lines.append(_told('plugin.pmx_bone_names.counts.none',
                               '%d bones, and every one of their names can pass VMD'
                               % len(model.bone_names), len(model.bone_names)))
        morphs = [name for name in model.morph_names if bone_names.problems(name)]
        if morphs:
            lines.append(_told('plugin.pmx_bone_names.morphs',
                               '%d morph name(s) cannot pass VMD either, and this window writes bone names only'
                               % len(morphs), len(morphs)))
        self._summary.setText('\n'.join(lines))
        if problems:
            shown = '; '.join('%s: %s' % (self._rows[position].stem,
                                          ', '.join(_reason(token) for token in tokens))
                              for position, tokens in problems[:4])
            self._state.setText(_told('plugin.pmx_bone_names.problems',
                                      '%d row(s) cannot be written yet: %s' % (len(problems), shown),
                                      len(problems), shown))
        elif not self._changes:
            self._state.setText(_told('plugin.pmx_bone_names.nothing',
                                      'no bone name changes, so there is nothing to write'))
        else:
            self._state.setText(_told('plugin.pmx_bone_names.ready',
                                      '%d bone name(s) in %d group(s) will change'
                                      % (len(self._changes), len(rows)), len(self._changes), len(rows)))
        self._write_button.setEnabled(not problems and bool(self._changes))

    def _write(self):
        model = self._document.model
        document = self._document
        path = self._source if self._in_place.isChecked() else self._output_edit.text().strip()
        if not path:
            path = _default_output(self._source)
            self._output_edit.setText(path)
        if not self._in_place.isChecked() and os.path.exists(path) and not _may_write_over(path):
            print('nothing was written: the file at %s was left as it stood' % path)
            self._state.setText(_told('plugin.pmx_bone_names.kept',
                                      'nothing was written: the file at %s was left as it stood' % path, path))
            return
        data = document.renamed(self._changes)
        written = pmx_reader.read_bytes(data)
        faults = pmx_reader.problems_after_write(model, written.model, self._changes)
        if faults:
            line = '; '.join(faults[:4])
            print('the written model did not read back as itself: %s' % line)
            self._state.setText(_told('plugin.pmx_bone_names.check_failed',
                                      'the written model did not read back as itself, so nothing was written: %s'
                                      % line, line))
            return
        try:
            self._store(path, data)
        except OSError as failure:
            print('the file was not written: %s' % failure)
            self._state.setText(_told('plugin.pmx_bone_names.write_failed',
                                      'the file was not written: %s' % failure, failure))
            return
        print('wrote %s: renamed %d bone name(s), so import that file and bake again'
              % (path, len(self._changes)))
        told = _told('plugin.pmx_bone_names.written',
                     'wrote %s: renamed %d bone name(s), so import that file and bake again'
                     % (path, len(self._changes)), path, len(self._changes))
        left = bone_plan.still_unsafe(model, self._changes)
        if left:
            print('%d bone name(s) still cannot pass VMD' % len(left))
            told = told + '; ' + _told('plugin.pmx_bone_names.written.left',
                                      '%d bone name(s) still cannot pass VMD' % len(left), len(left))
        self._state.setText(told)
        if self._say is not None:
            self._say(told)

    def _store(self, path, data):
        if self._in_place.isChecked():
            backup = path + '.bak'
            if not os.path.exists(backup):
                with open(backup, 'wb') as handle:
                    handle.write(self._document.data)
                print('the file read is kept as %s' % backup)
        with open(path, 'wb') as handle:
            handle.write(data)


def open_dialog(say=None):
    #   A modal window on the offscreen platform is never shown and waits forever, so that run is told nobody answered.
    if QGuiApplication.platformName() == _OFFSCREEN:
        print('no bone name was rewritten: this run draws on the offscreen platform, where a modal window is never'
              ' shown and would wait forever, so nobody could answer it; nothing was done')
        return
    dialog = NamesDialog(say)
    dialog.exec()
