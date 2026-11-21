import QtQuick
import QtQuick.Controls

//   A row the scene writes itself: an Action whose two display cells - the sentence a reader is told about it, and the
//   combination the keymap answered - stand here once, so the one translation pass can fill every row the same way.
Action {
    property string toolTip
    property string shortcutText
}
