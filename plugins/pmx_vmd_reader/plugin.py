from pmx_vmd_reader.reader_dialog import open_dialog


def register(add_menu_actions):
    add_menu_actions("file", [("plugin.pmx_vmd_reader.row", open_dialog)])
