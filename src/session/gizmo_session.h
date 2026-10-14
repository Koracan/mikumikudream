#pragma once

#include "session/edit_seam.h"
#include "session/gizmo.h"
#include "session/selection.h"
#include "session/session_camera.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kGizmoSchema = "mmdm_gui.gizmo.dump/1";

//   七个姿态分量名**不在这里**：唯一那一份住在 eval/pose_components.h 的 pose_component_decls()
//   （Qt 无关层，cli 与 gui 两边都 include 它）。名单住在 gui 里的时候 cli 读不到 ⇒ 会话上那些动作的
//   声明只能自己抄一份名字，声明与界面就一定会漂。

struct GizmoPoseFields {
    bool ok = false;
    std::string problem;     // 非空 = 现读不出来（点名；面板据此显示"未选中骨"之类）
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;             // 平移（键空间：VMD 键里那三个数）
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;   // 旋转四元数（键空间）
};

struct GizmoPoseEditRequest {
    int frame = 0;
    std::string bone_name;    // 必填（算子按**名字**找骨；与 VMD 的名字段同一把尺子）
    std::string component;    // 见 eval/pose_components.h 的 pose_component_decls()
    double value = 0.0;       // 那个分量的新值（**原样**交给算子：不归一化、不夹取）
};

struct GizmoOp {
    enum class Kind { Pick, Drag, SelectBone, Scrub, SetKey, DeleteKey, Hit, Grab, KeyPose, Undo, Redo };
    Kind kind = Kind::Pick;
    float px = 0.0f, py = 0.0f;          // Pick / Hit：像素
    int bone = -1;                       // SelectBone：直接点名一根骨（无头脚本用；GUI 路径走拾取）
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float snap = 0.0f;
    float x0 = 0.0f, y0 = 0.0f;          // Drag：按下的像素
    float x1 = 0.0f, y1 = 0.0f;          // Drag：移动到的像素
    std::string edit_bone;               // SetKey / DeleteKey：骨名（算子按名字找；与 VMD 名字段同一把尺子）
    int edit_frame = 0;                  // Scrub / SetKey / DeleteKey：帧号
    GizmoTransform edit_transform;       // SetKey：目标变换（算子只改被点到的分量；这里两个都给）
};

struct GizmoUploadEvidence {
    bool attempted = false;              // 真的装配过（装配不出来时 ok=false + error 点名）
    bool ok = false;
    std::string error;
    int frame = 0;                       // 这一批字节属于哪一帧
    std::size_t instances = 0;           // 实例数（时间轴会话是 1；--viewport-dump 是 2 ⇒ 只比实例 0）
    //   **点名才算**：上传的那批字节的内容摘要（上一行那三格现算）。装配自己不喂哈希。
    std::string digest;
    std::size_t vertex_bytes = 0, index_bytes = 0;
    std::string camera_matrix_sha256;    // 相机矩阵摘要（与 --viewport-dump / --gizmo-dump 对账）
    std::string instance0_vertex_sha256, instance0_index_sha256;
    std::size_t instance0_vertex_count = 0, instance0_index_count = 0;
    std::string instance0_transform;
};

struct GizmoOpResult {
    int index = 0;
    std::string kind;                    // "pick" / "drag" / "select_bone" / "press" / "move" / "release"
    int frame = 0;
    float px = 0.0f, py = 0.0f, px2 = 0.0f, py2 = 0.0f;
    Ray ray;                             // 按下那一帧的射线（像素 -> 射线的唯一实现算出来的那一根）
    Vec3 pivot;
    Quat basis;
    Vec3 view_forward;
    GizmoTransform start_transform;
    float snap = 0.0f;
    Vec3 axis_vector;                    // 实际用的手柄轴（世界）
    bool ok = false;
    std::string error;                   // 非空 = 这一步失败（点名）
    bool picked = false;
    int bone = -1;
    std::string bone_name;
    std::string source;                  // "bone" / "bounds"
    float t = -1.0f;
    std::size_t candidates = 0;
    std::size_t hits = 0;
    std::vector<PickCandidate> pick_detail;   // 这一次拾取的候选集（几何 + 两条判据的 t；JSON 里就是它）
    std::string handle, space, constraint;
    GizmoTransform transform;
    std::string transform_sha256;
    std::string axis_name;
    float amount = 0.0f;
    bool snapped = false;
    EditOutcome edit;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    std::string undo_top;                    // 栈顶的**序列化字节**（空 = 没有可撤销的条目）
    long long undo_record_calls = 0;         // record() 一共被叫了几次（含事务外）
    long long undo_dangling_deltas = 0;      // **事务外**收到的 delta 条数（正常路径恒 0）
    bool undo_attempted = false;
    bool undo_ok = false;
    std::string undo_problem;
    std::string undo_label;                  // 被撤销/重做的那一条手势
    std::size_t undo_deltas = 0;
    std::size_t undo_depth_before = 0, undo_depth_after = 0;
    std::size_t undo_cursor_before = 0, undo_cursor_after = 0;
    std::string undo_top_before, undo_top_after;
    //   撤销前后那两份编辑数据摘要：由**点名**它的那一族填（探针在这条 op 前后各求一次），
    //   会话的撤销自身一次都不算 —— 没被点名时它们是缺席（空串 = 没有值）。
    std::string undo_digest_before, undo_digest_after;
    std::string restore_problem;             // 缝（恢复入口）那一条的 problem（算子拒绝时非空）
    std::size_t undo_product_bytes = 0;      // 恢复之后编码出来的产品字节（判据 1/3 比它）
    std::string undo_product_sha256;
    bool range_recomputed = false;
    int max_frame_before = 0, max_frame_after = 0;
    int timeline_end_before = 0, timeline_end_after = 0;
    std::size_t cache_entries_dropped = 0;
    std::string stale_max_frame_before;    // 重算**之前**独立判据（eval/motion_edit.h）的点名（空 = 本来就一致）
    std::string stale_max_frame_after;     // 重算**之后**（非空 = 会话的重算没做对 ⇒ 判红）
    std::string pose_before_sha256;        // 同一帧（这一次 op 的帧）重算前后的姿态摘要
    std::string pose_after_sha256;
    std::string bone_world_before;         // 那根骨的世界矩阵（%.9g 十六个数，与 CLI 的 motion_edit.eval 行同格式）
    std::string bone_world_after;
    bool pose_changed = false;
    GizmoHandleHit handle_hit;
    bool edit_transform_given = false;
    GizmoTransform edit_transform;
    bool edit_has_translation = false;
    bool edit_has_rotation = false;
    GizmoUploadEvidence upload_before;
    GizmoUploadEvidence upload_after;
    bool upload_changed = false;
    bool takeover_considered = false;
    bool takeover_attempted = false;     // 真的把"落一条标记"交给算子跑过（被拒 = false）
    std::string takeover_chain;          // 哪条链（IK 骨名）；不是本会话图里的链时为空
    bool takeover_refused = false;
    std::string takeover_problem;
    bool takeover_ik_off = false;        // 拒绝的原因之一：这一帧这条 IK 关着（模型的事实）
    EditOutcome takeover;
    std::string graph_sha_before, graph_sha_after;
    std::string graph_slot_before, graph_slot_after;   // 会话摘要里"图那一格"的前后取值
    bool graph_restored = false;
    std::string graph_problem;
};

struct GizmoSelection {
    std::size_t model = 0;
    std::vector<BoneIndex> bones;
    bool empty() const { return bones.empty(); }
};

struct GizmoDragSpec {
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float snap = 0.0f;
};

struct GizmoSessionRequest {
    std::string model_path;
    std::string motion_path;
    int start_frame = 0;
    int end_frame = -1;                  // -1 = 用动作的最后一帧
    int frame = 0;
    std::string profile = "none";        // 拾取用不到物理；默认空步进器（纯 FK），可 --profile 覆盖
    //   世界的起点（--preview 那两个名字）。手柄这一族没有"会话此刻那一格"可问（它开的是自己这条
    //   只读会话）⇒ 不点名时仍是导出预览：世界从起始帧连续跑到点名的那一帧。**取值只有一处判**
    //   （session/timeline.h 的 world_start_point_for()）：入口把不认识的名字点名拒绝，这里只把那一格
    //   原样带过去，谁都不再比较这两个名字。
    std::string preview = kPreviewExport;
    std::string ik_graph_path;
    int substeps = 0;                    // <= 0 = 没点名：N 取 profile 自己的默认（timeline.cpp）
    int width = 1280;
    int height = 800;
    float radius = kBonePickRadius;
    std::vector<GizmoOp> ops;
};

struct GizmoRun {
    bool ok = false;
    std::string error;                   // 非空 = 跑不起来（点名）
    std::string violation;               // 非空 = 跑起来了但某个 op 破坏了不变量（调用方判红）
    std::string model_path, motion_path, model_name;
    int frame = 0, start_frame = 0, end_frame = 0;
    std::string profile;
    //   这一跑看到的是哪一份预览：两格都从**会话自己的 TimelineSession::meta()** 原样取来
    //   （preview = 问了什么，world_start = 那条缝答了什么），不在这里重新推一遍 —— 推一遍就是
    //   第二处映射，而这一族要的正是"只有一处"。
    std::string preview;
    std::string world_start;
    int width = 0, height = 0;
    float aspect = 1.6f;
    float radius = kBonePickRadius;
    CameraParameters camera;
    std::string camera_source;           // "motion(<路径>)" / "vmd-key-defaults"（"读到"还是"没读到"，说清楚）
    bool camera_from_track = false;
    CameraViewProjection camera_matrices;   // 这一跑 aspect 下的 view/projection（与视口对账的那两个矩阵）
    std::string camera_matrix_sha256;       // 上面那两个矩阵的 sha256（"是不是同一台相机"的一句话摘要）
    std::string edit_before_sha256, edit_after_sha256;
    bool edit_unchanged = false;
    std::string edit_graph;
    std::size_t ik_graph_constraints = 0;
    std::size_t ik_graph_taken_over = 0;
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
    int max_frame = 0;                   // == Motion::max_frame（现读；编辑之后是重算过的那个值）
    int timeline_end = 0;                // == Scene::timeline.end（现读）
    GizmoUploadEvidence upload_before, upload_after;
    bool upload_changed = false;
    std::vector<GizmoOpResult> results;
    std::vector<std::string> log;
};

bool parse_gizmo_op(const std::string &text, GizmoOp *op, std::string *error);

class GizmoSession {
public:
    GizmoSession();
    ~GizmoSession();

    void adopt(TimelineSession &session, const GizmoSessionRequest &request);
    bool open(TimelineSession &session, const GizmoSessionRequest &request, std::string *error);

    void set_viewport_size(int width, int height);
    int viewport_width() const { return request_.width; }
    int viewport_height() const { return request_.height; }
    static bool validate_request(const GizmoSessionRequest &request, bool require_ops, std::string *error);
    TimelineSession &timeline() { return *timeline_; }
    const TimelineSession &timeline() const { return *timeline_; }
    bool has_session() const { return timeline_ != nullptr; }
    void release_session();
    const GizmoSessionRequest &request() const { return request_; }
    const std::vector<std::string> &log() const { return log_; }
    const TimelineRun &meta() const { return timeline().meta(); }   // 装载/帧范围的如实回显
    int motion_end() const { return static_cast<int>(timeline().motion_end()); }
    int display_frame() const { return timeline().display_frame(); }
    int timeline_end() const { return static_cast<int>(timeline().timeline_end()); }
    const Scene &scene() const { return timeline().scene(); }
    bool has_ik_graph() const { return timeline().has_ik_graph(); }
    std::size_t ik_graph_constraints() const { return timeline().has_ik_graph() ? timeline().ik_graph().constraints.size() : 0; }
    std::size_t ik_graph_taken_over() const { return timeline().has_ik_graph() ? timeline().ik_graph().takeover.size() : 0; }
    std::string ik_graph_text() const { return timeline().ik_graph_text(); }
    std::string ik_graph_sha256() const { return timeline().ik_graph_sha256(); }
    std::string ik_graph_slot() const { return timeline().edit_graph_slot(); }
    const EditStack &undo_stack() const { return timeline().undo_stack(); }
    EditStack &undo_stack() { return timeline().undo_stack(); }
    UndoOutcome undo() { return timeline().undo(); }
    UndoOutcome redo() { return timeline().redo(); }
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
        Vec3 world;                  // 那根骨的头部世界位置（投影的输入）
        Vec2 pixel;                  // 它投影到的像素（左上角原点、y 向下）
        Vec3 look_at;                // 当前相机的注视点（= 轨道中心）
        Vec2 look_at_pixel;          // 注视点投影到的像素（轨道/推拉的判据要用它）
        CameraViewProjection matrices;   // 这一次投影用的矩阵（**与拾取反解同一组**）
        std::string camera_matrix_sha256;
        std::string camera_source;
    };
    BonePixelProjection project_bone_pixel(int bone);

    GizmoOpResult press(float px, float py);
    GizmoOpResult move(float px, float py);
    GizmoOpResult release();

    void set_drag_spec(const GizmoDragSpec &spec) { drag_spec_ = spec; drag_armed_ = true; }
    void disarm_drag() { drag_armed_ = false; }
    bool dragging() const { return dragging_; }

    GizmoHandleHit hit_test(float px, float py, GizmoHandleMode mode, std::string *error);

    void set_grab_spec(const GizmoDragSpec &spec, GizmoHandleMode mode) {
        grab_spec_ = spec;
        grab_mode_ = mode;
        grab_armed_ = true;
    }
    void disarm_grab() { grab_armed_ = false; }
    bool grab_armed() const { return grab_armed_; }
    GizmoHandleMode grab_mode() const { return grab_mode_; }
    const GizmoDragSpec &grab_spec() const { return grab_spec_; }
    GizmoOpResult press_grab(float px, float py);

    ViewportScene assemble_upload_scene(int frame, int width, int height, std::string *error);
    GizmoUploadEvidence upload_evidence(int frame, int width, int height);
    GizmoPoseFields pose_fields(int bone, int frame, std::string *error);
    GizmoOpResult edit_pose_component(const GizmoPoseEditRequest &request, int index);
    void clear_selection();
    std::string selected_bone_name() const;
    const GizmoTransform &transform() const { return transform_; }
    const GizmoSelection &selection() const { return selection_; }
    int selected_bone() const { return selection_.bones.empty() ? -1 : selection_.bones.front(); }

    GizmoOpResult run_op(const GizmoOp &op, int index);
    void drain_timeline_log();

private:
    GizmoOpResult run_op_inner(const GizmoOp &op, int index);
    GizmoOpResult run_undo_op(const GizmoOp &op, int index);
    void fill_stack_fields(GizmoOpResult &result) const;
    bool ensure_frame(std::string *error);
    bool evaluate_at(int frame, std::string *error);
    GizmoOpResult run_edit_op(const GizmoOp &op, int index);
    GizmoOpResult run_scrub_op(const GizmoOp &op, int index);
    GizmoOpResult run_hit_op(const GizmoOp &op, int index);
    GizmoOpResult run_grab_op(const GizmoOp &op, int index);
    GizmoOpResult run_keypose_op(const GizmoOp &op, int index);
    bool begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result);
    void capture_upload_before(GizmoOpResult &result);
    struct TakeoverSubject {
        bool is_ik_bone = false;         // 这根骨是模型自带 IK 的骨（BoneIk::enabled）
        BoneIndex ik_bone = -1;
        bool ik_on_at_frame = false;     // 这一帧这条 IK 使能吗（ik_switch_on）
        bool is_graph_chain = false;     // 本会话的图里有这条链（⇒ 接管要落一条标记）
        std::size_t constraint = 0;      // 那条约束的下标（拒绝文本用）
        std::string chain_token;         // 交给算子的 --chain（骨名）
        std::string ik_off_message;      // 关着时的点名文本（空 = 开着 / 不是 IK 骨）
    };
    TakeoverSubject takeover_subject_of(const std::string &bone_name, int frame) const;
    void refuse_takeover(GizmoOpResult &result, const std::string &why);
    void run_takeover_for(GizmoOpResult &result, const TakeoverSubject &subject, int frame,
                          const mmdm::BoneSelection &view);
    mmdm::BoneSelection selection_view() const;
    std::string pose_digest_at(int frame, int bone, std::string *bone_world);
    void fill_range_after_edit(GizmoOpResult &result);
    bool pixel_ray(float px, float py, Ray *out, std::string *error) const;
    SessionCamera camera_view() const;
    float viewport_aspect() const { return static_cast<float>(request_.width) / static_cast<float>(request_.height); }
    GizmoOpResult prepare_result(const char *kind, int index) const;
    void note(const std::string &line);

    GizmoSessionRequest request_;
    TimelineSession *timeline_ = nullptr;
    // 存下来的那份会随帧号过期（"两份必然漂"）。view_forward 同理（drag_request_ 里那一份是
    std::vector<std::string> log_;
    std::size_t timeline_log_seen_ = 0;
    int evaluated_frame_ = -1;
    GizmoSelection selection_;
    GizmoTransform transform_;           // 当前拖拽的输出（drag 期间）
    GizmoDragRequest drag_request_;
    GizmoTransform drag_start_;
    GizmoDragSpec drag_spec_;
    bool drag_armed_ = false;
    GizmoDragSpec grab_spec_;
    GizmoHandleMode grab_mode_ = GizmoHandleMode::Translate;
    bool grab_armed_ = false;
    bool dragging_ = false;
    bool drag_violated_ = false;
    float move_amount_ = 0.0f;
    bool move_snapped_ = false;
    std::string move_axis_name_;
    Vec3 move_axis_vector_;
};

GizmoOpResult combine_drag_results(const GizmoOpResult &press, const GizmoOpResult &released, int index);

GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene);

TimelineRequest timeline_request_of(const GizmoSessionRequest &request);

bool open_own_gizmo_session(TimelineSession &timeline, GizmoSession &session,
                            const GizmoSessionRequest &request, std::string *error);

GizmoRun run_gizmo_session(const GizmoSessionRequest &request);

std::string gizmo_run_json(const GizmoRun &run);
std::string gizmo_run_summary(const GizmoRun &run);

}  // namespace gui
}  // namespace mmdm
