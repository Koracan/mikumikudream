#pragma once

#include "session/edit_seam.h"
#include "session/gizmo.h"
#include "session/selection.h"
#include "session/scene_camera.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

constexpr const char *kGizmoSchema = "mmdm_gui.gizmo.dump/2";

struct GizmoPoseFields {
    bool ok = false;
    std::string problem;
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;
};

struct GizmoPoseEditRequest {
    int frame = 0;
    std::string bone_name;
    std::string component;
    double value = 0.0;
};

struct GizmoOp {
    //   Cancel = Esc（丢掉候选姿态）；Controllers = 在这一次会话里按骨名与层级生成控制器（窗口里那一条菜单命令）。
    enum class Kind {
        Pick,
        Drag,
        SelectBone,
        Scrub,
        SetKey,
        DeleteKey,
        Hit,
        Grab,
        KeyPose,
        Undo,
        Redo,
        Cancel,
        Controllers
    };
    Kind kind = Kind::Pick;
    float px = 0.0f, py = 0.0f;
    int bone = -1;
    //   select 点名的那一个模型（-1 = 选择现在那一格，也就是当前模型）。
    int model = -1;
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float snap = 0.0f;
    float x0 = 0.0f, y0 = 0.0f;
    float x1 = 0.0f, y1 = 0.0f;
    std::string edit_bone;
    int edit_frame = 0;
    GizmoTransform edit_transform;
    //   拾取怎么改集合：一次普通点击替换，Ctrl + 左键加选。
    SelectMode select_mode = SelectMode::Replace;
};

struct GizmoUploadEvidence {
    bool attempted = false;
    bool ok = false;
    std::string error;
    int frame = 0;
    std::size_t instances = 0;
    std::string digest;
    std::size_t vertex_bytes = 0, index_bytes = 0;
    //   这一批的每拍那一半：骨矩阵流的摘要与行数（每实例骨数 + 1）加上形态权重的字节。
    std::string bone_matrix_sha256;
    std::size_t bone_matrix_rows = 0, morph_weight_bytes = 0;
    std::string camera_matrix_sha256;
    std::string instance0_vertex_sha256, instance0_index_sha256;
    std::size_t instance0_vertex_count = 0, instance0_index_count = 0;
    std::string instance0_transform;
};

//   手势里一根骨交给求值（或交给写回缝）的键空间那一份数：候选与落笔读的都是它。
struct GizmoBoneKey {
    int bone = -1;
    std::string bone_name;
    GizmoTransform transform;
};

//   一次手势跳过的一根骨：名字、是哪一条说的，以及它自己写下的那一根固定轴（世界方向；没有写下它是零向量）。
struct GizmoSkippedBone {
    std::string name;
    GestureScope why = GestureScope::Applies;
    Vec3 own_axis;
};

struct GizmoOpResult {
    int index = 0;
    std::string kind;
    int frame = 0;
    float px = 0.0f, py = 0.0f, px2 = 0.0f, py2 = 0.0f;
    Ray ray;
    Vec3 pivot;
    Quat basis;
    Vec3 view_forward;
    GizmoTransform start_transform;
    float snap = 0.0f;
    Vec3 axis_vector;
    bool ok = false;
    std::string error;
    bool picked = false;
    int bone = -1;
    std::string bone_name;
    std::string source;
    float t = -1.0f;
    float pixel_distance = 0.0f;
    float marker_reach = 0.0f;
    //   这一下命中落在场景相机的注视点圆点上：圆的圆心、它画多大、光标离圆心多远（与标记同一处尺寸声明）。
    bool picked_camera = false;
    Vec2 gaze_centre;
    float gaze_radius = 0.0f;
    bool gaze_inside = false;
    std::size_t candidates = 0;
    std::size_t hits = 0;
    std::vector<PickCandidate> pick_detail;
    std::string handle, space, constraint;
    GizmoTransform transform;
    std::string transform_sha256;
    //   这一次手势动的那一组骨：每根骨一份键空间的数（平移还是旋转由 axis_name 那一格说）。
    std::size_t moved_bones = 0;
    std::vector<GizmoBoneKey> group;
    //   选中的那一组里这一门手势对之不成立的那几根骨，与它们各自为什么：骨自己的位说"编辑器不许动它"，
    //   或者它只绕自己写下的那一根轴转、而这一次绕的是另一根。skipped_why 是同一件事的一句人话（名字也在里面）。
    std::vector<GizmoSkippedBone> skipped;
    std::string skipped_why;
    std::string axis_name;
    float amount = 0.0f;
    bool snapped = false;
    EditOutcome edit;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    std::string undo_top;
    long long undo_record_calls = 0;
    long long undo_dangling_deltas = 0;
    bool undo_attempted = false;
    bool undo_ok = false;
    std::string undo_problem;
    std::string undo_label;
    std::size_t undo_deltas = 0;
    std::size_t undo_depth_before = 0, undo_depth_after = 0;
    std::size_t undo_cursor_before = 0, undo_cursor_after = 0;
    std::string undo_top_before, undo_top_after;
    std::string undo_digest_before, undo_digest_after;
    std::string restore_problem;
    std::size_t undo_product_bytes = 0;
    std::string undo_product_sha256;
    bool range_recomputed = false;
    int max_frame_before = 0, max_frame_after = 0;
    int timeline_end_before = 0, timeline_end_after = 0;
    std::size_t cache_entries_dropped = 0;
    std::string stale_max_frame_before;
    std::string stale_max_frame_after;
    std::string pose_before_sha256;
    std::string pose_after_sha256;
    std::string bone_world_before;
    std::string bone_world_after;
    bool pose_changed = false;
    GizmoHandleHit handle_hit;
    bool edit_transform_given = false;
    GizmoTransform edit_transform;
    bool edit_has_translation = false;
    bool edit_has_rotation = false;
    //   面板那一格写下的旋转折到骨自己写下的那一根固定轴上：留下的 twist、丢掉的 swing，与那一根轴。
    FixedAxisProjection projection;
    GizmoUploadEvidence upload_before;
    GizmoUploadEvidence upload_after;
    bool upload_changed = false;
    bool takeover_considered = false;
    bool takeover_attempted = false;
    std::string takeover_chain;
    bool takeover_refused = false;
    std::string takeover_problem;
    bool takeover_ik_off = false;
    EditOutcome takeover;
    std::string graph_sha_before, graph_sha_after;
    std::string graph_slot_before, graph_slot_after;
    bool graph_restored = false;
    std::string graph_problem;
    //   控制器那一半：拾取/拖拽落在哪一个控制器上（名字即身份），以及这一次操作之后那一帧解了什么。
    std::string controller;
    bool picked_controller = false;
    std::string selected_controller;
    std::size_t controller_markers = 0;
    //   这一帧求值之后、蒙皮之前的那一半：几条约束来自控制器、解了几条、最大残差多少（与 internal_ik 同一条读数）。
    bool ik_ran = false;
    std::size_t ik_controller_sourced = 0;
    std::size_t ik_solved = 0;
    std::size_t ik_without_a_value = 0;
    std::size_t ik_switched_off = 0;
    float ik_residual = 0.0f;
    std::string ik_worst;
    std::string ik_text;
    //  这一帧每条来自控制器的约束解到哪（末端与目标的世界坐标、残差）。
    std::vector<IkApplyEntry> ik_chains;
    //  这一帧的姿态水印：求值交出来的每根骨的世界矩阵（停在这里的那一份，IK 解出来的也在里面）。
    std::string ik_pose_sha256;
    //   「这一帧由 IK 驱动」= 这一份动作里由控制器键驱动的帧数。
    std::size_t ik_driven_frames = 0;
    //   这一下手势动的是场景相机（不是骨）：候选的取景在这几格，写键那一下写的就是它。
    bool moved_camera = false;
    CameraParameters camera;
    bool camera_replaced = false;
    //   这一次 op 生成的控制器（名字）与图里那几条约束：'controllers' 那一条自己报的那一份。
    std::size_t controllers_built = 0;
    std::size_t ik_graph_constraints = 0;
    std::vector<std::string> controller_names;
};

struct GizmoSelection {
    std::size_t model = 0;
    //   按点击顺序排列：最后一个就是主选中（手柄与属性面板读它）。
    std::vector<BoneIndex> bones;
    //   选中的那一个非骨控制器（名字即身份）。骨型控制器不走这一格：它的名字就是一根骨，它在 bones 里。
    std::string controller;
    //   一组选中的形态（名字即身份，按点击顺序）：最后一个就是主选中，与骨那一组同形。
    std::vector<std::string> morphs;
    //   场景相机：一份场景一台，不是模型的骨，也不是模型池的成员。它进选择时骨那三组都清空。
    bool camera = false;
    bool empty() const { return bones.empty() && controller.empty() && morphs.empty() && !camera; }
    BoneIndex main() const { return bones.empty() ? -1 : bones.back(); }
    std::string main_morph() const { return morphs.empty() ? std::string() : morphs.back(); }
    void apply(BoneIndex bone, SelectMode mode);
    void apply_controller(const std::string &name, SelectMode mode);
    void apply_morph(const std::string &name, SelectMode mode);
    void apply_camera(SelectMode mode);
};

struct GizmoDragSpec {
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float snap = 0.0f;
};

struct GizmoSessionRequest {
    int start_frame = 0;
    int end_frame = -1;
    int frame = 0;
    std::string profile = "none";
    std::string preview = kPreviewExport;
    std::string ik_graph_path;
    int substeps = 0;
    //   上传证据只在被点名时算：读那一对字节的驱动脚本（gizmo_window.py）把它打开，
    //   窗口里那条指针路不付这份钱。
    bool upload_evidence = false;
    std::vector<GizmoOp> ops;
};

struct GizmoRun {
    bool ok = false;
    std::string error;
    std::string violation;
    std::string model_path, motion_path, model_name;
    int frame = 0, start_frame = 0, end_frame = 0;
    std::string profile;
    std::string preview;
    std::string world_start;
    int width = 0, height = 0;
    float aspect = 1.6f;
    CameraParameters camera;
    std::string camera_source;
    bool camera_from_track = false;
    CameraViewProjection camera_matrices;
    std::string camera_matrix_sha256;
    std::string edit_before_sha256, edit_after_sha256;
    bool edit_unchanged = false;
    std::string edit_graph;
    std::size_t ik_graph_constraints = 0;
    std::size_t ik_graph_driven_frames = 0;
    std::size_t ik_graph_text_bytes = 0;
    std::string ik_graph_text_sha256;
    std::string ik_graph_text;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    std::string undo_top;
    long long undo_record_calls = 0;
    long long undo_dangling_deltas = 0;
    std::string undo_dangling_problem;
    std::string undo_nested_problem;
    int max_frame = 0;
    int timeline_end = 0;
    //  这一跑最后的选择里画了几族手柄、每一族画了几根：与画那一处同一个决定。
    GizmoHandleFamilyReading handles;
    int handles_translate = 0, handles_rotate = 0;
    GizmoUploadEvidence upload_before, upload_after;
    bool upload_changed = false;
    std::vector<GizmoOpResult> results;
    std::vector<std::string> log;
};

bool parse_gizmo_op(const std::string &text, GizmoOp *op, std::string *error);

class GizmoSession {
  public:
    //   只读地问一句：这一帧算过了吗（问它不会把世界推一帧）。
    int evaluated_frame() const { return evaluated_frame_; }
    explicit GizmoSession(TimelineSession &session);
    ~GizmoSession();

    void adopt(const GizmoSessionRequest &request);
    bool open(const GizmoSessionRequest &request, std::string *error);

    //  这一层写会话时借的那一份会话：口只认会话，写控制器值那一条算子从它上面借条。由拥有它的那一方落一次。
    void set_the_operator_session(mmdm::Session &face) { the_operator_session_ = &face; }
    mmdm::Session &the_operator_session() const { return *the_operator_session_; }

    static bool validate_request(const GizmoSessionRequest &request, bool require_ops, std::string *error);
    TimelineSession &timeline() { return timeline_; }
    const TimelineSession &timeline() const { return timeline_; }
    const GizmoSessionRequest &request() const { return request_; }
    const std::vector<std::string> &log() const { return log_; }
    const TimelineRun &meta() const { return timeline().meta(); }
    int motion_end() const { return static_cast<int>(timeline().motion_end(model_index())); }
    int display_frame() const { return timeline().display_frame(); }
    int timeline_end() const { return static_cast<int>(timeline().timeline_end()); }
    //   The model this call is about, as this layer reads it: its own value (the identity, the action, the static
    //   half) and the asset that value's record names. Both are null when the position names no model.
    struct GizmoModel {
        const ModelValue *value = nullptr;
        const ModelAsset *asset = nullptr;
    };
    EditData const &edit() const { return timeline().edit(); }
    //   图与动作的对账按当前模型回答：约束条数、这份动作里被驱动了几帧、图是谁的 —— 主语都是那一格模型。
    bool has_ik_graph() const { return timeline().has_ik_graph(model_index()); }
    const IkConstraintGraph *ik_graph() const { return timeline().ik_graph_of(model_index()); }
    std::size_t ik_graph_constraints() const {
        const IkConstraintGraph *graph = ik_graph();
        return graph != nullptr ? graph->constraints.size() : 0;
    }
    std::size_t ik_graph_driven_frames() const {
        const IkConstraintGraph *graph = ik_graph();
        const MotionValue *motion = timeline().edit().motion_of(model_index());
        if (graph == nullptr || motion == nullptr)
            return 0;
        return ik_constraint_graph_driven_frames(*graph, *motion);
    }
    std::string ik_graph_text() const { return timeline().ik_graph_text(model_index()); }
    std::string ik_graph_sha256() const { return timeline().ik_graph_sha256(model_index()); }
    std::string ik_graph_slot() const { return timeline().edit_graph_slot(); }
    const EditStack &undo_stack() const { return timeline().undo_stack(); }
    EditStack &undo_stack() { return timeline().undo_stack(); }
    UndoOutcome undo() { return timeline().undo(model_index()); }
    UndoOutcome redo() { return timeline().redo(model_index()); }
    CameraParameters camera() const;
    std::string camera_source() const;
    bool camera_from_track() const;

    struct BonePixelProjection {
        bool ok = false;
        std::string error;
        int frame = 0;
        int bone = -1;
        std::string bone_name;
        int width = 0, height = 0;
        Vec3 world;
        Vec2 pixel;
        Vec3 look_at;
        Vec2 look_at_pixel;
        CameraViewProjection matrices;
        std::string camera_matrix_sha256;
        std::string camera_source;
    };
    BonePixelProjection project_bone_pixel(int bone, ViewportSite site);

    //   播放这一格住在会话里：一条手势要在播放中起的时候由这一格回答（会话把那一个读者交给它，它不另存一份）。
    void set_the_playback_runs(std::function<bool()> runs) { playback_runs_ = std::move(runs); }
    //   叠加层那个显示开关同理：画与点得中读的是同一格，于是这里也只拿一个读者，不留第二份。
    void set_the_overlay_switch(std::function<bool()> reads) { overlay_on_ = std::move(reads); }
    bool the_overlay_is_on() const { return overlay_on_ ? overlay_on_() : false; }

    GizmoOpResult press(float px, float py, ViewportSite site, SelectMode mode = SelectMode::Replace);
    GizmoOpResult move(float px, float py, ViewportSite site);
    GizmoOpResult release(ViewportSite site);

    void set_drag_spec(const GizmoDragSpec &spec) {
        drag_spec_ = spec;
        drag_armed_ = true;
    }
    void disarm_drag() { drag_armed_ = false; }
    bool dragging() const { return dragging_; }

    GizmoHandleHit hit_test(float px, float py, GizmoHandleMode mode, ViewportSite site, std::string *error);

    //   画出来的那一份：每一族一份几何，加上"画了几族 / 选择里能做到它各几根"那一格读数。
    //   画与读数是同一处决定：选择里至少一根骨能做到这一族它才画，一根都不能就不画。
    GizmoHandleDrawing drawn_handles(ViewportSite site);

    void set_grab_spec(const GizmoDragSpec &spec, GizmoHandleMode mode) {
        grab_spec_ = spec;
        grab_mode_ = mode;
        grab_armed_ = true;
    }
    void disarm_grab() { grab_armed_ = false; }
    bool grab_armed() const { return grab_armed_; }
    GizmoHandleMode grab_mode() const { return grab_mode_; }
    const GizmoDragSpec &grab_spec() const { return grab_spec_; }
    GizmoOpResult press_grab(float px, float py, ViewportSite site);

    //   窗口里的一次点击：手柄优先（命中就拖），手柄之外才是拾取骨头。
    GizmoOpResult press_pointer(float px, float py, ViewportSite site, SelectMode mode = SelectMode::Replace);
    //   键盘那条模态拖拽（G / R）：不需要手柄，从指针当前那一像素起拖。
    GizmoOpResult begin_modal(GizmoHandleMode mode, const GizmoDragSpec &spec, float px, float py, ViewportSite site);
    //   取消这次拖拽：什么都不写，姿态停在拖拽之前。
    GizmoOpResult cancel_drag();
    //   手上有没有候选姿态：两条拖拽路上 Esc 都要能丢掉它，视口那条按键路与按键那条路读的是这一格。
    bool holding_a_candidate() const { return timeline().has_gesture_override(); }

    ViewportScene assemble_upload_scene(int frame, int width, int height, std::string *error);
    GizmoUploadEvidence upload_evidence(int frame, int width, int height);
    GizmoPoseFields pose_fields(int bone, int frame, std::string *error);
    GizmoOpResult edit_pose_component(const GizmoPoseEditRequest &request, int index);
    void clear_selection();
    //   当前模型换到另一份（追加之后、撤销把它拿掉之后）：骨属于另一份，所以选择清空。
    void stand_on_the_model(std::size_t model);
    //   场景重排：当前模型还是那一份实例，只是它换了个位置 —— 选择属于那一份模型，所以骨一根不动，只换下标。
    void the_current_model_moved_to(std::size_t model) { selection_.model = model; }
    //   结构视图里点一行控制器（或者脚本点名一个名字）：选中的是它自己，骨那一组不再兼任。
    void select_controller(const std::string &name, SelectMode mode);
    //   结构视图里点一行形态：选中的是这一组形态（名字即身份），骨与控制器那一格不再兼任。
    void select_morph(const std::string &name, SelectMode mode);
    //   结构视图里点镜头那一行：选中的是场景相机自己（骨、控制器与形态都不再兼任）。
    void select_camera(SelectMode mode);
    //   回车写的目标是不是场景相机：它自己站在选择里、没有别的在兼任、也没有点名一根骨。
    bool the_camera_is_the_write_target(const std::string &named_bone) const;
    std::string selected_bone_name() const;
    const GizmoTransform &transform() const { return transform_; }
    //   当前模型就是选择里那一格：它的下标只从这里读，越界由读者点名拒绝，不读成 0。
    std::size_t model_index() const { return selection_.model; }
    const GizmoSelection &selection() const { return selection_; }
    int selected_bone() const { return selection_.main(); }
    const std::vector<BoneIndex> &selected_bones() const { return selection_.bones; }

    GizmoOpResult run_op(const GizmoOp &op, int index, ViewportSite site);
    void drain_timeline_log();

  private:
    //   这一条拖拽动的那一组骨：按下那一刻各自的键空间起点与父骨世界旋转（整条手势不变）。
    struct DragBone {
        BoneIndex bone = -1;
        GizmoTransform key_space;
        Quat parent_world;
    };
    //   这一条拖拽动的那一个非骨控制器：它自己的值（父骨空间里相对 rest 的偏移与旋转）、父骨世界旋转、
    //   以及它这一帧的世界位置（指针拖拽的支点）。0029：链上的骨一根也不写成键。
    struct DragController {
        std::string name;
        GizmoTransform key_space;
        Quat parent_world;
        Vec3 pivot;
        Vec3 parent_origin;
    };
    bool hit_request(GizmoHandleMode mode, GizmoHitRequest *out, std::string *error);
    //   画出来的手柄读的也是这一份：与 hit_test() 同一个请求、同一个枚举函数，所以画与点不可能漂。
    GizmoHandleGeometry handle_geometry(GizmoHandleMode mode, std::string *error);
    GizmoHandleFamilyReading the_families_to_draw() const;
    GizmoOpResult run_op_inner(const GizmoOp &op, int index);
    GizmoOpResult run_undo_op(const GizmoOp &op, int index);
    void fill_stack_fields(GizmoOpResult &result) const;
    bool ensure_frame(std::string *error);
    //   指针落帧：指针、手柄与拖拽落在会话的游标那一帧上（读一次不挪它 —— 读的那一帧由调用者点名）。
    void land_on_the_displayed_frame();
    //   这一条手势被换帧带走了吗：会话把覆盖收走了（用户自己点了另一帧，判词在 TimelineSession::stand_on
    //   那一处）。覆盖还在 = 那一格是节拍走的，拖动跟着它走；覆盖没了 = 手势到此为止，指针还按着也不写。
    bool the_frame_change_took_the_gesture(int live) const;
    bool evaluate_at(int frame, std::string *error);
    //   只读地问一句：这一帧算过了吗（问它不会把世界推一帧）。
    GizmoOpResult run_edit_op(const GizmoOp &op, int index);
    GizmoOpResult run_scrub_op(const GizmoOp &op, int index);
    GizmoOpResult run_hit_op(const GizmoOp &op, int index);
    GizmoOpResult run_grab_op(const GizmoOp &op, int index);
    GizmoOpResult run_keypose_op(const GizmoOp &op, int index);
    bool begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result);
    //   落在控制器上的那一条拖拽：支点是控制器这一帧的世界位置，动的是它自己的值。
    bool begin_controller_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result);
    //   控制器那一条拖拽的那一拍：世界增量落到它自己的值上，并把候选交给求值之后那一半。
    bool the_controller_drag_moved(const GizmoDragOutcome &outcome, GizmoOpResult &result);
    bool hold_the_controller_candidate();
    //   控制器这一帧的世界位置（与拾取、叠加层读的是同一处：eval/ik_apply.h 的 controller_world_position）。
    bool controller_position(const std::string &name, Vec3 *out) const;
    //   回车落在控制器上：一条控制器键、一次事务（ControllerKeys），链上的骨一个键都不写。
    GizmoOpResult key_the_controller(const GizmoOp &op, GizmoOpResult &result);
    //   回车落在场景相机上：一条镜头键、一条事务（CameraKey），写的整键走同一道写回缝的那一条算子。
    GizmoOpResult key_the_camera(const GizmoOp &op);
    //   抓相机那一条拖拽：支点是它的注视点，g 写注视点、r 写角度（眼绕自己的注视点转），距离与视场角不动。
    bool begin_camera_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result);
    bool the_camera_drag_moved(const GizmoDragOutcome &outcome, GizmoOpResult &result);
    //   这一帧的取景：键与候选只有这一处答案（TimelineSession::scene_camera_only）。
    CameraParameters the_framing_now() const;
    void fill_ik_fields(GizmoOpResult &result) const;
    GizmoOpResult run_controllers_op(const GizmoOp &op, int index);
    //   父骨在该帧的世界旋转（根骨的父链就是模型实例变换）：键空间那一份换算读它。
    Quat parent_world_rotation(int bone);
    void capture_upload_before(GizmoOpResult &result);
    //   这一显示帧的候选姿态：拖动改的是求值读什么（覆盖），不是编辑数据。
    bool hold_the_candidate_pose(GizmoOpResult &result);
    //   这根骨在这一次拖拽里那一份键空间的数（同一个世界增量各按自己的父骨换算）。
    GizmoKeySpace key_space_of(const GizmoDragOutcome &outcome, const DragBone &bone) const;
    //   物理驱动的骨：这一帧的写回是物理做的，键写下去在物理下不会复现。
    bool the_pose_is_physics_driven(int bone) const;
    void refuse_the_write(GizmoOpResult &result, const std::string &why);
    //   起手势这一道门：播放中在门口拒绝，一个字节都不动（判词点名正在播放）。
    bool the_gesture_may_begin(GizmoOpResult &result);
    struct TakeoverSubject {
        bool is_ik_bone = false;
        BoneIndex ik_bone = -1;
        bool ik_on_at_frame = false;
        bool is_graph_chain = false;
        std::size_t constraint = 0;
        std::string chain_token;
        std::string ik_off_message;
    };
    TakeoverSubject takeover_subject_of(const std::string &bone_name, int frame) const;
    void refuse_takeover(GizmoOpResult &result, const std::string &why);
    void run_takeover_for(GizmoOpResult &result, const TakeoverSubject &subject, int frame,
                          const mmdm::BoneSelection &view);
    mmdm::BoneSelection selection_view() const;
    //   当前模型那一份实例与那一份求值；没有这一号模型时是 nullptr，读者自己点名拒绝。
    GizmoModel the_model() const;
    const ModelEvaluation *the_model_pose(const std::vector<ModelEvaluation> &poses) const;
    std::string model_out_of_range_text() const;
    std::string pose_digest_at(int frame, int bone, std::string *bone_world);
    void fill_range_after_edit(GizmoOpResult &result);
    bool pixel_ray(float px, float py, Ray *out, std::string *error) const;
    SceneCamera camera_view() const;
    float viewport_aspect() const { return site_.aspect(); }
    GizmoOpResult prepare_result(const char *kind, int index) const;
    void note(const std::string &line);

    GizmoSessionRequest request_;
    //  这一次拾取 / 拖拽用的那一对像素：每一个公开的指针入口把它按次交进来，内部只读这一格。
    ViewportSite site_;
    TimelineSession &timeline_;
    mmdm::Session *the_operator_session_ = nullptr;
    std::vector<std::string> log_;
    std::size_t timeline_log_seen_ = 0;
    std::function<bool()> playback_runs_;
    //   叠加层那个显示开关的读者：空 = 这一份会话没有那个开关，于是它按关着算。
    std::function<bool()> overlay_on_;
    int evaluated_frame_ = -1;
    GizmoSelection selection_;
    GizmoTransform transform_;
    GizmoDragRequest drag_request_;
    GizmoTransform drag_start_;
    Quat drag_parent_world_;
    std::vector<DragBone> drag_bones_;
    std::size_t drag_main_ = 0;
    DragController drag_controller_;
    bool drags_a_controller_ = false;
    //   抓相机那一条拖拽的起点（按下那一刻这一帧的取景）：整条手势都从它算起。
    bool drags_the_camera_ = false;
    CameraParameters camera_drag_start_;
    GizmoTransform gesture_controller_value_;
    //   最近一帧的候选姿态（每根骨一份键空间的值）：松手那一拍原样报出去，不重算第二次。
    std::vector<GizmoBoneKey> gesture_group_;
    GizmoDragSpec drag_spec_;
    bool drag_armed_ = false;
    GizmoDragSpec grab_spec_;
    GizmoHandleMode grab_mode_ = GizmoHandleMode::Translate;
    bool grab_armed_ = false;
    bool dragging_ = false;
    float move_amount_ = 0.0f;
    bool move_snapped_ = false;
    std::string move_axis_name_;
    Vec3 move_axis_vector_;
    //   这一条拖拽压上去之前的那一份姿态：写键那一下的 before/after 两头分别属于按下与回车，
    //   候选姿态在两者之间一直压在求值上，所以"它压上去之前"只能在按下那一刻读。
    int candidate_seed_bone_ = -1;
    std::string candidate_seed_pose_sha256_;
    std::string candidate_seed_bone_world_;
    //   注入那一句 WARN 每一次会话只说一次（画那一处每一帧都会问一次）。
    //   上传证据那一份装配的常驻输出：同一个对象每一拍原地覆写，不每次新建第二份。
    ViewportAssembly gesture_assembly_;
};

GizmoOpResult combine_drag_results(const GizmoOpResult &press, const GizmoOpResult &released, int index);

GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene);

TimelineRequest timeline_request_of(const GizmoSessionRequest &request);

bool open_own_gizmo_session(GizmoSession &session, const GizmoSessionRequest &request, const SessionFiles &files,
                            std::string *error);

GizmoRun run_gizmo_session(const GizmoSessionRequest &request, ViewportSite site, const SessionFiles &files);

std::string gizmo_run_json(const GizmoRun &run);
std::string gizmo_run_summary(const GizmoRun &run);

}
}
