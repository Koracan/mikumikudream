from mmdm import i18n
from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.paste_keys_relatively()
    first, last = reading['frames']
    print('pasted %d key(s) relatively onto frames %d to %d: %d written, %d unchanged'
          % (reading['keys'], first, last, reading['written'], reading['no_op']))
    window.toast(i18n.tr('toast.keys.pasted_relatively')
                  % (reading['keys'], first, last, reading['written'], reading['no_op']))


if __name__ == '__main__':
    main()
