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

            readonly property bool keyed: modelData.keyed === true
            readonly property bool expanded: modelData.expanded === true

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
            Behavior on height {
                NumberAnimation {
                    duration: 140
                    easing.type: Easing.OutCubic
                }
            }
            Behavior on width {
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

                //   The kind's word is the catalog's and always stands whole; it is what the row is, the sentence below
                //   is what the caller had to say.
                Label {
                    objectName: "mmdm_toastkind_" + oneRow.modelData.id
                    x: oneRow.modelData.kindX
                    y: oneRow.modelData.kindY
                    width: oneRow.modelData.kindWidth
                    height: oneRow.modelData.kindHeight
                    font: backend.toasts.kindFont
                    text: oneRow.modelData.kindText
                    color: backend.colorWindowText
                    elide: Text.ElideNone
                    horizontalAlignment: Text.AlignLeft
                    verticalAlignment: Text.AlignVCenter
                }

                Label {
                    x: oneRow.modelData.textX
                    width: Math.max(0, oneRow.width - oneRow.modelData.textX - oneRow.modelData.textRight)
                    y: oneRow.expanded ? oneRow.modelData.textPad : 0
                    height: Math.max(0, oneRow.height - (oneRow.expanded ? 2 * oneRow.modelData.textPad : 0))
                    //   The row is measured with this same font on the stack's side, so "too long to fit" means one
                    //   thing in both places.
                    font: backend.toasts.font
                    text: oneRow.modelData.text
                    color: backend.colorWindowText
                    elide: oneRow.expanded ? Text.ElideNone : Text.ElideRight
                    wrapMode: oneRow.expanded ? Text.WrapAnywhere : Text.NoWrap
                    maximumLineCount: oneRow.expanded ? -1 : 1
                    verticalAlignment: oneRow.expanded ? Text.AlignTop : Text.AlignVCenter
                }

                //   One click says nothing and two say it: the person who missed the expand key is the one who would
                //   have closed the row instead of reading it.
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onDoubleClicked: backend.toasts.dismiss(oneRow.modelData.id)
                }
            }

            Chevron {
                x: oneRow.modelData.keyX
                y: oneRow.modelData.keyY
                width: oneRow.modelData.keyWidth
                height: oneRow.modelData.keyHeight
                visible: oneRow.keyed
                pointsDown: oneRow.expanded

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: backend.toasts.toggle_expanded(oneRow.modelData.id)
                }
            }
        }
    }
}
