#pragma once

#include "core/model_asset.h"
#include "io/data_sink.h"

#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace session {

enum class SessionCellWhen {
    Always,
    //   说的是当前那一份模型的几格（"有哪一份"、它的身份、路径、名字）：0 份模型的会话里这一档缺席
    //   （不是报一个越界的 0，也不是报第 0 份的数）。
    WhenTheCurrentModelIsNamed,
};

enum class SessionCell {
    Surface,
    HasModel,
    HasMotion,
    ModelPath,
    ModelName,
    //   会话站着的那一帧。
    Frame,
    StartFrame,
    MaxKeyFrame,
    UndoDepth,
    UndoCursor,
    //   值那一半与检查点那一半各自的身份：两者相等就是"手上的值就是游标站着的那个检查点"（不变量本身）。
    EditIdentity,
    HistoryCheckpointIdentity,
    SelectedBone,
    SelectedBoneName,
    //   当前模型就是选择里那一格：下标与它那一份 reference 是同一个事实的两读法。
    ModelIndex,
    //   当前模型的身份（#3 这种形式）：与下标是两件事，身份随实例走，下标随位置走。
    ModelIdentity,
    ModelReference,
    //   场景里有几份模型（与装载/追加读数的 instances 是同一个事实）。
    Instances,
    //   场景的模型，按位置序，每一份是位置、身份与名字：顺序是编辑数据，所以它自己是一格，不由下标反推。
    Models,
    //   整组选中的骨（身份 = 骨的名字，按点击顺序）：单值那一格是它的最后一根，也就是主选中。
    SelectedBones,
    //   整组选中的形态（身份 = 形态的名字）：与骨那一对同形，单值那一格是它的最后一条，也就是主选中。
    SelectedMorphs,
    SelectedMorph,
    //   选择此刻站在场景相机上：与骨那三格同一个选择，选中它时骨那一组是空的。
    SelectedCamera,
    //   视角附着那一格：视口用的是场景相机这一帧的取景（View 菜单那一行读同一格）。
    ViewAttached,
    Bones,
    ProjectPath,
    Profile,
    ProfileOrigin,
    PrerollSeed,
    PrerollBlendSteps,
    PrerollHoldSteps,
    PrerollCurve,
    PrerollSource,
    Substeps,
    StepSeconds,
    Gravity,
    Physics,
    Preview,
    Dirty,
    RenderDevice,
    GestureBones,
    CandidatePoses,
    GestureMorphs,
    CandidateMorphs,
};

struct SessionCellDecl {
    SessionCell cell;
    const char *name;
    SessionCellWhen when;
};
const std::vector<SessionCellDecl> &session_state_cells();

constexpr const char *kPreviewExport = "export";
constexpr const char *kPreviewRealTime = "real-time";

//   这一台宿主用哪个渲染器那一格的闭集文本；两个名字的拼法住在 cpu_render/renderer.h。
std::string render_device_names_text(const std::string &separator);

//   当前模型这一格：有哪一份（present=false 就是"没有"，这时 index 不被读）。0 不冒充"没有"，
//   也没有第二个并行的布尔位：整个会话只有这一处说"现在没有当前模型"。
struct CurrentModel {
    bool present = false;
    std::size_t index = 0;
};

//   场景里的一份模型，按它站的位置、身份（#3 这种形式）与名字：位置随顺序走，身份随实例走，两者是两件事。
struct ModelRow {
    long long position = 0;
    std::string identity;
    std::string name;
    //   承载这份模型整体站位的那根骨：空就是这份模型没有骨。
    std::string master_bone;
};

struct SessionStateCells {
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;
    std::string model_name;
    long long frame = -1;
    long long start_frame = 0;
    long long max_key_frame = 0;
    long long undo_depth = 0;
    long long undo_cursor = 0;
    //   编辑数据的身份与撤销史游标所站那个检查点值的身份（都是 sha256 的十六进制）：两个相等就是不变量成立。
    std::string edit_identity;
    std::string history_checkpoint_identity;
    long long selected_bone = -1;
    std::string selected_bone_name;
    CurrentModel current_model;
    //  当前模型的身份（#3）：与 model_index 同一个事实的另一种读法，也是窗口与结构视图报的那一串。
    std::string model_identity;
    std::string model_reference;
    long long instances = 0;
    //   模型的顺序那一格：位置、身份与名字，位置序（0 份模型时它是空数组，不是缺席）。
    std::vector<ModelRow> models;
    std::vector<std::string> selected_bones;
    std::vector<std::string> selected_morphs;
    std::string selected_morph;
    bool selected_camera = false;
    bool view_attached = false;
    long long bones = 0;
    std::string project_path;
    std::string profile;
    std::string profile_origin;
    //   生效的预滚：起点、两段步数与曲线，以及它出自哪里（profile / document）。
    std::string preroll_seed;
    long long preroll_blend_steps = 0;
    long long preroll_hold_steps = 0;
    InterpolationCurve preroll_curve;
    std::string preroll_source;
    long long substeps = 0;
    double step_seconds = 0.0;
    Vec3 gravity;
    bool physics = false;
    std::string preview;
    bool dirty = false;
    std::string render_device; // 这一跑用哪个渲染器（闭集见 render_device_names_text；不进工程文件）
    //   手势覆盖握着的那几根骨（身份 = 骨的名字；空 = 手上没有候选姿态）：拖动与数值输入期间它是会话的
    //   一格活状态，不进撤销栈、不进工程文件，候选的帧不在这里（它恒等于游标那一帧）。
    std::vector<std::string> gesture_bones;
    //   此刻有几根骨握着候选姿态（0 = 没有候选）：与 gesture_bones 同一个事实的计数那一面，状态行读它。
    long long candidate_poses = 0;
    //   候选姿态里形态权重那几格：名字是形态的身份，计数是同一个事实的另一面（与骨头那一对同形）。
    std::vector<std::string> gesture_morphs;
    long long candidate_morphs = 0;
};

struct SessionState {
    std::string_view surface;
    const SessionStateCells &cells;
};

//   The cells of the state, written into the sink as they stand: this layer's table is the only place that knows them.
void session_state_cells_into(const SessionState &state, io::DataSink &out);

} // namespace session
}
