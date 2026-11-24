import mmdm_i18n
import mmdm_keys
import mmdm_ui


def main():
    reading = mmdm_keys.copy_keys()
    print('copied %d key(s) from %d row(s), anchored at frame %d'
          % (reading['keys'], reading['rows'], reading['anchor']))
    mmdm_ui.toast(mmdm_i18n.tr('toast.keys.copied') % (reading['keys'], reading['rows'], reading['anchor']))


main()
