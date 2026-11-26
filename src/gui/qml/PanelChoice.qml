import QtQuick
import QtQuick.Controls

//   One cell of a panel's choice: the two roles the curve section's channel buttons are drawn in - the accent fill with
//   the ink on it while this cell is the one chosen, the canvas and its hairline while it is not - so every row of
//   exclusive cells in this window is drawn once. Which cell is chosen is a binding of the caller's, never a state this
//   control keeps: a click asks for a state and the answer is what moves the fill.
Button {
    id: cell

    property bool active: false

    implicitHeight: 24

    background: Rectangle {
        implicitWidth: cell.width
        implicitHeight: cell.implicitHeight
        radius: 2
        color: cell.active ? backend.colorCheckFill : backend.colorBase
        border.width: cell.active ? 0 : 1
        border.color: backend.colorButton
    }

    contentItem: Text {
        text: cell.text
        font: cell.font
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        color: cell.active ? backend.colorCheckText : backend.colorText
    }
}
