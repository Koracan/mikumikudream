#define MMDM_LABEL(X) \
    X(Optional, std::string_view, label, "what this checkpoint is called in the history; left out means 'checkpoint'. The scope close names it after the last call in the scope that wrote the edit data")

MMDM_CALL(push_checkpoint, CheckpointReport, MMDM_LABEL)
MMDM_CALL(undo, StepReport, MMDM_EMPTY)
MMDM_CALL(redo, StepReport, MMDM_EMPTY)

#undef MMDM_LABEL
