import mmdm
from mmdm import window

FRAME_MAX = 2 ** 31 - 1


def main():
    frame = mmdm.ops.timeline()['start_frame']
    chosen = window.integer('dialog.edit-start-frame.title', 'dialog.edit-start-frame.label', frame, 0, FRAME_MAX)
    if chosen is None:
        print('the start frame was not changed: nobody answered')
        return
    mmdm.ops.set_start_frame(frame=chosen)


if __name__ == '__main__':
    main()
