import os

from pmx_vmd_reader import pmx, pmx_tree, vmd, vmd_tree
from pmx_vmd_reader.model_tree import Node
from pmx_vmd_reader.words import told
from PySide6.QtCore import QAbstractItemModel, QModelIndex, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QTreeView, QVBoxLayout)


_OFFSCREEN = 'offscreen'
_DIRECTORY = os.path.expanduser('~')
_FILTERS = (
    ('filter.both', 'PMX / VMD (*.pmx *.vmd)'),
    ('filter.pmx', 'PMX model (*.pmx)'),
    ('filter.vmd', 'VMD motion (*.vmd)'),
    ('filter.all', 'All files (*)'),
)


def _w(suffix, english, *values):
    return told('plugin.pmx_vmd_reader.' + suffix, english, *values)


class TreeModel(QAbstractItemModel):
    def __init__(self, root, parent=None):
        super().__init__(parent)
        children = [] if root is None else [root]
        self._hidden = Node('', (), children)
        if root is not None:
            self._hidden.child(0)

    def index(self, row, column, parent=QModelIndex()):
        if column != 0 or row < 0:
            return QModelIndex()
        node = self._node(parent)
        if row >= node.child_count():
            return QModelIndex()
        return self.createIndex(row, column, node.child(row))

    def parent(self, index):
        if not index.isValid():
            return QModelIndex()
        node = index.internalPointer()
        parent = node.parent()
        if parent is None or parent is self._hidden:
            return QModelIndex()
        return self.createIndex(parent.row(), 0, parent)

    def rowCount(self, parent=QModelIndex()):
        if parent.column() > 0:
            return 0
        return self._node(parent).child_count()

    def columnCount(self, parent=QModelIndex()):
        return 1

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return index.internalPointer().title()
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return _w('tree.header', 'Key')
        return None

    def _node(self, index):
        if index.isValid():
            return index.internalPointer()
        return self._hidden


class ReaderDialog(QDialog):
    def __init__(self):
        super().__init__()
        self._path = ''
        self._model = None
        self.setWindowTitle(_w('title', 'PMX / VMD Reader'))
        self.resize(1120, 700)
        self._build()
        self._over_the_scene()
        self._status.setText(_w('empty', 'Open a PMX or VMD file to inspect its contents.'))

    def _build(self):
        path_label = QLabel(_w('file.label', 'File'))
        self._path_edit = QLineEdit()
        self._path_edit.setReadOnly(True)
        self._open_button = QPushButton(_w('file.open', 'Open…'))
        self._open_button.clicked.connect(self._choose_file)
        self._reload_button = QPushButton(_w('file.reload', 'Reload'))
        self._reload_button.setEnabled(False)
        self._reload_button.clicked.connect(self._reload)
        path_row = QHBoxLayout()
        path_row.addWidget(path_label)
        path_row.addWidget(self._path_edit, 1)
        path_row.addWidget(self._open_button)
        path_row.addWidget(self._reload_button)

        self._tree = QTreeView()
        self._tree.setHeaderHidden(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree.setAnimated(False)

        self._details = QTableWidget(0, 3)
        self._details.setHorizontalHeaderLabels([
            _w('column.name', 'Name'),
            _w('column.type', 'Type'),
            _w('column.data', 'Data'),
        ])
        self._details.verticalHeader().setVisible(False)
        self._details.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._details.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._details.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._details.setWordWrap(False)
        header = self._details.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._tree)
        splitter.addWidget(self._details)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([380, 740])

        self._status = QLabel()
        self._status.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addLayout(path_row)
        layout.addWidget(splitter, 1)
        layout.addWidget(self._status)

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

    def _choose_file(self):
        global _DIRECTORY
        filters = ';;'.join(_w(key, english) for key, english in _FILTERS)
        path, _chosen_filter = QFileDialog.getOpenFileName(
            self, _w('file.open_caption', 'Open PMX or VMD'), _DIRECTORY, filters)
        if not path:
            print('no file was opened: the file dialog was dismissed')
            return
        _DIRECTORY = os.path.dirname(path)
        self.load_file(path)

    def _reload(self):
        if self._path:
            self.load_file(self._path)

    def load_file(self, path):
        try:
            with open(path, 'rb') as handle:
                data = handle.read()
        except OSError as failure:
            self._failed(path, str(failure))
            return False
        try:
            if data[:4] == pmx.MAGIC:
                model = pmx.read_bytes(data)
                root = pmx_tree.build(model, path, len(data))
            elif data[:20] == vmd.SIGNATURE_PREFIX:
                motion = vmd.read_bytes(data)
                root = vmd_tree.build(motion, path, len(data))
            else:
                self._failed(path, _w('error.unknown_format',
                                      'this file is neither a PMX model nor a VMD motion'))
                return False
        except (pmx.PmxError, vmd.VmdError) as failure:
            self._failed(path, str(failure))
            return False
        self._path = path
        self._path_edit.setText(path)
        self._reload_button.setEnabled(True)
        self._install(root)
        self._status.setText(_w('ready', '%s, %d bytes', path, len(data)))
        return True

    def _install(self, root):
        old = self._model
        self._model = TreeModel(root, self)
        self._tree.setModel(self._model)
        if old is not None:
            old.deleteLater()
        self._tree.selectionModel().currentChanged.connect(self._on_current_changed)
        root_index = self._model.index(0, 0, QModelIndex())
        self._tree.expand(root_index)
        self._tree.setCurrentIndex(root_index)
        self._show_node(root_index)

    def _failed(self, path, reason):
        print('no file was read from %s: %s' % (path, reason))
        self._path = path
        self._path_edit.setText(path)
        self._reload_button.setEnabled(bool(path))
        self._install(None)
        self._details.setRowCount(0)
        self._status.setText(_w('read_failed', 'Cannot read %s: %s', path, reason))

    def _on_current_changed(self, current, _previous):
        self._show_node(current)

    def _show_node(self, index):
        if not index.isValid():
            self._details.setRowCount(0)
            return
        node = index.internalPointer()
        rows = node.fields()
        self._details.setUpdatesEnabled(False)
        self._details.setRowCount(len(rows))
        for row, (name, kind, data) in enumerate(rows):
            for column, text in enumerate((name, kind, data)):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if column == 2:
                    item.setToolTip(text)
                self._details.setItem(row, column, item)
        self._details.setUpdatesEnabled(True)
        self._details.setColumnWidth(0, self._details.sizeHintForColumn(0) + 24)
        self._details.setColumnWidth(1, self._details.sizeHintForColumn(1) + 24)
        self._details.viewport().update()
        self._details.scrollToTop()


def open_dialog():
    #   A modal window on the offscreen platform is never shown and waits forever, so that run is told nobody answered.
    if QGuiApplication.platformName() == _OFFSCREEN:
        print('no file was read: this run draws on the offscreen platform, where a modal window is never shown and'
              ' would wait forever, so nobody could answer it; nothing was done')
        return
    dialog = ReaderDialog()
    dialog.exec()
