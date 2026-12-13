from mmdm import window
from mmdm_file import opening


def main():
    path = window.open_path('dialog.open-model.caption', [opening.MODEL_FILTER])
    if path is None:
        print('no model was imported: nobody answered')
        return
    opening.open_a_path(path)


if __name__ == '__main__':
    main()
