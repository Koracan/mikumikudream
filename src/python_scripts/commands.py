import runpy

import mmdm
from mmdm_file import dropped
from PySide6.QtCore import QObject, Slot


def _the_script(module):
    #   A script beside this module is a program: it calls its own main() on its last line, so running the module is what
    #   calls that main() once, and the script stays the only place its behaviour is written. The name is the whole
    #   request: the search path commands.py was found on is the one these resolve on, a person's own copy first.
    return runpy.run_module(module, run_name='__main__')


class Commands(QObject):
    """This window's own commands: one slot per command, each run in a scope of its own and implemented by one of the
    scripts of the program's own script tree."""

    @Slot()
    @mmdm.callback
    def import_model(self):
        _the_script('mmdm_file.import_model')

    @Slot()
    @mmdm.callback
    def import_motion(self):
        _the_script('mmdm_file.import_motion')

    @Slot()
    @mmdm.callback
    def open_project(self):
        _the_script('mmdm_file.open_project')

    @Slot()
    @mmdm.callback
    def save_project(self):
        _the_script('mmdm_file.save_project')

    @Slot()
    @mmdm.callback
    def export_baked_vmd(self):
        _the_script('mmdm_file.export_baked_vmd')

    @Slot('QVariantList')
    @mmdm.callback
    def drop_files(self, urls):
        dropped.open_dropped(urls)

    @Slot()
    @mmdm.callback
    def set_start_frame(self):
        _the_script('mmdm_edit.set_start_frame')

    @Slot()
    @mmdm.callback
    def physics_config(self):
        _the_script('mmdm_edit.physics_config')

    @Slot()
    @mmdm.callback
    def external_parent(self):
        _the_script('mmdm_edit.external_parent')

    @Slot()
    @mmdm.callback
    def copy_keys(self):
        _the_script('mmdm_edit.copy_keys')

    @Slot()
    @mmdm.callback
    def cut_keys(self):
        _the_script('mmdm_edit.cut_keys')

    @Slot()
    @mmdm.callback
    def paste_keys(self):
        _the_script('mmdm_edit.paste_keys')

    @Slot()
    @mmdm.callback
    def paste_keys_relatively(self):
        _the_script('mmdm_edit.paste_keys_relatively')

    @Slot(result=bool)
    @mmdm.callback
    def quit(self):
        return _the_script('mmdm_window.close_window')['the_window_closes']


#   The window imports this module at startup and publishes this instance as its 'commands' object.
the_commands = Commands()
