import mmdm
import mmdm_export_dialog


def main():
    decision = mmdm_export_dialog.ask()
    if decision is None:
        print('nothing was exported: nobody answered the export dialog')
        return
    answer = mmdm.invoke_operator('export_baked_vmd', **decision)
    if answer['error']:
        print(answer['error'])


main()
