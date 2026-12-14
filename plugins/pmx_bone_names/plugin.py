from pmx_bone_names.bone_dialog import open_dialog


def register(add_menu_actions):
    add_menu_actions("file", [("plugin.pmx_bone_names.row", open_dialog)])
