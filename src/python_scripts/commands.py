import os
import runpy

import mmdm
from PySide6.QtCore import QObject, Slot

_HERE = os.path.dirname(os.path.abspath(__file__))


def _the_script(name):
    #   A script beside this module is a program: it calls its own main() on its last line, so running the file is what
    #   calls that main() once, and the script stays the only place its behaviour is written. What it names next to that
    #   call is its answer, and a caller that needs one reads it from here.
    return runpy.run_path(os.path.join(_HERE, name + '.py'), run_name='__main__')


class Commands(QObject):
    """This window's own commands: one slot per command, each run in a scope of its own and implemented by one of the
    scripts beside this file."""

    @Slot()
    @mmdm.command
    def import_model(self):
        _the_script('import_model')

    @Slot()
    @mmdm.command
    def import_motion(self):
        _the_script('import_motion')

    @Slot()
    @mmdm.command
    def open_project(self):
        _the_script('open_project')

    @Slot()
    @mmdm.command
    def save_project(self):
        _the_script('save_project')

    @Slot()
    @mmdm.command
    def export_baked_vmd(self):
        _the_script('export_baked_vmd')

    @Slot()
    @mmdm.command
    def set_start_frame(self):
        _the_script('set_start_frame')

    @Slot()
    @mmdm.command
    def external_parent(self):
        _the_script('external_parent_dialog')

    @Slot()
    @mmdm.command
    def copy_keys(self):
        _the_script('copy_keys')

    @Slot()
    @mmdm.command
    def cut_keys(self):
        _the_script('cut_keys')

    @Slot()
    @mmdm.command
    def paste_keys(self):
        _the_script('paste_keys')

    @Slot()
    @mmdm.command
    def paste_keys_relatively(self):
        _the_script('paste_keys_relatively')

    @Slot(result=bool)
    @mmdm.command
    def quit(self):
        return _the_script('close_window')['the_window_closes']


#   The window imports this module at startup and publishes this instance as its 'commands' object.
the_commands = Commands()
