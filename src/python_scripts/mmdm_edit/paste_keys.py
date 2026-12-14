from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.paste_keys()
    first, last = reading['frames']
    counts = reading['keys'], first, last, reading['written'], reading['no_op']
    window.message('toast.keys.pasted',
                   'pasted %d key(s) onto frames %d to %d: %d written, %d unchanged' % counts, *counts)
    return reading


if __name__ == '__main__':
    main()
