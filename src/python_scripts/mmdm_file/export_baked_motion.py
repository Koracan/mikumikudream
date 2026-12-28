import mmdm
from mmdm_file import export_dialog


def main():
    decision = export_dialog.ask()
    if decision is None:
        print('nothing was exported: nobody answered the export dialog')
        return
    mmdm.ops.export_baked_motion(**decision)


if __name__ == '__main__':
    main()
