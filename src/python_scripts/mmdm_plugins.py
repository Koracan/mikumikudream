import importlib.util
import os
import sys
import traceback

import mmdm
import mmdm_i18n
import mmdm_ui
from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlContext, QQmlEngine, QQmlExpression
from PySide6.QtQuick import QQuickWindow

API = 1

_MENUS = ('file', 'edit', 'view', 'help')
_ENTRY = 'plugin.py'
_ROW_PREFIX = 'mmdm_plugin_row_'
_ACTION_PREFIX = 'mmdm_action_'
_NAME_CHARACTERS = frozenset('abcdefghijklmnopqrstuvwxyz0123456789_')
_ROW_QML = b'import QtQuick\nimport QtQuick.Controls\nMenuItem {}\n'
_SEPARATOR_QML = b'import QtQuick\nimport QtQuick.Controls\nMenuSeparator {}\n'
_FIND_ROW = "mmdm_menu.itemAt(%d).action ? mmdm_menu.itemAt(%d).action.objectName : ''"


def _stderr(text):
    print(text, file=sys.stderr, flush=True)


def _legal(name):
    return bool(name) and all(character in _NAME_CHARACTERS for character in name)


def _last_line(failure):
    lines = [line.strip() for line in str(failure).splitlines() if line.strip()]
    return lines[-1] if lines else failure.__class__.__name__


def _told(key, english, *values):
    #   A run with no catalog read (no window) has no translated line: this speaker then hands over its English one.
    template = mmdm_i18n.tr(key)
    return english if template == key else template % values


def _report(plugin, directory, what, key, failure):
    #   The traceback is the log and stays English; the row is the sentence a person reads, so this speaker
    #   translates it before handing it over.
    reason = _last_line(failure)
    english = "plugin '%s' at %s: %s: %s" % (plugin, directory, what, reason)
    _stderr(english)
    _stderr(''.join(traceback.format_exception(failure)).rstrip('\n'))
    mmdm_ui.toast(_told(key, english, plugin, directory, reason), 'failure')


def _the_scene():
    scene = next((window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)), None)
    if scene is None:
        raise RuntimeError('the scene has no window to hang a plugin row on')
    return scene


def _plugin_directories(root):
    plugins = os.path.join(root, 'plugins')
    if not os.path.isdir(plugins):
        return []
    try:
        names = sorted(os.listdir(plugins))
    except OSError as failure:
        _stderr("plugins: cannot list %s: %s" % (plugins, failure))
        return []
    found = []
    for name in names:
        path = os.path.join(plugins, name)
        if not os.path.isdir(path) or name == '__pycache__' or name.startswith('.'):
            continue
        if not _legal(name):
            _stderr(
                "plugins: skipped directory '%s' at %s: a plugin name may hold only lowercase letters, digits and "
                "underscores" % (name, path))
            continue
        if not os.path.isfile(os.path.join(path, _ENTRY)):
            continue
        found.append((name, path))
    return found


def _chosen_directories(data_root, exe_dir):
    roots = []
    for root in (data_root, exe_dir):
        if not root:
            continue
        folded = os.path.normcase(os.path.abspath(root))
        if folded not in [os.path.normcase(os.path.abspath(one)) for one in roots]:
            roots.append(root)
    named = {}
    for root in roots:
        for name, path in _plugin_directories(root):
            if name in named:
                _stderr(
                    "plugins: '%s' at %s is not loaded: the same name under the data root at %s is the one loaded"
                    % (name, path, named[name]))
                continue
            named[name] = path
    return [(name, named[name]) for name in sorted(named)]


class PluginHost(QObject):
    def __init__(self, scene):
        super().__init__()
        self._scene = scene
        self._context = QQmlEngine.contextForObject(scene)
        self._engine = self._context.engine()
        self._lookup = QQmlContext(self._context)
        self._component = QQmlComponent(self._engine)
        self._component.setData(_ROW_QML, QUrl())
        if not self._component.isReady():
            raise RuntimeError('the plugin row component is not valid: %s'
                               % ', '.join(error.toString() for error in self._component.errors()))
        self._separator = QQmlComponent(self._engine)
        self._separator.setData(_SEPARATOR_QML, QUrl())
        if not self._separator.isReady():
            raise RuntimeError('the plugin separator component is not valid: %s'
                               % ', '.join(error.toString() for error in self._separator.errors()))
        self._rows = []
        self._menus = {}
        self._backend = self._context.contextProperty('backend')

    def say(self, text):
        if self._backend is None:
            raise RuntimeError('the scene has no backend to say a plugin sentence on')
        self._backend.plugin_status(str(text))

    @Slot()
    def retranslate(self):
        for item, label in self._rows:
            item.setProperty('text', mmdm_i18n.tr(label))

    def menu(self, name):
        found = self._menus.get(name)
        if found is None:
            found = self._scene.findChild(QObject, 'mmdm_menu_' + name)
            if found is None:
                raise RuntimeError("the window has no menu '%s'" % name)
            self._menus[name] = found
        return found

    def index_of(self, menu, row):
        if menu is None:
            return None
        self._lookup.setContextProperty('mmdm_menu', menu)
        for index in range(menu.property('count')):
            expression = QQmlExpression(self._lookup, menu, _FIND_ROW % (index, index))
            name, failed = expression.evaluate()
            if not failed and str(name or '') == _ACTION_PREFIX + row:
                return index
        return None

    def add_rows(self, plugin, directory, rows):
        for menu_name, before, after, name, label, run, separator in rows:
            try:
                menu = self.menu(menu_name)
                anchor = after if after is not None else before
                position = menu.property('count') if anchor is None else self.index_of(menu, anchor)
                if position is None:
                    raise RuntimeError("the window has no row named '%s' in the %s menu" % (anchor, menu_name))
                if after is not None:
                    position += 1
                line = None
                if separator:
                    line = self._separator.create(self._context)
                    if line is None:
                        raise RuntimeError('the plugin separator component made nothing: %s'
                                           % ', '.join(error.toString() for error in self._separator.errors()))
                    line.setParent(menu)
                    menu.insertItem(position, line)
                    position += 1
                item = self._component.create(self._context)
                if item is None:
                    raise RuntimeError('the plugin row component made nothing: %s'
                                       % ', '.join(error.toString() for error in self._component.errors()))
                QQmlEngine.setObjectOwnership(item, QQmlEngine.ObjectOwnership.CppOwnership)
                item.setObjectName(_ROW_PREFIX + plugin + '_' + name)
                item.setProperty('text', mmdm_i18n.tr(label))
                item.setParent(menu)
                menu.insertItem(position, item)
                item.triggered.connect(self._command(plugin, name, run))
                self._rows.append((item, label))
            except Exception as failure:
                _report(plugin, directory, 'could not add a row', 'toast.problem.plugin_row_not_added',
                        failure)
                return

    def _command(self, plugin, row, run):
        def invoke():
            try:
                run()
            except Exception as failure:
                raise RuntimeError("plugin '%s': row '%s' failed: %s" % (plugin, row, failure)) from failure

        return mmdm.command(invoke)


class PluginApi:
    def __init__(self, host, name):
        self.api = API
        self._host = host
        self._name = name
        self._rows = []
        self._catalogs = []

    def add_menu_row(self, *, menu, name, label, run, after=None, before=None, separator=False):
        if menu not in _MENUS:
            raise ValueError("add_menu_row: menu must be one of %s" % ', '.join(_MENUS))
        if not isinstance(name, str) or not name:
            raise ValueError('add_menu_row: name must be a non-empty str')
        if not isinstance(label, str):
            raise TypeError('add_menu_row: label must be a str')
        if not callable(run):
            raise TypeError('add_menu_row: run must be callable')
        if after is not None and before is not None:
            raise ValueError('add_menu_row: after and before cannot both name a row')
        if not isinstance(separator, bool):
            raise TypeError('add_menu_row: separator must be a bool')
        menu_object = self._host.menu(menu)
        for anchor in (after, before):
            if anchor is not None and self._host.index_of(menu_object, anchor) is None:
                raise ValueError("add_menu_row: the %s menu has no row named '%s'" % (menu, anchor))
        self._rows.append((menu, before, after, name, label, run, separator))

    def say(self, text):
        if not isinstance(text, str):
            raise TypeError('say: text must be a str')
        self._host.say(text)

    def add_catalog(self, path):
        if not isinstance(path, str) or not path:
            raise ValueError('add_catalog: path must be a non-empty str')
        try:
            handle = mmdm_i18n.add_catalog(path)
        except Exception as failure:
            _stderr("plugin '%s': catalog '%s' was not read: %s" % (self._name, path, failure))
            return
        self._catalogs.append(handle)


def _load_one(host, name, directory):
    path = os.path.join(directory, _ENTRY)
    module_name = 'mmdm_plugin_' + name
    api = PluginApi(host, name)
    added = directory not in sys.path
    if added:
        sys.path.insert(0, directory)
    try:
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError('plugin.py cannot be imported')
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        register = getattr(module, 'register', None)
        if not callable(register):
            raise AttributeError('plugin.py has no register(host)')
        register(api)
    except Exception as failure:
        sys.modules.pop(module_name, None)
        if added and directory in sys.path:
            sys.path.remove(directory)
        for handle in api._catalogs:
            mmdm_i18n.drop_catalog(handle)
        _report(name, directory, 'could not be loaded', 'toast.problem.plugin_not_loaded', failure)
        return
    host.add_rows(name, directory, api._rows)


_HOST = None


def start(data_root, exe_dir):
    #   The window keeps a C++ pointer, not a reference: this one Python name is what keeps the object alive.
    global _HOST
    _HOST = PluginHost(_the_scene())
    for name, directory in _chosen_directories(data_root, exe_dir):
        _load_one(_HOST, name, directory)
    backend = QQmlEngine.contextForObject(_HOST._scene).contextProperty('backend')
    if backend is None:
        raise RuntimeError('the scene has no backend to publish the plugins object on')
    backend.publish_plugins(_HOST)
