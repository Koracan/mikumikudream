import QtQuick
import QtQuick.Controls

MenuBar {
    id: bar
    objectName: "mmdm_menubar"
    Component.onCompleted: backend.register_named("mmdm_menubar", bar)

    //   The File menu is this file's own rows: each of them is an Action, so a criterion finds it by its object name and
    //   triggers it, and the one translation pass fills its words. The six that run a command of the data root are off
    //   while that module is not there; a disabled Action's trigger is not evaluated at all.
    Menu {
        id: fileMenu
        objectName: "mmdm_menu_file"
        Component.onCompleted: backend.register_named("mmdm_menu_file", fileMenu)
        delegate: ShellMenuRow {
        }

        ShellAction {
            objectName: "mmdm_action_new_project"
            onTriggered: backend.newProject()
        }

        ShellAction {
            objectName: "mmdm_action_import_pmx"
            enabled: backend.commandsReady
            onTriggered: commands.import_model()
        }

        ShellAction {
            objectName: "mmdm_action_import_vmd"
            enabled: backend.commandsReady
            onTriggered: commands.import_motion()
        }

        ShellAction {
            objectName: "mmdm_action_open_project"
            enabled: backend.commandsReady
            onTriggered: commands.open_project()
        }

        ShellAction {
            objectName: "mmdm_action_save_project"
            enabled: backend.commandsReady
            onTriggered: commands.save_project()
        }

        ShellAction {
            objectName: "mmdm_action_export_baked_vmd"
            enabled: backend.commandsReady
            onTriggered: commands.export_baked_vmd()
        }

        MenuSeparator {
        }

        ShellAction {
            objectName: "mmdm_action_quit"
            enabled: backend.commandsReady
            onTriggered: backend.quit()
        }
    }

    //   The Edit menu is this file's own rows as well: undo and redo are greyed while the history holds nothing to move,
    //   and the start-frame row runs the data root's dialog command as the File rows do.
    Menu {
        id: editMenu
        objectName: "mmdm_menu_edit"
        Component.onCompleted: backend.register_named("mmdm_menu_edit", editMenu)
        delegate: ShellMenuRow {
        }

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
            enabled: backend.propertiesPanel.externalParentRow
            reason: backend.propertiesPanel.externalParentRowProblem
            onTriggered: commands.external_parent()
        }

        ShellAction {
            objectName: "mmdm_action_copy_keys"
            enabled: backend.commandsReady
            onTriggered: commands.copy_keys()
        }

        ShellAction {
            objectName: "mmdm_action_cut_keys"
            enabled: backend.commandsReady
            onTriggered: commands.cut_keys()
        }

        ShellAction {
            objectName: "mmdm_action_paste_keys"
            enabled: backend.commandsReady
            onTriggered: commands.paste_keys()
        }

        ShellAction {
            objectName: "mmdm_action_paste_keys_relatively"
            enabled: backend.commandsReady
            onTriggered: commands.paste_keys_relatively()
        }

        ShellAction {
            objectName: "mmdm_action_select_all_keys"
            onTriggered: backend.select_all_keys()
        }

        ShellAction {
            objectName: "mmdm_action_edit_start_frame"
            enabled: backend.commandsReady
            onTriggered: commands.set_start_frame()
        }

        MenuSeparator {
        }

        //   The physics configuration's box: it keeps no value of its own, so this row only opens it.
        ShellAction {
            objectName: "mmdm_action_physics_config"
            enabled: backend.commandsReady
            onTriggered: commands.physics_config()
        }
    }

    //   The View menu is this file's own rows too. A row that holds a cell starts checked from that cell and hands the
    //   tick it now carries - the state the click asks for - to the window's own method; the two previews are one
    //   exclusive group, so the row already chosen cannot be clicked off what it chooses.
    Menu {
        id: viewMenu
        objectName: "mmdm_menu_view"
        Component.onCompleted: backend.register_named("mmdm_menu_view", viewMenu)
        delegate: ShellMenuRow {
        }

        ActionGroup {
            id: thePreviewGroup
            exclusive: true
        }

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
            objectName: "mmdm_action_view_reset_physics"
            onTriggered: backend.resetPhysics()
        }

        MenuSeparator {
        }

        ShellAction {
            objectName: "mmdm_action_play_pause"
            checkable: true
            checked: backend.playing
            onTriggered: backend.setPlaying(checked)
        }

        ShellAction {
            objectName: "mmdm_action_view_bones"
            checkable: true
            checked: backend.bonesVisible
            onTriggered: backend.setDisplay("bones", checked)
        }

        MenuSeparator {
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

        ShellAction {
            objectName: "mmdm_action_view_console"
            checkable: true
            checked: backend.consoleVisible
            onTriggered: backend.setPanel("console", checked)
        }
    }

    Menu {
        id: helpMenu
        objectName: "mmdm_menu_help"
        Component.onCompleted: backend.register_named("mmdm_menu_help", helpMenu)
        delegate: ShellMenuRow {
        }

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
