#define MMDM_CANVAS(X) \
    X(Optional, long long, width, width_parameter_summary()) \
    X(Optional, long long, height, height_parameter_summary())

#define MMDM_SET_PREVIEW(X) \
    X(Required, std::string_view, name, \
      "which preview this session is in: export (bit-for-bit reproducible) or real-time (keeps going and is not" \
      " reproducible); a name outside the two is" \
      " refused by name instead of guessed", \
      preview_choices())

#define MMDM_SET_RENDER_DEVICE(X) \
    X(Required, std::string_view, device, render_device_parameter_help(), render_device_choices())

#define MMDM_ATTACH_VIEW(X) \
    X(Required, bool, attached, \
      "true = the viewport looks through the scene camera's framing of this frame and the mouse gestures write it," \
      " false = it goes back to the editor camera seated on that same framing; it is the state the call asks for," \
      " never a turn")

#define MMDM_MOVE_VIEW(X) \
    MMDM_CANVAS(X) \
    X(Required, std::string_view, gesture, \
      "which navigation this is (the values cell lists the three); the pixel delta belongs to orbit and to pan and" \
      " the wheel notches belong to zoom", \
      editor_camera_gesture_choices()) \
    X(Optional, double, dx, \
      "the horizontal pixel delta of an orbit or a pan (those two gestures only: it is refused by name for zoom)") \
    X(Optional, double, dy, \
      "the vertical pixel delta of an orbit or a pan (those two gestures only: it is refused by name for zoom)") \
    X(Optional, long long, steps, \
      "the wheel notch count of a zoom (that gesture only, and it may be negative: down scrolled = further away;" \
      " it is refused by name for orbit and pan)")

#define MMDM_PLAY_PAUSE(X) \
    X(Required, bool, playing, \
      "true = the playback runs, false = it stands still; it is the state the call asks for, never a turn")

#define MMDM_SELECT_BONE(X) \
    X(Required, long long, index, "the bone index to select, as a whole number (0 is the first bone in the model)") \
    X(Optional, std::string_view, model, \
      "which model the bone belongs to, by the identity the readings report (#3); left out means the model the" \
      " selection stands on. A position is not an identity, so a number without the #, or one no model of this" \
      " scene carries, is refused by name")

#define MMDM_SELECT_KEY(X) \
    X(Required, std::string_view, row, key_row_parameter_help()) \
    X(Required, long long, frame, \
      "the frame the key stands on, as a whole number; the row has to have a key on exactly that frame. The number" \
      " says which key this is, not where the cursor goes") \
    X(Optional, std::string_view, mode, \
      "how this one key changes the key set: replace clears the set and selects this key, add puts it into the set" \
      " (an existing copy moves to the main place and is not doubled), remove takes it out. The default is replace", \
      select_mode_choices())

#define MMDM_SELECT_KEYS(X) \
    X(Required, std::string_view, row, key_row_parameter_help()) \
    X(Required, long long, first_frame, \
      "the frame the window begins at, as a whole number: a key of the row on exactly that frame is in the block") \
    X(Optional, long long, last_frame, \
      "the frame the window ends at, inclusive, and never earlier than first_frame; left out means every frame from" \
      " first_frame on, so a window that runs to the row's last key names this and nothing else") \
    X(Optional, std::string_view, mode, \
      "how this block changes the key set: replace clears the set and selects the block, add puts it into the set" \
      " (keys already held move to the main place and are not doubled), remove takes them out. The default is" \
      " replace", \
      select_mode_choices())

#define MMDM_SELECT_ROW(X) \
    X(Required, std::string_view, row, row_selection_parameter_help()) \
    X(Optional, std::string_view, mode, \
      "how this click changes the selection: replace clears the set and selects this one, add puts it into the set" \
      " (the last one clicked becomes the main selection), remove takes it out. The default is replace", \
      select_mode_choices())

#define MMDM_SWITCH_PANEL(X) \
    X(Required, std::string_view, panel, \
      "which panel this is about (the values cell lists the cells a panel can be)", panel_choices()) \
    X(Required, bool, on, \
      "true = show that panel, false = hide it - the target, not a change: asking for the state it already has is" \
      " not an error")

#define MMDM_RENDER_DISPLAY(X) \
    X(Optional, bool, gizmo, \
      "true = draw the handles over the selected bone, false = leave them out, and not naming it leaves the switch" \
      " as it is; name at least one of the four") \
    X(Optional, bool, grid, \
      "true = draw the world grid, false = leave it out, and not naming it leaves the switch as it is; name at" \
      " least one of the four") \
    X(Optional, bool, axes, \
      "true = draw the three world axes (red x, green y, blue z), false = leave them out, and not naming it leaves" \
      " the switch as it is; name at least one of the four") \
    X(Optional, bool, overlay, \
      "true = draw the overlay layer: a marker per bone of the selected model and the scene camera's gizmo; false =" \
      " leave it out (it is false unless named), and not naming it leaves the switch as it is; the gpu renderer" \
      " draws it, the cpu renderer refuses it by name")

#define MMDM_PICK(X) \
    MMDM_CANVAS(X) \
    X(Required, double, x, \
      "the x coordinate of the viewport pixel to ask about, in the viewport widget's own pixels (origin at the top" \
      " left, the same pair the click itself reports)") \
    X(Required, double, y, \
      "the y coordinate of the viewport pixel to ask about, in the viewport widget's own pixels (origin at the top" \
      " left, y downwards)") \
    X(Optional, std::string_view, model, \
      "which model this call is about, by the identity the readings report (#3); left out (or None) means the model" \
      " the selection stands on. A position is not an identity, and a name no model of this scene carries is refused" \
      " by name")

#define MMDM_RENDER_FRAME(X) \
    X(Required, std::string_view, output, "where the PNG is written (an empty path writes nothing)") \
    MMDM_CANVAS(X) \
    X(Optional, std::string_view, device, \
      "the renderer this run draws with, one of the values cell (the renderer table this build carries); without it" \
      " this call draws with the session's current renderer, and an override applies to this call only", \
      render_frame_device_choices()) \
    X(Optional, bool, part_colours, \
      "true = paint every material segment in the colour of its vertex-side group, and answer the table of group," \
      " material name and colour the picture was drawn in; only the gpu renderer draws it, the cpu raster draws one" \
      " neutral grey and refuses this cell by name")

#define MMDM_PIXEL_OF(X) \
    MMDM_CANVAS(X) \
    X(Required, long long, bone, "which bone, by the index the session's own bone list gives it")

#define MMDM_DUMP_BONES(X) \
    X(Optional, std::string_view, model, \
      "the model this session stands on, as a pin: it only accepts a value that is that model, and a value that is" \
      " not is refused by name") \
    X(Required, std::string_view, output, \
      "output file (JSONL): the bones of the frame this session stands on") \
    X(Optional, std::string_view, format, dump_bones_format_help(), dump_bones_format_choices())

#define MMDM_BEAT(X) \
    MMDM_CANVAS(X) \
    X(Optional, std::string_view, held, \
      "the batch key the picture already holds: if it is the key this call would compute, the picture is already the" \
      " one this beat stands on, so nothing is assembled and the answer says assembled = false")

#define MMDM_POINTER_STEP(X) \
    X(Required, std::string_view, phase, "which phase of the pointer this is", view_pointer_phase_choices()) \
    X(Required, double, x, \
      "the pixel the pointer is at, horizontal, in the canvas's own logical pixels (origin at the top left)") \
    X(Required, double, y, "the pixel the pointer is at, vertical, y downwards") \
    MMDM_CANVAS(X) \
    X(Optional, std::string_view, button, \
      "which button this event is about (a move with no button held carries none)", view_pointer_button_choices()) \
    X(Optional, bool, held, "true = that button stays down during a move") \
    X(Optional, bool, ctrl, "true = the control key is held with this event") \
    X(Optional, bool, shift, "true = the shift key is held with this event") \
    X(Optional, bool, alt, "true = the alt key is held with this event")

#define MMDM_DRAG_KEY(X) \
    X(Required, std::string_view, key, "which key to type (the values cell lists the names): g and r open a drag on the" \
      " pixel the pointer last stood at, x, y and z cycle the running drag axis world, local and then free (shift" \
      " excludes that axis), digits, period, decimal, minus, plus and backspace type an exact number into the drag," \
      " return or enter confirms it, escape lets it go, and space plays", viewport_key_choices()) \
    X(Optional, double, x, \
      "the pixel the pointer last stood at, horizontal, or left out for a key that stands on none: space, escape" \
      " and return need no pixel, and g, r, x, y and z are refused by name without one") \
    X(Optional, double, y, "the pixel the pointer last stood at, vertical, beside x") \
    MMDM_CANVAS(X) \
    X(Optional, bool, ctrl, "true = the control key is held with this event") \
    X(Optional, bool, shift, "true = the shift key is held with this event") \
    X(Optional, bool, alt, "true = the alt key is held with this event")

MMDM_CALL(set_preview, PreviewReport, MMDM_SET_PREVIEW)
MMDM_CALL(set_render_device, DeviceReport, MMDM_SET_RENDER_DEVICE)
MMDM_CALL(attach_view, AttachmentReport, MMDM_ATTACH_VIEW)
MMDM_CALL(discard_candidate_pose, CandidateDiscardedReport, MMDM_EMPTY)
MMDM_CALL(_move_view, ViewMovementReport, MMDM_MOVE_VIEW)
MMDM_CALL(play_pause, PlaybackReport, MMDM_PLAY_PAUSE)
MMDM_CALL(_select_bone, RowSelectedReport, MMDM_SELECT_BONE)
MMDM_CALL(_select_key, KeySelectedReport, MMDM_SELECT_KEY)
MMDM_CALL(_select_keys, KeyBlockSelectedReport, MMDM_SELECT_KEYS)
MMDM_CALL(clear_key_selection, KeySelectionEmptiedReport, MMDM_EMPTY)
MMDM_CALL(_select_model, SelectionReport, MMDM_EMPTY)
MMDM_CALL(select_row, RowSelectedReport, MMDM_SELECT_ROW)
MMDM_CALL(switch_panel, PanelReport, MMDM_SWITCH_PANEL)
MMDM_CALL(render_display, DisplayReport, MMDM_RENDER_DISPLAY)
MMDM_CALL(pick, PickReport, MMDM_PICK)
MMDM_CALL(render_frame, RenderedFrameReport, MMDM_RENDER_FRAME)
MMDM_CALL(_pixel_of, PixelOfReport, MMDM_PIXEL_OF)
MMDM_CALL(properties, PropertiesReport, MMDM_EMPTY)
MMDM_CALL(_handles, HandlesReport, MMDM_CANVAS)
MMDM_CALL(_model_usage, ModelUsageReport, MMDM_EMPTY)
MMDM_CALL(dump_bones, BonesReport, MMDM_DUMP_BONES)
MMDM_CALL(beat, BeatReport, MMDM_BEAT)
MMDM_CALL(_pointer_step, PointerStepReport, MMDM_POINTER_STEP)
MMDM_CALL(_drag_key, DragKeyReport, MMDM_DRAG_KEY)

#undef MMDM_DRAG_KEY
#undef MMDM_POINTER_STEP
#undef MMDM_BEAT
#undef MMDM_DUMP_BONES
#undef MMDM_PIXEL_OF
#undef MMDM_RENDER_FRAME
#undef MMDM_PICK
#undef MMDM_RENDER_DISPLAY
#undef MMDM_SWITCH_PANEL
#undef MMDM_SELECT_ROW
#undef MMDM_SELECT_KEYS
#undef MMDM_SELECT_KEY
#undef MMDM_SELECT_BONE
#undef MMDM_PLAY_PAUSE
#undef MMDM_MOVE_VIEW
#undef MMDM_ATTACH_VIEW
#undef MMDM_SET_RENDER_DEVICE
#undef MMDM_SET_PREVIEW
#undef MMDM_CANVAS
