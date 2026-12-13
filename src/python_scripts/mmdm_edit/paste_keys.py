from mmdm import i18n
from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.paste_keys()
    first, last = reading['frames']
    print('pasted %d key(s) onto frames %d to %d: %d written, %d unchanged'
          % (reading['keys'], first, last, reading['written'], reading['no_op']))
    window.toast(i18n.tr('toast.keys.pasted')
                  % (reading['keys'], first, last, reading['written'], reading['no_op']))


if __name__ == '__main__':
    main()
