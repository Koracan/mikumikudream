import mmdm
from PySide6.QtCore import QObject, Slot


class Commands(QObject):

    @Slot()
    @mmdm.callback
    def import_model(self):
        from mmdm_file import import_model
        import_model.main()

    @Slot()
    @mmdm.callback
    def import_motion(self):
        from mmdm_file import import_motion
        import_motion.main()

    @Slot()
    @mmdm.callback
    def open_project(self):
        from mmdm_file import open_project
        open_project.main()

    @Slot()
    @mmdm.callback
    def save_project(self):
        from mmdm_file import save_project
        save_project.main()

    @Slot()
    @mmdm.callback
    def export_baked_vmd(self):
        from mmdm_file import export_baked_vmd
        export_baked_vmd.main()

    @Slot('QVariantList')
    @mmdm.callback
    def drop_files(self, urls):
        from mmdm_file import dropped
        dropped.open_dropped(urls)

    @Slot()
    @mmdm.callback
    def set_start_frame(self):
        from mmdm_edit import set_start_frame
        set_start_frame.main()

    @Slot()
    @mmdm.callback
    def physics_config(self):
        from mmdm_edit import physics_config
        physics_config.main()

    @Slot()
    @mmdm.callback
    def external_parent(self):
        from mmdm_edit import external_parent
        external_parent.main()

    @Slot()
    @mmdm.callback
    def copy_keys(self):
        from mmdm_edit import copy_keys
        copy_keys.main()

    @Slot()
    @mmdm.callback
    def cut_keys(self):
        from mmdm_edit import cut_keys
        cut_keys.main()

    @Slot()
    @mmdm.callback
    def paste_keys(self):
        from mmdm_edit import paste_keys
        paste_keys.main()

    @Slot()
    @mmdm.callback
    def paste_keys_relatively(self):
        from mmdm_edit import paste_keys_relatively
        paste_keys_relatively.main()

    @Slot(result=bool)
    @mmdm.callback
    def quit(self):
        from mmdm_window import close_window
        return close_window.main()


#   The window imports this module at startup and publishes this instance as its 'commands' object.
the_commands = Commands()
