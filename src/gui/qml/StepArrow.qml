import QtQuick

//   One notch key at one end of a number cell. It holds no number of its own: a press is one notch, and the cell that
//   owns it is what turns that into a step through the panel.
Item {
    id: arrow

    property bool pointsLeft: true
    property bool the_cell_takes_it: true
    property string name: ""

    objectName: arrow.name

    signal stepped()

    implicitWidth: 12
    implicitHeight: 20

    Text {
        anchors.centerIn: parent
        text: arrow.pointsLeft ? "\u25C2" : "\u25B8"
        font.pixelSize: 11
        color: arrow.the_cell_takes_it ? backend.colorWindowText : backend.colorMid
    }

    MouseArea {
        anchors.fill: parent
        enabled: arrow.the_cell_takes_it
        onClicked: arrow.stepped()
    }
}
