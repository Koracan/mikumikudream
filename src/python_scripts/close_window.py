import mmdm

QUESTION = "Save before quitting?"
ANSWERS = "save,discard,cancel"
SAVE_ROW = "mmdm_action_save_project"


def close_after_asking():
    if not mmdm.invoke_operator("state")["data"]["dirty"]:
        print("there is nothing unsaved in this session, so the window closes without asking")
        mmdm.invoke_operator("close_window")
        return
    asked = mmdm.invoke_operator("ask_choice", question=QUESTION, options=ANSWERS)
    print(asked["data"])
    if asked["error"]:
        print(asked["error"])
    option = asked["data"]["answer"]
    if option == "cancel":
        return
    if option == "save":
        mmdm.invoke_operator("trigger_action", action=SAVE_ROW)
        if mmdm.invoke_operator("state")["data"]["dirty"]:
            print("the window stays open: the project was not saved")
            return
    mmdm.invoke_operator("close_window")


close_after_asking()
