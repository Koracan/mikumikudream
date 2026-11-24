import mmdm_i18n
import mmdm_keys
import mmdm_ui


def main():
    reading = mmdm_keys.paste_keys_relatively()
    first, last = reading['frames']
    print('pasted %d key(s) relatively onto frames %d to %d: %d written, %d unchanged'
          % (reading['keys'], first, last, reading['written'], reading['no_op']))
    mmdm_ui.toast(mmdm_i18n.tr('toast.keys.pasted_relatively')
                  % (reading['keys'], first, last, reading['written'], reading['no_op']))


main()
