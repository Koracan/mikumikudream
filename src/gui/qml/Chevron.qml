import QtQuick

//   The mark is two thin bars, not a glyph and not a filled triangle: a font's arrow at this size is a smudge and a
//   triangle is a dot, while a bar keeps its edge at any size. The box is square and the mark stands in the middle of
//   it, so one quarter turn turns the same mark from pointing right to pointing down.
Item {
    id: chevron

    property int thickness: 1
    property bool pointsDown: false
    property bool pointsLeft: false
    property color ink: backend.colorWindowText

    implicitWidth: 10
    implicitHeight: 10

    readonly property real the_reach: Math.max(1, height / 2 - 2.5)
    readonly property real the_arm: Math.SQRT2 * the_reach + thickness

    Item {
        anchors.fill: parent
        rotation: chevron.pointsDown ? 90 : (chevron.pointsLeft ? 180 : 0)

        Rectangle {
            width: chevron.thickness
            height: chevron.the_arm
            x: chevron.width / 2 - width / 2
            y: chevron.height / 2 - chevron.the_reach / 2 - height / 2
            color: chevron.ink
            antialiasing: true
            rotation: -45
        }

        Rectangle {
            width: chevron.thickness
            height: chevron.the_arm
            x: chevron.width / 2 - width / 2
            y: chevron.height / 2 + chevron.the_reach / 2 - height / 2
            color: chevron.ink
            antialiasing: true
            rotation: 45
        }
    }
}
