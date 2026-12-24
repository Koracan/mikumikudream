module;

#include "core/physics_profile.h"
#include "core/physics_snapshot.h"
#include "core/physics_report.h"
#include "core/gesture_override.h"
#include <cstddef>
#include <memory>
#include <string>
#include <vector>
#include "core/camera.h"
#include <cstdint>
#include <deque>
#include <map>
#include "core/project_value.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/display_options.h"
#include "core/viewport_site.h"
#include <array>
#include <functional>
#include <span>

export module mmdm.operator_values;

import mmdm.cpu_render;
import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.persistent;
import mmdm.session;
import mmdm.types;

export namespace mmdm {
namespace operators {

struct WorldFrameOutput {
    bool advanced = false;
    std::vector<WorldWrittenRow> written_back;

    long long bytes() const {
        return static_cast<long long>(sizeof(*this) + written_back.size() * sizeof(WorldWrittenRow));
    }
};

struct SettledFramePose {
    const std::vector<ModelEvaluation> *poses = nullptr;
    std::shared_ptr<const WorldFrameOutput> output;
    std::string refusal;
};

std::string the_export_rule_refusal(OperatorId op, const session::View &view);
SettledFramePose the_settled_pose_of_a_frame(const EditData &edit, const session::View &view, long long asked);

struct ExportWorldRead {
    std::shared_ptr<const WorldFrameOutput> output;
    bool hit = false;
    FrameIndex walked_from = -1;
};

struct ExportWorldSummary {
    long long world_builds = 0;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    bool hit = false;
    long long substeps = 0;
    long long steps = 0;
    long long moves = 0;
    double elapsed_ms = 0.0;
    bool has_world = false;
    PhysicsSettlingReport preroll;
};

struct ExportWorldIdentity {
    bool answered = false;
    FrameIndex frame = -1;
    Identity prefix;
    Identity state;
    bool has_state = false;
};

Identity identity_of_world_configuration(const EditData &edit, const PhysicsPrerollSettings &preroll);
ExportWorldRead export_world_frame(const EditData &edit, const GestureOverride &candidate, FrameIndex frame);
ExportWorldSummary export_world_summary();
ExportWorldIdentity export_world_identity();

struct WorldHistorySlot {
    struct Impl;
    std::unique_ptr<Impl> impl;

    WorldHistorySlot();
    ~WorldHistorySlot();
    WorldHistorySlot(const WorldHistorySlot &) = delete;
    WorldHistorySlot &operator=(const WorldHistorySlot &) = delete;

    long long bytes() const;
    bool let_it_go();
};

}
}

export namespace mmdm {
namespace session {

//   顶点流：这一批自有的那一半。它住在共享的那块缓冲上——会话侧常驻一份，尺寸不变就原地覆写。
class VertexStream {
  public:
    VertexStream() = default;
    explicit VertexStream(std::shared_ptr<std::vector<float>> bytes) : bytes_(std::move(bytes)) {}
    const float *data() const { return bytes_ ? bytes_->data() : nullptr; }
    std::size_t size() const { return bytes_ ? bytes_->size() : 0; }
    bool empty() const { return size() == 0; }

  private:
    std::shared_ptr<std::vector<float>> bytes_;
};

//   索引流：住在资产几何里，这一格是它的视图（不拥有那些字节）。
class IndexStream {
  public:
    IndexStream() = default;
    IndexStream(const std::uint32_t *bytes, std::size_t count) : bytes_(bytes), count_(count) {}
    const std::uint32_t *data() const { return bytes_; }
    std::size_t size() const { return count_; }
    bool empty() const { return count_ == 0; }
    const std::uint32_t &operator[](std::size_t at) const { return bytes_[at]; }

  private:
    const std::uint32_t *bytes_ = nullptr;
    std::size_t count_ = 0;
};

//   材质段：住在资产几何里，这一格是它的视图（不拥有那些字节）。
class MaterialSegments {
  public:
    MaterialSegments() = default;
    MaterialSegments(const cpu_render::MaterialSegment *bytes, std::size_t count) : bytes_(bytes), count_(count) {}
    const cpu_render::MaterialSegment *data() const { return bytes_; }
    std::size_t size() const { return count_; }
    bool empty() const { return count_ == 0; }
    const cpu_render::MaterialSegment &operator[](std::size_t at) const { return bytes_[at]; }

  private:
    const cpu_render::MaterialSegment *bytes_ = nullptr;
    std::size_t count_ = 0;
};

//   资产几何：一个资产版本的静置网格（位置 / 法线 / uv）、它的蒙皮属性、形态的顶点偏移表、索引流与材质段。
//   不可变，按共享所有权持有，每个资产版本一份：同一份资产放两份实例时，那一半一个字节也只有一份。
struct AssetGeometry {
    SkinMesh still;
    std::vector<std::uint32_t> indices;
    std::vector<cpu_render::MaterialSegment> materials;
    std::size_t id = 0;
};

using AssetGeometryRef = std::shared_ptr<const AssetGeometry>;

//   资产身份：这一份资产几何是为哪一份资产建的（它不进批次身份文本）。
//   同一份资产重新读进来（换动作会把模型重读一遍）仍然是同一个身份。
struct AssetIdentity {
    std::string source_path;
    std::size_t source_bytes = 0;
    //   盘上那一版是几时写的：同一个路径、同样的字节数、内容换了，是另一份资产。
    long long source_written = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::size_t materials = 0;
    bool same_as(const AssetIdentity &other) const;
};

//   资产几何的常驻缓存：按资产身份各留一份。同一个资产身份（哪怕重新读进来一遍）仍是同一份，
//   另一份资产是另一份 —— 而两份模型同处一个场景时谁也不会把谁挤掉。
class AssetGeometryCache {
  public:
    //   这一份模型的资产几何；reused = 这个身份已经在缓存里（上一批拿的就是它）。
    AssetGeometryRef geometry_for(const ModelAsset &model, bool *reused);
    std::size_t slot_count() const { return geometry_slots_.size(); }
    //   每一份资产几何的静置网格、索引与材质段占的字节。
    std::size_t resident_bytes() const;

  private:
    struct GeometrySlot {
        AssetIdentity identity;
        AssetGeometryRef geometry;
    };
    std::vector<GeometrySlot> geometry_slots_;
    //   这一份缓存发出的号：从 1 起，只增不减。它跟着缓存走，不跟着进程走（缓存只活一次会话）。
    std::size_t id_cursor_ = 0;
};

//   这一批里的不变的那一半：静置网格（顶点流）、它的蒙皮属性与形态偏移表（在资产几何里）、索引流与材质段。
//   它只在资产换的那一刻写一次，之后每拍一个字节都不动。
struct ViewportStillHalf {
    VertexStream vertices;
    AssetGeometryRef geometry;
    IndexStream indices;
    MaterialSegments materials;
};

//   这一批里每拍变的那一半：这一拍的骨矩阵流（每骨一行，最后一行是单位矩阵）与形态权重，以及它的版本号。
//   版本号没变 = 这一份已经在设备上；变了就是另一份骨矩阵流。
struct ViewportBeatHalf {
    std::vector<Mat4> bone_matrices;
    std::vector<float> morph_weights;
    //   这一拍每个材质的颜色那几格：材质形态改写的就是它们，于是它们与形态权重同一拍变。
    std::vector<cpu_render::MaterialValues> material_values;
    std::string version;
};

//   一份实例的姿态身份：模型自己的号（0 = 这一份还没有号）与这一份模型此刻是第几份姿态。
//   号来自求值器给那一份模型的姿态号，不是从整批那个合并号硬凑的：拿合并号当逐实例身份，
//   改一份模型会让所有实例一起变，装配就退回整批一个号的样子而看不出来。
//   它是这台机器自己的号（"这些字节动过没有"的便宜那一半），不是这一批内容的名字：同一批字节在两种
//   机器走法下会得到两个号，所以它不进批身份。
struct InstancePoseIdentity {
    int model = 0;
    long long pose = 0;
    bool same_as(const InstancePoseIdentity &other) const { return model == other.model && pose == other.pose; }
};

//   这一拍一条实例的顶点流落在哪儿：写了一遍，还是上一批那一份还在设备上。why 说的是凭什么这么判
//   （哪一个条件还成立、哪一个已经动了），于是"哪一份命中、为什么重传"在一行里答完。
struct InstanceStreamStanding {
    int model = 0;
    bool written = false;
    std::string why;
};

struct ViewportInstanceData {
    std::size_t index = 0;
    std::string name;
    //   这一份交出去的字节是哪一份姿态的：命中时它仍是这一批字节自己的号（字节没动，号就不动）。
    InstancePoseIdentity pose;
    Mat4 model_matrix;
    ViewportStillHalf still;
    ViewportBeatHalf beat;
    std::size_t vertex_count = 0;
    std::size_t triangle_count = 0;
    //   这一份实例的资产几何是不是缓存里已经有的那一份（同一批里第二份资产不算命中）。
    bool asset_geometry_reused = false;
    std::string model_path;
    std::vector<std::string> textures;
};

//   这一批的名字：哪一帧、哪一份编辑数据、哪一份视图，加上交给设备的顶点与索引有多少。它答的是"现在窗口
//   里这一批就是刚装出来的那一批吗"，不是"这些字节是什么" —— 后者是这一批自己的摘要（每份实例的
//   beat.version、camera_matrix_sha256），读数里各自有格。所以这里没有一个计数器：机器走过几帧、
//   先走过哪些帧，都不是这一批的事实，同一份值在两种走法下必须给出同一个名字。
struct ViewportBatchIdentity {
    int frame = 0;
    int start_frame = 0;
    std::string preview;
    //   \u8fd9\u4e00\u6279\u5b57\u8282\u662f\u54ea\u4e00\u4efd\u7f16\u8f91\u6570\u636e\u7684\uff1a\u90a3\u4efd\u503c\u7684\u8eab\u4efd\u3002
    std::string edit_version;
    std::size_t instances = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::string text() const;
};

struct ViewportScene {
    bool ok = false;
    std::string error;
    int start_frame = 0;
    int frame = 0;
    float aspect = 1.6f;
    CameraParameters camera;
    std::string camera_source;
    bool camera_from_track = false;
    CameraViewProjection matrices;
    std::string camera_matrix_sha256;
    std::vector<ViewportInstanceData> instances;
    std::string identity;
    //   不变的那一半的字节（整条静置顶点流与索引流）：每拍上传的账读的是它们与下面那两格的和。
    std::size_t vertex_bytes = 0;
    std::size_t index_bytes = 0;
    //   每拍变的那一半的字节：骨矩阵流与形态权重。这一批的实际负载就是它们，量级是骨数而不是顶点数。
    std::size_t bone_matrix_bytes = 0;
    std::size_t bone_matrix_rows = 0;
    std::size_t morph_weight_bytes = 0;
    //   这一拍算版本读了多少行骨矩阵：逐实例的版本只读姿态动过的那几份，其余沿用上一批那一个串。
    std::size_t version_bone_matrix_rows = 0;
    //   这一批蒙了几次（装配那一半数出来的那一格）：姿态没变时它是 0。合计是逐模型那几格的和。
    std::size_t skin_count = 0;
    std::vector<std::size_t> skin_by_model;
    //   这一拍写了哪几份实例的顶点流（模型号，一次写入一个）：装配那一处记录交到这一格，
    //   "这拍写了几个实例"就是它的长度。
    std::vector<int> written_instances;
    //   同一件事的逐实例说明，按场景次序：写了的与命中的各一行，连同它凭什么（written_instances 是它的读者）。
    std::vector<InstanceStreamStanding> stream_standings;
    //   这一批有几条实例的资产几何命中了（装配侧 asset_geometry_reused 那几格数出来的）。
    std::size_t asset_geometry_hits = 0;
    //   叠加层的事实：骨标记那几格、场景相机的注视点圆点与视锥（世界里的线段）。开关关着时它们都是空的
    //   （这一层一个像素也不画），画的与点得中的读的都是它。
    values::BoneOverlayFacts bone_overlay;
};

//   一份实例自己占的字节：共享的顶点缓冲与资产几何不在里面（它们算在持有它们的那一处）。
std::size_t viewport_instance_bytes(const ViewportInstanceData &instance);

struct SessionSceneRequest {
    int width = 1280;
    int height = 800;
    //   这一份装配要世界按哪一套走到 frame：寻常那一条是会话此刻预览的那一套；渲染帧那一条永远点名 StartFrame
    //   （它给的是可复现的那张图，世界被它拉走是接受的代价）。
    values::WorldStartPoint world_start = values::WorldStartPoint::CurrentState;
    //   叠加层：开关、画哪一个模型、整组选中与主选中（后两者是骨架里的号）。
    bool overlay = false;
    std::size_t selected_model = 0;
    std::vector<int> selected_bones;
    //   选择站在场景相机上：相机图形换那一档颜色（画多大不随它变）。
    bool camera_selected = false;
    //   选中的那一个非骨控制器（名字即身份；骨型控制器在 selected_bones 里）。
    std::string selected_controller;
    int main_bone = -1;
};

//   顶点流缓冲的池子：一小池。每一块在被交出去之前只有池子自己拿着，于是覆写它不会改到
//   任何人手里的字节 —— 视口放下上一批之后，那一块回到池子里，可以原地覆写。
class VertexStreamPool {
  public:
    //   这一拍要写的那一块：挑一块没有别人拿着的；都有人拿着就新分配一块。
    std::shared_ptr<std::vector<float>> &take();
    //   池子自己那几块缓冲占的字节（账的尺子见 session/derived_bytes.h）。
    std::size_t resident_bytes() const;
    std::size_t writes = 0;
    std::size_t allocations = 0;
    //   写进了别人还拿着的那一块的次数：不变量说它永远是 0（这一格就是量它的那把尺）。
    std::size_t writes_on_a_held_buffer = 0;

  private:
    std::deque<std::shared_ptr<std::vector<float>>> buffers_;
};

//   会话侧常驻的装配输出：顶点流的缓冲与资产几何都在这里，批次只是指向它们。
struct ViewportAssembly {
    //   一份实例一池，按模型的号索引：位置会被 move_model 换掉，号不会。
    std::map<int, VertexStreamPool> vertex_pools;
    AssetGeometryCache assets;
    //   上一批装配交出去的那些实例。一份实例的身份是它的姿态身份（模型号 + 姿态号）与它指向的那份资产几何的号，
    //   不是它手里那块缓冲的地址 —— 池子下一拍可能把另一块空闲缓冲交给同一份实例（字节同、指针变）。
    std::vector<ViewportInstanceData> resident_instances;
    //   这一拍写了哪几份实例的顶点流（模型号，一次写入一个）。合计、逐模型那几行与"这拍写了几个实例"这一格
    //   都是它的读者：同一次写入只记在这一处。
    std::vector<int> stream_writes;
    //   上面那条记录的读数（只在装配那一处填）。
    std::size_t skin_count = 0;
    std::vector<std::size_t> skin_by_model;
    //   上一拍算版本读了多少行骨矩阵（一拍一个数，装配那一处写）：上传账读它。
    std::size_t version_bone_matrix_rows = 0;

    //   换一份会话：上一批那一份姿态不再属于谁，交出去的那几份实例、姿态身份与顶点流池一起作废 ——
    //   模型的号是一份工程自己的，另一份工程里的 #1 不是这里的 #1。资产几何留着：它按资产说话，不按会话。
    void forget_batch();

    //   装配这一半常驻的字节：资产几何、逐池的顶点流、上一批那几份实例自己的那半。
    std::size_t resident_bytes() const;
    //   What this cell of the store costs: the same resident bytes, counted as the account's own number.
    long long bytes() const;
    //   Letting the batch go, and only the batch: the instances it handed out and the pools they came from. The asset
    //   geometry stays, because the batch in the widget's hand points at those same objects - the store's reference is
    //   not the memory, so taking it away would free nothing. True when there was a batch to let go of.
    bool let_it_go();
};

//   The batch one value at one view assembles, into the one assembly this layer keeps: the vertex streams are
//   written where they already stand and the asset geometry is carried by shared ownership, so two frames of one
//   asset wear one mesh. It computes nothing of its own - the frame, the world, the pose and the camera are asked of
//   the cells that answer them, and this function only spells the batch out of the answers.
ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, const EditData &edit, const View &view);

//   视口作用域那一份字节的版本：作用域从"装配蒙完的顶点流"变成"静置网格 + 当拍骨矩阵流"，
//   于是它的值换了前缀（换名、换号，或者一个能说出"这是哪一版"的字段，至少要有一样）。
extern const char *const kViewportSceneDigestVersion;

}
}

export namespace mmdm {

namespace operators {

//   The arithmetic the three values carry and the readouts read the same way: where the keys reach, which frame the
//   session stands on, which model is current, and the names a selection or a candidate holds.
//   The last frame the camera track and every motion carry, and never earlier than the start frame: it is derived
//   from the keys and remembered per leaf, so reading it costs one comparison per model and one last-frame query per
//   track it recomputes.
//   The pre-roll this value stands on: the edit data's own four cells when it declares them, and the profile's segment
//   otherwise. The resolution happens here and nowhere else; the source it answers with is what the readings and the
//   manifest record.
ResolvedPreroll resolved_preroll(const EditData &edit);
//   The pre-roll the world is seeded with: the resolved value, with the curve a gesture holds in the place of the one it
//   resolved. A draft curve changes what the seed is and nothing else, so the digest and the key are taken from this
//   same value - a candidate that slipped past them would leave a world addressed as the one without it.
PhysicsPrerollSettings preroll_in_effect(const EditData &edit, const session::View &view);
FrameIndex max_key_frame(const EditData &edit);
//   The camera track's span: how many keys it holds, and the frame its last one stands on (0 for a track that holds
//   none).
std::size_t camera_keys(const EditData &edit);
FrameIndex camera_track_end(const EditData &edit);
int display_frame(const EditData &edit, const session::View &view);
//   One beat of the playback: the cursor walks one frame on, and a playback that has reached the last frame the keys
//   reach stops there instead of wrapping to the start. The command that starts the playback and the window's beat
//   share this one rule.
session::View playback_beat(const EditData &edit, const session::View &view);
//   The scene camera's framing at one frame: the camera track, with the candidate a gesture is holding laid over it.
//   The handles reading, the picture and the assembly are all laid out by this one camera, so the frame that is drawn,
//   the frame that is picked and the frame that is assembled cannot part company over a camera gesture in flight.
values::SceneCamera scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame);
//   The camera this viewport looks through: the scene camera while the view is attached to it or while the editor
//   camera is not the one in use, the editor camera otherwise. Three cells - the track, the attachment and the editor
//   camera - which are the same three the view writes read.
values::SceneCamera camera_viewport_looks_through(const EditData &edit, const session::View &view, FrameIndex frame);
//   The frame this session stands on: the cursor pulled into the timeline's own range, or the start frame when there is
//   no frame to stand on at all.
FrameIndex frame_this_session_stands_on(const EditData &edit, const session::View &view);
std::size_t index_of_model(const EditData &edit, int identity);
//   The identity the model at one position carries - the number the readings write down as #3 - and 0 for a position
//   the scene does not hold.
int model_identity_at(const EditData &edit, std::size_t index);
std::string model_identity_cell(const EditData &edit, std::size_t index);
std::string model_reference(const EditData &edit, std::size_t index);
std::vector<std::string> model_order(const EditData &edit);
//   The scene's models as the state carries them: one row per instance, in the order the scene stands in, with the
//   position it stands at, the identity the readings write down and the name its asset carries.
std::vector<session::ModelRow> model_rows(const EditData &edit);
//   The model the selection stands on: the identity in the view, resolved against this value's own order.
session::CurrentModel current_model(const EditData &edit, const session::View &view);
//   The view an edit-data write hands back: while the edit data still carries the model the selection stands on, the view
//   is the one it was handed, because that model is still there. When it does not, the selection stands on the
//   edit data's first model with none of the marks that belonged to the model it left, and edit data that carries no
//   model leaves a selection that names none. A scene that holds a model always stands on one, and this is the one
//   place a write that can land a different set of models puts the selection back on one.
session::View view_on_the_edit_data(const EditData &edit, const session::View &view);

//   The names a selection holds. The asset is the one the standing model's record names; a session that stands on no
//   model holds no selection, and a bone index the skeleton does not carry is not a name.
//   Which model a call names: named says whether it named one at all, and text is then the identity written the way
//   the readings write it down (#3); a call that named none stands on the model the selection stands on. A position is
//   not an identity, so nothing here reads one as another.
bool model_a_call_names(const EditData &edit, const session::View &view, bool named, std::string_view text,
                        std::size_t *index, std::string *refusal);
//   The number an identity is written as ('#3'): a bare number is a position, and a position is not an identity, so it
//   reads as no number here.
bool model_identity_in_text(std::string_view text, int *identity);
//   The sentence a text that names no model identity is refused with, this scene's identities spelled inside it: the one
//   place that sentence is written, so every cell that names a model refuses a bad one the same way.
std::string not_a_model_identity(const EditData &edit, std::string_view text);
//   The answer's cell for "which model this is": the position, the identity and the name, all of one model.
std::string model_cell(const EditData &edit, const ModelAsset *asset, std::size_t index);

std::string main_bone_name(const session::View &view, const ModelAsset *standing);
std::vector<std::string> selected_bone_names(const session::View &view, const ModelAsset *standing);
std::vector<int> selected_morph_indices(const session::View &view, const ModelAsset *standing);
std::vector<std::string> morph_names_of(const std::vector<int> &indices, const ModelAsset *standing);
//   The candidate a gesture is holding: it belongs to one model, so another model's candidate is not this model's.
std::vector<std::string> candidate_bone_names(const session::View &view, const ModelAsset *standing);
std::vector<std::string> candidate_morph_names(const session::View &view);

//   The chain one selection carries the IK switch cell of: the chain whose goal the selection names, and no other
//   chain. A bone is its own controller, so a chain the model derives answers to the IK bone itself and a chain this
//   tool planned answers to its goal controller. A pole and the bone a chain's switch record lives on are not goals,
//   so a cell standing there would be the same fact in a second place.
const IkChain *chain_of_the_switch_cell(const session::View &view, const ModelAsset &asset, const IkChainList &chains);

}
}

export namespace mmdm {
namespace operators {

//   The product one model's motion encodes to right now: the bytes, their digest, and how many keys of each kind the
//   file it wrote carries. It is the value the evidence reading answers and the store keeps, so it lives with the cell
//   that holds it.
struct EditProductEvidence {
    bool ok = false;
    std::size_t bytes = 0;
    std::string sha256;
    //   产物里那几样键各几条（读的是写出去的那一份文件）。
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

//   The cells the state answer is computed from, one per owner: the three values' own identities and the checkpoint of
//   the history it reads. Nothing a host or a machine holds is in here, so "does this snapshot still answer" is one
//   comparison of identities and never a second counter.
struct StateStamp {
    Identity edit_version;
    Identity view;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    Identity history_checkpoint;

    bool same_version(const StateStamp &other) const;
};

//   The ceiling the store settles to once a scope closes: not a promise about how fast anything is, only a bound on
//   what one long edit may keep alive. It is this layer's cell; the reading that moves it arrives with the store's own
//   account.
constexpr long long kDefaultDerivedBudgetBytes = 1024LL * 1024 * 1024;

//   The cells a cap may drop, and the cells the account names: the droppable ones and the three cells a cap keeps - the
//   state snapshot a later call asks for, the world, whose rebuild is the most expensive thing this store holds, and
//   the batch a beat assembled that nobody has drawn yet.
constexpr std::size_t kDroppableCellCount = 10;
constexpr std::size_t kDerivedCellCount = kDroppableCellCount + 3;
inline constexpr std::array<const char *, kDerivedCellCount> kDerivedCellNames = {
    "gesture",  "profile", "max_key_frame",      "chain_plans", "row_model", "frames",    "product_evidence",
    "assembly", "rig",     "crossings_geometry", "state",       "world",     "beat_batch"};

//   The ruler every cell reports itself with: a container costs its elements at their own size plus the bytes they
//   point at, a lone cell costs what it carries, and a cell that holds nothing costs nothing. The struct a lone cell is
//   declared with is not in the account: those bytes are the shape of the thing that keeps the store, not its cost.
inline long long bytes_of_texts(const std::vector<std::string> &texts) {
    long long bytes = static_cast<long long>(texts.size() * sizeof(std::string));
    for (const std::string &text : texts)
        bytes += static_cast<long long>(text.size());
    return bytes;
}

inline long long bytes_of_model_rows(const std::vector<session::ModelRow> &rows) {
    long long bytes = static_cast<long long>(rows.size() * sizeof(session::ModelRow));
    for (const session::ModelRow &row : rows)
        bytes += static_cast<long long>(row.identity.size() + row.name.size() + row.master_bone.size());
    return bytes;
}

//   One asset's surface: the per-bone triangles and the two trees over them, the vertices they file, the hierarchy they
//   hang in, and the still mesh every frame's skin is laid from.
inline long long bytes_of_a_crossings_geometry(const CrossingsGeometry &geometry) { return geometry.bytes; }

//   A chain plan: per derived constraint the texts it names, per generated chain the names it recognized and the two
//   controllers it plans, and the tracks and constraints that came with them.
inline long long bytes_of_a_chain_plan(const IkChainPlan &plan) {
    long long bytes = 0;
    for (const IkConstraint &constraint : plan.derived) {
        bytes += static_cast<long long>(constraint.name.size() + constraint.end_name.size() +
                                        constraint.goal_bone_name.size() + constraint.goal_controller.size() +
                                        constraint.pole_controller.size());
        for (const IkConstraintLink &link : constraint.links)
            bytes += static_cast<long long>(link.bone_name.size());
    }
    for (const GeneratedArmChain &chain : plan.generated.chains) {
        bytes +=
            static_cast<long long>(sizeof(chain.side) + chain.arm_name.size() + chain.elbow_name.size() +
                                   chain.wrist_name.size() + chain.parent_bone.size() + chain.constraint_name.size() +
                                   chain.goal_controller.size() + chain.pole_controller.size() + chain.refusal.size());
        bytes += bytes_of_texts(chain.twist_names);
    }
    for (const IkConstraint &constraint : plan.generated.constraints) {
        bytes += static_cast<long long>(constraint.name.size() + constraint.end_name.size() +
                                        constraint.goal_bone_name.size() + constraint.goal_controller.size() +
                                        constraint.pole_controller.size());
        for (const IkConstraintLink &link : constraint.links)
            bytes += static_cast<long long>(link.bone_name.size());
    }
    for (const IkChainCovered &row : plan.covered) {
        bytes += static_cast<long long>(row.constraint.size()) +
                 static_cast<long long>(row.bones.size() * sizeof(BoneIndex));
    }
    bytes += bytes_of_texts(plan.overlaps);
    return bytes;
}

//   The batch one beat assembled: the scene it spelled, the display switches it carries, the handles over the
//   selection, the key those bytes are and the canvas they were laid out for. The front end that draws takes it away,
//   so a cell that still holds one is a batch nobody has drawn - and that is why a cap never drops it.
struct BeatBatchSlot {
    bool holds = false;
    std::string key;
    ViewportSite site;
    session::ViewportScene scene;
    cpu_render::DisplayOptions display;
    HandleOverlay handles;

    long long bytes() const;
};

//   The derived store: what is computed from the three values and is not one of them, one copy, held by this layer.
//   Every slot names the cells it was computed from, so a slot that still answers is one comparison. Every slot also
//   reports the bytes it holds and, when a cap may drop it, the one door that lets it go.
struct DerivedStore {
    //   The state: the answer, the stamp it was computed from, and how many times this slot computed it.
    struct StateSnapshot {
        values::AppState value;
        StateStamp stamp;
        bool holds = false;
        long long changes = 0;

        long long bytes() const;
    };
    //   A model's product evidence: the product is a function of that model's motion and its asset, so the value it
    //   was encoded from is its whole key.
    struct ProductEvidenceSlot {
        Identity edit_version;
        EditProductEvidence evidence;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The row model: the panel's rows, and the two cells they were spelled from. The value's identity carries every
    //   edit the rows are spelled from; the assets cell carries the files those rows' names came out of. A row model
    //   answers while both stand where they stood.
    struct RowModelSlot {
        Identity edit_version;
        std::string assets;
        values::RowModel rows;
        bool holds = false;
        //   How many times this slot spelled the rows: a hit does not move it.
        long long builds = 0;

        long long bytes() const;
        bool let_it_go();
    };
    //   The physics profile the edit data's own name resolves to.
    struct ProfileSlot {
        std::string name;
        PhysicsProfile profile;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The rig: the pose of one frame and the machine that computes it. Its key is the value, the view's frame key
    //   and the frame, so "does the resident pose answer this frame" is one comparison and never a second counter.
    //   The machine is built from the edit data's own profile cells: a switch of those is another machine.
    struct RigSlot {
        Identity edit_version;
        Identity frame_key;
        FrameIndex frame = -1;
        bool holds = false;
        long long changes = 0;
        std::string profile;
        int substeps = 1;
        std::unique_ptr<SkeletonEvaluator> machine;
        PoseSet poses;
        //   Whether the pose in hand is the one the controller half wrote. The half is the last step of the evaluation
        //   that made this pose, so a trip that derives that pose again (the physics write-back) clears this bit and the
        //   next read runs the half once more.
        bool solved = false;
        bool write_back_folded = false;

        long long bytes() const;
        //   Letting this answer go is not letting the machine go: the machine is the bones' own, and the next read hands
        //   it the same buffers a cap cannot take away.
        bool let_it_go();
    };
    //   The chains one asset carries: the half its own PMX IK derives and the arm chains this tool plans for it. Its
    //   key is the asset's file identity, because both halves are a function of that skeleton and of nothing else.
    struct ChainPlanSlot {
        std::string asset_key;
        std::shared_ptr<const IkChainPlan> plan;
        bool holds = false;
        //   How many times this slot planned those chains: a hit does not move it.
        long long builds = 0;

        long long bytes() const;
        bool let_it_go();
    };
    //   One asset's surface, as the crossing reads it: which bone owns which vertex and which triangle, and one tree of
    //   triangles per bone. Its key is the asset's file identity, because every part of it is read off that asset and
    //   nothing else, so two models of one file share one surface and no pose or candidate is part of the key.
    struct CrossingsSlot {
        std::string asset_key;
        std::shared_ptr<const CrossingsGeometry> geometry;
        bool holds = false;
        //   How many times this slot built that surface: a hit does not move it.
        long long builds = 0;

        long long bytes() const;
        bool let_it_go();
    };
    //   Where one leaf's keys reach: the last frame of a motion's four track lists, or of the camera track, memoised
    //   by the identity of that leaf. A key written into another model leaves this cell alone, and the cell is a
    //   last-frame query per track rather than a walk over the keys.
    struct MaxKeyFrameSlot {
        Identity leaf;
        FrameIndex frame = 0;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The real-time world: the one path-dependent preview, kept apart from the shared export history so a drag or beat
    //   can never change what the export rule answers.
    struct WorldSlot {
        std::unique_ptr<PhysicsStepper> stepper;
        Identity built_configuration;
        Identity built_evaluation;
        bool built = false;
        FrameIndex last_frame = -1;
        std::shared_ptr<const WorldState> state;
        //   The frame the write-back settled and the rows it wrote there. A pose this store computes again for that
        //   frame is folded onto those rows, so a reader of the pose reads the settled one and never the animation one.
        //   They go with the world: a world built again or thrown away has settled nothing.
        FrameIndex settled_frame = -1;
        //   One row per bone a rigid body drove, carrying the pose it settled on and the frame's own pose it was written
        //   from: that is what lets a pose computed again carry the settled one along with it.
        std::vector<WorldWrittenRow> written_back;
        //   How many substeps this store's world has taken over its whole life, plus one per world it built: a number
        //   that only grows. The stepper's own step count belongs to the world in hand and starts over with a build, so
        //   it cannot say "the world moved" across one.
        long long moves = 0;
        long long builds = 0;
        //   The account of the world this cell holds: whether the last read was a hit, and what the reads cost.
        bool hit = false;
        long long substeps = 0;
        double elapsed_ms = 0.0;

        long long bytes() const;
        //   What the write-back just wrote into the channel, taken as this world's answer for that frame.
        void hold_write_back(const std::vector<WorldWrittenRow> &rows, FrameIndex frame);
        //   The rows go with the world: a world built again, thrown away or stepped past that frame has no settled pose.
        void let_write_back_go();
    };
    //   The gesture step: what one pointer position of a held drag computes - the candidate pose that step holds and
    //   every cell the gesture takes from it. Its key is the gesture's own stable inputs (the drag request, the bones it
    //   grabbed, the frame and the pointer), never the view's identity: the step writes the view, so the identity it
    //   would be keyed by has already moved when a replay of the same pointer position asks again.
    struct GestureSlot {
        Identity edit_version;
        Identity drag;
        FrameIndex frame = -1;
        bool holds = false;
        //   Whether the last step asked was answered from this cell instead of computed.
        bool hit = false;
        long long builds = 0;
        long long hits = 0;
        session::GizmoGesture step;

        long long bytes() const;
        bool let_it_go();
    };

    //   The assets this value's records name. The cache's own key is the file on disk, not a value's identity.
    values::ParsedAssetCache assets;
    //   One entry per frame this session reached: the version it was reached under and the two cells a reader asks of
    //   a frame. A frame nobody reached is not here.
    std::map<FrameIndex, values::TimelineFrameState> frames;
    //   One slot per model, in scene order.
    std::vector<ProductEvidenceSlot> product_evidence;
    ProfileSlot profile;
    //   One slot per model, in scene order, and one for the scene's camera track: the two kinds of leaf the last frame
    //   a key stands on is read from.
    std::vector<MaxKeyFrameSlot> model_max_key_frames;
    MaxKeyFrameSlot camera_max_key_frame;
    RowModelSlot row_model;

    StateSnapshot state;
    RigSlot rig;
    WorldHistorySlot history;
    WorldSlot world;
    bool world_account_export = false;
    //   The viewport assembly: the batch this value at this view last assembled, resident - the vertex streams the
    //   widget may be holding, the asset geometry the batch points at, and the record of which instances the last beat
    //   wrote. It is not an answer keyed by a value: the batch a frame assembles is compared to the one the widget
    //   holds against the pose's own identity and this instance's version, the asset geometry is keyed by the asset
    //   file, and the model numbers it maps its pools by are one project's (another edit data clears it).
    session::ViewportAssembly assembly;
    //   The batch the last beat assembled and the drawing layer has not taken: one cell, because a beat hands over one
    //   picture at a time.
    BeatBatchSlot beat_batch;
    GestureSlot gesture;
    std::vector<ChainPlanSlot> chain_plans;
    std::vector<CrossingsSlot> crossings_geometry;

    long long bytes_of_frames() const;
    bool let_a_frame_go();
    long long bytes_of_product_evidence() const;
    bool let_an_evidence_go();
    long long bytes_of_chain_plans() const;
    bool let_a_chain_plan_go();
    long long bytes_of_crossings_geometry() const;
    long long builds_of_crossings_geometry() const;
    bool let_a_crossings_geometry_go();

    bool state_still_answers(const StateStamp &now) const;
    void hold_state(const StateStamp &now, values::AppState snapshot);
    const values::AppState &held_state() const { return state.value; }

    //   Whether the rows this store holds were spelled from that value and those files, and the one door that puts a
    //   freshly spelled row model in.
    bool rows_still_answer(const Identity &edit_version, const std::string &assets) const;
    void hold_rows(const Identity &edit_version, const std::string &assets, values::RowModel rows);

    const values::TimelineFrameState *frame_recorded_at(FrameIndex frame, const Identity &edit_version) const;

    const EditProductEvidence *product_evidence_for(std::size_t model, const Identity &edit_version) const;
    const EditProductEvidence &note_product_evidence(std::size_t model, const Identity &edit_version,
                                                     EditProductEvidence evidence);

    //   Whether the resident pose answers this value at this frame: the three cells that decide it, and nothing else.
    bool pose_stands_at(const Identity &edit_version, const Identity &frame_key, FrameIndex frame) const;
    //   The pose in hand stops being an answer to anything: a machine that was replaced no longer posed it, and a world
    //   a writer threw away had already written its bodies into it, so the next reader has to pose the frame again.
    void the_pose_no_longer_stands();
    //   The pose of one frame, one row per model: computed when the key moved, handed back otherwise. The controller
    //   half runs on that pose before it is handed back, so what a reader takes is the solved one.
    const std::vector<ModelEvaluation> &pose_at(const EditData &edit, const session::View &view, FrameIndex frame);
    //   One of this model's own chains solved on the pose this frame hands out, towards a world point of the caller's own:
    //   the machine that posed the frame runs it and puts the chain back, so the pose this store hands out next is the one
    //   it handed out before the call and nothing of the frame moves.
    IkTrialSolve trial_solve_chain(const EditData &edit, const session::View &view, FrameIndex frame, std::size_t model,
                                   BoneIndex ik_bone, const Vec3 &goal);
    //   The trip after a physics write-back derives the pose of the frame again from the motion it sampled: what the
    //   controller half wrote is not in that pose, so the next read has to run the half again.
    void pose_was_derived_again() { rig.solved = false; }
    //   What the controller half read the last time it ran on the resident pose: its own account, and how many times it
    //   has run. Both are the machine's: the half is one of its steps.
    const IkApplyReadings &ik_half() const;
    long long ik_half_runs() const;
    //   The half run again on the pose in hand, for a trip that derived that pose after the evaluation that solved it;
    //   the solved rows are published to the channel the world reads before this returns.
    void solve_controller_half(const EditData &edit, const session::View &view, FrameIndex frame);
    //   The machine that computed it: its own account is what the model usage reading answers, and null says no pose
    //   has been asked for yet (there is no account then, and nothing here invents one).
    const SkeletonEvaluator *rig_machine() const;

    //   The chains this store holds for one asset, and the one door that puts a freshly planned set in.
    const ChainPlanSlot *chain_plan_for(const std::string &asset_key) const;
    void note_chain_plan(const std::string &asset_key, std::shared_ptr<const IkChainPlan> plan);

    //   The surface this store holds for one asset, and the one door that puts a freshly built one in.
    const CrossingsSlot *crossings_for(const std::string &asset_key) const;
    void note_crossings_geometry(const std::string &asset_key, std::shared_ptr<const CrossingsGeometry> geometry);

    //   Whether this gesture step still answers that value at that frame with those drag inputs, and the two doors that
    //   put a computed step in or count a replay of one.
    bool gesture_step_answers(const Identity &edit_version, const Identity &drag, FrameIndex frame) const;
    const session::GizmoGesture *held_gesture_step() const;
    void hold_gesture_step(const Identity &edit_version, const Identity &drag, FrameIndex frame,
                           session::GizmoGesture step);
    void note_gesture_step_hit();

    //   One leaf's last key frame: the cell answers while that leaf's identity stands, and a read of the leaf is a
    //   last-frame query per track.
    FrameIndex max_key_frame_of_a_motion(std::size_t model, const MotionValue &motion);
    FrameIndex max_key_frame_of_camera(const PersistentKeyMap<CameraKeyframe> &keys);
    long long bytes_of_max_key_frames() const;
    bool let_a_max_key_frame_go();

    //   What a cap has dropped so far, one counter per cell: the price a settle charged, which no answer of the three
    //   values can say.
    struct DroppedCells {
        long long profile = 0;
        long long max_key_frame = 0;
        long long chain_plans = 0;
        long long crossings_geometry = 0;
        long long row_model = 0;
        long long frames = 0;
        long long product_evidence = 0;
        long long rig = 0;
        long long world = 0;
        long long gesture = 0;
        long long assembly = 0;
    };
    //   One row of the account: the name a reader sees, the bytes the cell holds right now, and how many times a cap
    //   dropped it.
    struct CellAccount {
        const char *name;
        long long bytes;
        long long dropped;
    };
    //   The store's own account: one row per cell, the droppable ones in the order a cap drops them and the two cells a
    //   cap keeps last, plus the sum of the rows. Parsing this fills nothing and drops nothing.
    struct Account {
        std::array<CellAccount, kDerivedCellCount> cells;
        long long total() const;
    };
    Account account() const;
    //   The bytes the cells hold: the account's own sum, so a cell is counted in one place only.
    long long held_bytes() const { return account().total(); }

    //   One cell a cap may drop: the one door that lets a unit of it go, and the counter a drop is counted on. A slot
    //   that holds one answer answers true once and false after that; a notebook lets one entry go per call. So the
    //   ladder a settle used to be is a loop over one table.
    struct ADroppedCell {
        bool (*let_one_go)(DerivedStore &);
        long long DroppedCells::*dropped;
    };
    //   The order a cap drops cells in, the cheapest to rebuild first. This table is the only place that order is
    //   written: a gesture step is one drag and one candidate, a name resolves in one lookup, a leaf's last key
    //   frame is one last-frame query per track, the chains of one asset are one derive pass plus one arm plan over
    //   the same skeleton, a row model is one pass over the value and the files its records name, a frame notebook entry
    //   and the pose of one frame are one evaluation each, and a product is an encode of a motion. The assembly goes before that pose
    //   because letting it go costs one write of each instance's vertex stream and the hash of this beat's bone rows -
    //   the pose it is spelled from is a cell of its own and outlives it - and after the evidence because the widget in
    //   hand holds the batch it took until the next beat replaces it. The pose of one frame goes next because letting it
    //   go lets go of the answer and not of the machine that gave it.
    static const std::array<ADroppedCell, kDroppableCellCount> &order_a_cap_drops_them();

    //   Settle the store to its budget: while it holds more than budget_bytes, walk that table and let cells go.
    void settle();

    long long budget_bytes = kDefaultDerivedBudgetBytes;
    DroppedCells dropped;
};

inline long long DerivedStore::StateSnapshot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = 0;
    for (const std::string *text :
         {&value.model_path, &value.model_name, &value.model_identity, &value.selected_bone_name, &value.selected_morph,
          &value.selected_controller, &value.profile, &value.profile_origin, &value.preroll_seed, &value.preview,
          &value.render_device})
        bytes += static_cast<long long>(text->size());
    bytes += bytes_of_model_rows(value.models) + bytes_of_texts(value.selected_bones) +
             bytes_of_texts(value.selected_morphs) + bytes_of_texts(value.gesture_bones) +
             bytes_of_texts(value.gesture_morphs);
    return bytes;
}

inline long long DerivedStore::ProductEvidenceSlot::bytes() const {
    if (!holds)
        return 0;
    return static_cast<long long>(sizeof(*this) + evidence.sha256.size() + evidence.problem.size());
}

inline bool DerivedStore::ProductEvidenceSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ProductEvidenceSlot{};
    return true;
}

inline long long DerivedStore::RowModelSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(assets.size());
    for (const values::Row &row : rows.rows)
        bytes +=
            static_cast<long long>(sizeof(values::Row) + row.name.size() + row.key_frames.size() * sizeof(FrameIndex));
    bytes += static_cast<long long>(rows.at_row.size()) *
             static_cast<long long>(sizeof(values::RowIdentity) + sizeof(int) + 2 * sizeof(void *));
    return bytes;
}

inline bool DerivedStore::RowModelSlot::let_it_go() {
    if (!holds)
        return false;
    *this = RowModelSlot{};
    return true;
}

inline long long DerivedStore::ProfileSlot::bytes() const {
    if (!holds)
        return 0;
    return static_cast<long long>(name.size() + profile.name.size() + profile.source_path.size() +
                                  profile.allowed_substeps.size() * sizeof(int));
}

inline bool DerivedStore::ProfileSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ProfileSlot{};
    return true;
}

inline long long DerivedStore::RigSlot::bytes() const {
    long long bytes = static_cast<long long>(profile.size());
    if (machine != nullptr) {
        bytes += bytes_of_ik_readings(machine->ik_half());
        for (const ModelEvaluation &row : machine->results())
            bytes += static_cast<long long>(sizeof(row) + row.bones.size() * sizeof(BonePose) +
                                            row.morph_weights.size() * sizeof(float) +
                                            (row.skinned_positions.size() + row.skinned_normals.size()) * sizeof(Vec3));
    }
    for (std::size_t model = 0; model < poses.size(); model++) {
        const PoseChannel &channel = poses.at(model);
        bytes += static_cast<long long>(sizeof(PoseChannel) + channel.bones.size() * sizeof(BonePoseSample));
    }
    return bytes;
}

inline bool DerivedStore::RigSlot::let_it_go() {
    if (!holds)
        return false;
    holds = false;
    solved = false;
    write_back_folded = false;
    return true;
}

inline long long DerivedStore::ChainPlanSlot::bytes() const {
    if (!holds)
        return 0;
    return plan == nullptr ? static_cast<long long>(sizeof(*this) + asset_key.size())
                           : static_cast<long long>(sizeof(*this) + asset_key.size()) + bytes_of_a_chain_plan(*plan);
}

inline bool DerivedStore::ChainPlanSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ChainPlanSlot{};
    return true;
}

inline long long DerivedStore::CrossingsSlot::bytes() const {
    if (!holds)
        return 0;
    return static_cast<long long>(sizeof(*this) + asset_key.size()) +
           (geometry == nullptr ? 0 : bytes_of_a_crossings_geometry(*geometry));
}

inline bool DerivedStore::CrossingsSlot::let_it_go() {
    if (!holds)
        return false;
    *this = CrossingsSlot{};
    return true;
}

inline long long DerivedStore::MaxKeyFrameSlot::bytes() const {
    return holds ? static_cast<long long>(sizeof(*this)) : 0;
}

inline long long DerivedStore::WorldSlot::bytes() const {
    const long long written_back_bytes = static_cast<long long>(written_back.size() * sizeof(WorldWrittenRow));
    const long long state_bytes = state == nullptr ? 0 : static_cast<long long>(state->bytes());
    return written_back_bytes + state_bytes;
}

inline long long DerivedStore::GestureSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this));
    bytes += static_cast<long long>(step.move_axis_name.size() + step.candidate_seed_pose_sha256.size() +
                                    step.candidate_seed_bone_world.size() + step.drag_controller.name.size());
    bytes += static_cast<long long>(step.drag_bones.size() * sizeof(session::GizmoDragBone));
    for (const session::GizmoBoneKey &key : step.group)
        bytes += static_cast<long long>(sizeof(key) + key.bone_name.size());
    return bytes;
}

inline bool DerivedStore::GestureSlot::let_it_go() {
    if (!holds)
        return false;
    *this = GestureSlot{};
    return true;
}

//   The batch's own bytes: the arrays it spells, and the instances it hands over at the size every instance is counted
//   at. The vertex streams it points into are the assembly's and are counted there.
inline long long BeatBatchSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this) + key.size() + handles.bytes());
    for (const session::ViewportInstanceData &instance : scene.instances)
        bytes += static_cast<long long>(session::viewport_instance_bytes(instance));
    return bytes;
}

inline bool DerivedStore::MaxKeyFrameSlot::let_it_go() {
    if (!holds)
        return false;
    *this = MaxKeyFrameSlot{};
    return true;
}

inline long long DerivedStore::bytes_of_max_key_frames() const {
    long long bytes = camera_max_key_frame.bytes();
    for (const MaxKeyFrameSlot &slot : model_max_key_frames)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_a_max_key_frame_go() {
    for (MaxKeyFrameSlot &slot : model_max_key_frames) {
        if (slot.let_it_go())
            return true;
    }
    return camera_max_key_frame.let_it_go();
}

inline long long DerivedStore::bytes_of_frames() const {
    long long bytes = 0;
    for (const auto &entry : frames)
        bytes += static_cast<long long>(sizeof(entry.second)) +
                 static_cast<long long>(entry.second.identity.preview.size() + entry.second.pose_sha256.size());
    return bytes;
}

inline bool DerivedStore::let_a_frame_go() {
    if (frames.empty())
        return false;
    frames.erase(frames.begin());
    return true;
}

inline long long DerivedStore::bytes_of_product_evidence() const {
    long long bytes = 0;
    for (const ProductEvidenceSlot &slot : product_evidence)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_an_evidence_go() {
    for (ProductEvidenceSlot &slot : product_evidence) {
        if (slot.let_it_go())
            return true;
    }
    return false;
}

inline long long DerivedStore::bytes_of_chain_plans() const {
    long long bytes = 0;
    for (const ChainPlanSlot &slot : chain_plans)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_a_chain_plan_go() {
    if (chain_plans.empty())
        return false;
    chain_plans.erase(chain_plans.begin());
    return true;
}

inline long long DerivedStore::bytes_of_crossings_geometry() const {
    long long bytes = 0;
    for (const CrossingsSlot &slot : crossings_geometry)
        bytes += slot.bytes();
    return bytes;
}

inline long long DerivedStore::builds_of_crossings_geometry() const {
    long long builds = 0;
    for (const CrossingsSlot &slot : crossings_geometry)
        builds += slot.builds;
    return builds;
}

inline bool DerivedStore::let_a_crossings_geometry_go() {
    if (crossings_geometry.empty())
        return false;
    crossings_geometry.erase(crossings_geometry.begin());
    return true;
}

inline long long DerivedStore::Account::total() const {
    long long bytes = 0;
    for (const CellAccount &cell : cells)
        bytes += cell.bytes;
    return bytes;
}

inline DerivedStore::Account DerivedStore::account() const {
    return {{CellAccount{kDerivedCellNames[0], gesture.bytes(), dropped.gesture},
             CellAccount{kDerivedCellNames[1], profile.bytes(), dropped.profile},
             CellAccount{kDerivedCellNames[2], bytes_of_max_key_frames(), dropped.max_key_frame},
             CellAccount{kDerivedCellNames[3], bytes_of_chain_plans(), dropped.chain_plans},
             CellAccount{kDerivedCellNames[4], row_model.bytes(), dropped.row_model},
             CellAccount{kDerivedCellNames[5], bytes_of_frames(), dropped.frames},
             CellAccount{kDerivedCellNames[6], bytes_of_product_evidence(), dropped.product_evidence},
             CellAccount{kDerivedCellNames[7], assembly.bytes(), dropped.assembly},
             CellAccount{kDerivedCellNames[8], rig.bytes(), dropped.rig},
             CellAccount{kDerivedCellNames[9], bytes_of_crossings_geometry(), dropped.crossings_geometry},
             CellAccount{kDerivedCellNames[10], state.bytes(), 0},
             CellAccount{kDerivedCellNames[11], world.bytes() + history.bytes(), dropped.world},
             CellAccount{kDerivedCellNames[12], beat_batch.bytes(), 0}}};
}

inline const std::array<DerivedStore::ADroppedCell, kDroppableCellCount> &DerivedStore::order_a_cap_drops_them() {
    static const std::array<ADroppedCell, kDroppableCellCount> table = {{
        {[](DerivedStore &store) { return store.gesture.let_it_go(); }, &DroppedCells::gesture},
        {[](DerivedStore &store) { return store.profile.let_it_go(); }, &DroppedCells::profile},
        {[](DerivedStore &store) { return store.let_a_max_key_frame_go(); }, &DroppedCells::max_key_frame},
        {[](DerivedStore &store) { return store.let_a_chain_plan_go(); }, &DroppedCells::chain_plans},
        {[](DerivedStore &store) { return store.row_model.let_it_go(); }, &DroppedCells::row_model},
        {[](DerivedStore &store) { return store.let_a_frame_go(); }, &DroppedCells::frames},
        {[](DerivedStore &store) { return store.let_an_evidence_go(); }, &DroppedCells::product_evidence},
        {[](DerivedStore &store) { return store.assembly.let_it_go(); }, &DroppedCells::assembly},
        {[](DerivedStore &store) { return store.rig.let_it_go(); }, &DroppedCells::rig},
        {[](DerivedStore &store) { return store.let_a_crossings_geometry_go(); }, &DroppedCells::crossings_geometry},
    }};
    return table;
}

//   The one instance: the store lives in this layer, one per process, and an implementation takes it here instead of
//   carrying it as a parameter.
DerivedStore &derived_store();

//   Every asset this value's model records name, bound into the store's one cache: a record's source path is the one
//   naming of "which file this model came from", and the cache is the one place that path becomes a parsed asset.
void bind_assets(const EditData &edit);

//   The chains one asset carries, read through the store's own cell: planned now when that cell does not answer yet.
//   Whether this call found the cell and how many times it planned come with the plan, and a model whose own PMX IK
//   cannot be read as chains answers no plan with the reason.
struct ChainPlanLookup {
    const IkChainPlan *plan = nullptr;
    bool hit = false;
    long long builds = 0;
    std::string problem;
};
ChainPlanLookup chains_planned_for(const ModelAsset &asset);

//   The surface one asset carries, read through the store's own cell: built now when that cell does not answer yet, so a
//   second model of the same file and a second call pay one comparison. Empty when the store could not hold it.
const CrossingsGeometry &crossings_geometry_of(const ModelAsset &asset);

//   The non-bone controllers that asset's plan names, as the one list every reading of them consults: rows, markers,
//   pick candidates and the two doors that answer where a controller stands. Empty when its plan cannot be read at all.
PlannedControllers planned_controllers_of(const ModelAsset &asset);

//   The asset one position stands for: null when its record names no file this session could parse.
const ModelAsset *asset_of(const EditData &edit, std::size_t index);
//   The physics profile the edit data's own cell names, resolved once per name it spells.
const PhysicsProfile &resolved_profile(const EditData &edit);
//   Where the keys of one model reach: read off that model's own motion identity through the store's cell, so a
//   write into one model recomputes that model alone and a read is one comparison per model.
FrameIndex max_key_frame_of_model(const EditData &edit, std::size_t model);

}
}

export namespace mmdm {
namespace operators {

//   The world's own account, read now: builds over this slot's life, retained-state restarts and the frames replayed
//   after one on the export rule, whether the last read was a hit and the substeps it took, the steps and pre-roll of
//   the world that answered it, moves (substeps plus builds) over the slot's life, and how long the last read took.
//   None of it is a cell of any of the three values.
struct WorldAccount {
    long long world_builds = 0;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    bool hit = false;
    long long substeps = 0;
    long long steps = 0;
    //   The substeps the world has taken plus the worlds it has built, over this store's whole life: it never goes back,
    //   so a reader asking "did the world move" can compare it across a build.
    long long moves = 0;
    double elapsed_ms = 0.0;
    //   What the pre-roll of the world in hand ran, and whether there was a world to ask: the two lengths it was seeded
    //   with, the dynamic bodies it moved, the steps it took and the residuals it settled to.
    bool has_preroll = false;
    PhysicsSettlingReport preroll;
};

//   What one read of the world did: whether it was a hit (the world took no substep) and the first frame it walked
//   (-1: it walked none).
struct WorldRead {
    bool hit = false;
    FrameIndex walked_from = -1;
};

//   What one beat did to the world: whether the world had to be carried to the cursor first (that beat takes no
//   substep of its own) and whether it advanced a frame from there.
struct WorldBeat {
    bool carried = false;
    bool advanced = false;
};

//   One beat of the real-time preview: the world in hand takes one frame's worth of substeps where it stands. Edit data
//   whose physics cell is off, and a view that is not the real-time preview, advance nothing: the export preview walks
//   its world inside the read that needs it. The world is a cache here as everywhere, so no cell of the three values
//   moves; a world that is not on the cursor is carried there by the read door and this beat takes no substep.
WorldBeat world_advances_one_beat(const EditData &edit, const session::View &view);

//   Bring the world the store holds to this frame: the one place a frame moves the world. The real-time rule carries
//   the world it has to that frame and steps once there, however far the jump; the export rule answers from the
//   shared history, stepping from the nearest retained state or from a fresh seed. The world is a cache, so
//   this call is invisible to every answer of the three values - it changes what the next read costs and nothing that
//   any of them holds. Edit data whose physics cell is off runs no world; the frame's own pose is computed and nothing
//   is built. The frame is in the value's own [start, end] segment: the calls that move the cursor refuse the ones that
//   are not, so this door never has to clamp one.
WorldRead world_stands_on_frame(const EditData &edit, const session::View &view, FrameIndex frame);

//   The rows one frame's write-back wrote, folded into the pose this store hands out for that frame: the rows go into the
//   channel, the trip that runs after a write-back derives the pose from them, and the frame's own rows come back
//   afterwards. True when the fold ran; the pose it leaves is not solved, so the caller's next read of the pose runs the
//   controller half on it exactly as a reader of a walked frame does.
bool write_back_folded_into_the_pose(const EditData &edit, const session::View &view, FrameIndex frame,
                                     std::span<const WorldWrittenRow> rows);

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. False when the
//   store holds no world to throw away. The next read builds one again.
bool reset_world();

//   The world's account, read now. Parsing it fills nothing, drops nothing and moves no frame.
WorldAccount world_account();
WorldAccount world_account_for_view(const session::View &view);

}
}
