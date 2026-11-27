import mmdm
from mmdm_file import export_dialog


def main():
    decision = export_dialog.ask()
    if decision is None:
        print('nothing was exported: nobody answered the export dialog')
        return
    answer = mmdm.invoke_operator('export_baked_vmd', **decision)
    if answer['error']:
        print(answer['error'])


main()
