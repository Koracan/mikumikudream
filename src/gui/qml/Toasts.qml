import QtQuick
import QtQuick.Controls

//   The sentences this window has to say, in the lower left corner of the picture: the newest on the bottom edge and the
//   ones before it above it. Where a row stands is the stack's own answer, so this scene draws the geometry it is handed
//   instead of laying rows out a second time.
Item {
    id: theToasts
    objectName: "mmdm_toasts"
    anchors.fill: parent
    z: 1000
    //   A sentence never takes the keyboard from the viewport or the time view.
    focus: false

    Component.onCompleted: backend.attach_toast_layer(theToasts)

    Repeater {
        model: backend.toasts.items

        delegate: Item {
            id: oneRow
            required property var modelData

            x: modelData.layerX
            y: modelData.layerY
            width: modelData.width
            height: modelData.height
            opacity: modelData.leaving ? 0 : 1
            //   A row on its way out is still drawn over the place it left, so it must not take the click that row's
            //   replacement is owed.
            enabled: !modelData.leaving

            Behavior on y {
                NumberAnimation {
                    duration: 140
                    easing.type: Easing.OutCubic
                }
            }
            Behavior on opacity {
                NumberAnimation {
                    duration: 160
                }
            }

            Rectangle {
                id: theBubble
                objectName: "mmdm_toast_" + oneRow.modelData.id
                //   The colour the border is really drawn with, in the one place a reader can ask this row about it.
                readonly property color borderColour:
                    oneRow.modelData.kind === "failure" ? backend.colorToastFailure : backend.colorMid

                anchors.fill: parent
                radius: 3
                color: backend.colorWindow
                border.width: 1
                border.color: borderColour

                ParallelAnimation {
                    id: theArrival

                    NumberAnimation {
                        target: theBubble
                        property: "opacity"
                        from: 0
                        to: 1
                        duration: 160
                    }
                    NumberAnimation {
                        target: theBubble
                        property: "scale"
                        from: 0.94
                        to: 1
                        duration: 160
                        easing.type: Easing.OutCubic
                    }
                }

                Component.onCompleted: theArrival.start()

                Label {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    text: oneRow.modelData.text
                    color: backend.colorWindowText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    verticalAlignment: Text.AlignVCenter
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: backend.toasts.dismiss(oneRow.modelData.id)
                }
            }
        }
    }
}
