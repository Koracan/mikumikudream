from mmdm import i18n
from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.copy_keys()
    print('copied %d key(s) from %d row(s), anchored at frame %d'
          % (reading['keys'], reading['rows'], reading['anchor']))
    window.toast(i18n.tr('toast.keys.copied') % (reading['keys'], reading['rows'], reading['anchor']))


if __name__ == '__main__':
    main()
