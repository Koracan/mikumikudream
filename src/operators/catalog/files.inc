#define MMDM_NEW_PROJECT_FIELDS(X) \
    X(Optional, double, camera_aspect, "the width over height the scene camera of the new edit data is laid out by; it has to be greater than 0, and a number that is not a width over height is refused by name")

#define MMDM_OPEN_PROJECT_FIELDS(X) \
    X(Required, std::string_view, path, "the project file to open as the session")

#define MMDM_OPEN_MOTION_FIELDS(X) \
    X(Required, std::string_view, path, "the VMD whose bone, morph and IK keys land on the model this scene is on; the camera keys it carries are left out, and the answer names how many")

#define MMDM_OPEN_CAMERA_FIELDS(X) \
    X(Required, std::string_view, path, "the VMD whose camera track this scene takes; the file's bone and morph keys are left out, and the answer names how many of each")

#define MMDM_ADD_MODEL_FIELDS(X) \
    X(Required, std::string_view, path, "the model file this call appends (a .pmx); a file that cannot be read is refused by name and the scene is left as it was")

#define MMDM_DELETE_MODEL_FIELDS(X) \
    X(Optional, std::string_view, model, "which model this call takes out, by the identity the readings report (#3); left out means the model the selection stands on. A position is not an identity, so a number without the #, or one no model of this scene carries, is refused by name")

#define MMDM_MOVE_MODEL_FIELDS(X) \
    X(Required, std::string_view, identity, "the model to move, by the identity the readings report (#3): a position is not an identity, so a number without the #, or one no model of this scene carries, is refused by name") \
    X(Required, long long, to, "the position in the scene's order that model moves to, as a whole number (0 is the first); a position this scene does not have, and the one the model already stands on, are refused by name")

#define MMDM_SAVE_PROJECT_FIELDS(X) \
    X(Required, std::string_view, path, "where to write the project file. The file extension is just for decoration; depending on the encoding, it's recommended to use .mmdm or .mmdm.json") \
    X(Optional, std::string_view, encoding, "which of the two encodings to write: binary is the compressed one, text is the indented one the same document is written in under the same format number", project_encoding_choices())

#define MMDM_EXPORT_CAMERA_FIELDS(X) \
    X(Required, std::string_view, path, "where to write the scene's camera track as a VMD")

#define MMDM_EXPORT_PROGRESS_FIELDS(X) \
    X(Optional, bool, wait, "false = read where the export stands right now; true = block until that export has finished, then answer with its final record. With no export started in this run it is refused by name")

#define MMDM_GENERATE_FIXTURES_FIELDS(X) \
    X(Required, std::string_view, output_dir, "directory to write the samples into (created if it does not exist)") \
    X(Optional, std::string_view, spec_dir, "directory of .spec files (default: <exe dir>/assets/specs, next to the executable)")

#define MMDM_JSON_ECHO_FIELDS(X) \
    X(Required, std::string_view, hex, "the text as its bytes spelled in hex digits, two per byte and no separators (any case); spelling the bytes is how a case carries a text that is not valid UTF-8, which the reader refuses like any other text it will not take")

#define MMDM_EXPORT_BAKED_FIELDS(X) \
    X(Optional, Texts, models, "the models this call bakes, each by the identity the readings report (#3); left out means the model the selection stands on, so one path is then the only length that fits") \
    X(Required, Texts, paths, "where to write each baked product, one per model in the same order") \
    X(Optional, std::string_view, format, "which file format to write for every product: vmd writes the baked keyframes as a VMD, alembic writes the baked model as one per-material poly mesh cache per model in an .abc (0.08 meters per MMD unit) with a .mtl and its textures beside it; left out means vmd", export_baked_format_choices()) \
    X(Optional, long long, first_frame, "the first frame every product carries, as a whole number no earlier than this session's start frame; left out means the start frame itself. A frame before the start frame is refused by name") \
    X(Optional, long long, last_frame, "the last frame every product carries, as a whole number no earlier than first_frame; left out means the largest frame any key reaches. A frame past that one is a normal frame with no key, and a frame before first_frame is refused by name. The world's values come from playing the session's start frame through last_frame, so the write window changes which frames are written, never where their values come from") \
    X(Optional, bool, include_physics, "true = every product carries the keys of the physics bones (the host bones of dynamic rigid bodies); false = bake without physics and leave every physics bone's track out; left out means true. With physics off, true still writes those keys")

MMDM_CALL(export_progress, MMDM_EXPORT_PROGRESS_FIELDS)
MMDM_CALL(cancel_export, MMDM_EMPTY)
MMDM_CALL(export_baked_motion, MMDM_EXPORT_BAKED_FIELDS)
MMDM_CALL(new_project, MMDM_NEW_PROJECT_FIELDS)
MMDM_CALL(open_project, MMDM_OPEN_PROJECT_FIELDS)
MMDM_CALL(open_motion, MMDM_OPEN_MOTION_FIELDS)
MMDM_CALL(open_camera, MMDM_OPEN_CAMERA_FIELDS)
MMDM_CALL(add_model, MMDM_ADD_MODEL_FIELDS)
MMDM_CALL(delete_model, MMDM_DELETE_MODEL_FIELDS)
MMDM_CALL(move_model, MMDM_MOVE_MODEL_FIELDS)
MMDM_CALL(save_project, MMDM_SAVE_PROJECT_FIELDS)
MMDM_CALL(export_camera, MMDM_EXPORT_CAMERA_FIELDS)
MMDM_CALL(_generate_fixtures, MMDM_GENERATE_FIXTURES_FIELDS)
MMDM_CALL(_json_echo, MMDM_JSON_ECHO_FIELDS)

#undef MMDM_NEW_PROJECT_FIELDS
#undef MMDM_OPEN_PROJECT_FIELDS
#undef MMDM_OPEN_MOTION_FIELDS
#undef MMDM_OPEN_CAMERA_FIELDS
#undef MMDM_ADD_MODEL_FIELDS
#undef MMDM_DELETE_MODEL_FIELDS
#undef MMDM_MOVE_MODEL_FIELDS
#undef MMDM_SAVE_PROJECT_FIELDS
#undef MMDM_EXPORT_CAMERA_FIELDS
#undef MMDM_EXPORT_PROGRESS_FIELDS
#undef MMDM_GENERATE_FIXTURES_FIELDS
#undef MMDM_JSON_ECHO_FIELDS
#undef MMDM_EXPORT_BAKED_FIELDS
