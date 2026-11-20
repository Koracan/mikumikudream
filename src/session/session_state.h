#pragma once

#include "core/model_asset.h"
#include "io/text_builder.h"

#include <string>
#include <vector>

namespace mmdm {
namespace session {

enum class SessionCellWhen {
    Always,
    //   说的是当前那一份模型的几格（"有哪一份"、它的身份、路径、名字）：0 份模型的会话里这一档缺席
    //   （不是报一个越界的 0，也不是报第 0 份的数）。
    WhenTheCurrentModelIsNamed,
    WhenEvidenceIsNamed,
    WhenAppearanceIsNamed,
    WhenDigestIsNamed,
    WhenTheDigestIsAboutAFrame,
    WhenTheIkGraphIsNamed,
    WhenTheControllerValueIsNamed,
    //   逐模型的重建 / 绑定 / 蒙皮那几格：只在那条读数被点名时出现（与 evidence / appearance / digest 同一族）。
    WhenModelUsageIsNamed,
};

enum class SessionCell {
    Surface,
    HasModel,
    HasMotion,
    ModelPath,
    MotionPath,
    ModelName,
    //   会话站着的那一帧；游标那一格是它问的那一帧，两者只在范围缩小时不同（越界的那一格）。
    Frame,
    Cursor,
    StartFrame,
    EndFrame,
    LoadEnd,
    UndoDepth,
    UndoCursor,
    //   值那一半与格子那一半各自的身份：两者相等就是"手上的值就是游标站着的那一格"（不变量本身）。
    EditIdentity,
    HistoryCellIdentity,
    SelectedBone,
    SelectedBoneName,
    //   当前模型就是选择里那一格：下标与它那一份 reference 是同一个事实的两读法。
    ModelIndex,
    //   当前模型的身份（#3 这种形式）：与下标是两件事，身份随实例走，下标随位置走。
    ModelIdentity,
    ModelReference,
    //   场景里有几份模型（与装载/追加读数的 instances 是同一个事实）。
    Instances,
    //   场景的顺序：每一份模型的身份，按位置序。顺序是编辑数据，所以它自己是一格，不由下标反推。
    ModelOrder,
    //   整组选中的骨（身份 = 骨的名字，按点击顺序）：单值那一格是它的最后一根，也就是主选中。
    SelectedBones,
    //   整组选中的形态（身份 = 形态的名字）：与骨那一对同形，单值那一格是它的最后一条，也就是主选中。
    SelectedMorphs,
    SelectedMorph,
    //   选择此刻站在场景相机上：与骨那三格同一个选择，选中它时骨那一组是空的。
    SelectedCamera,
    //   视角附着那一格：视口用的是场景相机这一帧的取景（View 菜单那一行读同一格）。
    ViewAttached,
    //   手里那张画面是按哪一台相机装的（与装配自己那一行报的是同一个摘要）。
    UploadCameraMatrixSha256,
    Bones,
    ProjectPath,
    Profile,
    ProfileOrigin,
    Substeps,
    StepSeconds,
    Gravity,
    Physics,
    Preview,
    Dirty,
    RenderDevice,
    GestureBones,
    CandidatePoses,
    ProductBytes,
    ProductSha256,
    EvidenceModel,
    EvidenceModelIdentity,
    EvidenceBones,
    EvidenceBoneKeys,
    EvidenceMorphKeys,
    EvidenceCameraKeys,
    UploadIdentity,
    UploadBatchSha256,
    UploadFrame,
    UploadVertices,
    UploadIndices,
    DigestScope,
    DigestValue,
    DigestFrame,
    DigestsComputed,
    IkGraphConstraints,
    IkGraphDerived,
    IkGraphGenerated,
    IkGraphDrivenFrames,
    IkGraphSource,
    ControllerKind,
    ControllerName,
    ControllerFrame,
    ControllerKey,
    ControllerValue,
    ControllerRotation,
    ControllerParent,
    ControllerRest,
    ControllerShadowed,
    ControllerMotionEmpty,
    GestureMorphs,
    CandidateMorphs,
    ModelUsageRows,
    ModelUsageColumns,
    //   Not a cell: a reader that writes a cell of its own into the state's text says here that no cell of the session's
    //   table is left out.
    NotACell,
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

struct SessionStateCells {
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;
    std::string motion_path;
    std::string model_name;
    long long frame = -1;
    long long cursor = -1;
    long long start_frame = 0;
    long long end_frame = 0;
    long long load_end = 0;
    long long undo_depth = 0;
    long long undo_cursor = 0;
    //   编辑数据的身份与撤销史游标所站那一格值的身份（都是 sha256 的十六进制）：两个相等就是不变量成立。
    std::string edit_identity;
    std::string history_cell_identity;
    long long selected_bone = -1;
    std::string selected_bone_name;
    CurrentModel current_model;
    //  当前模型的身份（#3）：与 model_index 同一个事实的另一种读法，也是窗口与结构视图报的那一串。
    std::string model_identity;
    std::string model_reference;
    long long instances = 0;
    //   顺序那一格：#3 这种形式，位置序（0 份模型时它是空数组，不是缺席）。
    std::vector<std::string> model_order;
    std::vector<std::string> selected_bones;
    std::vector<std::string> selected_morphs;
    std::string selected_morph;
    bool selected_camera = false;
    bool view_attached = false;
    long long bones = 0;
    std::string project_path;
    std::string profile;
    std::string profile_origin;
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

struct SessionEvidence {
    long long product_bytes = 0;
    std::string product_sha256;
    long long model = 0;
    std::string model_identity;
    long long bones = 0;
    long long bone_keys = 0;
    long long morph_keys = 0;
    long long camera_keys = 0;
};

struct SessionAppearance {
    std::string identity;
    std::string batch_sha256;
    std::string camera_matrix_sha256;
    long long frame = 0;
    long long vertices = 0;
    long long indices = 0;
};

struct SessionDigest {
    std::string scope;
    std::string value;
    long long frame = -1;
    //   这一趟算了几份内容摘要（一帧的全模型摘要算一份）：默认路径上是 0，只有点名要它的请求才让它长。
    long long content_digests = 0;
};

struct SessionIkGraph {
    long long constraints = 0;
    // 几条从模型派生、几条由控制器生成：每一条约束自己报，这两格是它们的计数。
    long long derived = 0;
    long long generated = 0;
    // 这一份动作里有几帧由这张图的控制器驱动（= 那一帧有没有那个控制器的键）。
    long long driven_frames = 0;
    std::string source;
};

// 一条 model_usage 读数的那两格：逐模型的重建 / 绑定那几行（产品自己的 JSON）与它旁边印的那一句（合计在那一句里）。
// 两者都由 operators/model_usage_cells.h 生成，这里只是把它们交给答案，不另存第二份。
struct SessionModelUsage {
    std::string rows;
    std::string columns;
};

// 一条 controller_value 读数的那几格：一个名字此刻是谁、值住在哪、这一帧的值是多少。
struct SessionControllerValue {
    std::string kind; // bone / controller / missing
    std::string name;
    long long frame = 0;
    bool key = false;
    Vec3 value;
    Vec4 rotation;
    std::string parent;
    Vec3 rest;
    // 名字是骨、动作里又有一条同名控制器轨道：两处来源，读的是骨键那一份。
    bool shadowed = false;
    // 这份动作一个键都没有（控制器键也算键）。
    bool motion_empty = true;
};

struct SessionState {
    std::string surface;
    const SessionStateCells &cells;
    const SessionEvidence *evidence = nullptr;
    const SessionAppearance *appearance = nullptr;
    const SessionDigest *digest = nullptr;
    const SessionIkGraph *ik_graph = nullptr;
    const SessionControllerValue *controller = nullptr;
    const SessionModelUsage *model_usage = nullptr;
};

//   The cells of the state, without the braces: a reader that appends a cell of its own writes it into the same builder
//   instead of cutting the finished text open, and the left_out cell is the one that reader means to write itself.
void session_state_cells_into(const SessionState &state, io::TextBuilder &out, SessionCell left_out);

std::string session_state_text(const SessionState &state, SessionCell left_out);

std::string session_state_text(const SessionState &state);

} // namespace session
}
