import QtQuick
import QtQuick.Controls

MenuBar {
    id: bar
    objectName: "mmdm_menubar"
    Component.onCompleted: backend.register_named("mmdm_menubar", bar)

    ShellMenu {
        id: fileMenu
        objectName: "mmdm_menu_file"
        Component.onCompleted: backend.register_named("mmdm_menu_file", fileMenu)

        ShellAction {
            objectName: "mmdm_action_new_project"
            onTriggered: backend.newProject()
        }

        ShellAction {
            objectName: "mmdm_action_import_pmx"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_import_vmd"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_open_project"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_save_project"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_export_baked_motion"
            enabled: pythonConnected
        }

        MenuSeparator {
        }

        ShellAction {
            objectName: "mmdm_action_quit"
            onTriggered: backend.quit()
        }
    }

    ShellMenu {
        id: editMenu
        objectName: "mmdm_menu_edit"
        Component.onCompleted: backend.register_named("mmdm_menu_edit", editMenu)

        ShellAction {
            objectName: "mmdm_action_undo"
            enabled: backend.canUndo
            onTriggered: backend.undo()
        }

        ShellAction {
            objectName: "mmdm_action_redo"
            enabled: backend.canRedo
            onTriggered: backend.redo()
        }

        ShellAction {
            objectName: "mmdm_action_keypose"
            onTriggered: backend.keypose()
        }

        //   The external parent's dialog: one box binds, unbinds or takes this frame's record away, each as one write of
        //   its own. The row greys when the selection is no node a record can be indexed by, and the reason cell carries
        //   the reading's own sentence about why.
        ShellAction {
            objectName: "mmdm_action_external_parent"
            enabled: backend.propertiesPanel.externalParentRow && pythonConnected
            reason: backend.propertiesPanel.externalParentRowProblem
        }

        ShellAction {
            objectName: "mmdm_action_copy_keys"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_cut_keys"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_paste_keys"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_select_all_keys"
            enabled: pythonConnected
        }

        ShellAction {
            objectName: "mmdm_action_edit_start_frame"
            enabled: pythonConnected
        }

        MenuSeparator {
        }

        //   The physics configuration's box: it keeps no value of its own, so this row only opens it.
        ShellAction {
            objectName: "mmdm_action_physics_config"
            enabled: pythonConnected
        }
    }

    ShellMenu {
        id: viewMenu
        objectName: "mmdm_menu_view"
        Component.onCompleted: backend.register_named("mmdm_menu_view", viewMenu)

        ShellAction {
            objectName: "mmdm_action_view_viewport"
            checkable: true
            checked: backend.viewportVisible
            onTriggered: backend.setPanel("viewport", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_timeline"
            checkable: true
            checked: backend.timelineVisible
            onTriggered: backend.setPanel("timeline", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_structure"
            checkable: true
            checked: backend.structureVisible
            onTriggered: backend.setPanel("structure", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_properties"
            checkable: true
            checked: backend.propertiesVisible
            onTriggered: backend.setPanel("properties", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_attach"
            checkable: true
            checked: backend.attached
            onTriggered: backend.setAttached(checked)
        }

        MenuSeparator {
        }

        ShellAction {
            objectName: "mmdm_action_view_gizmo"
            checkable: true
            checked: backend.gizmoVisible
            onTriggered: backend.setDisplay("gizmo", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_grid"
            checkable: true
            checked: backend.gridVisible
            onTriggered: backend.setDisplay("grid", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_axes"
            checkable: true
            checked: backend.axesVisible
            onTriggered: backend.setDisplay("axes", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_overlay"
            checkable: true
            checked: backend.overlayVisible
            onTriggered: backend.setDisplay("overlay", checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_console"
            checkable: true
            checked: backend.consoleVisible
            onTriggered: backend.setPanel("console", checked)
        }
    }

    ShellMenu {
        id: playbackMenu
        objectName: "mmdm_menu_playback"
        Component.onCompleted: backend.register_named("mmdm_menu_playback", playbackMenu)

        ActionGroup {
            id: thePreviewGroup
            exclusive: true
        }

        ShellAction {
            objectName: "mmdm_action_play_pause"
            checkable: true
            checked: backend.playing
            onTriggered: backend.setPlaying(checked)
        }

        ShellAction {
            objectName: "mmdm_action_step_back_one"
            onTriggered: backend.stepFrame(-1)
        }

        ShellAction {
            objectName: "mmdm_action_step_forward_one"
            onTriggered: backend.stepFrame(1)
        }

        ShellAction {
            objectName: "mmdm_action_step_back_ten"
            onTriggered: backend.stepFrame(-10)
        }

        ShellAction {
            objectName: "mmdm_action_step_forward_ten"
            onTriggered: backend.stepFrame(10)
        }

        MenuSeparator {
        }

        ShellAction {
            objectName: "mmdm_action_view_physics"
            checkable: true
            checked: backend.physicsOn
            onTriggered: backend.setPhysics(checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_preview_export"
            checkable: true
            checked: backend.previewName === "export"
            ActionGroup.group: thePreviewGroup
            onTriggered: backend.setPreview("export")
        }

        ShellAction {
            objectName: "mmdm_action_view_preview_real_time"
            checkable: true
            checked: backend.previewName === "real-time"
            ActionGroup.group: thePreviewGroup
            onTriggered: backend.setPreview("real-time")
        }

        ShellAction {
            objectName: "mmdm_action_view_reset_physics"
            onTriggered: backend.resetPhysics()
        }
    }

    ShellMenu {
        id: helpMenu
        objectName: "mmdm_menu_help"
        Component.onCompleted: backend.register_named("mmdm_menu_help", helpMenu)

        ShellAction {
            objectName: "mmdm_action_help_usage"
            onTriggered: backend.helpUsage()
        }

        ShellAction {
            objectName: "mmdm_action_help_about"
            onTriggered: backend.helpAbout()
        }
    }
}
