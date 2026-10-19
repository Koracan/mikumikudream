#pragma once

#include <string>
#include <vector>

namespace mmdm {

enum class SessionCellWhen {
    Always,
    WithTheSession,
    WhenEvidenceIsNamed,
    WhenAppearanceIsNamed,
    WhenDigestIsNamed,
    WhenTheDigestIsAboutAFrame,
};

enum class SessionCell {
    Surface, HasSession,
    HasModel, HasMotion, ModelPath, MotionPath, ModelName,
    Frame, WorldFrame, StartFrame, EndFrame,
    UndoDepth, UndoCursor, SelectedBone, SelectedBoneName, Bones, AccountLines,
    FromProject, ProjectPath, Profile, Substeps, StepSeconds, Physics, Preview, Dirty,
    ProductBytes, ProductSha256,
    UploadIdentity, UploadBatchSha256, UploadFrame, UploadVertices, UploadIndices,
    DigestScope, DigestValue, DigestFrame,
};

struct SessionCellDecl {
    SessionCell cell;
    const char* name;
    SessionCellWhen when;
};
const std::vector<SessionCellDecl>& session_state_cells();

constexpr const char* kPreviewExport = "export";
constexpr const char* kPreviewRealTime = "real-time";

struct SessionStateCells {
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;
    std::string motion_path;
    std::string model_name;
    long long frame = -1;
    long long world_frame = -1;
    long long start_frame = 0;
    long long end_frame = 0;
    long long undo_depth = 0;
    long long undo_cursor = 0;
    long long selected_bone = -1;
    std::string selected_bone_name;
    long long bones = 0;
    long long account_lines = 0;
    bool from_project = false;
    std::string project_path;
    std::string profile;
    long long substeps = 0;
    double step_seconds = 0.0;
    bool physics = false;
    std::string preview;
    bool dirty = false;
};

struct SessionEvidence {
    long long product_bytes = 0;
    std::string product_sha256;
};

struct SessionAppearance {
    std::string identity;
    std::string batch_sha256;
    long long frame = 0;
    long long vertices = 0;
    long long indices = 0;
};

struct SessionDigest {
    std::string scope;
    std::string value;
    long long frame = -1;
};

struct SessionState {
    std::string surface;
    bool has_session = false;
    const SessionStateCells* cells = nullptr;
    const SessionEvidence* evidence = nullptr;
    const SessionAppearance* appearance = nullptr;
    const SessionDigest* digest = nullptr;
};

std::string session_state_text(const SessionState& state);

}
