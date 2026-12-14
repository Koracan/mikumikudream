from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.cut_keys()
    counts = reading['deleted'], reading['rows']
    window.message('toast.keys.cut', 'cut %d key(s) from %d row(s) into the key clipboard' % counts, *counts)
    return reading


if __name__ == '__main__':
    main()
