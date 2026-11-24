import QtQuick

//   One notch key at one end of a number cell. It holds no number of its own: a press is one notch, and the cell that
//   owns it is what turns that into a step through the panel.
Item {
    id: arrow

    property bool pointsLeft: true
    property bool cell_takes_it: true
    property string name: ""

    objectName: arrow.name

    Component.onCompleted: if (arrow.name.length > 0)
                               backend.register_named(arrow.name, arrow)

    signal stepped()

    implicitWidth: 18
    implicitHeight: 20

    Chevron {
        anchors.centerIn: parent
        pointsLeft: arrow.pointsLeft
        ink: arrow.cell_takes_it ? backend.colorWindowText : backend.colorDisabledText
    }

    MouseArea {
        anchors.fill: parent
        enabled: arrow.cell_takes_it
        preventStealing: true
        onClicked: arrow.stepped()
    }
}
