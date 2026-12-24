module;

#include <cstddef>
#include <string_view>
#include <iterator>
#include <span>
#include <string>
#include <vector>
#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <tuple>
#include <utility>
#include <cstdint>
#include "core/gesture_override.h"
#include "core/camera.h"
#include "core/editor_camera.h"
#include "core/evaluation_model_sources.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"
#include "core/project_value.h"

export module mmdm.operator_base;

import mmdm.cpu_render;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

export namespace mmdm {
namespace operators {

#ifdef Q_MOC_RUN

enum class OperatorId;

#else

enum class OperatorId {
#define MMDM_CALL(id, fields) id,
#include "operators/catalog.inc"
#undef MMDM_CALL
};

inline constexpr std::string_view kOperatorNames[] = {
#define MMDM_CALL(id, fields) std::string_view(#id),
#include "operators/catalog.inc"
#undef MMDM_CALL
};

inline constexpr std::size_t kOperatorCount = sizeof(kOperatorNames) / sizeof(kOperatorNames[0]);

constexpr std::string_view name_of(OperatorId id) { return kOperatorNames[static_cast<std::size_t>(id)]; }

#endif

}
}

export namespace mmdm {
namespace operators {

//   The text a set of names is spelled as.
inline void write_joined(TextBuilder &out, const std::vector<std::string> &names, std::string_view separator) {
    for (std::size_t at = 0; at < names.size(); at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(names[at]);
    }
}

inline void write_joined(TextBuilder &out, const char *const *names, std::size_t count, std::string_view separator) {
    for (std::size_t at = 0; at < count; at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(names[at]);
    }
}

inline std::string joined(const std::vector<std::string> &names, std::string_view separator) {
    TextBuilder out;
    write_joined(out, names, separator);
    return out.take();
}

inline std::vector<std::string> param_values(std::span<const char *const> names) {
    return {names.begin(), names.end()};
}

//   The two phases a curve gesture has: hold puts a draft curve into the view, drop takes it out again and leaves every
//   other candidate where it is.
enum class CurvePhase { Hold, Drop, kCount };

inline constexpr const char *kCurvePhaseNames[] = {"hold", "drop"};
static_assert(std::size(kCurvePhaseNames) == static_cast<std::size_t>(CurvePhase::kCount));

inline const char *curve_phase_name(CurvePhase phase) { return kCurvePhaseNames[static_cast<std::size_t>(phase)]; }

inline bool curve_phase_from(std::string_view text, CurvePhase *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(CurvePhase::kCount); slot++) {
        if (text != kCurvePhaseNames[slot])
            continue;
        *out = static_cast<CurvePhase>(slot);
        return true;
    }
    return false;
}

inline std::string curve_phase_values(std::string_view separator) {
    TextBuilder out;
    write_joined(out, kCurvePhaseNames, std::size(kCurvePhaseNames), separator);
    return out.take();
}

}
}

export namespace mmdm {
namespace operators {

using session::written_cells::carries;
using session::written_cells::cell_of;

//   Which of the three values a call wrote. An empty face writes none of them.
struct Writes {
    bool edit_data = false;
    bool view = false;
    bool history = false;

    constexpr bool empty() const { return !edit_data && !view && !history; }
    constexpr bool operator==(const Writes &other) const {
        return edit_data == other.edit_data && view == other.view && history == other.history;
    }
    constexpr bool operator!=(const Writes &other) const { return !(*this == other); }
};

struct OperatorData {
    io::DataSink *sink = nullptr;

    OperatorData() = default;
    explicit OperatorData(io::DataSink &into) : sink(&into) {}

    bool writing() const { return sink != nullptr; }
    bool declaring() const { return sink != nullptr && sink->declaring(); }

    OperatorData nullable(bool present) const {
        if (declaring())
            return nullable();
        if (present)
            return *this;
        null();
        return {};
    }

    template <class Element> std::span<const Element> each(const std::vector<Element> &given) const {
        return io::elements(given, declaring());
    }

    OperatorData key(std::string_view name) const {
        if (sink != nullptr)
            sink->key(name);
        return *this;
    }
    OperatorData text(std::string_view value) const {
        if (sink != nullptr)
            sink->text(value);
        return *this;
    }
    OperatorData integer(long long value) const {
        if (sink != nullptr)
            sink->integer(value);
        return *this;
    }
    OperatorData number(double value) const {
        if (sink != nullptr)
            sink->number(value);
        return *this;
    }
    OperatorData truth(bool value) const {
        if (sink != nullptr)
            sink->truth(value);
        return *this;
    }
    OperatorData null() const {
        if (sink != nullptr)
            sink->null();
        return *this;
    }
    OperatorData nullable() const {
        if (sink != nullptr)
            sink->nullable();
        return *this;
    }
    OperatorData begin_object() const {
        if (sink != nullptr)
            sink->begin_object();
        return *this;
    }
    OperatorData end_object() const {
        if (sink != nullptr)
            sink->end_object();
        return *this;
    }
    OperatorData begin_array() const {
        if (sink != nullptr)
            sink->begin_array();
        return *this;
    }
    OperatorData end_array() const {
        if (sink != nullptr)
            sink->end_array();
        return *this;
    }
};

using Error = std::optional<std::string>;

//   这里只有错误信息；返回值用 DataSink 取。
struct Verdict {
    Error error;

    void refuse(std::string why) { error = std::move(why); }
    void refuse(const TextBuilder &why) { error.emplace(why.value()); }
};

//   A call that wrote those cells and only those: the face is the template's arguments.
template <class... Written> struct VerdictWith : Verdict {
    static_assert(((std::same_as<Written, EditData> || std::same_as<Written, session::View> ||
                    std::same_as<Written, session::EditStack>) &&
                   ...));
    static_assert(sizeof...(Written) == carries<EditData, Written...> + carries<session::View, Written...> +
                                            carries<session::EditStack, Written...>);
    VerdictWith() = default;
    //   The cells a call lands on, built once where the answer is made: an answer that hands back a value it already
    //   has would otherwise default-construct a second one only to overwrite it.
    explicit VerdictWith(Written... written) : cells(std::move(written)...) {}

    std::tuple<Written...> cells;

    EditData &edit() { return cell_of<EditData>(cells); }
    session::View &view() { return cell_of<session::View>(cells); }
    session::EditStack &history() { return cell_of<session::EditStack>(cells); }
};

//   The answer a call that wrote nothing hands back: a landing has no way to skip a cell an answer wrote, so the only
//   value a refusal of an edit-data writer can carry is the one that stood when the call came in.
VerdictWith<EditData> keep_edit_data(VerdictWith<EditData> answer, const EditData &edit, const std::string &why);
VerdictWith<EditData> keep_edit_data(VerdictWith<EditData> answer, const EditData &edit, const TextBuilder &why);

//   The same for a call that writes two cells: a refusal hands both of them back as they came in, because a landing has
//   no way to skip a cell an answer wrote.
VerdictWith<EditData, session::View> keep_both(VerdictWith<EditData, session::View> answer, const EditData &edit,
                                               const session::View &view, const std::string &why);
VerdictWith<EditData, session::View> keep_both(VerdictWith<EditData, session::View> answer, const EditData &edit,
                                               const session::View &view, const TextBuilder &why);

//   The face an answer type names: read off its own arguments, so a declaration has no second place to be wrong.
template <class AnswerType> struct writes_of;

template <> struct writes_of<Verdict> {
    static constexpr Writes value{};
};

template <class... Written> struct writes_of<VerdictWith<Written...>> {
    static constexpr Writes value{carries<EditData, Written...>, carries<session::View, Written...>,
                                  carries<session::EditStack, Written...>};
};

static_assert(writes_of<Verdict>::value.empty());
static_assert(writes_of<VerdictWith<session::View>>::value == Writes{false, true, false});
static_assert(writes_of<VerdictWith<EditData, session::EditStack>>::value == Writes{true, false, true});

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
    ContextRefused,
};

//   What a front end leaves behind for one end of one call, as the number a caller concludes from. A refusal carries
//   one number whatever refused it; a call that ran carries whether it judged yes; the fourth is the front end's own.
enum ExitCode : int {
    kJudgedYes = 0,
    kJudgedNo = 1,
    kRefused = 2,
    kNoSuchName = 3,
};

}
}

export namespace mmdm {
namespace operators {

//   Bytes take a file's name in one step: they go to a part file beside the target and are renamed onto it, so a
//   reader never sees half a product, and a write that fails leaves the file that was already there untouched.
bool install_bytes(const std::string &target, const std::vector<std::uint8_t> &bytes, std::string *problem);

//   Bytes into a file this run is making for itself (a scratch file, a sample it generates): the file is the call's
//   own, so there is nothing to hide from a reader and no rename to take.
bool write_bytes(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *error);

}
}

export namespace mmdm {
namespace values {

//   一帧的身份就是"同一份"的全部答案：帧号、起始帧、预览、内容序号、编辑版本、骨数/顶点数。
struct TimelineFrameIdentity {
    FrameIndex frame = 0;
    int start_frame = 0;
    std::string preview;
    //   The view's frame key: the cells of the view that change what this frame evaluates to.
    Identity view;
    long long sequence = 0;
    Identity edit_version;
    std::size_t bones = 0;
    std::size_t vertices = 0;
    std::string text() const;
};

//   那一格廉价水印（姿态）是"这一帧的字节变了没有"的水印，不是内容摘要：它不蒙皮、不喂顶点与骨矩阵。
struct TimelineFrameState {
    bool present = false;
    FrameIndex frame = 0;
    TimelineFrameIdentity identity;
    std::string pose_sha256;
    bool physics_advanced = false;
};

} // namespace values
}

export namespace mmdm {
namespace values {

//   What one model of a run cost -- the state it was built with, the sampler bound to its motion, and how many
//   times the skin path ran for it -- together with the two numbers that are that model's own: which version its
//   edit data is at, and which of its poses it published last. One row per model, in scene order.
struct ModelUsageRow {
    std::size_t index = 0;
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long skins = 0;
    //   \u8fd9\u4e00\u4efd\u6a21\u578b\u81ea\u5df1\u90a3\u4efd\u7f16\u8f91\u6570\u636e\u7684\u8eab\u4efd\uff1a\u90a3\u4efd\u503c\u7684\u5b57\u8282\u3002
    std::string edit_version;
    long long pose_serial = 0;
    //   The world matrices this model's beats wrote, and the share the trip after the physics write-back wrote.
    long long world_matrix_updates = 0;
    long long after_physics_world_matrix_updates = 0;
};

struct ModelUsageTotals {
    long long runtime_builds = 0;
    long long sampler_builds = 0;
    long long skins = 0;
    long long world_matrix_updates = 0;
    long long after_physics_world_matrix_updates = 0;
};

//   The rows are this model's own counts, never the batch's: one count for the whole batch passed off as one
//   per model is the defect these rows exist to refuse. The edit versions are the session's own per-model
//   numbers, in scene order.
std::vector<ModelUsageRow> model_usage_rows(const SkeletonEvaluator &evaluator,
                                            const std::vector<Identity> &model_identities);

//   The batch counts, each the sum of the rows above (there is no second count of the same thing).
ModelUsageTotals model_usage_totals(const SkeletonEvaluator &evaluator);

//   The two rebuild cells of each row, as the session reading answers them. The skin count is not one of them: the
//   same pass that skins also bumps it, so it belongs to the assembly's own reading (and a count that another
//   request can move is not this row's fact).
std::string model_usage_rebuild_json(const std::vector<ModelUsageRow> &rows);
std::string model_usage_rebuild_columns(const std::vector<ModelUsageRow> &rows, const ModelUsageTotals &totals);

}
}

export namespace mmdm {
namespace operators {

//   The two halves a VMD carries, read apart: the bone, morph and controller keys one model takes, and the camera track
//   the scene takes. A file this call cannot read is a problem and no halves at all.
struct MotionFileRead {
    Motion motion;
    Motion camera;
    std::vector<LoadWarning> warnings;
    std::string problem;
};

//   The one road from a .vmd to those halves, so that both loaders read a file the same way: the asset is the one the
//   store parsed for the model the keys land on, and a call that loads the camera half has none to name.
MotionFileRead halves_a_motion_file_holds(const std::string &path, const ModelAsset *asset);

}
}

export namespace mmdm {
namespace values {

//   The two spellings of a model's reference: the one a project file carries, relative to the file it sits in, and the
//   one a load needs, which is a path on this machine.
std::string project_relative_reference(const std::string &from_file, const std::string &target);
std::string project_resolve_reference(const std::string &from_file, const std::string &reference);

}
}

export namespace mmdm {
namespace values {

CameraParameters viewport_default_camera(FrameIndex frame);

//   Where a frame's framing came from, as an answer spells it: the track's own key, the defaults that stand in when the
//   track carries none, a gesture's candidate, or the editor camera. The only judgement anyone makes on the set is
//   whether a gesture's candidate holds the frame.
enum class SceneCameraSource { Track, VmdKeyDefaults, Candidate, EditorCamera, kCount };

inline constexpr const char *kSceneCameraSourceNames[] = {"track", "vmd-key-defaults", "candidate", "editor-camera"};
static_assert(std::size(kSceneCameraSourceNames) == static_cast<std::size_t>(SceneCameraSource::kCount));

inline const char *scene_camera_source_name(SceneCameraSource source) {
    return kSceneCameraSourceNames[static_cast<std::size_t>(source)];
}

struct SceneCamera {
    CameraParameters camera;
    SceneCameraSource source = SceneCameraSource::Track;
};

//   The framing this frame reads off the track, with the curves a candidate camera key gives put in their place: the
//   pose candidate still wins over it, and a channel the candidate does not name stays the key's own.
SceneCamera scene_camera_at(const PersistentKeyMap<CameraKeyframe> &keys, FrameIndex frame,
                            const GestureOverrideCurve *curves = nullptr);

std::string scene_camera_matrix_sha256(const CameraParameters &camera, float aspect);

//   视角附着着的时候那三格鼠标手势写的就是这台相机：它们改的是 MMD 相机自己的参数，不是"看的方式"那一台
//   的（yaw, pitch, roll）。轨道走的是两台相机共用的那一条旋转规则，两台都不夹取。
//   平移改注视点，推拉改距离，轨道只改角度（眼绕自己的注视点转）；视场角与透视不给手势。
struct SceneCameraPan {
    CameraParameters camera;
    float world_per_pixel = 0.0f;
};
CameraParameters scene_camera_orbit(const CameraParameters &camera, float dx, float dy);
SceneCameraPan scene_camera_pan(const CameraParameters &camera, float dx, float dy, int height);
CameraParameters scene_camera_zoom(const CameraParameters &camera, int steps);

//   相机图形：眼点处张开的那一只视锥，往前只画一小截（显示用的固定长度，不是一直伸到注视点），
//   张角就是这台相机自己的视场角，于是它说的是"它在哪、朝哪边"；注视点那个圆点在注视点那一处，不在这里，
//   它是一种屏幕常数大小的图形。
constexpr float kCameraGizmoDisplayDepth = 4.5f;

struct CameraGizmoFacts {
    bool drawn = false;
    bool selected = false;
    Vec3 eye;
    Vec3 look_at;
    Vec3 corners[4];
};

CameraGizmoFacts camera_gizmo_of(const CameraParameters &camera, float aspect, bool selected);

//   相机图形画不画，两个事实各说各的：那个显示开关（叠加层关着就一个像素都不画）与"视口那一台是不是你正
//   看着的那台相机自己"。视口用的是编辑器相机（鼠标一拨它就启用）时你站在外面，才有"它在哪里、朝哪边"可看；
//   视口就是场景相机自己时（视角附着着它是其中一种）你在它里面，画出来的只是贴着画面边的一圈，也没有一个
//   像素可点。
bool camera_gizmo_is_drawn(const EditorCamera &editor, bool view_attached, bool overlay);

//   视锥的那八条线段：眼点到四个角，四个角围成的那一圈。它们是叠加层里过深度的那一半（session/bone_overlay.h）。
std::vector<cpu_render::LineSegment> camera_frustum_lines(const CameraGizmoFacts &gizmo);

}
}

export namespace mmdm {
namespace operators {

//   One bone's seven cells at one frame, as the properties panel shows them: the translation and the rotation the keys
//   carry, and the two permission bits that bone holds. A frame nobody computed is not this shape's answer.
struct PoseReading {
    bool ok = false;
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;
    bool can_translate = false;
    bool can_rotate = false;
    std::string problem;
};

//   One morph's weight at one frame: the number the picture reads, so the evaluation of that frame answers it and never
//   a second sampling of the motion.
struct MorphWeightReading {
    bool ok = false;
    bool selected = false;
    int index = -1;
    std::string morph;
    int frame = 0;
    double weight = 0.0;
    std::string problem;
};

//   The IK switch cell the selection stands on at one frame: the one chain whose goal the selection names, whether
//   this frame drives it, and the frames that carry that chain's record. The cell stands on the goal, and the record
//   lives on the switch bone, which is another bone for a chain this tool planned - so the switch bone is named beside
//   the chain and never instead of it. A selection that is no chain's goal answers selected=false and names no chain.
struct IkSwitchCellReading {
    bool selected = false;
    std::string chain;
    std::string switch_bone;
    std::vector<FrameIndex> switch_keys;
    int frame = 0;
    bool driven = true;
    std::string problem;
};

//   One model a node can hang on: the identity a record carries, the words the row above the dropdowns shows, and the
//   bones of it that already stand on that node this frame - hanging on one of those would close a ring.
struct ExternalParentTargetModelReading {
    std::string model;
    std::string label;
    std::vector<std::string> ring;
};

//   The external parent cell the selection stands on at one frame: whether the selected node is one a record can be
//   indexed by, where it hangs on at this frame, whether that target still stands, the frames it is bound on, and
//   whether this frame carries a record of its own. A binding is a record that names a target; the record that ends one
//   is a record of the track and not a frame the node hangs on, so the two lists are two facts. The models beside the
//   cell are the ones it could hang on here, which is every model of the scene this session parsed, its own included:
//   which bone of which model a target is, is this frame's graph's answer and not the model the node stands in.
struct ExternalParentCellReading {
    bool selected = false;
    std::string model;
    std::string node;
    int frame = 0;
    bool bound = false;
    std::string target_model;
    std::string target_bone;
    bool alive = false;
    bool has_record = false;
    std::vector<FrameIndex> bindings;
    std::vector<ExternalParentTargetModelReading> models;
    std::string problem;
};

//   The bones of one model a node of another can hang on: the skeleton this session parsed, named as the record names
//   them. The target side of the edge refuses only a model or a name nothing answers, so the list is that skeleton.
struct ExternalParentTargetsReading {
    std::string model;
    std::string name;
    std::vector<std::string> bones;
};

//   The scene camera's framing at one frame: which track answered, where it looks and how it is shaped.
struct CameraFramingReading {
    bool selected = false;
    int frame = 0;
    std::string source;
    Vec3 look_at;
    Quat rotation;
    double distance = 0.0;
    double fov_degrees = 0.0;
    bool perspective = true;
};

//   The camera this viewport lays a frame out by: the editor camera when that is the one looking, the scene camera's
//   framing otherwise. The three digests are the assembly's, the picking's and the scene camera's own.
struct ViewCameraReading {
    int width = 0;
    int height = 0;
    int frame = -1;
    bool editor_camera = false;
    bool view_attached = false;
    Vec3 pivot;
    float yaw = 0.0f;
    float pitch = 0.0f;
    float distance = 0.0f;
    std::string camera_source;
    std::string scene_camera_source;
    std::string assembly_camera_sha256;
    std::string picking_camera_sha256;
    std::string scene_camera_sha256;
    bool cameras_matched = false;
};

//   The scene camera drawn as a gizmo: where its eye is, whether it is drawn at all, and the one pixel the gaze dot
//   stands on. It is a pixel and a radius, so a call that carries no pixel pair is answered with a problem.
struct CameraGizmoReading {
    bool selected = false;
    bool drawn = false;
    int frame = -1;
    bool ok = false;
    std::string camera_source;
    Vec3 eye;
    Vec3 look_at;
    int width = 0;
    int height = 0;
    float radius = 0.0f;
    Vec2 pixel;
    std::string problem;
};

struct HandleFeedback {
    bool dragging = false;
    bool link_pointer = false;
    values::GizmoHandle handle = values::GizmoHandle::TranslateView;
    values::GizmoSpace space = values::GizmoSpace::World;
    values::GizmoConstraint constraint = values::GizmoConstraint::View;
    Vec2 origin;
    Vec2 start;
    Vec2 end;
    struct Guide {
        Vec2 direction;
        values::GizmoHandle axis = values::GizmoHandle::TranslateX;
    } guides[2];
    bool clockwise = false;
    Vec3 displacement;
    float angle = 0;
    bool fixed = false;
    bool precise = false;
    bool snapping = false;
    float snap_step = 0.0f;
    int moving = 0;
    std::string numeric;
    std::string problem;
};

struct HandleOverlay {
    values::GizmoHandleFamilyReading reading;
    values::GizmoHandleGeometry translate;
    values::GizmoHandleGeometry rotate;
    HandleFeedback feedback;

    std::size_t bytes() const;
};

struct HandlesReading : HandleOverlay {
    ViewCameraReading view;
    CameraGizmoReading camera;
    std::string edit_digest;
};

struct BonesReading {
    bool ok = false;
    std::string problem;
};

}
}

export namespace mmdm {
namespace values {

constexpr int kMaxScreenshotSide = 16384;

}
}

export namespace mmdm {
namespace values {

//   这一拍上传的那几格：新建了几个缓冲、传了多少字节、凭什么跳过。字节按这一批的两半分开：
//   静置网格与索引流是只传一次的那一半，骨矩阵与形态权重是每拍都传的那一半 —— 两者的量级差就是省下的活。
struct UploadFacts {
    std::size_t created_vertex_buffers = 0;
    std::size_t created_skin_attribute_buffers = 0;
    std::size_t created_index_buffers = 0;
    std::size_t created_material_buffers = 0;
    std::size_t created_world_line_buffers = 0;
    //   这一拍新建了几条"每拍那一半"的缓冲（骨矩阵流与形态权重各一条）；复用的那一拍是 0。
    std::size_t created_beat_buffers = 0;
    std::size_t uploaded_vertex_bytes = 0;
    std::size_t uploaded_skin_attribute_bytes = 0;
    std::size_t uploaded_index_bytes = 0;
    //   这一拍的骨矩阵字节：每实例（骨数 + 1）× 64。它取代了原来"整条顶点流每拍重传"那一笔。
    std::size_t uploaded_bone_matrix_bytes = 0;
    //   这一拍传上去的骨矩阵行数（每实例骨数 + 1）：字节那一格因此读得成"行数 × 64"。
    std::size_t uploaded_bone_matrix_rows = 0;
    std::size_t uploaded_morph_weight_bytes = 0;
    std::string skipped;
};

} // namespace values
}

export namespace mmdm {
namespace values {

//   The canonical content identity of an asset's physical static data: the skeleton bones that place rest poses and
//   resolve the master bone, the rigid bodies and the joints. Poses of every non-static bone come from the evaluated
//   pose channel and are keyed per frame instead.
Identity physics_asset_content_identity(const ModelAsset &asset);

//   The identity of everything fixed for a world run: the physics switch, the profile numbers the solver reads,
//   the effective frame rate, substep count and gravity, the seed frame, the effective pre-roll settings and curve,
//   and each model's identity, order and asset content. Motion values and candidates are not part of it.
Identity physics_configuration_identity(const PhysicsProfile &profile, int substeps, bool physics_enabled,
                                        const Vec3 &gravity, FrameIndex seed_frame,
                                        const PhysicsPrerollSettings &preroll,
                                        const std::vector<EvaluationModelSource> &models);

//   The identity of the pre-physics pose inputs the world consumes on one frame: the transform of every rigid body's
//   host bone, always its position and rotation, for every model whose pose row is aligned to its skeleton. The master
//   bone is added when include_master is set, which is the seed frame of a pre-roll that reads its stance.
Identity physics_frame_input_identity(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                                      FrameIndex frame, bool include_master);

//   One step of the causal input prefix chain: the identity of every input from the configuration through this frame.
//   The first step extends the configuration identity at the seed frame; each later step extends the previous frame.
Identity physics_prefix_extend(const Identity &prefix_before, FrameIndex frame, const Identity &frame_input);

}
}

export namespace mmdm {
namespace values {

//   一条读数要世界按哪一套起点走：从起始帧带预滚重跑、一帧一帧走到这里（导出那一套），还是接着它当下这一份
//   走（实时那一套）。它不是世界那把键的一段：键说"这是哪一个世界"，起点说"这一份世界是被哪条路走到这里的"。
enum class WorldStartPoint {
    StartFrame,
    CurrentState,
};

}
}

export namespace mmdm {
namespace operators {

//   What one write gate of the edit data hands back: the value after the write and the reason it could not land. A gate
//   is called here and nowhere else in this layer, so no write of the edit data can land without handing back its value.
struct WrittenEdit {
    EditData value;
    std::string problem;

    bool landed() const { return problem.empty(); }
};

WrittenEdit a_bone_key_written(const EditData &old, const BoneKeyWrite &write);
WrittenEdit a_morph_key_written(const EditData &old, const MorphKeyWrite &write);
WrittenEdit a_controller_key_written(const EditData &old, const ControllerKeyWrite &write);
WrittenEdit keys_of_a_track_removed(const EditData &old, const TrackKeysDelete &write);
WrittenEdit a_controller_track_dropped(const EditData &old, const ControllerTrackDrop &write);
WrittenEdit an_ik_switch_written(const EditData &old, const IkSwitchWrite &write);
WrittenEdit an_external_parent_written(const EditData &old, const ExternalParentWrite &write);
WrittenEdit a_motion_written(const EditData &old, const MotionWrite &write);
WrittenEdit a_motion_merged(const EditData &old, const MotionMergeWrite &write);
WrittenEdit a_camera_key_written(const EditData &old, const CameraKeyWrite &write);
WrittenEdit a_camera_track_merged(const EditData &old, const CameraTrackWrite &write);
WrittenEdit a_project_written(const EditData &old, const ProjectValue &project);
WrittenEdit a_model_added(const EditData &old, const ModelAddWrite &write);
WrittenEdit a_model_removed(const EditData &old, std::size_t at);
WrittenEdit a_model_moved(const EditData &old, std::size_t from, std::size_t to);

}
}
