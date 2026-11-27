import mmdm
from mmdm import dialogs

FRAME_MAX = 2 ** 31 - 1


def main():
    frame = mmdm.invoke_operator('state')['data']['start_frame']
    chosen = dialogs.integer('dialog.edit-start-frame.title', 'dialog.edit-start-frame.label', frame, 0, FRAME_MAX)
    if chosen is None:
        print('the start frame was not changed: nobody answered')
        return
    answer = mmdm.invoke_operator('set_start_frame', frame=chosen)
    if answer['error']:
        print(answer['error'])


main()
