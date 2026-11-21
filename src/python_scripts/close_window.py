import mmdm
import mmdm_dialogs

SAVE_ROW = 'mmdm_action_save_project'
QUIT_BUTTONS = (('save', 'dialog.quit.save'), ('discard', 'dialog.quit.discard'), ('cancel', 'dialog.quit.cancel'))


def main():
    if not mmdm.invoke_operator('state')['data']['dirty']:
        mmdm.invoke_operator('close_window')
        return
    answer = mmdm_dialogs.choice('dialog.quit.title', 'dialog.quit.question', QUIT_BUTTONS)
    if answer is None:
        print('the window was left open: nobody answered')
        return
    if answer == 'cancel':
        return
    if answer == 'save':
        mmdm.invoke_operator('trigger_action', action=SAVE_ROW)
        if mmdm.invoke_operator('state')['data']['dirty']:
            print('the window was left open: the project was not saved')
            return
    mmdm.invoke_operator('close_window')


main()
