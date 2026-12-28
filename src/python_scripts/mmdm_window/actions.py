import mmdm
from mmdm import window
from mmdm_window import close_window
from PySide6.QtCore import QObject, Slot


class _CloseGuard(QObject):
    @Slot(result=bool)
    def confirm(self):
        return bool(self._confirm())

    _confirm = staticmethod(mmdm.callback(close_window.main))


def connect():
    backend = window.window()
    scene = window._scene()
    guard = _CloseGuard(scene)
    backend.set_close_guard(guard)

    from mmdm_edit import copy_keys, cut_keys, external_parent, paste_keys, physics_config, set_start_frame
    from mmdm_file import dropped, export_baked_motion, import_model, import_motion, open_project, save_project
    from mmdm_ik import switch
    from mmdm_view import time_view_gesture, time_view_select_all

    for name, function in (
        ("import_pmx", import_model.main),
        ("import_vmd", import_motion.main),
        ("open_project", open_project.main),
        ("save_project", save_project.main),
        ("export_baked_motion", export_baked_motion.main),
        ("edit_start_frame", set_start_frame.main),
        ("physics_config", physics_config.main),
        ("external_parent", external_parent.main),
        ("copy_keys", copy_keys.main),
        ("cut_keys", cut_keys.main),
        ("paste_keys", paste_keys.main),
        ("select_all_keys", time_view_select_all.select_every_shown_key),
    ):
        action = scene.findChild(QObject, "mmdm_action_" + name)
        if action is None:
            raise RuntimeError("no Qt Action for " + name)
        window._connect_action(action, function)
        action.setProperty("pythonConnected", True)

    backend.files_dropped.connect(mmdm.callback(dropped.open_dropped))
    backend.time_gesture.connect(mmdm.callback(time_view_gesture.respond))
    switch.connect(backend)
