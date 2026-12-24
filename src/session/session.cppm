module;

#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>
#include <utility>

export module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

export namespace mmdm {

//   The part of the project file that talks about this model and nothing else, plus the file the model itself came
//   from: where a model stands is one fact, and the reference in a saved project is that same fact written down. A
//   model whose record carries no reference answers with its own source.
class ModelRecord {
  public:
    ModelRecord();
    ModelRecord(std::string source_path, std::string reference);

    const Identity &identity() const { return identity_; }
    const std::string &source_path() const { return source_path_; }
    const std::string &reference() const { return reference_; }

  private:
    Identity compute() const;

    Identity identity_;
    std::string source_path_;
    std::string reference_;
};

//   One model of the edit data: its number in the pool, its action and its record. Where the model stands is not a
//   cell here: it is the pose of its root bone, which is a key inside the action.
class Model {
  public:
    Model();
    Model(int model_identity, MotionValue motion, ModelRecord record);

    const Identity &identity() const { return identity_; }
    int model_identity() const { return model_identity_; }
    const MotionValue &motion() const { return motion_; }
    const ModelRecord &record() const { return record_; }

  private:
    Identity compute() const;

    Identity identity_;
    int model_identity_ = 0;
    MotionValue motion_;
    ModelRecord record_;
};

//   The edit data: every fact an edit can change, and nothing an edit can only derive. Models are held in slot
//   order and order() is the permutation that says which slot stands where, so moving a model writes one leaf.
class EditData {
  public:
    EditData();
    EditData(PersistentVector<Model> model_slots, PersistentVector<int> order,
             PersistentKeyMap<CameraKeyframe> camera_keys, ProjectValue project);

    const Identity &identity() const { return identity_; }

    std::size_t models() const { return order_.size(); }
    //   Precondition: position < models(). Null means the position names no model.
    const Model *model_at(std::size_t position) const;
    const MotionValue *motion_of(std::size_t position) const;
    const PersistentKeyMap<CameraKeyframe> &camera_keys() const { return camera_keys_; }
    const ProjectValue &project() const { return project_; }
    FrameIndex start_frame() const { return project_.timeline().start_frame(); }
    int fps() const { return project_.timeline().fps(); }
    const PersistentVector<int> &order() const { return order_; }
    const PersistentVector<Model> &model_slots() const { return model_slots_; }

    //   The same value with one model in another slot. Every other part keeps the identity it already carries; only
    //   the root is made again, because one of its children moved.
    EditData with_model_at(std::size_t slot, Model model) const;

  private:
    Identity compute() const;

    Identity identity_;
    PersistentVector<Model> model_slots_;
    PersistentVector<int> order_;
    PersistentKeyMap<CameraKeyframe> camera_keys_;
    ProjectValue project_;
};

template <> struct VectorElementBytes<Model> {
    static void write(CanonicalBytes &out, const Model &value);
};

}

export namespace mmdm {

//   Who writes the local of one node of one model, which is the one question a binding point is answered by: a node that
//   writes its own local can be bound, and a bone a chain solve or a physics write-back writes cannot. A name neither a
//   bone nor a planned controller names nothing at all, so it can carry no record either.
enum class NodeLocalWriter { Missing = 0, TheNodeItself, ItsControllerTrack, AnIkChain, ThePhysicsWriteBack };

NodeLocalWriter node_local_writer(const ModelAsset &asset, const PlannedControllers &planned, const std::string &name);

}

export namespace mmdm {
namespace session {

//   One history checkpoint keeps one version's root: measured at about 32 KB per checkpoint on a one-model session, so
//   this cap is about 32 MB of retained history. The oldest checkpoints go first; the newest value is never dropped.
constexpr std::size_t kUndoHistoryCheckpoints = 1024;

//   One value of the history: the edit data as it stood after that step. The first checkpoint is the value before the
//   first step and carries no label. A checkpoint is the value at that moment: once it is written, nothing writes it
//   again.
struct Checkpoint {
    std::string label;
    EditData value;
};

//   The history is a string of checkpoints with a cursor on the checkpoint the session holds. Three calls write it and
//   no other call does: a checkpoint appends the value the session now holds, and undo / redo move the cursor.
class EditStack {
  public:
    //   Appends the value this session holds. It becomes a checkpoint only when the value is not the one the cursor
    //   already names: a step that lands the value it started from is not a step (and it is not allowed to end the
    //   redo tail either). Answers whether it appended.
    bool push_checkpoint(std::string label, const EditData &value);

    std::size_t depth() const { return checkpoints_.empty() ? 0 : checkpoints_.size() - 1; }
    std::size_t cursor() const { return cursor_; }
    //   The identity of the value the cursor stands on: the other half of the one invariant the history carries
    //   (the session's edit data is always the checkpoint its cursor names).
    Identity history_checkpoint_identity() const;

    //   The step above the cursor (what an undo takes back) and the step below it (what a redo puts back). Their
    //   values are where that step lands: the value before the step above, the value after the step below.
    const Checkpoint *checkpoint_above() const;
    const Checkpoint *checkpoint_below() const;
    const EditData *value_above() const;
    const EditData *value_below() const;
    void set_cursor(std::size_t cursor);

    void clear();
    void start_history_over(const EditData &value);

  private:
    std::vector<Checkpoint> checkpoints_;
    std::size_t cursor_ = 0;
};

}
}

export namespace mmdm {
namespace values {

//   One session's parsed assets. The key is the identity of the file on disk (path, bytes, when it was
//   written): a second instance of a file this session already parsed takes the same object back, so nothing
//   is read twice, nothing is parsed twice, and the bytes exist once however many instances stand for them.
class ParsedAssetCache {
  public:
    //   The one door every load path of this session shares. nullptr plus an error when the file cannot be parsed.
    std::shared_ptr<const ModelAsset> asset_for(const AssetKey &key, std::string *error, LoadStats *stats);
    //   The read door: the asset this session already parsed for that path, or null. It parses nothing.
    const ModelAsset *asset_parsed_for(const std::string &path) const;
    long long parses() const { return parses_; }
    long long hits() const { return hits_; }
    std::size_t asset_count() const { return slots_.size(); }
    //   The key each asset was recognised by, by the number the cache handed that asset: what was compared,
    //   not what the file happens to be now.
    std::string key_of(std::size_t asset_id) const;

  private:
    struct Slot {
        AssetKey key;
        std::string key_text;
        std::shared_ptr<const ModelAsset> asset;
    };
    std::vector<Slot> slots_;
    std::size_t id_cursor_ = 0;
    long long parses_ = 0;
    long long hits_ = 0;
};

} // namespace values
}

export namespace mmdm {
namespace values {

//   The asset a position's model stands for: the record's source path is the one naming of "which file this model
//   came from", and the cache is the one place that path is turned into the parsed asset. Null when the path names
//   no asset this session parsed (a model the loading road put in without a file).
const ModelAsset *asset_of_model(const EditData &edit, const ParsedAssetCache &assets, std::size_t position);

//   The assets of every position, in model order: what the operator layer reads a skeleton or a morph list from.
std::vector<const ModelAsset *> model_assets_of(const EditData &edit, const ParsedAssetCache &assets);

//   The two tables a physics or an evaluation call reads. Both come out of the same three things -- the edit data,
//   the assets and the position -- so a call that names a model reads the same asset every door hands over.
std::vector<EvaluationModelSource> evaluation_model_sources_of(const EditData &edit, const ParsedAssetCache &assets);
std::vector<PhysicsModelSource> physics_model_sources_of(const EditData &edit, const ParsedAssetCache &assets);

}
}

export namespace mmdm {

//   A write door: a pure function from the old edit data and one edit to the new edit data. There is no derived storage,
//   no writable reference and no session in any of these signatures. A write that cannot land (a position that names no
//   model, a key to delete that is not there) returns the old value unchanged and names the reason.

struct BoneKeyWrite {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = true;
    //   Where this bone's own track already stands in the motion's list, when the caller has read it: the write then
    //   keys that track in place instead of walking the list to find it again.
    std::size_t track = kNoSuchTrack;
    BoneKeyframe key;
};
EditData write_a_bone_key(const EditData &old, const BoneKeyWrite &write, std::size_t *removed = nullptr,
                          std::string *problem = nullptr);

struct MorphKeyWrite {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool has_key = true;
    MorphKeyframe key;
};
EditData write_a_morph_key(const EditData &old, const MorphKeyWrite &write, std::size_t *removed = nullptr,
                           std::string *problem = nullptr);

struct ControllerKeyWrite {
    std::size_t model = 0;
    std::string name;
    //   A controller the motion does not carry yet grows a track here; where it is captured is the plan's fact, not
    //   this write's.
    bool has_track = true;
    //   frame < 0 = this write only says the track exists; it writes no key.
    FrameIndex frame = -1;
    bool has_key = true;
    BoneKeyframe key;
};
EditData write_a_controller_key(const EditData &old, const ControllerKeyWrite &write, std::size_t *removed = nullptr,
                                std::string *problem = nullptr);

//   A controller track going out because a bone key took its name: one bone has one source, so the track that
//   carried the same name leaves whole. This is a write of its own, not a flag on a controller key write.
struct ControllerTrackDrop {
    std::size_t model = 0;
    std::string name;
};
EditData drop_controller_track_named(const EditData &old, const ControllerTrackDrop &write,
                                     std::string *problem = nullptr);

struct IkSwitchWrite {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = true;
    IkKeyframe key;
};
EditData write_an_ik_switch(const EditData &old, const IkSwitchWrite &write, std::size_t *removed = nullptr,
                            std::string *problem = nullptr);

//   Whether the target a record names still stands: the model the number names, and the bone of that model's skeleton. A
//   value holds neither, so the two answers are read off the scene and arrive together, and one enum says which of them
//   is missing.
enum class ExternalParentTarget { Stands = 0, NoSuchModel, NoSuchBone, Unreadable };

//   One node's record at one frame. A record naming no target says the node hangs on nothing from that frame on, which is
//   the write that ends a binding, and taking the frame's record out whole is a write of its own: it hands the frame back
//   to the record before it, so it names no target either. The two facts below are read by the caller, because a value
//   holds no skeleton.
struct ExternalParentWrite {
    std::size_t model = 0;
    std::string node;
    FrameIndex frame = 0;
    bool has_a_target = false;
    bool delete_the_record = false;
    int target_model = 0;
    std::string target_bone;
    NodeLocalWriter writer = NodeLocalWriter::Missing;
    ExternalParentTarget target = ExternalParentTarget::Stands;
    //   Whether this frame's dependency graph already carries the target above the node, so this one more edge would make
    //   the two read each other. The caller computes it on the scene, where the skeletons are.
    bool closes_a_ring = false;
};
EditData write_an_external_parent(const EditData &old, const ExternalParentWrite &write,
                                  std::string *problem = nullptr);

//   A run of one track's keys gone at once: which model, which of the motion's track lists the name stands in, and the
//   frames that go. The value is what the same deletions one key at a time would leave - a track that keeps no key keeps
//   its place in the list, so whether an empty one leaves is the caller's own write, made on the value this one hands
//   back.
enum class TrackKeys { Bone, Morph, Controller };
struct TrackKeysDelete {
    std::size_t model = 0;
    TrackKeys track = TrackKeys::Bone;
    std::string name;
    std::vector<FrameIndex> frames;
};
EditData delete_keys_of_a_track(const EditData &old, const TrackKeysDelete &write, std::string *problem = nullptr);

//   A whole action replacing the one a model carries: the keys alone, because the action does not remember the file.
struct MotionWrite {
    std::size_t model = 0;
    MotionValue motion;
};
EditData write_motion(const EditData &old, const MotionWrite &write, std::string *problem = nullptr);

//   A whole action folded into the one a model carries: every key moves by the same amount, and a track is matched by
//   its name, so a key that lands where an old key stands replaces that record. A shift that would carry a key past the
//   highest frame a frame number holds refuses the whole action: not one key of it lands.
struct MotionMergeWrite {
    std::size_t model = 0;
    MotionValue motion;
    FrameIndex shift = 0;
};
EditData merge_motion(const EditData &old, const MotionMergeWrite &write, std::string *problem = nullptr);

//   A model entering the value. The number comes from the pool's cursor unless the write carries one (a model
//   coming back from an undo has its own number and the cursor rises to meet it).
struct ModelAddWrite {
    Model model;
    std::size_t at = 0;
    bool has_an_identity = false;
    int identity = 0;
};
EditData add_a_model(const EditData &old, const ModelAddWrite &write, std::string *problem = nullptr);

EditData remove_a_model(const EditData &old, std::size_t at, std::string *problem = nullptr);

EditData move_a_model(const EditData &old, std::size_t from, std::size_t to, std::string *problem = nullptr);

struct CameraKeyWrite {
    FrameIndex frame = 0;
    bool has_key = true;
    CameraKeyframe key;
};
EditData write_a_camera_key(const EditData &old, const CameraKeyWrite &write, std::size_t *removed = nullptr,
                            std::string *problem = nullptr);

//   A file's camera keys folded onto the track the scene carries, by the same rules the models' actions are folded by:
//   every key moves by the same amount and a key that lands at a frame the track already has replaces that record.
struct CameraTrackWrite {
    std::vector<CameraKeyframe> keys;
    FrameIndex shift = 0;
};
EditData write_camera_track(const EditData &old, const CameraTrackWrite &write);
EditData merge_camera_track(const EditData &old, const CameraTrackWrite &write, std::string *problem = nullptr);

//   The edit data's other segments: the number pool's cursor, the timeline span, gravity, the object list, and the
//   segments this version only writes back.
EditData write_project(const EditData &old, const ProjectValue &project);
}

export namespace mmdm {
namespace values {

//  Controller = 一个非骨控制器自己那一行（骨型控制器不进这一档：它仍然只是一行骨）。
enum class RowKind { Model, Group, Bone, Morph, Camera, Controller };

const char *row_kind_name(RowKind kind);
bool row_kind_named(const std::string &name, RowKind *out);

//   组行的那一档，闭集：一个显示枠、没有显示枠列出的那几根骨、控制器、以及形态的一个类别。非组行的这一格是
//   None。形态类别只写在号那一格里，这一档只说"它按类别寻址"，不再另存一遍类别。
enum class RowGroup { None, DisplayFrame, Ungrouped, Controllers, Morph };

//   一组身份的四个格子：哪一类、第几个、组的那一档、以及它属于哪一个模型。没有字符串，可平凡拷贝：它能便宜地
//   进选择集、载荷与持久化值。文本拼法只此一处：第一号模型是 <kind>:<number>（模型行就是 model:0），之后的模型
//   带自己的前缀 model:<n>/<kind>:...（它的模型行是 model:<n>）。寻址按这一串，不按可见位置。
struct RowIdentity {
    RowKind kind = RowKind::Model;
    int index = 0;
    RowGroup group = RowGroup::None;
    //  模型行的身份是 model:<model>，它的 index 不被读；其余行的 index 是模型内的号（组行按它那档读：形态类别
    //  组读出的号就是类别）。
    int model = 0;

    bool operator==(const RowIdentity &) const = default;
    std::string text() const;
};
static_assert(std::is_trivially_copyable_v<RowIdentity>, "a row identity is a value of four numbers");

//   身份那四格合成一个哈希：查一条行只哈希四个整数，不经过文本。
struct RowIdentityHash {
    std::size_t operator()(const RowIdentity &identity) const;
};

//  一条行身份怎么拼：那些拒绝里点名的那一串，只写这一处（拼法就在 text() 那一处实现里）。
std::string row_identity_syntax_text();
bool parse_row_identity(const std::string &text, RowIdentity *out);

}
}

export namespace mmdm {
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

std::vector<std::string> render_device_names();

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
    std::string render_device; // 这一跑用哪个渲染器（不进工程文件）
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

export namespace mmdm {
namespace values {

struct AppState {
    bool has_motion = false;
    std::string model_path;
    std::string model_name;
    //   当前模型就是选择里那一格：present=false 就是"没有"，这一格自己说，不留一个并行的 bool。
    session::CurrentModel current_model;
    //   它的身份（#3 那种形式，与下标是两件事）：窗口、结构视图与读数报的是同一串。
    std::string model_identity;
    //   场景的模型（每一份的位置、身份与名字，位置序）：顺序是编辑数据，所以在读数里它自己是一格，不由下标反推。
    std::vector<session::ModelRow> models;
    int frame = -1;
    int selected_bone = -1;
    std::string selected_bone_name;
    //   整组选中的骨（身份 = 骨的名字，按点击顺序，最后一个就是主选中）：单值那一格是它的最后一个。
    std::vector<std::string> selected_bones;
    //   整组选中的形态（身份 = 形态的名字，按点击顺序，最后一个就是主选中）：与骨那一对同形。
    std::vector<std::string> selected_morphs;
    std::string selected_morph;
    //   选择此刻站在场景相机上（一份场景一台）：选中它时骨那一组是空的，它也不在骨、形态与控制器任何一组里。
    bool selected_camera = false;
    //   选中的那一个非骨控制器（名字即身份，与选择里那一格同源）：空 = 控制器不在选择里。
    std::string selected_controller;
    //   视角附着那一格：视口此刻用的是场景相机这一帧的取景（View 菜单那一行与读数读的是同一格）。
    bool view_attached = false;
    std::size_t bones = 0;
    std::string profile;
    std::string profile_origin;
    //   生效的预滚四格与它的来源（profile / document）：读数报的是它，不是 profile 那份默认。
    std::string preroll_seed;
    int preroll_blend_steps = 0;
    int preroll_hold_steps = 0;
    InterpolationCurve preroll_curve;
    std::string preroll_source;
    int substeps = 0;
    double step_seconds = 0.0;
    //   The gravity the edit data this session runs on carries: the one cell every world input is resolved from.
    Vec3 gravity;
    bool physics = false;
    std::string preview;
    std::string render_device;
    //   手势覆盖握着的那几根骨（身份 = 骨的名字；空 = 手上没有候选姿态），候选的帧不在这里。
    std::vector<std::string> gesture_bones;
    //   候选姿态里形态权重那几格（身份 = 形态的名字），与骨头那一对同形：一个数组说身份，一格说个数。
    std::vector<std::string> gesture_morphs;
};

}
}

export namespace mmdm {

namespace values {

enum class Phase {
    EditDigest,
    MotionEncode,
    ViewportAssembly,
    EvaluationReplay,
    State,
    //  拼一份行模型：结构视图与时间视图读的是同一份，一次版本只在这里付一次钱。
    RowModel,
    OutlineAndLiveRange,
    RealTimeWorldAdvance,
    //   A beat that found the picture it would assemble already in hand: it assembled nothing and handed
    //   nothing over, so for this cell only the count says anything.
    ViewportBeatSkipped,
    //   画进视口控件的那个回合的三段：交接并提交（把这一批交给绘制处、把排队的更新送进设备）、上传（把这
    //   一拍变脏的字节与贴图铺进更新批）、绘制（把这一帧记进调用方的目标）。三段由控件与绘制核心各自
    //   计时，记在这里，于是每一段都有次数、累计与逐拍样本。
    ViewportBeatHandOver,
    ViewportBeatUpload,
    ViewportBeatDraw,
    Count,
};

constexpr int kPhaseCount = static_cast<int>(Phase::Count);

//   每一格留多少个最近的读数：够一轮拍子的中位数与 p95，又仍然只是一条读数。
constexpr int kPhaseSamples = 4096;

const char *phase_name(Phase phase);

struct PhaseReading {
    long long calls = 0;
    double ms = 0.0;
};

struct PhaseTotals {
    PhaseReading phase[kPhaseCount];
};

PhaseTotals phase_totals();

//   One reading of a phase the caller measured itself, in microseconds: the same count and duration the
//   timer's own destructor records, for a phase whose stretch is measured somewhere else.
void phase_note_us(Phase phase, double us);

//   The last that many durations of one phase in microseconds, oldest first: what a reader that wants a median asks
//   for, and never more than the ledger holds.
std::vector<double> phase_recent_us(Phase phase, int wanted);

class PhaseTimer {
  public:
    explicit PhaseTimer(Phase phase);
    ~PhaseTimer();
    PhaseTimer(const PhaseTimer &) = delete;
    PhaseTimer &operator=(const PhaseTimer &) = delete;

  private:
    Phase phase_;
    std::chrono::steady_clock::time_point began_;
};

}
}

export namespace mmdm {
namespace session {

//   One key the row model picked: which row and which frame. The row is the identity itself, so a key never has to be
//   parsed back into a row and two keys that name one row are equal as four numbers.
struct SelectedKey {
    values::RowIdentity row;
    FrameIndex frame = -1;
    bool operator==(const SelectedKey &) const = default;
};
//   How one selected key is written into bytes: the row it names and the frame it stands on.
struct SelectedKeyBytes {
    static void write(CanonicalBytes &out, const SelectedKey &value);
};
using SelectedKeys = PersistentVector<SelectedKey, SelectedKeyBytes>;

//   The keys the time view picked, in the order they were picked and once each, with the cell the last click landed
//   on. A shift click lays a block from that anchor to the cell it hits, so the anchor is a cell of this value and not
//   of the widget. It is not an edit and it does not enter a project file, but it is what the next write acts on.
struct KeySelection {
    SelectedKeys keys;
    SelectedKey anchor;

    bool present() const { return !keys.empty(); }
    //   The key the last click landed on: the last one picked, or the anchor when the set holds none.
    const SelectedKey &main() const { return keys.empty() ? anchor : keys.at(keys.size() - 1); }
    bool holds(const SelectedKey &key) const { return keys.index_of(key) != keys.size(); }
    bool operator==(const KeySelection &) const = default;
};

//   What is selected. The model is named by its number in the pool, not by the slot it happens to stand in, so a
//   reorder leaves the selection on the same model. Every set here carries the identity of what it holds, so a view
//   reads one value per set instead of writing the elements out again.
struct Selection {
    int model_identity = 0;
    PersistentVector<BoneIndex> bones;
    std::string controller;
    PersistentVector<std::string> morphs;
    bool on_scene_camera = false;
    KeySelection keys;

    bool empty() const { return bones.empty() && controller.empty() && morphs.empty() && !on_scene_camera; }
    BoneIndex main_bone() const { return bones.empty() ? -1 : bones.at(bones.size() - 1); }
    std::string main_morph() const { return morphs.empty() ? std::string() : morphs.at(morphs.size() - 1); }
};

//   Which of the window's panes are shown. A panel has no scroll position here: that belongs to the window.
struct AppViewFlags {
    bool viewport = true;
    bool timeline = true;
    bool structure = true;
    bool properties = true;
    bool console = false;
    bool help = false;
};

enum class AppPanel { Viewport, Timeline, Structure, Properties, Console, Help };
const char *app_panel_name(AppPanel panel);
bool app_panel_from_name(const std::string &name, AppPanel *out);
std::vector<std::string> app_panel_names();
//   Every panel this session knows, in the order a reading lists them.
const std::vector<AppPanel> &app_panels();
const bool *panel_cell(const AppViewFlags *views, AppPanel panel);
bool *panel_cell(AppViewFlags *views, AppPanel panel);

//   The view: where the cursor stands, what is selected, which candidate pose is in hand, the gesture the pointer
//   is in the middle of, where the preview starts, whether the viewport looks through the scene camera, the editor
//   camera, the panels that are shown, whether the timeline is playing, the renderer the frames are drawn with and
//   the display switches. Every field is a value; the only way to another view is a write door that builds one.
class View {
  public:
    View();
    View(FrameIndex cursor, Selection selection, GestureOverride candidate, std::string preview, bool attached,
         EditorCamera editor_camera, AppViewFlags panels = AppViewFlags(),
         cpu_render::DisplayOptions display = cpu_render::DisplayOptions(), bool overlay = false, bool playing = false,
         std::string render_device = cpu_render::kCpuRendererName, GizmoGesture gesture = GizmoGesture());

    const Identity &identity() const { return identity_; }
    FrameIndex cursor() const { return cursor_; }
    const Selection &selection() const { return selection_; }
    const GestureOverride &candidate() const { return candidate_; }
    //   The gesture the pointer is in the middle of: it has one home, this cell, so a new value is a new view and
    //   no one has to ask whether the gesture still belongs to the value it was started on.
    const GizmoGesture &gesture() const { return gesture_; }
    const std::string &preview() const { return preview_; }
    bool attached() const { return attached_; }
    const EditorCamera &editor_camera() const { return editor_camera_; }
    const AppViewFlags &panels() const { return panels_; }
    const cpu_render::DisplayOptions &display() const { return display_; }
    bool overlay() const { return overlay_; }
    //   Whether the timeline is playing. It is a cell of this value because the call that flips it writes the view
    //   and nothing else: a session whose cell lived on the host would be written around the operator door.
    bool playing() const { return playing_; }
    //   The renderer this run draws its frames with, for the same reason the play switch is here: the call that
    //   chooses another one writes the view and nothing else.
    const std::string &render_device() const { return render_device_; }
    //   The projection a reader of one frame's bytes declares: the cells that change what that frame evaluates to.
    //   The cursor is not one of them -- the frame is already the key, so scrubbing back to a frame it has been on
    //   reads the answer that frame already has. The gesture is not one of them either: it moves handles, it does
    //   not change what this frame evaluates to.
    const Identity &frame_key() const { return frame_key_; }
    //   The projection the picture declares: the frame it draws and every cell drawing it reads out of the view,
    //   the gesture among them -- a drag draws the handles it is moving -- and the preview, which says how the world
    //   walks to that frame.
    const Identity &picture_key() const { return picture_key_; }

  private:
    Identity compute() const;
    Identity compute_frame_key() const;
    Identity compute_picture_key() const;

    FrameIndex cursor_ = -1;
    Selection selection_;
    GestureOverride candidate_;
    std::string preview_ = kPreviewExport;
    bool attached_ = false;
    EditorCamera editor_camera_;
    AppViewFlags panels_;
    cpu_render::DisplayOptions display_;
    bool overlay_ = false;
    bool playing_ = false;
    std::string render_device_ = cpu_render::kCpuRendererName;
    GizmoGesture gesture_;
    Identity identity_;
    Identity frame_key_;
    Identity picture_key_;
};

}
}

export namespace mmdm {
namespace session {

//   The view's write doors: pure functions from the old view and one edit to the new view. A view write has no
//   delta: nothing here enters an undo history and nothing here enters a project file.

//   The view a session is born with: a front end with a real window stands on the real-time preview, draws its frames
//   with the gpu renderer and starts at the frame the edit data starts on; a front end with no window is the export rule
//   and the cpu raster. The three defaults are here and nowhere else, so the window and the command line are born the
//   same way.
View birth_view(FrameIndex start_frame, bool a_real_window);

View write_cursor(const View &old, FrameIndex frame);
View write_selection(const View &old, const Selection &selection);
//   An empty candidate is how a candidate is dropped: the value carries its own frame and model, so a cursor or a
//   model that moved on has already dropped it without anyone writing anything.
View write_candidate(const View &old, const GestureOverride &candidate);
void write_candidate_bytes(CanonicalBytes &out, const GestureOverride &candidate);
//   The gesture the pointer is in the middle of. It is a cell of the view like any other, so a step of it is a
//   whole view: the picture key that says which picture the gesture drew is derived from the cell, never behind it.
View write_gesture(const View &old, const GizmoGesture &gesture);
View write_preview(const View &old, const std::string &preview);
View write_view_attachment(const View &old, bool attached);
View write_editor_camera(const View &old, const EditorCamera &camera);
View write_panels(const View &old, const AppViewFlags &panels);
View write_display(const View &old, const cpu_render::DisplayOptions &display, bool overlay);
//   The play switch: whether the beat walks the timeline. It changes what this session does next, not the bytes of
//   any frame, so it is a cell of the view and of nothing else.
View write_playback(const View &old, bool playing);
//   The renderer the frames of this run are drawn with. The viewport keeps drawing with its own device; what this cell
//   decides is the renderer render_frame draws with when the call names none.
View write_render_device(const View &old, const std::string &device);
//   The framing handed back to the editor camera: the camera candidate is dropped and the camera that takes over
//   is the one the caller sampled, in one value.
View write_framing_handed_back(const View &old, const EditorCamera &camera);

//   The key set after one click: the clicked cell and the block a shift click lays from the anchor, under the same
//   three modes the row selection speaks. The anchor becomes the clicked cell, so the next range starts where this
//   one ended. Order is the pick order, once each, and the clicked key is the main one (the last).
Selection selection_after_a_key_click(const Selection &old, const SelectedKey &clicked,
                                      const std::vector<SelectedKey> &range, values::SelectMode mode, bool extend);

//   The key set after a block of one row's keys, taken in the frame order the block comes in: the set the same clicks
//   would leave, once instead of once per key. Frames the set already holds move to the main place and are not doubled.
Selection selection_after_a_key_block(const Selection &old, const values::RowIdentity &row,
                                      const std::vector<FrameIndex> &frames, values::SelectMode mode);

//   The selection after one click, as a function of the selection before it: a click names a bone, a controller, a
//   morph or the scene camera, and the mode says whether it replaces the set, joins it or leaves it.
Selection selection_after_a_bone_click(const Selection &old, BoneIndex bone, values::SelectMode mode);
Selection selection_after_a_controller_click(const Selection &old, const std::string &name, values::SelectMode mode);
Selection selection_after_a_morph_click(const Selection &old, const std::string &name, values::SelectMode mode);
Selection selection_after_a_camera_click(const Selection &old, values::SelectMode mode);
//   The selection cleared, on the model it already stood on: the reorder door lands here.
Selection selection_cleared(const Selection &old);
//   The key set and the anchor it extends from, both gone: the keys are one cell of the selection and this is the
//   door that empties it. Every other mark of the selection - the bones, the controller, the morphs, the camera, the
//   model it stands on - is left as it is.
Selection keys_cleared(const Selection &old);

//   A click on nothing: the bones, the controller and the scene camera go; the morphs and the model stay.
Selection selection_without_its_marks(const Selection &old);
//   The selection standing on another model: bones belong to one model, so the set goes with the model it named.
Selection selection_on_model(const Selection &old, int model_identity);

}
}

export namespace mmdm {

namespace values {

//  形态行的那一格：这一种形态被权重驱动之后会不会改变画面。不是形态行的那一行没有这一格（读数里是 null）。
enum class MorphPicture { NotAMorph, Changes, DoesNotChange };

struct Row {
    RowIdentity identity;
    std::string name;
    int level = 0;
    //  父行就是上面那条行；顶级行没有父（level 0）。父子按身份说，不按可见位置。
    std::optional<RowIdentity> parent;
    bool special = false;
    MorphPicture picture = MorphPicture::NotAMorph;
    std::vector<FrameIndex> key_frames;
};

//  哪一类行：身份说不出的那一格都收在这里（组行按它带的那一个标签分成四类，特殊枠单独一类），
//  读者照它查自己的那本目录，不再各自拼一份英文。
enum class RowClass {
    Model,
    DisplayFrame,
    SpecialFrame,
    Ungrouped,
    MorphCategory,
    Controllers,
    Bone,
    Morph,
    Camera,
    Controller
};

RowClass row_class_of(const Row &row);
//   The rows that fold the keys beneath them: a model row and a display group stand for every key under them, so a
//   diamond on one says "this frame has keys" and never names a key of its own.
bool row_is_aggregate(const Row &row);

struct RowModel {
    bool has_model = false;
    //  顶级行（level 0、没有父）的身份，按行序：镜头那一行在最前，随后每一份模型一行。
    std::vector<RowIdentity> roots;
    std::vector<Row> rows;
    //  结构 -> 行：这一份行模型里那一条站在哪一格。行建好时填一次（index_rows），此后只读。
    std::unordered_map<RowIdentity, int, RowIdentityHash> at_row;
    std::size_t groups = 0;
    std::size_t bone_rows = 0;
    std::size_t morph_rows = 0;
    std::size_t camera_rows = 0;
    //  控制器那一组的行数（只有非骨控制器；骨型控制器是骨那一行）。
    std::size_t controller_rows = 0;
    std::size_t ungrouped_bones = 0;
    std::size_t duplicate_bone_items = 0;
    std::size_t morph_items_under_display_frames = 0;
};

//   行建好之后填一次那张"结构 -> 行"的表：填表与查表各只一处。
void index_rows(RowModel &model);

//   这一条行站在第几格（-1 = 这份行模型里没有它）：按结构查那张表。
int row_index_of(const RowModel &model, const RowIdentity &identity);
const Row *find_row(const RowModel &model, const RowIdentity &identity);
//  这一行在这一帧有没有一条键：行模型自己记的那一串帧号里认，不去读动作。
bool row_holds_a_key(const Row &row, int frame);

//  一份选择站在哪几行：整组选中的行身份，以及当家的那一行（没有就是空）。
struct SelectionRows {
    std::vector<RowIdentity> members;
    std::optional<RowIdentity> main;
};

//  选择里的四档各换成它自己那一行：骨、控制器与形态带模型维度（选择说的是模型的身份，行身份写的是它在池里的
//  位置），相机是 camera:0（一份场景一台，不带模型维度）。当家的那一行按"场景相机 > 控制器 > 骨 > 最后一个形态 >
//  模型行"取；它可能不在上面那一组里（什么都没选时它说的是当前模型那一行），读者按"只有成员才上底色"画。
//  两块面板的标记与控件当前行都只读这一处答案。
SelectionRows selection_rows_of(const EditData &edit, const session::Selection &selection, const RowModel &model);

}
}

export namespace mmdm {
namespace session {

namespace written_cells {

//   Where a cell stands in the pack an answer wrote, and past the end of the pack when the answer did not write it.
template <class Cell, class... Written> struct rank_of : std::integral_constant<std::size_t, 0> {};

template <class Cell, class First, class... Rest>
struct rank_of<Cell, First, Rest...>
    : std::integral_constant<std::size_t, std::is_same<Cell, First>::value ? 0 : 1 + rank_of<Cell, Rest...>::value> {};

template <class Cell, class... Written> constexpr bool carries = rank_of<Cell, Written...>::value < sizeof...(Written);

//   The cell an answer wrote, out of the pack it wrote. An answer that did not write it has none to hand out.
template <class Cell, class... Written> Cell &cell_of(std::tuple<Written...> &cells) {
    static_assert(carries<Cell, Written...>, "the answer wrote no cell of this type");
    return std::get<rank_of<Cell, Written...>::value>(cells);
}

//   The cell a landing keeps: the answer's own when it wrote it, the one the landing stood on otherwise, which is the
//   one it already holds and nothing is moved over it.
template <class Cell, class... Written> void land_cell(Cell &onto, std::tuple<Written...> &cells) {
    if constexpr (carries<Cell, Written...>)
        onto = std::move(std::get<rank_of<Cell, Written...>::value>(cells));
}

template <class Given, class = void> struct pack_of {
    static constexpr bool there = false;
};

template <class Given> struct pack_of<Given, std::void_t<decltype(std::declval<Given &>().cells)>> {
    static constexpr bool there = true;
};

}

}
}
