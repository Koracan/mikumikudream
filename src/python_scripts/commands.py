import mmdm
from mmdm_edit import copy_keys, cut_keys, external_parent, paste_keys, paste_keys_relatively, physics_config
from mmdm_edit import set_start_frame
from mmdm_file import dropped, export_baked_vmd, import_model, import_motion, open_project, save_project
from mmdm_window import close_window
from PySide6.QtCore import QObject, Slot


class Commands(QObject):
    """This window's own commands: one slot per command, each run in a scope of its own."""

    @Slot()
    @mmdm.callback
    def import_model(self):
        import_model.main()

    @Slot()
    @mmdm.callback
    def import_motion(self):
        import_motion.main()

    @Slot()
    @mmdm.callback
    def open_project(self):
        open_project.main()

    @Slot()
    @mmdm.callback
    def save_project(self):
        save_project.main()

    @Slot()
    @mmdm.callback
    def export_baked_vmd(self):
        export_baked_vmd.main()

    @Slot('QVariantList')
    @mmdm.callback
    def drop_files(self, urls):
        dropped.open_dropped(urls)

    @Slot()
    @mmdm.callback
    def set_start_frame(self):
        set_start_frame.main()

    @Slot()
    @mmdm.callback
    def physics_config(self):
        physics_config.main()

    @Slot()
    @mmdm.callback
    def external_parent(self):
        external_parent.main()

    @Slot()
    @mmdm.callback
    def copy_keys(self):
        copy_keys.main()

    @Slot()
    @mmdm.callback
    def cut_keys(self):
        cut_keys.main()

    @Slot()
    @mmdm.callback
    def paste_keys(self):
        paste_keys.main()

    @Slot()
    @mmdm.callback
    def paste_keys_relatively(self):
        paste_keys_relatively.main()

    @Slot(result=bool)
    @mmdm.callback
    def quit(self):
        return close_window.main()


#   The window imports this module at startup and publishes this instance as its 'commands' object.
the_commands = Commands()
