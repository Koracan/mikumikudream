#define MMDM_LABEL(X) \
    X(Optional, std::string_view, label, "what this checkpoint is called in the history; left out means 'checkpoint'")

MMDM_CALL(push_checkpoint, MMDM_LABEL)
MMDM_CALL(undo, MMDM_EMPTY)
MMDM_CALL(redo, MMDM_EMPTY)

#undef MMDM_LABEL
