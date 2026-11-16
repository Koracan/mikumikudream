import QtQuick
import QtQuick.Controls
import Mmdm 1.0

Item {
    id: panel

    Rectangle {
        anchors.fill: parent
        color: backend.colorWindow
    }

    Label {
        anchors.centerIn: parent
        text: "the picture's host (the viewport's own ticket draws it)"
        color: backend.colorText
        opacity: 0.6
    }

    Viewport {
        id: theViewport
        objectName: "mmdm_viewport"
        anchors.fill: parent
        Component.onCompleted: backend.register_named("mmdm_viewport", theViewport)
    }
}
