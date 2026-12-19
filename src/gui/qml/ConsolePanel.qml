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
            if (!window) {
                if (visible)
                    backend.open_console()
                return
            }
            window.setVisible(visible)
            if (visible)
                backend.open_console()
        }
    }
}
