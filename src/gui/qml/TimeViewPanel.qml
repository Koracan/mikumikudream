import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    objectName: "mmdm_time_view"
    color: backend.colorWindow
    readonly property int theBarWidth: 10
    border.width: 1
    border.color: backend.colorMid
    Component.onCompleted: backend.register_named("mmdm_time_view", panel)

    //   A press that lands on nothing a control put here gives this panel the keyboard: it is what takes the keyboard out
    //   of the frame box (whose unconfirmed number is confirmed on the way out) and it is what leaves the arrow keys to
    //   the frame instead of to the structure tree that held them.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onPressed: () => panel.forceActiveFocus()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 4
        spacing: 4

        RowLayout {
            id: theControls
            Layout.fillWidth: true
            Layout.preferredHeight: implicitHeight
            spacing: 6

            Flow {
                id: theReadings
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                spacing: 6

                Button {
                    id: thePlay
                    objectName: "mmdm_time_view_play"
                    text: backend.timeView.playLabel
                    onClicked: backend.timeView.play_pause_pressed()
                    Component.onCompleted: backend.register_named("mmdm_time_view_play", thePlay)
                }

                Label {
                    objectName: "mmdm_time_view_start_label"
                    text: backend.timeView.startLabel
                    height: thePlay.height
                    verticalAlignment: Text.AlignVCenter
                    color: backend.colorWindowText
                }

                TextField {
                    id: theStart
                    objectName: "mmdm_time_view_start"
                    width: 80
                    horizontalAlignment: TextInput.AlignRight
                    validator: IntValidator {
                    }
                    //   A Return closes the box and hands the keyboard back to the panel; the close lands once, so the
                    //   blur it causes does not close the same number a second time.
                    property bool the_close_has_landed: false

                    //   While the box holds the keyboard its words are what the hand typed; the moment it lets go they
                    //   are the session's start frame again.
                    function follow_the_start() {
                        if (!activeFocus && text !== backend.timeView.startText)
                            text = backend.timeView.startText;
                    }

                    function close_the_box() {
                        if (the_close_has_landed)
                            return;
                        the_close_has_landed = true;
                        backend.timeView.submit_the_start(text);
                        panel.forceActiveFocus();
                    }

                    Keys.onReturnPressed: (event) => {
                        close_the_box();
                        event.accepted = true;
                    }
                    Keys.onEnterPressed: (event) => {
                        close_the_box();
                        event.accepted = true;
                    }
                    onEditingFinished: close_the_box()
                    onActiveFocusChanged: {
                        if (activeFocus) {
                            the_close_has_landed = false;
                            selectAll();
                        } else {
                            follow_the_start();
                        }
                    }
                    ToolTip.text: backend.timeView.startTip
                    ToolTip.visible: theStartHover.hovered
                    HoverHandler {
                        id: theStartHover
                    }
                    Component.onCompleted: {
                        text = backend.timeView.startText;
                        backend.register_named(objectName, theStart);
                    }
                    Connections {
                        target: backend.timeView
                        function onRange_changed() {
                            theStart.follow_the_start();
                        }
                    }
                }

                TextField {
                    id: theFrame
                    objectName: "mmdm_time_view_frame"
                    width: 80
                    horizontalAlignment: TextInput.AlignRight
                    validator: IntValidator {
                    }
                    property bool the_close_has_landed: false

                    function follow_the_frame() {
                        if (!activeFocus && text !== backend.timeView.frameText)
                            text = backend.timeView.frameText;
                    }

                    function close_the_box() {
                        if (the_close_has_landed)
                            return;
                        the_close_has_landed = true;
                        backend.timeView.submit_the_frame(text);
                        panel.forceActiveFocus();
                    }

                    Keys.onReturnPressed: (event) => {
                        close_the_box();
                        event.accepted = true;
                    }
                    Keys.onEnterPressed: (event) => {
                        close_the_box();
                        event.accepted = true;
                    }
                    onEditingFinished: close_the_box()
                    onActiveFocusChanged: {
                        if (activeFocus) {
                            the_close_has_landed = false;
                            selectAll();
                        } else {
                            follow_the_frame();
                        }
                    }
                    Component.onCompleted: {
                        text = backend.timeView.frameText;
                        backend.register_named(objectName, theFrame);
                    }
                    Connections {
                        target: backend.timeView
                        function onFrame_changed() {
                            theFrame.follow_the_frame();
                        }
                    }
                }

                Label {
                    objectName: "mmdm_time_view_range"
                    width: Math.min(implicitWidth, 200)
                    height: thePlay.height
                    verticalAlignment: Text.AlignVCenter
                    text: backend.timeView.rangeText
                    color: backend.colorWindowText
                    elide: Text.ElideRight
                }

                Label {
                    objectName: "mmdm_time_view_time"
                    width: Math.min(implicitWidth, 170)
                    height: thePlay.height
                    verticalAlignment: Text.AlignVCenter
                    text: backend.timeView.timeText
                    color: backend.colorWindowText
                    elide: Text.ElideRight
                }
            }

            Row {
                id: theFilters
                Layout.preferredWidth: implicitWidth
                spacing: 6

                ButtonGroup {
                    id: theFilterGroup
                    exclusive: true
                }

                //   The three filters are one control in three states, so its look stands here once and every state is
                //   painted from the same pair of roles: the checked fill with the ink the platform puts on it, and the
                //   canvas with its hairline for a row that is not the chosen one.
                Repeater {
                    model: [
                        {
                            filter: "selected",
                            name: "mmdm_time_view_filter",
                            label: backend.timeView.filterSelectedLabel
                        },
                        {
                            filter: "with_keys",
                            name: "mmdm_time_view_filter_with_keys",
                            label: backend.timeView.filterKeysLabel
                        },
                        {
                            filter: "all",
                            name: "mmdm_time_view_filter_all",
                            label: backend.timeView.filterAllLabel
                        }
                    ]

                    delegate: Button {
                        id: theFilter
                        required property var modelData

                        objectName: theFilter.modelData.name
                        text: theFilter.modelData.label
                        checkable: true
                        ButtonGroup.group: theFilterGroup
                        onClicked: backend.timeView.choose_the_filter(theFilter.modelData.filter)
                        Component.onCompleted: backend.register_named(theFilter.objectName, theFilter)

                        Binding {
                            target: theFilter
                            property: "checked"
                            value: backend.timeView.filterName === theFilter.modelData.filter
                            restoreMode: Binding.RestoreBindingOrValue
                        }

                        background: Rectangle {
                            implicitWidth: 80
                            implicitHeight: 24
                            radius: 2
                            color: theFilter.checked ? backend.colorCheckFill : backend.colorBase
                            border.width: theFilter.checked ? 0 : 1
                            border.color: backend.colorButton
                        }

                        contentItem: Text {
                            text: theFilter.text
                            font: theFilter.font
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            color: theFilter.checked ? backend.colorCheckText : backend.colorText
                        }
                    }
                }
            }
        }

        Rectangle {
            id: theGrid
            objectName: "mmdm_time_view_grid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: backend.colorWindow
            clip: true
            Component.onCompleted: {
                backend.register_named("mmdm_time_view_grid", theGrid)
                backend.timeView.set_the_grid_extent(width, height)
            }
            onWidthChanged: backend.timeView.set_the_grid_extent(width, height)
            onHeightChanged: backend.timeView.set_the_grid_extent(width, height)

            Rectangle {
                x: backend.timeView.labelWidth
                y: backend.timeView.rulerHeight
                width: Math.max(0, theGrid.width - backend.timeView.labelWidth)
                height: Math.max(0, theGrid.height - backend.timeView.rulerHeight)
                color: backend.colorBase
            }

            Rectangle {
                x: backend.timeView.labelWidth - 1
                y: 0
                width: 1
                height: theGrid.height
                color: backend.colorMid
            }

            MouseArea {
                id: thePointer
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton
                onPressed: (mouse) => {
                    panel.forceActiveFocus();
                    backend.timeView.press_the_grid(mouse.x, mouse.y, mouse.modifiers);
                }
                onPositionChanged: (mouse) => {
                    if (pressed)
                        backend.timeView.drag_the_grid(mouse.x, mouse.y);
                }
                onReleased: (mouse) => backend.timeView.release_the_grid(mouse.x, mouse.y)
                onWheel: function (wheel) {
                    const notches = wheel.angleDelta.y / 120;
                    backend.timeView.wheel_the_grid(notches,
                                                    (wheel.modifiers & Qt.ControlModifier) !== 0,
                                                    (wheel.modifiers & Qt.ShiftModifier) !== 0);
                    wheel.accepted = true;
                }
            }

            Canvas {
                id: theRuler
                width: theGrid.width
                height: backend.timeView.rulerHeight

                property int theZoom: backend.timeView.zoom
                property int theScrollFrame: backend.timeView.scrollFrame
                property int theStart: backend.timeView.startFrame
                property int theEnd: backend.timeView.endFrame
                property int theStep: backend.timeView.rulerStep
                property int theLabelWidth: backend.timeView.labelWidth

                onTheZoomChanged: requestPaint()
                onTheScrollFrameChanged: requestPaint()
                onTheStartChanged: requestPaint()
                onTheEndChanged: requestPaint()
                onTheStepChanged: requestPaint()
                onWidthChanged: requestPaint()

                onPaint: {
                    const ctx = getContext("2d");
                    ctx.reset();
                    ctx.clearRect(0, 0, width, height);
                    const labelWidth = theLabelWidth;
                    const step = theStep;
                    const zoom = theZoom;
                    const scrollFrame = theScrollFrame;
                    const columns = Math.max(0, Math.floor((width - labelWidth) / zoom));
                    const first = scrollFrame + (scrollFrame % step === 0 ? 0 : step - scrollFrame % step);
                    const last = scrollFrame + columns;
                    ctx.textBaseline = "middle";
                    ctx.lineWidth = 1;
                    ctx.strokeStyle = backend.colorWindowText;
                    ctx.fillStyle = backend.colorWindowText;
                    for (let frame = first; frame <= last + step; frame += step) {
                        if (frame < theStart || frame > theEnd)
                            continue;
                        const x = labelWidth + (frame - scrollFrame) * zoom;
                        if (x < labelWidth)
                            continue;
                        ctx.beginPath();
                        ctx.moveTo(x + 0.5, 0);
                        ctx.lineTo(x + 0.5, height);
                        ctx.stroke();
                        ctx.fillText(String(frame), x + 2, height / 2);
                    }
                    ctx.strokeStyle = backend.colorMid;
                    ctx.beginPath();
                    ctx.moveTo(labelWidth - 0.5, 0);
                    ctx.lineTo(labelWidth - 0.5, height);
                    ctx.stroke();
                }
            }

            //   The playhead is one line drawn once and the rows stand over it: a row's ground is opaque on the rows that
            //   take the band, so a row paints the line again over that ground and before its own keys. What this
            //   rectangle still covers is the ruler and the room under the last row.
            Rectangle {
                x: backend.timeView.lineX - width / 2
                y: 0
                width: 2
                height: theGrid.height
                visible: backend.timeView.lineX >= backend.timeView.labelWidth && backend.timeView.lineX <= theGrid.width
                color: backend.colorHighlight
            }

            ListView {
                id: theRows
                objectName: "mmdm_time_view_rows"
                y: backend.timeView.rulerHeight
                width: theGrid.width
                height: Math.max(0, theGrid.height - backend.timeView.rulerHeight)
                clip: true
                interactive: false
                cacheBuffer: 0
                //   This list holds one page of the rows, as many as the grid takes from the scroll row on, so it never
                //   scrolls: the row at the top is the page's first row, and the time view's own row math stays the only
                //   place a pixel is turned back into a row or a frame.
                model: backend.timeView.rowsModel
                delegate: TimeRow {
                    theName: model.name
                    theKeyFrames: model.keyFrames
                    theMarked: model.marked
                    theMain: model.main
                    theAggregate: model.aggregate
                    theSelectedFrames: model.selectedKeyFrames
                }
            }

            Rectangle {
                id: theBand
                visible: backend.timeView.bandActive
                x: backend.timeView.bandRect.x
                y: backend.timeView.bandRect.y
                width: backend.timeView.bandRect.width
                height: backend.timeView.bandRect.height
                color: Qt.rgba(backend.colorHighlight.r, backend.colorHighlight.g, backend.colorHighlight.b, 0.15)
                border.width: 1
                border.color: backend.colorHighlight
            }

            //   The two bars answer the view and never write it: a drag hands the view where the handle stands and the
            //   view's own display call is what moves the rows and the columns. They lie over the grid, so a page that
            //   fits loses no room to them.
            TimeScrollBar {
                id: theRowBar
                objectName: "mmdm_time_view_vscroll"
                vertical: true
                x: theGrid.width - width
                y: backend.timeView.rulerHeight
                width: panel.theBarWidth
                height: Math.max(0, theGrid.height - backend.timeView.rulerHeight - width)
                start: backend.timeView.rowBarPosition
                handleSize: backend.timeView.rowBarSize
                onSlid: (position) => backend.timeView.slide_to_row(position)
                Component.onCompleted: backend.register_named("mmdm_time_view_vscroll", theRowBar)
            }

            TimeScrollBar {
                id: theFrameBar
                objectName: "mmdm_time_view_hscroll"
                vertical: false
                x: backend.timeView.labelWidth
                y: theGrid.height - height
                width: Math.max(0, theGrid.width - backend.timeView.labelWidth - panel.theBarWidth)
                height: panel.theBarWidth
                start: backend.timeView.frameBarPosition
                handleSize: backend.timeView.frameBarSize
                onSlid: (position) => backend.timeView.slide_to_frame(position)
                Component.onCompleted: backend.register_named("mmdm_time_view_hscroll", theFrameBar)
            }
        }

        Label {
            id: theData
            objectName: "mmdm_time_view_data"
            text: backend.timeView.dataText
            color: backend.colorWindowText
            ToolTip.text: backend.timeView.dataCountsText
            ToolTip.visible: theDataHover.hovered
            HoverHandler {
                id: theDataHover
            }
        }
    }
}
