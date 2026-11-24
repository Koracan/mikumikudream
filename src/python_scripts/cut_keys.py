import mmdm_i18n
import mmdm_keys
import mmdm_ui


def main():
    reading = mmdm_keys.cut_keys()
    print('cut %d key(s) from %d row(s) into the key clipboard' % (reading['deleted'], reading['rows']))
    mmdm_ui.toast(mmdm_i18n.tr('toast.keys.cut') % (reading['deleted'], reading['rows']))


main()
