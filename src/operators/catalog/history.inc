#define MMDM_LABEL(X) \
    X(Optional, std::string_view, label, "what this checkpoint is called in the history; left out means 'checkpoint'")

MMDM_CALL(push_checkpoint, NoReport, MMDM_LABEL)
MMDM_CALL(undo, NoReport, MMDM_EMPTY)
MMDM_CALL(redo, NoReport, MMDM_EMPTY)

#undef MMDM_LABEL
