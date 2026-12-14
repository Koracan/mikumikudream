import QtQuick
import QtQuick.Controls

Menu {
    id: menu
    delegate: ShellMenuRow {}

    function appendPluginAction(label) {
        const action = pluginAction.createObject(menu, {text: label})
        if (action)
            addAction(action)
        return action
    }

    function appendPluginSeparator() {
        const line = separator.createObject(contentItem)
        if (line)
            addItem(line)
        return line
    }

    function removePluginAction(action) {
        removeAction(action)
    }

    function removePluginSeparator(line) {
        removeItem(line)
    }

    Component {
        id: pluginAction
        ShellAction {}
    }

    Component {
        id: separator
        MenuSeparator {}
    }
}
