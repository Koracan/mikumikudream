import mmdm
import mmdm_external_parent_dialog


def main():
    decision = mmdm_external_parent_dialog.ask()
    if decision is None:
        print('nothing was written: the external parent dialog was not answered')
        return
    answer = mmdm.invoke_operator('external_parent', **decision)
    if answer['error']:
        print(answer['error'])


main()
