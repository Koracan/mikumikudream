from mmdm import window
from mmdm_edit import keys


def main():
    reading = keys.copy_keys()
    counts = reading['keys'], reading['rows'], reading['anchor']
    window.message('toast.keys.copied', 'copied %d key(s) from %d row(s), anchored at frame %d' % counts, *counts)
    return reading


if __name__ == '__main__':
    main()
