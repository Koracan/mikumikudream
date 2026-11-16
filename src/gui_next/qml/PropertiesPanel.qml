import QtQuick
import QtQuick.Controls

PanelFrame {
    id: panel
    panelName: "properties"
    title: backend.dockTitles["properties"]
    Component.onCompleted: backend.register_named("mmdm_dock_properties", panel)

    ScrollView {
        id: theBody
        objectName: "mmdm_properties_body"
        anchors.fill: parent
        clip: true
        Component.onCompleted: backend.register_named("mmdm_properties_body", theBody)

        Column {
            width: theBody.availableWidth
            spacing: 6

            Label {
                objectName: "mmdm_properties_state"
                width: parent.width
                padding: 6
                wrapMode: Text.Wrap
                color: backend.colorText
                visible: text.length > 0
                text: backend.propertiesPanel.stateText
            }

            Label {
                width: parent.width
                padding: 6
                wrapMode: Text.Wrap
                color: backend.colorMid
                text: "the cells of the selection (the panel's own ticket fills them)"
            }
        }
    }
}
