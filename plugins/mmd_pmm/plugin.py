import os

from importer import import_project

_HERE = os.path.dirname(os.path.abspath(__file__))


def import_pmm():
    import mmdm_dialogs
    path = mmdm_dialogs.open_path('plugin.mmd_pmm.open.caption', 'plugin.mmd_pmm.filter', '*.pmm')
    if path is None:
        print('no MMD project was imported: nobody answered')
        return
    import_project(path)


def register(host):
    host.add_catalog(os.path.join(_HERE, 'catalog.tsv'))
    host.add_menu_row(menu='file', after='import_motion', name='import_pmm', label='plugin.mmd_pmm.import',
                      run=import_pmm, separator=True)
