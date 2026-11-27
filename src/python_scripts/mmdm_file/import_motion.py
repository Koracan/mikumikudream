import mmdm
from mmdm import dialogs


def main():
    path = dialogs.open_path('dialog.open-vmd.caption', [('dialog.filter.vmd', '*.vmd')])
    if path is None:
        print('no VMD was imported: nobody answered')
        return
    camera = mmdm.invoke_operator('state')['data']['selected_camera']
    answer = mmdm.invoke_operator('open_camera' if camera else 'open_motion', path=path)
    if answer['error']:
        print(answer['error'])


main()
