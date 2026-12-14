from mmd_pmm.importer import import_project
from mmdm import window


def import_pmm():
    path = window.open_path("plugin.mmd_pmm.open.caption", [("plugin.mmd_pmm.filter", "*.pmm")])
    if path is None:
        print("no MMD project was imported: nobody answered")
        return
    return import_project(path)


def register(add_menu_actions):
    add_menu_actions("file", [("plugin.mmd_pmm.import", import_pmm)])
