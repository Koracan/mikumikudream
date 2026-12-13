import mmdm
from mmdm_edit import external_parent_dialog


def main():
    decision = external_parent_dialog.ask()
    if decision is None:
        print('nothing was written: the external parent dialog was not answered')
        return
    mmdm.ops.external_parent(**decision)


if __name__ == '__main__':
    main()
