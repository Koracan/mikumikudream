import QtQuick

PanelFrame {
    id: panel
    panelName: "console"
    title: backend.dockTitles["console"]
    Component.onCompleted: backend.register_named("mmdm_dock_console", panel)

    WindowContainer {
        objectName: "mmdm_console_container"
        anchors.fill: parent
        onVisibleChanged: {
            if (visible) {
                backend.open_console()
                if (window) {
                    window.setVisible(true)
                    window.requestActivate()
                }
            } else if (window) {
                window.setVisible(false)
            }
        }
    }
}
