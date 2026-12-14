import importlib
import os
import sys
import traceback

from mmdm import i18n, window
from PySide6.QtCore import QObject
from shiboken6 import isValid


def _plugin_directories(container):
    if not os.path.isdir(container):
        return
    try:
        names = sorted(os.listdir(container))
    except OSError as failure:
        print("plugins: cannot list %s: %s" % (container, failure), file=sys.stderr)
        return
    for name in names:
        directory = os.path.join(container, name)
        if not os.path.isfile(os.path.join(directory, "plugin.py")):
            continue
        if not name.isidentifier() or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in name):
            print("plugins: skipped directory %r: it is not a lowercase Python package name" % directory,
                  file=sys.stderr)
            continue
        yield name, directory


def _load_one(scene, name, directory):
    groups = {}
    actions = []
    separators = []
    catalog = None

    def add_menu_actions(menu, rows):
        target = scene.findChild(QObject, "mmdm_menu_" + menu)
        if target is None:
            raise ValueError("no menu named " + menu)
        group = groups.setdefault(target, [])
        for label, function in rows:
            if not isinstance(label, str) or not callable(function):
                raise TypeError("each menu action needs a label and a callable")
            group.append((label, function))

    try:
        path = os.path.join(directory, "catalog.tsv")
        if os.path.isfile(path):
            try:
                catalog = i18n._add_catalog(path)
            except (OSError, ValueError) as failure:
                print("plugin %r: catalog could not be read: %s" % (name, failure), file=sys.stderr)
        importlib.import_module(name + ".plugin").register(add_menu_actions)
        for menu, group in groups.items():
            if not group:
                continue
            separator = menu.appendPluginSeparator()
            if separator is None:
                raise RuntimeError("could not append a menu separator")
            separators.append((menu, separator))
            for label, function in group:
                action = menu.appendPluginAction(i18n.tr(label))
                if action is None:
                    raise RuntimeError("could not append a menu action")
                actions.append((menu, action, label))
                window._connect_action(action, function)
    except Exception as failure:
        for menu, action, _ in reversed(actions):
            menu.removePluginAction(action)
        for menu, separator in reversed(separators):
            menu.removePluginSeparator(separator)
        for loaded in tuple(sys.modules):
            if loaded == name or loaded.startswith(name + "."):
                sys.modules.pop(loaded, None)
        if catalog is not None:
            i18n._drop_catalog(catalog)
        traceback.print_exception(failure)
        reason = str(failure).strip().split("\n")[-1] or type(failure).__name__
        key = "toast.problem.plugin_not_loaded"
        text = i18n.tr(key)
        if text == key:
            text = "plugin %r at %s: could not be loaded: %s"
        window.toast(text % (name, directory, reason), "failure")
        return []

    return [(action, label) for _, action, label in actions]


def start(container):
    scene = window._scene()
    actions = []
    for name, directory in _plugin_directories(container):
        actions.extend(_load_one(scene, name, directory))

    def retranslate():
        for action, label in actions:
            if isValid(action):
                action.setProperty("text", i18n.tr(label))

    window.window().language_changed.connect(retranslate)
