import QtQuick
import QtQuick.Controls

ApplicationWindow {
    id: window
    objectName: "mmdm_main_window"
    visible: true
    width: 1280
    height: 800
    title: qsTr("MikuMikuDream")

    menuBar: MenuBar {
        objectName: "mmdm_menubar"
        Menu {
            title: qsTr("&File")
            MenuItem {
                objectName: "mmdm_action_quit"
                text: qsTr("&Quit")
                onTriggered: window.close()
            }
        }
    }

    Item {
        objectName: "mmdm_shell_placeholder"
        anchors.fill: parent
    }

    footer: Label {
        objectName: "mmdm_statusbar"
        text: qsTr("Ready")
        padding: 4
    }
}
