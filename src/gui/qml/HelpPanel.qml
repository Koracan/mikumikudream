import QtQuick
import QtQuick.Controls

PanelFrame {
    id: panel
    panelName: "help"
    title: backend.dockTitles["help"]
    Component.onCompleted: backend.register_named("mmdm_dock_help", panel)

    ScrollView {
        id: theHelp
        objectName: "mmdm_help_text"
        anchors.fill: parent
        clip: true
        Component.onCompleted: backend.register_named("mmdm_help_text", theHelp)

        TextArea {
            readOnly: true
            wrapMode: TextArea.Wrap
            color: backend.colorText
            text: backend.helpText
            background: Rectangle {
                color: backend.colorBase
            }
        }
    }
}
