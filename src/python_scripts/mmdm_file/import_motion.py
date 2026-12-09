from mmdm import dialogs
from mmdm_file import opening


def main():
    path = dialogs.open_path('dialog.open-vmd.caption', [opening.MOTION_FILTER])
    if path is None:
        print('no VMD was imported: nobody answered')
        return
    opening.open_a_path(path)


main()
