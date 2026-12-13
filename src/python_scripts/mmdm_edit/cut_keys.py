from mmdm import i18n
from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.cut_keys()
    print('cut %d key(s) from %d row(s) into the key clipboard' % (reading['deleted'], reading['rows']))
    window.toast(i18n.tr('toast.keys.cut') % (reading['deleted'], reading['rows']))


if __name__ == '__main__':
    main()
