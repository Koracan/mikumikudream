import mmdm
import mmdm_dialogs


def main():
    path = mmdm_dialogs.save_path('dialog.export-baked-vmd.caption', [('dialog.filter.motion', '*.vmd')])
    if path is None:
        print('nothing was exported: nobody answered the save dialog')
        return
    answer = mmdm.invoke_operator('export_baked_vmd', path=path)
    if answer['error']:
        print(answer['error'])


main()
