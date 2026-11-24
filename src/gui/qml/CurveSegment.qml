import QtQuick
import QtQuick.Controls
import QtQuick.Controls.impl
import QtQuick.Layouts

//   The interpolation curve section of the properties panel: the address of the main selected key, its channels, the
//   plot of the one channel it is looking at and that channel's four numbers. It draws and presses with the pixels the
//   section worked out, and writes no key: the four cells keep what the key carries.
Column {
    id: page

    property var view: null

    readonly property var curve: backend.curveSection
    readonly property int inset: backend.panelInset
    //   The square the plot is drawn at, and the one column every row of this section stands on: the channel row, the
    //   four numbers, the buttons and the reading line keep the plot's two edges, so the section reads as one block and
    //   the last control of a row ends where the plot ends.
    readonly property int plotSide: Math.max(0, Math.min(width - 2 * inset, 240))
    readonly property int gridSpacing: 6
    readonly property int cellWidth: Math.max(0, (plotSide - gridSpacing) / 2)

    objectName: "mmdm_curve_page"
    width: parent ? parent.width : 0
    height: visible ? implicitHeight : 0
    spacing: 6
    visible: curve.visible

    Component.onCompleted: backend.register_named("mmdm_curve_page", page)

    //   The words of the section stand on the whole width the panel gives them, not on the plot's square: an address
    //   and the sentence about the key carry far more than a square can, and a line that is one character short of
    //   fitting leaves a single character alone under it.
    Label {
        objectName: "mmdm_curve_heading"
        x: page.inset
        width: page.width - 2 * page.inset
        text: page.curve.heading
        font.bold: true
        color: backend.colorWindowText
    }

    Label {
        objectName: "mmdm_curve_title"
        x: page.inset
        width: page.width - 2 * page.inset
        wrapMode: Text.Wrap
        color: backend.colorWindowText
        text: page.curve.title
    }

    //   Whether the key still carries the block the file gave it and whether its channel is MMD's own linear curve or a
    //   custom one: a line of its own, so the address above it never ends with that sentence's last character alone.
    Label {
        objectName: "mmdm_curve_state"
        x: page.inset
        width: page.width - 2 * page.inset
        wrapMode: Text.Wrap
        visible: text.length > 0
        color: backend.colorWindowText
        text: page.curve.stateLine
    }

    //   The one line a row without a curve, a frame with two records or a refused read leaves: the plot and the numbers
    //   are not drawn under it.
    Label {
        objectName: "mmdm_curve_note"
        x: page.inset
        width: page.width - 2 * page.inset
        wrapMode: Text.Wrap
        visible: text.length > 0
        color: backend.colorWindowText
        text: page.curve.note
    }

    //   The channels the key carries and the All switch at the far end of the same row: the buttons share what the plot
    //   leaves and the switch keeps the plot's right edge, so six channels and the switch still stand inside the panel.
    RowLayout {
        id: theChannels

        x: page.inset
        width: page.plotSide
        spacing: 4
        visible: page.curve.plotShown

        Repeater {
            model: page.curve.channelList

            delegate: Button {
                id: theChannel

                required property var modelData

                objectName: "mmdm_curve_channel_" + theChannel.modelData.name
                text: theChannel.modelData.label
                checkable: true
                checked: theChannel.modelData.active
                hoverEnabled: true
                onClicked: page.curve.choose_channel(theChannel.modelData.name)
                Component.onCompleted: backend.register_named(theChannel.objectName, theChannel)

                Layout.fillWidth: true
                Layout.preferredWidth: 34
                Layout.minimumWidth: 14
                Layout.maximumWidth: 40

                ToolTip.visible: theChannel.hovered
                ToolTip.text: theChannel.modelData.full
                ToolTip.delay: 400

                background: Rectangle {
                    implicitWidth: 34
                    implicitHeight: 24
                    radius: 2
                    color: theChannel.checked ? backend.colorCheckFill : backend.colorBase
                    border.width: theChannel.checked ? 0 : 1
                    border.color: backend.colorButton
                }

                contentItem: Text {
                    text: theChannel.text
                    font: theChannel.font
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    color: theChannel.checked ? backend.colorCheckText : backend.colorText
                }

                //   The dot says this channel's curve is not MMD's own linear one, so the shape of the button reads
                //   before the numbers beside it do.
                Rectangle {
                    visible: !theChannel.modelData.linear
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.rightMargin: 3
                    anchors.topMargin: 3
                    width: 5
                    height: 5
                    radius: 2.5
                    color: theChannel.checked ? backend.colorCheckText : backend.colorText
                }
            }
        }

        //   What the buttons leave of the row: it takes the room so the switch ends on the plot's right edge whichever
        //   count of channels the key carries.
        Item {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
        }

        CheckBox {
            id: theAll

            objectName: "mmdm_curve_all"
            text: page.curve.allLabel
            padding: 4
            spacing: 4
            checked: page.curve.all
            onClicked: page.curve.set_all(checked)
            Component.onCompleted: backend.register_named("mmdm_curve_all", theAll)

            indicator: Rectangle {
                x: theAll.leftPadding
                y: theAll.topPadding + (theAll.availableHeight - height) / 2
                implicitWidth: 14
                implicitHeight: 14
                radius: 2
                color: theAll.checked ? backend.colorCheckFill : backend.colorBase
                border.width: theAll.checked ? 0 : 1
                border.color: backend.colorMid

                ColorImage {
                    anchors.centerIn: parent
                    visible: theAll.checked
                    color: backend.colorCheckText
                    source: "qrc:/qt-project.org/imports/QtQuick/Controls/Fusion/images/checkmark.png"
                }
            }
        }
    }

    Item {
        id: thePlot

        objectName: "mmdm_curve_plot"
        visible: page.curve.plotShown
        x: page.inset
        width: page.plotSide
        height: page.plotSide

        Component.onCompleted: {
            backend.register_named("mmdm_curve_plot", thePlot)
            page.curve.set_plot_extent(thePlot.width, thePlot.height)
        }
        onWidthChanged: page.curve.set_plot_extent(thePlot.width, thePlot.height)
        onHeightChanged: page.curve.set_plot_extent(thePlot.width, thePlot.height)

        Canvas {
            id: theCanvas

            anchors.fill: parent

            property var theRect: page.curve.plotRect
            property var thePoints: page.curve.curvePoints
            property var theHandleOne: page.curve.point1
            property var theHandleTwo: page.curve.point2
            property var theCursor: page.curve.cursorPoint
            property bool theCursorShown: page.curve.cursorShown
            property int theHovered: page.curve.hoveredHandle

            onTheRectChanged: requestPaint()
            onThePointsChanged: requestPaint()
            onTheHandleOneChanged: requestPaint()
            onTheHandleTwoChanged: requestPaint()
            onTheCursorChanged: requestPaint()
            onTheCursorShownChanged: requestPaint()
            onTheHoveredChanged: requestPaint()
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()

            function a_dot(ctx, at, radius) {
                ctx.beginPath();
                ctx.arc(at.x, at.y, radius, 0, 2 * Math.PI);
                ctx.fill();
            }

            onPaint: {
                const ctx = getContext("2d");
                ctx.reset();
                const area = theRect;
                const left = area.x;
                const top = area.y;
                const right = area.x + area.width;
                const bottom = area.y + area.height;

                ctx.fillStyle = backend.colorBase;
                ctx.fillRect(left, top, area.width, area.height);

                ctx.strokeStyle = backend.colorMid;
                ctx.lineWidth = 1;
                ctx.beginPath();
                for (let part = 1; part < 4; ++part) {
                    const x = left + area.width * part / 4;
                    const y = top + area.height * part / 4;
                    ctx.moveTo(x + 0.5, top);
                    ctx.lineTo(x + 0.5, bottom);
                    ctx.moveTo(left, y + 0.5);
                    ctx.lineTo(right, y + 0.5);
                }
                ctx.stroke();
                ctx.strokeRect(left + 0.5, top + 0.5, area.width - 1, area.height - 1);

                //   The diagonal is MMD's own linear curve: (20,20,107,107) has both control points on it, so a
                //   linear channel is drawn on top of this line. The dashes are what makes it a reference.
                ctx.setLineDash([3, 3]);
                ctx.beginPath();
                ctx.moveTo(left, bottom);
                ctx.lineTo(right, top);
                ctx.stroke();
                ctx.setLineDash([]);

                ctx.strokeStyle = backend.colorLink;
                ctx.beginPath();
                ctx.moveTo(left, bottom);
                ctx.lineTo(theHandleOne.x, theHandleOne.y);
                ctx.moveTo(theHandleTwo.x, theHandleTwo.y);
                ctx.lineTo(right, top);
                ctx.stroke();

                const points = thePoints || [];
                if (points.length > 1) {
                    ctx.strokeStyle = backend.colorHighlight;
                    ctx.lineWidth = 2;
                    ctx.beginPath();
                    ctx.moveTo(points[0].x, points[0].y);
                    for (let at = 1; at < points.length; ++at)
                        ctx.lineTo(points[at].x, points[at].y);
                    ctx.stroke();
                }

                ctx.fillStyle = backend.colorLink;
                a_dot(ctx, theHandleOne, theHovered === 1 ? 5 : 4);
                a_dot(ctx, theHandleTwo, theHovered === 2 ? 5 : 4);
                ctx.strokeStyle = backend.colorWindowText;
                ctx.lineWidth = 1;
                if (theHovered === 1 || theHovered === 2) {
                    const held = theHovered === 1 ? theHandleOne : theHandleTwo;
                    ctx.beginPath();
                    ctx.arc(held.x, held.y, 7, 0, 2 * Math.PI);
                    ctx.stroke();
                }

                if (theCursorShown) {
                    ctx.fillStyle = backend.colorWindowText;
                    a_dot(ctx, theCursor, 3.5);
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: page.curve.hoveredHandle > 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
            acceptedButtons: Qt.LeftButton
            preventStealing: true

            onPositionChanged: (mouse) => {
                if (pressed)
                    page.curve.drag_at(mouse.x, mouse.y);
                else
                    page.curve.hover_at(mouse.x, mouse.y);
            }
            onExited: page.curve.hover_at(-1, -1)
            onPressed: (mouse) => {
                thePlot.forceActiveFocus();
                page.curve.press_at(mouse.x, mouse.y);
            }
            onReleased: (mouse) => page.curve.release_at(mouse.x, mouse.y)
        }
    }

    //   The four numbers as two rows of two: a cell keeps its two arrows, its box and room for three digits at the
    //   panel's own floor, which four cells in one row could not do.
    Grid {
        x: page.inset
        width: page.plotSide
        columns: 2
        spacing: page.gridSpacing
        visible: page.curve.plotShown

        Repeater {
            model: ["curve_x1", "curve_y1", "curve_x2", "curve_y2"]

            delegate: PropertiesCell {
                id: aCell

                required property string modelData

                view: page.view
                component: aCell.modelData
                rowLabel: page.view ? page.view.curve_cell_label(aCell.modelData) : ""
                inset: 0
                width: page.cellWidth
                canType: true
                steppable: true
                inputValidator: RegularExpressionValidator {
                    regularExpression: /^(0|[1-9][0-9]?|1[0-1][0-9]|12[0-7])$/
                }
            }
        }
    }

    RowLayout {
        id: theActions

        x: page.inset
        width: page.plotSide
        spacing: 6
        visible: page.curve.plotShown

        //   Three quiet buttons, one write each: the linear curve, the four numbers into the section's own clipboard,
        //   and those numbers back onto the key. Paste needs something copied first.
        Button {
            objectName: "mmdm_curve_linear"
            text: page.curve.linearLabel
            flat: true
            enabled: page.curve.plotShown
            onClicked: page.curve.make_linear()
            Component.onCompleted: backend.register_named(objectName, this)

            Layout.fillWidth: true
        }

        Button {
            objectName: "mmdm_curve_copy"
            text: page.curve.copyLabel
            flat: true
            enabled: page.curve.plotShown
            onClicked: page.curve.copy_curve()
            Component.onCompleted: backend.register_named(objectName, this)

            Layout.fillWidth: true
        }

        Button {
            objectName: "mmdm_curve_paste"
            text: page.curve.pasteLabel
            flat: true
            enabled: page.curve.plotShown && page.curve.pasteEnabled
            onClicked: page.curve.paste_curve()
            Component.onCompleted: backend.register_named(objectName, this)

            Layout.fillWidth: true
        }
    }

    Label {
        objectName: "mmdm_curve_reading"
        x: page.inset
        width: page.plotSide
        wrapMode: Text.Wrap
        visible: text.length > 0
        color: backend.colorWindowText
        text: page.curve.reading
    }
}
