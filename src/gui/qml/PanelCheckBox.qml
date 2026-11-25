import QtQuick
import QtQuick.Controls
import QtQuick.Controls.impl

//   A panel's switch: a label and a box drawn in this window's own two roles - the accent fill with the ink the platform
//   puts on it while it is on, the canvas and its hairline while it is off. The style's own indicator reads neither, so it
//   is drawn here once for every switch the panels carry, and a click is the scene's own handler rather than this one's.
CheckBox {
    id: box

    leftPadding: backend.panelInset
    width: parent ? parent.width : implicitWidth

    indicator: Rectangle {
        x: box.leftPadding
        y: box.topPadding + (box.availableHeight - height) / 2
        implicitWidth: 14
        implicitHeight: 14
        radius: 2
        color: box.checked ? backend.colorCheckFill : backend.colorBase
        border.width: box.checked ? 0 : 1
        border.color: backend.colorMid

        ColorImage {
            anchors.centerIn: parent
            visible: box.checked
            color: backend.colorCheckText
            source: "qrc:/qt-project.org/imports/QtQuick/Controls/Fusion/images/checkmark.png"
        }
    }
}
