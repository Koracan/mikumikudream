// 票 16：选择与操作器的**会话**（唯一的控制器）。
//
// ★ 本票最重要的一条 ★：鼠标像素 -> 射线 -> 纯函数 -> 新变换 -> 写回请求，这条链**只有一份实现**，
// 就是本文件。两条路都调它：
//
//   * 无头 --gizmo-dump <file.json>（数据路径）：把脚本里的 op 列表喂给会话；
//   * 视口控件 Viewport（gui/viewport.h）的 mousePress/Move/Release：把 **Qt 的真实鼠标像素**
//     喂给同一个会话（--gizmo-probe 无头地建起外壳 + 发真 QMouseEvent，读回同一个指纹）。
//
// 于是"无头调用与 GUI 路径给出相同结果"不是一句话，而是**同一个函数、同一组像素**算出来的
// 指纹逐位相同（gizmo_transform_sha256）。控件那一侧只做一件事：把像素喂进来。
//
// 会话自己**不写**编辑数据：拖拽的结果交给 gui/edit_seam.h 的唯一写回缝（算子）。
//
// ★ 票 34：拾取用的相机 = **会话相机** ★（不是"默认相机"）
//   票 16 的披露第 3 条登记过：那时拾取用的是 viewport_default_camera()，**不消费动作里的相机轨**
//   ⇒ 带相机动作时「点的地方」不是「你看见的地方」。本票把它接上：相机来自
//   gui/session_camera.h 的**同一份**实现（场景相机轨 + 本会话的帧），视口（gui/viewport_scene.h）
//   用的是它、拾取用的是它 —— 而且本类**不存**这份相机（camera() 每次现算），因为帧号会变。
#pragma once

#include "gui/edit_seam.h"
#include "gui/gizmo.h"
#include "gui/selection.h"
#include "gui/session_camera.h"   // 票 34：会话相机（拾取与视口共用同一台）的**唯一**实现
#include "gui/timeline.h"      // TimelineSession（装载 + 逐帧求值 + 蒙皮，票 15 的实现，本票复用）

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 无头出口的 schema（tests/test_16_selection.py 钉它）。
constexpr const char *kGizmoSchema = "mmdm_gui.gizmo.dump/1";

// 一个脚本 op。语法（--gizmo-op，可重复、按顺序执行）：
//   pick:<x>,<y>
//   select:<骨下标>
//   drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>
// handle / space / constraint 的取值见 gui/gizmo.h 的 gizmo_handle_list()。
// snap = 0 表示不吸附；否则是平移的步长（MMD 单位）/ 旋转的步长（度）。
struct GizmoOp {
    enum class Kind { Pick, Drag, SelectBone };
    Kind kind = Kind::Pick;
    float px = 0.0f, py = 0.0f;          // Pick：要拾取的像素
    int bone = -1;                       // SelectBone：直接点名一根骨（无头脚本用；GUI 路径走拾取）
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float snap = 0.0f;
    float x0 = 0.0f, y0 = 0.0f;          // Drag：按下的像素
    float x1 = 0.0f, y1 = 0.0f;          // Drag：移动到的像素
};

// 一次 op 的结果（无头 dump 与控件报告**同一份结构**）。
struct GizmoOpResult {
    int index = 0;
    std::string kind;                    // "pick" / "drag" / "select_bone" / "press" / "move" / "release"
    int frame = 0;
    // 这一次 op 喂进去的像素：pick / drag 的按下点 -> (px, py)；drag 的移动点 -> (px2, py2)。
    // 把它们打进 JSON 是**故意的**：对账的人（Python）要能从 dump 本身知道"喂的是哪个像素"。
    float px = 0.0f, py = 0.0f, px2 = 0.0f, py2 = 0.0f;
    Ray ray;                             // 按下那一帧的射线（像素 -> 射线的唯一实现算出来的那一根）
    // 拖拽的**输入**（对账的人要能从 dump 本身复核这条数学：轴-射线最近点 / 平面交点 / 平面夹角）
    Vec3 pivot;
    Quat basis;
    Vec3 view_forward;
    GizmoTransform start_transform;
    float snap = 0.0f;
    Vec3 axis_vector;                    // 实际用的手柄轴（世界）
    bool ok = false;
    std::string error;                   // 非空 = 这一步失败（点名）
    // 拾取
    bool picked = false;
    int bone = -1;
    std::string bone_name;
    std::string source;                  // "bone" / "bounds"
    float t = -1.0f;
    std::size_t candidates = 0;
    std::size_t hits = 0;
    std::vector<PickCandidate> pick_detail;   // 这一次拾取的候选集（几何 + 两条判据的 t；JSON 里就是它）
    // 拖拽
    std::string handle, space, constraint;
    GizmoTransform transform;
    std::string transform_sha256;
    std::string axis_name;
    float amount = 0.0f;
    bool snapped = false;
    // 写回（只有 release 有）
    EditOutcome edit;
};

// 选择状态（**归票 16**；形状与票 32 的 BoneSelection 对齐：模型号 + 骨下标数组，只定义只读形状）。
// 这一版只会选一根骨（票面第 1 条：视口拾取骨骼），数组留着是因为票 32/19 会要多选。
struct BoneSelection {
    std::size_t model = 0;
    std::vector<BoneIndex> bones;
    bool empty() const { return bones.empty(); }
};

// 手柄 + 轴系 + 约束模式 + 吸附（GUI 的 UI 决定"鼠标抓住了哪个手柄"；见 viewport.h 的记账）。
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
    int substeps = 2;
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
    int width = 0, height = 0;
    float aspect = 1.6f;
    float radius = kBonePickRadius;
    // ★ 票 34：拾取用的**会话相机** ★ —— 与视口（gui/viewport_scene.h）用的是**同一台**：
    // 由「场景相机轨（Scene::camera_keyframes，装载时来自 --motion 的相机段）+ 这一跑的帧」决定，
    // 唯一实现在 gui/session_camera.h（有轨道用 sample_camera，没有才退回 viewport_default_camera）。
    // 它**按需算**（camera() 每次现算一份），本结构里不留第二份 —— 见 GizmoSession::camera()。
    CameraParameters camera;
    std::string camera_source;           // "motion(<路径>)" / "vmd-key-defaults"（"读到"还是"没读到"，说清楚）
    bool camera_from_track = false;
    CameraViewProjection camera_matrices;   // 这一跑 aspect 下的 view/projection（与视口对账的那两个矩阵）
    std::string camera_matrix_sha256;       // 上面那两个矩阵的 sha256（"是不是同一台相机"的一句话指纹）
    // 编辑数据的只读摘要（gui/timeline.h 的 scene_edit_digest）：整串 op 之前 / 之后各一次。
    // 票面第 4 条的守卫就是这三行：**变了 ⇒ 只能是因为算子跑过**（绕过去改 ⇒ 红）。
    std::string edit_before_sha256, edit_after_sha256;
    bool edit_unchanged = false;
    std::vector<GizmoOpResult> results;
    std::vector<std::string> log;
};

// 脚本 op 的解析（**唯一**一份：命令行与文档都取它）。语法错就点名（不猜）。
bool parse_gizmo_op(const std::string &text, GizmoOp *op, std::string *error);

class GizmoSession {
public:
    GizmoSession();
    ~GizmoSession();

    // 打开（装载模型 / 动作 + 建求值器；复用票 15 的 TimelineSession）。
    bool open(const GizmoSessionRequest &request, std::string *error);
    const GizmoSessionRequest &request() const { return request_; }
    const std::vector<std::string> &log() const { return log_; }
    const TimelineRun &meta() const { return timeline_.meta(); }   // 装载/帧范围的如实回显
    const Scene &scene() const { return timeline_.scene(); }
    // ★ 票 34：会话相机**按需算**（场景相机轨 + 本会话的帧）★ 返回**值**、不是引用：
    // 存下来就是第二份相机，而帧号一变它就过期（票面：不许存两份相机）。见 gui/session_camera.h。
    CameraParameters camera() const;
    std::string camera_source() const;
    bool camera_from_track() const;

    // ★ 三条唯一的鼠标入口（控件与无头都走它们）★
    //   press   —— 先拾取像素下的骨（票面第 1 条），再按**已备好的手柄**开始拖拽（没备手柄 = 只是拾取）
    //   move    —— 拖拽中的一次移动（把新像素喂成一条新射线）
    //   release —— 收尾：把拖拽的输出交给写回缝（算子），**不直接改数据**
    GizmoOpResult press(float px, float py);
    GizmoOpResult move(float px, float py);
    GizmoOpResult release();

    // 手柄（GUI 的 UI 决定"鼠标抓住了哪个手柄"；无头脚本在 op 里给）。
    void set_drag_spec(const GizmoDragSpec &spec) { drag_spec_ = spec; drag_armed_ = true; }
    void disarm_drag() { drag_armed_ = false; }
    bool dragging() const { return dragging_; }
    const GizmoTransform &transform() const { return transform_; }
    // 选择状态（只读形状；票 32 的 InteractionContext 只借它的地址，不读它）
    const BoneSelection &selection() const { return selection_; }
    int selected_bone() const { return selection_.bones.empty() ? -1 : selection_.bones.front(); }

    // 脚本 op 的执行（= 上面三条入口的组合；drag 是 press + move + release 三步）。
    GizmoOpResult run_op(const GizmoOp &op, int index);

private:
    bool ensure_frame(std::string *error);
    bool pixel_ray(float px, float py, Ray *out, std::string *error) const;
    SessionCamera camera_view() const;          // 上面三个 accessor 的唯一实现（票 34）
    float viewport_aspect() const { return static_cast<float>(request_.width) / static_cast<float>(request_.height); }
    GizmoOpResult prepare_result(const char *kind, int index) const;
    void note(const std::string &line);

    GizmoSessionRequest request_;
    TimelineSession timeline_;
    // 票 34：**没有** camera_ / view_forward_ 成员 —— 相机是按需算的（camera_view()），
    // 存下来的那份会随帧号过期（"两份必然漂"）。view_forward 同理（drag_request_ 里那一份是
    // 一次拖拽的**输入快照**，不是"当前相机"）。
    std::vector<std::string> log_;
    int evaluated_frame_ = -1;
    BoneSelection selection_;
    GizmoTransform transform_;           // 当前拖拽的输出（drag 期间）
    GizmoDragRequest drag_request_;
    GizmoTransform drag_start_;
    GizmoDragSpec drag_spec_;
    bool drag_armed_ = false;
    bool dragging_ = false;
    bool drag_violated_ = false;
    // 最近一次 move 的结果里的几个量（release 要把它们带进合成结果 —— op 级的"这一次拖拽"才完整）
    float move_amount_ = 0.0f;
    bool move_snapped_ = false;
    std::string move_axis_name_;
    Vec3 move_axis_vector_;
};

// 把 press / release 两份结果合成一个 drag op 的结果。**口径只有一份**：
// 无头脚本（run_op）与控件（Viewport::run_gizmo_ops）都走它 —— 两条路印出来的东西必须逐字同形。
GizmoOpResult combine_drag_results(const GizmoOpResult &press, const GizmoOpResult &released, int index);

// 跑完 request.ops 里的全部 op（数据路径的唯一驱动）。
GizmoRun run_gizmo_session(const GizmoSessionRequest &request);

// 无头出口：把 GizmoRun **原样**写成 JSON（schema 固定；tests/test_16_selection.py 钉字段）。
std::string gizmo_run_json(const GizmoRun &run);
// 每个 op 一行（[OK]/[FAIL]/[INFO]），调用方原样打出来。
std::string gizmo_run_summary(const GizmoRun &run);

}  // namespace gui
}  // namespace mmdm
