import QtQuick
import QtQuick.Controls

//   One choice of a panel out of a list: the cell says what is chosen and the list opens under it. Which entry is chosen
//   is the caller's own cell, never a state this control keeps, so a pick is a signal and the answer is what the cell
//   shows - the same shape the panel's exclusive cells have.
ComboBox {
    id: choice

    signal picked(int index)

    implicitHeight: 24
    leftPadding: backend.panelInset
    rightPadding: backend.panelInset
    //   The window's own roles, so this control is drawn like the cells beside it and not like the style's field.
    palette.text: backend.colorText
    palette.buttonText: backend.colorText
    palette.base: backend.colorBase
    palette.window: backend.colorWindow
    palette.highlight: backend.colorHighlight
    palette.highlightedText: backend.colorHighlightedText

    background: Rectangle {
        implicitWidth: 120
        implicitHeight: choice.implicitHeight
        radius: 2
        color: backend.colorBase
        border.width: 1
        border.color: backend.colorButton
    }

    contentItem: Text {
        leftPadding: choice.leftPadding
        rightPadding: choice.indicator.width + choice.spacing
        text: choice.displayText
        font: choice.font
        color: backend.colorText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    indicator: Chevron {
        x: choice.width - width - choice.rightPadding
        y: choice.topPadding + (choice.availableHeight - height) / 2
        pointsDown: true
        ink: backend.colorText
    }

    onActivated: (index) => choice.picked(index)
}
