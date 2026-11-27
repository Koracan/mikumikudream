import os

from pmx_bone_names import bone_dialog

_HERE = os.path.dirname(os.path.abspath(__file__))

_HOST = None


def ascii_bone_names():
    bone_dialog.open_dialog(say=None if _HOST is None else _HOST.say)


def register(host):
    global _HOST
    _HOST = host
    host.add_catalog(os.path.join(_HERE, 'catalog.tsv'))
    host.add_menu_row(menu='file', after='import_pmx', name='ascii_bone_names',
                      label='plugin.pmx_bone_names.row', run=ascii_bone_names)
