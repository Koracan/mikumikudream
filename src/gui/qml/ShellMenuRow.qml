import QtQuick
import QtQuick.Controls

//   One row of any of the four menus: its words on the left, the combination the keymap answered for it on the right,
//   and the height the platform's own menu gave a row (the font's own height and four above it, four below it). The key
//   text is a hint beside the row, never a second way in: no shortcut is registered, so the keyboard still reaches this
//   window through one entry. A row the moment cannot take is drawn in the disabled ink, the one the step arrows and the
//   structure panel's chevrons wear, so a row that would do nothing stands apart from the rows that would.
MenuItem {
    id: theItem

    property string shortcutText: action ? action.shortcutText : ""

    topPadding: 4
    bottomPadding: 4
    leftPadding: 6
    rightPadding: 6

    implicitHeight: theRowMetrics.height + 8

    FontMetrics {
        id: theRowMetrics
        font: theItem.font
    }

    //   A row that carries a reason says it while the pointer rests on it, so a greyed row is not a silence: the reason
    //   outranks the row's own tip, because that is the sentence the moment made.
    ToolTip.visible: theItem.hovered && theItem.toolTipText.length > 0
    ToolTip.text: theItem.toolTipText
    ToolTip.delay: 400

    readonly property string toolTipText: {
        if (!action)
            return "";
        if (action.reason && action.reason.length > 0)
            return action.reason;
        return action.toolTip ? action.toolTip : "";
    }

    contentItem: Item {
        id: theContent

        //   A row that can hold a tick leaves that column for the indicator the style draws at the same left padding this
        //   content starts at; the words begin after it, the key text sits against the right edge.
        readonly property real theIndicatorRoom: theItem.checkable ? theItem.indicator.width + theItem.spacing : 0

        implicitWidth: theLabel.implicitWidth
            + (theShortcut.visible ? theShortcut.implicitWidth + theItem.spacing * 2 : 0)
        implicitHeight: Math.max(theLabel.implicitHeight, theShortcut.implicitHeight)

        Text {
            id: theLabel
            x: theContent.theIndicatorRoom
            y: (parent.height - height) / 2
            text: theItem.text
            font: theItem.font
            color: !theItem.enabled ? backend.colorDisabledText
                : theItem.down || theItem.highlighted ? backend.colorHighlightedText : backend.colorText
        }

        Text {
            id: theShortcut
            anchors.right: parent.right
            y: (parent.height - height) / 2
            text: theItem.shortcutText
            visible: text.length > 0
            font: theItem.font
            color: theLabel.color
        }
    }
}
