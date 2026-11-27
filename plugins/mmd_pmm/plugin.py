import os

from mmd_pmm.importer import import_project

_HERE = os.path.dirname(os.path.abspath(__file__))

_HOST = None


def import_pmm():
    from mmdm import dialogs
    path = dialogs.open_path('plugin.mmd_pmm.open.caption', [('plugin.mmd_pmm.filter', '*.pmm')])
    if path is None:
        print('no MMD project was imported: nobody answered')
        return
    import_project(path, say=None if _HOST is None else _HOST.say)


def register(host):
    global _HOST
    _HOST = host
    host.add_catalog(os.path.join(_HERE, 'catalog.tsv'))
    host.add_menu_row(menu='file', after='import_vmd', name='import_pmm', label='plugin.mmd_pmm.import',
                      run=import_pmm, separator=True)
