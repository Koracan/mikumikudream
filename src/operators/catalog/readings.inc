MMDM_CALL(state, StateReport, MMDM_EMPTY)
MMDM_CALL(selection, NoReport, MMDM_EMPTY)
MMDM_CALL(history, NoReport, MMDM_EMPTY)
MMDM_CALL(config, NoReport, MMDM_EMPTY)
MMDM_CALL(candidate_pose, NoReport, MMDM_EMPTY)

#define MMDM_PHASES_FIELDS(X) \
    X(Optional, long long, samples, "how many of each phase's latest durations to answer, oldest first (the ledger caps them; left out answers none)")
MMDM_CALL(_phases, NoReport, MMDM_PHASES_FIELDS)
#undef MMDM_PHASES_FIELDS

MMDM_CALL(_appearance, NoReport, MMDM_EMPTY)

#define MMDM_EVIDENCE_FIELDS(X) \
    X(Optional, std::string_view, model, "which model this call is about, by the identity the readings report (#3); left out means the model the selection stands on")
MMDM_CALL(evidence, NoReport, MMDM_EVIDENCE_FIELDS)
#undef MMDM_EVIDENCE_FIELDS

MMDM_CALL(row_model, NoReport, MMDM_EMPTY)

#define MMDM_DIGEST_FIELDS(X) \
    X(Required, std::string_view, scope, digest_scope_help(), digest_scope_names()) \
    X(Optional, long long, frame, "the frame this digest is about, as a whole number, or left out for the frame this session stands on. It is a pin: a frame this session does not stand on is refused by name (a digest is always the digest of the bytes this session is on)") \
    X(Optional, long long, start_frame, "the start frame this digest is about, as a whole number, or left out for this session's own start frame. It is a pin: a different one is refused by name (a frame's world is replayed from the start frame, so the two are not the same bytes)") \
    X(Optional, std::string_view, preview, "the preview this digest is about, spelled the way this session spells it, or left out for the preview this session is in. It is a pin: the other one is refused by name (the two advance the world differently, so the bytes behind the digest differ)", digest_preview_values())
MMDM_CALL(digest, NoReport, MMDM_DIGEST_FIELDS)
#undef MMDM_DIGEST_FIELDS

MMDM_CALL(timeline, NoReport, MMDM_EMPTY)

MMDM_CALL(_derived_store, NoReport, MMDM_EMPTY)

#define MMDM_DERIVED_STORE_BUDGET_FIELDS(X) \
    X(Required, long long, bytes, "the cap in bytes, a positive whole number; 0 and negative are refused by name")
MMDM_CALL(_derived_store_budget, NoReport, MMDM_DERIVED_STORE_BUDGET_FIELDS)
#undef MMDM_DERIVED_STORE_BUDGET_FIELDS

MMDM_CALL(_world_diagnostics, NoReport, MMDM_EMPTY)
MMDM_CALL(_fail_on_purpose, NoReport, MMDM_EMPTY)
MMDM_CALL(reset_physics, NoReport, MMDM_EMPTY)

#define MMDM_SET_FRAME_FIELDS(X) \
    X(Required, long long, frame, "the frame to scrub to, as a whole number; a frame before the start frame is refused by name rather than clamped, while a frame past the last key is a legal frame")
MMDM_CALL(set_frame, FrameMoveReport, MMDM_SET_FRAME_FIELDS)
#undef MMDM_SET_FRAME_FIELDS

#define MMDM_STEP_FRAME_FIELDS(X) \
    X(Required, long long, frames, "how many frames to move the cursor by, as a whole number (negative moves back); a step back past the start frame is clamped to it and says so, and zero is refused by name")
MMDM_CALL(step_frame, FrameStepReport, MMDM_STEP_FRAME_FIELDS)
#undef MMDM_STEP_FRAME_FIELDS

#define MMDM_SET_START_FRAME_FIELDS(X) \
    X(Required, long long, frame, "the frame this session begins at, as a whole number from 0 to the largest frame number (a frame outside that range is refused rather than clamped)")
MMDM_CALL(set_start_frame, StartFrameReport, MMDM_SET_START_FRAME_FIELDS)
#undef MMDM_SET_START_FRAME_FIELDS

MMDM_CALL(_display_switches, NoReport, MMDM_EMPTY)
MMDM_CALL(_panel_switches, NoReport, MMDM_EMPTY)
MMDM_CALL(playback, NoReport, MMDM_EMPTY)
