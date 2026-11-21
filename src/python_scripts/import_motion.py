import mmdm
import mmdm_dialogs


def main():
    path = mmdm_dialogs.open_path('dialog.open-motion.caption', 'dialog.filter.motion', '*.vmd')
    if path is None:
        print('no motion was imported: nobody answered')
        return
    answer = mmdm.invoke_operator('open_motion', path=path)
    if answer['error']:
        print(answer['error'])


main()
