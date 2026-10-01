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
#include "gui/viewport_scene.h"   // 票 18：要上传的那批字节（装配只有一份实现）

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 无头出口的 schema（tests/test_16_selection.py 钉它）。
constexpr const char *kGizmoSchema = "mmdm_gui.gizmo.dump/1";

// ★ 票 03：属性面板能就地编辑的**分量清单**（唯一一份）★
//
// 它同时是三处的东西：面板的字段（每个分量一个数值框）、命令的校验（认不认得这个名字）、
// 会话的换算（换四元数的哪一个数）。三处各写一份名单必然漂 —— 所以名单只有这里一份。
// 顺序 = 面板上的顺序（先位置、后旋转）。
struct PoseComponent {
    const char *name;      // "px" / "py" / "pz" / "rx" / "ry" / "rz" / "rw"
    const char *what;      // 人话（面板的标签与报错文本都用它）
    bool rotation;         // false = 平移分量；true = 旋转四元数的分量
};
const std::vector<PoseComponent> &pose_components();

// 选中骨在**某一帧**的键空间位姿（现读求值器；与 keypose / 拖拽的换算**同一份**实现）。
// 属性面板与探针读的就是它 —— 不是"面板里缓存的一份"。
struct GizmoPoseFields {
    bool ok = false;
    std::string problem;     // 非空 = 现读不出来（点名；面板据此显示"未选中骨"之类）
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;             // 平移（键空间：VMD 键里那三个数）
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;   // 旋转四元数（键空间）
};

// ★ 票 03：属性面板的「改一个数」★ —— 选中骨在某一帧的位姿里**换掉一个分量**，交给**同一条**写回缝
//（同一个 EditRequest / apply_edit_request()，与 setkey / keypose 一模一样）。
// 这是"面板 -> 一条命令 -> 缝 -> 一步撤销"里那**一条命令**落在会话上的那一半。
struct GizmoPoseEditRequest {
    int frame = 0;
    std::string bone_name;    // 必填（算子按**名字**找骨；与 VMD 的名字段同一把尺子）
    std::string component;    // 见 pose_components()
    double value = 0.0;       // 那个分量的新值（**原样**交给算子：不归一化、不夹取）
};

// 一个脚本 op。语法（--gizmo-op，可重复、按顺序执行）：
//   pick:<x>,<y>
//   select:<骨下标>
//   drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>
//   scrub:<帧>                                              （票 33：擦洗到某一帧，报那一帧的姿态指纹）
//   setkey:<骨名>:<帧>:<tx,ty,tz>:<rx,ry,rz,rw>             （票 33：一次写回请求；平移 + 旋转都给）
//   delkey:<骨名>:<帧>                                      （票 33：删掉那一条键）
//   keypose:<骨名>:<帧>                                     （票 18：把**这一帧看见的姿态**写成键 ——
//                                                            "摆好姿势打键"；写出来的键让那一帧的姿态一点不变）
//   hit:<mode>:<x>,<y>                                      （票 18：屏幕空间的手柄命中 —— 只报"抓住了哪一根"）
//   grab:<mode>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>
//                                                           （票 18：按下 -> **抓住手柄** -> 拖动 -> 写入
//                                                            -> 同一帧重求值 -> 要上传的那批字节变了）
// mode = translate|rotate（见 gui/gizmo.h 的 gizmo_handle_mode_list()）；它是"这一次摆出来的是平移手柄还是
// 旋转手柄"，也是同一根轴上平移/旋转屏幕几何重合时唯一能区分它们的东西。
// handle / space / constraint 的取值见 gui/gizmo.h 的 gizmo_handle_list()。
// snap = 0 表示不吸附；否则是平移的步长（MMD 单位）/ 旋转的步长（度）。
//
// 票 33 加的三种 op 是**数据路径**的 op（不经过鼠标）：它们让"写回缝 + 会话重算"能被无头地驱动，
// 而 setkey 的参数与 CLI 的 motion_set_key 一模一样 —— 这就是"同一条编辑请求"那条判据的字面意思。
// 探针（--gizmo-probe）只跑鼠标 op：它比的是"控件那一路与无头那一路"，而数据路径的 op 没有控件那一路
// （见 gizmo_cli.cpp 的检查：探针收到数据路径 op 会点名拒绝，不猜）。
struct GizmoOp {
    // ★ 票 17：加两个数据路径的 op（undo / redo）。它们是**会话级**的（撤销栈住在会话里），
    // 与 scrub/setkey/delkey/keypose 同一条口径：没有鼠标那一路 ⇒ --gizmo-probe / --gizmo-window 点名拒绝。
    enum class Kind { Pick, Drag, SelectBone, Scrub, SetKey, DeleteKey, Hit, Grab, KeyPose, Undo, Redo };
    Kind kind = Kind::Pick;
    float px = 0.0f, py = 0.0f;          // Pick / Hit：像素
    int bone = -1;                       // SelectBone：直接点名一根骨（无头脚本用；GUI 路径走拾取）
    // 票 18：Hit / Grab 的手柄模式（"这一次摆出来的是平移手柄还是旋转手柄"）。
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float snap = 0.0f;
    float x0 = 0.0f, y0 = 0.0f;          // Drag：按下的像素
    float x1 = 0.0f, y1 = 0.0f;          // Drag：移动到的像素
    // 票 33：数据路径的 op（Scrub / SetKey / DeleteKey）
    std::string edit_bone;               // SetKey / DeleteKey：骨名（算子按名字找；与 VMD 名字段同一把尺子）
    int edit_frame = 0;                  // Scrub / SetKey / DeleteKey：帧号
    GizmoTransform edit_transform;       // SetKey：目标变换（算子只改被点到的分量；这里两个都给）
};

// ★ 票 18：编辑前后「要上传给渲染的那批字节」的账 ★
//
// 它由 gui/viewport_scene.h 的 build_viewport_scene_from_session() 装配 —— 数据来自**本会话**
// 当前那一帧的求值结果（编辑之后 = 写回缝改过的那份 Scene 重新求值 + 重新蒙皮）。
// 一句话判据：`fingerprint`（viewports 的"上传字节 sha256"）在编辑之后**必须变**，而且必须等于
// **新求值**出来的那一批（与 CLI 产物 VMD 的 --viewport-dump 按实例 0 逐位对账；装配口径 = gui/viewport_scene.h 的 build_viewport_scene_from_session()）。
struct GizmoUploadEvidence {
    bool attempted = false;              // 真的装配过（装配不出来时 ok=false + error 点名）
    bool ok = false;
    std::string error;
    int frame = 0;                       // 这一批字节属于哪一帧
    std::size_t instances = 0;           // 实例数（时间轴会话是 1；--viewport-dump 是 2 ⇒ 只比实例 0）
    std::string fingerprint;             // viewport_scene_fingerprint（**上传的那批字节**的 sha256）
    std::size_t vertex_bytes = 0, index_bytes = 0;
    std::string camera_matrix_sha256;    // 相机矩阵指纹（与 --viewport-dump / --gizmo-dump 对账）
    // 实例 0：两份字节摘要 + 计数 + 摆放（名字与 --viewport-dump 的字段同一套口径）
    std::string instance0_vertex_sha256, instance0_index_sha256;
    std::size_t instance0_vertex_count = 0, instance0_index_count = 0;
    std::string instance0_transform;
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
    // 写回（release 与 SetKey/DeleteKey 有）
    EditOutcome edit;
    // ★ 票 17：撤销栈的账（**每个 op 之后**现读；判据 6 的四段就是它）★
    //
    // 为什么要"每个 op 都带"：擦洗那条判据要的是「编辑之后 → 擦 100 → 回擦 5 → 擦 100」**每一步**的
    // depth / cursor / 栈顶字节 / record_calls —— 只报首尾就看不见中间那一次悄悄压栈（那正是反证③的形态）。
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    std::string undo_top;                    // 栈顶的**序列化字节**（空 = 没有可撤销的条目）
    long long undo_record_calls = 0;         // record() 一共被叫了几次（含事务外）
    long long undo_dangling_deltas = 0;      // **事务外**收到的 delta 条数（正常路径恒 0）
    // undo / redo 这一步自己的账（其它 op 保持默认值）
    bool undo_attempted = false;
    bool undo_ok = false;
    std::string undo_problem;
    std::string undo_label;                  // 被撤销/重做的那一条手势
    std::size_t undo_deltas = 0;
    std::size_t undo_depth_before = 0, undo_depth_after = 0;
    std::size_t undo_cursor_before = 0, undo_cursor_after = 0;
    std::string undo_top_before, undo_top_after;
    std::string undo_digest_before, undo_digest_after;   // 会话级 edit_digest()（撤销的判据锚在它上面）
    std::string restore_problem;             // 缝（恢复入口）那一条的 problem（算子拒绝时非空）
    std::size_t undo_product_bytes = 0;      // 恢复之后编码出来的产品字节（判据 1/3 比它）
    std::string undo_product_sha256;
    // ★ 票 33：编辑之后**会话重算**出来的范围（现读，不是会话里存的第二份）+ 这一次编辑是否可见 ★
    // 擦洗/编辑的 op 都会填这几格；set_key / delete_key 还会给出"同一帧重算前后"的姿态证据。
    bool range_recomputed = false;
    int max_frame_before = 0, max_frame_after = 0;
    int timeline_end_before = 0, timeline_end_after = 0;
    std::size_t cache_entries_dropped = 0;
    std::string stale_max_frame_before;    // 重算**之前**独立判据（eval/motion_edit.h）的点名（空 = 本来就一致）
    std::string stale_max_frame_after;     // 重算**之后**（非空 = 会话的重算没做对 ⇒ 判红）
    std::string pose_before_sha256;        // 同一帧（这一次 op 的帧）重算前后的姿态指纹
    std::string pose_after_sha256;
    std::string bone_world_before;         // 那根骨的世界矩阵（%.9g 十六个数，与 CLI 的 motion_edit.eval 行同格式）
    std::string bone_world_after;
    bool pose_changed = false;
    // ★ 票 18：这一次 op 的屏幕空间手柄命中（hit / grab / press_grab 有）★
    GizmoHandleHit handle_hit;
    // ★ 票 18：**交给写回缝的那组数** ★（与 CLI 的 motion_set_key / motion_delete_key 同源 ——
    // "GUI 写回的那批数" 与 "CLI 产物" 的逐位对账看的正是它；edit_transform_given=false = 这一步没写回）
    bool edit_transform_given = false;
    GizmoTransform edit_transform;
    bool edit_has_translation = false;
    bool edit_has_rotation = false;
    // ★ 票 18：编辑前后「要上传的那批字节」★（写/删键与拖拽收尾都填；upload_changed = 那批字节真的变了）
    GizmoUploadEvidence upload_before;
    GizmoUploadEvidence upload_after;
    bool upload_changed = false;
    // ★ 票 40：这一次手势的**图那一半**（IK 接管标记）★ —— 独立生产者与判据要的三组数都在这里：
    //   * takeover_considered：这一抓/这一键被当成"接管一根 IK 骨"判过（骨是模型自带 IK 的骨）；
    //   * takeover_refused / takeover_problem：**点名拒绝**（这一帧这条 IK 关着；或抓着旋转手柄）
    //     —— 拒绝 = 什么都没写（edit.attempted == false）；
    //   * takeover（缝的账：算子 ik_takeover 的结论 + before/after 会话摘要）与 graph_sha_*（图文本的
    //     sha256）—— "图真的变了没有"的通货；没有图 delta（这一抓不是接管 / 被拒）时两格相等。
    bool takeover_considered = false;
    bool takeover_attempted = false;     // 真的把"落一条标记"交给算子跑过（被拒 = false）
    std::string takeover_chain;          // 哪条链（IK 骨名）；不是本会话图里的链时为空
    bool takeover_refused = false;
    std::string takeover_problem;
    bool takeover_ik_off = false;        // 拒绝的原因之一：这一帧这条 IK 关着（模型的事实）
    EditOutcome takeover;
    std::string graph_sha_before, graph_sha_after;
    std::string graph_slot_before, graph_slot_after;   // 会话摘要里"图那一格"的前后取值
    // undo/redo 那一步自己的一次事务：图那一半到底回退了没有（非空 problem = 被算子拒绝）
    bool graph_restored = false;
    std::string graph_problem;
};

// 选择状态（**归票 16**；形状与票 32 的 mmdm::BoneSelection 对齐：模型号 + 骨下标数组）。
// 这一版只会选一根骨（票面第 1 条：视口拾取骨骼），数组留着是因为票 32/19 会要多选。
// ★ 名字叫 GizmoSelection 而不是 BoneSelection ★：票 32 在**算子层**已经有一个 mmdm::BoneSelection
// （只读视图），两个同名类型在 namespace gui 里会互相遮蔽 —— 写回缝要的是算子层那一个。
struct GizmoSelection {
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
    // ★ 票 40：约束图（.ikgraph 文本）的路径 —— 会话打开时装载、与模型对账，之后由**会话**持有。
    // 空 = 这个会话没有图：摘要写点名的 graph=absent，而"抓 IK 骨 = 接管一帧"这条手势在这里
    // 不成立（会点名说清楚）—— 但"这一帧这条 IK 关着"的**点名拒绝**与图无关（它是模型的事实）。
    std::string ik_graph_path;
    int substeps = 2;
    // ★ 票 07：下面这两个数在**窗口那条路**上不再是常数 —— 由 AppSession::set_viewport_size() 按
    //   视口控件的真几何**现填**（唯一的像素来源；命令行那两条路仍是 --viewport-size）。★
    //   这里的默认值 1280x800 只服务命令行那两条路的"没给 --viewport-size"（语义一个字没变）。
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
    // 编辑数据的只读摘要（★ 票 17 提交 1 起 = **会话成员** gui/timeline.h 的 TimelineSession::edit_digest()，
    // 同时读 Scene 与会话持有的图；只拿 Scene 会漏掉图那一格）：整串 op 之前 / 之后各一次。
    // 票面第 4 条的守卫就是这三行：**变了 ⇒ 只能是因为算子跑过**（绕过去改 ⇒ 红）。
    std::string edit_before_sha256, edit_after_sha256;
    bool edit_unchanged = false;
    // ★ 票 17：会话级摘要里**图那一格**的取值（"graph=absent" / "graph=<sha256>"）★ —— 与
    // --timeline-dump 的同一个字段同源（点名的一栏必须看得见）。
    std::string edit_graph;
    // ★ 票 40：跑完之后**会话持有的那份图**的账（现读；唯一序列化器写出来的那份文本）★
    // 判据的独立生产者拿它与 CLI 自己在同一张图上做出的结果按**字节 + sha256** 对账。
    std::size_t ik_graph_constraints = 0;
    std::size_t ik_graph_taken_over = 0;
    std::size_t ik_graph_text_bytes = 0;
    std::string ik_graph_text_sha256;
    // 那份文本本身（**产物**：宿主保存的就是它；不用时是空串）。跑完之后从会话现读一份，
    // 于是 --ik-graph-out 与 JSON 里的 sha256 说的是同一批字节（一处序列化器）。
    std::string ik_graph_text;
    // ★ 票 17：跑完之后撤销栈的四个只读出口（现读）★
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    std::string undo_top;
    long long undo_record_calls = 0;
    long long undo_dangling_deltas = 0;
    // 栈自己点名的两条"这不该发生"（事务外收到 delta / 手势里又开手势）：非空 ⇒ 调用方判红。
    std::string undo_dangling_problem;
    std::string undo_nested_problem;
    // ★ 票 33：跑完之后会话的活范围 ★（meta().end_frame 是**装载时**那个记录，两者都要能看见）
    int max_frame = 0;                   // == Motion::max_frame（现读；编辑之后是重算过的那个值）
    int timeline_end = 0;                // == Scene::timeline.end（现读）
    // ★ 票 18：整跑之前（第 --frame 帧、一个 op 还没跑）与之后（跑完所有 op）的上传账 ★
    // 每个 op 自己那一对在同名的两格上（编辑 op 与拖拽收尾才有）—— 同帧比较要看 op 级那一对。
    GizmoUploadEvidence upload_before, upload_after;
    bool upload_changed = false;
    std::vector<GizmoOpResult> results;
    std::vector<std::string> log;
};

// 脚本 op 的解析（**唯一**一份：命令行与文档都取它）。语法错就点名（不猜）。
bool parse_gizmo_op(const std::string &text, GizmoOp *op, std::string *error);

class GizmoSession {
public:
    GizmoSession();
    ~GizmoSession();

    // ★★ 票 03：会话归一 ★★
    //
    // 本类**不再持有 / 自建** TimelineSession：它**借用**调用方那一份。窗口里那份会话的所有者是
    // gui/app_session.h 的 AppSession（窗口只持有一份 Scene）；无头 / CLI 那两条路
    //（run_gizmo_session、--gizmo-window）自己在栈上开一份交给这里 —— 于是那两条路的形状不变。
    //
    // 判据（会红的路，见 tests/test_61_outliner_and_properties.py）：经视口那三个鼠标入口拖一次之后，
    // timeline().edit_digest() 与窗口结论里的 digest 必须**逐字相同**，两边的上传字节指纹也必须
    // 逐字相同 —— 谁再自建第二份会话（或在 AppSession 里另开一个），这两条当场红
    //（这就是本仓点名的"两份 Scene 必然漂"的缺陷形状）。
    //
    // 两条装载纪律：
    //   * adopt() —— 借用（窗口那条路：调用方已经 validate_request 过，所以它没有失败分支）；
    //   * open()  —— 借用 + 静态校验（命令行那两条路；它们的会话在栈上，见 open_own_gizmo_session）。
    void adopt(TimelineSession &session, const GizmoSessionRequest &request);
    bool open(TimelineSession &session, const GizmoSessionRequest &request, std::string *error);

    // ★★ 票 07：拾取 / 拖拽用的**像素空间**（宽高）—— 与装配用的是**同一对** ★★
    //
    // 为什么它必须与装配同源：像素 -> 射线用的是相机矩阵的 aspect（= width/height），而视口**画出来**的
    // 那一套用的是同一个 aspect。两个来源 ⇒ 你点在手上、选中的是别处（票 04 §7 登记的缺口）。
    // 窗口那条路的**唯一**来源是视口控件自己的 width()/height()：MainWindow::sync_viewport_size() 在每条
    // 命令之前把它交给 AppSession，AppSession **同时**交给装配与这里（一处读、两处用）。
    // 命令行那两条路（--gizmo-dump / --gizmo-window）仍然由 --viewport-size 给 —— 语义一个字没变。
    //
    // 0x0 = 还没交过 ⇒ pixel_ray() / hit_test() **点名拒绝**（拿一个常数顶上正是本票撤掉的那个错：
    // 票 01 的 1280x800 在拾取这条路上从本票起不存在）。
    void set_viewport_size(int width, int height);
    int viewport_width() const { return request_.width; }
    int viewport_height() const { return request_.height; }
    // **静态**校验（不碰会话）：窗口在"换上来之前"先问一次 ⇒ 失败时旧会话原样留着（不留半个产物）。
    // require_ops：命令行那两条路要 op 清单（没有就点名拒绝）；窗口那条路由控件/探针直接驱动，
    // 没有"op 脚本"这回事。
    static bool validate_request(const GizmoSessionRequest &request, bool require_ops, std::string *error);
    // 借来的那一份（**唯一**的会话）。adopt() 之前调用它是编程错误 —— 调用方用 has_session() 挡住。
    TimelineSession &timeline() { return *timeline_; }
    const TimelineSession &timeline() const { return *timeline_; }
    bool has_session() const { return timeline_ != nullptr; }
    // 「新建工程」：把借来的那一份还回去（此后本类没有会话，也不假装有）。
    void release_session();
    const GizmoSessionRequest &request() const { return request_; }
    const std::vector<std::string> &log() const { return log_; }
    const TimelineRun &meta() const { return timeline().meta(); }   // 装载/帧范围的如实回显
    // ★ 票 33：**活**的动作末帧 / 时间轴末帧（现读；编辑之后是重算过的那个值）★
    // meta().end_frame 是**装载时**那个记录 —— 两者都要能看见（"这个会话被编辑过"一眼看得出来）。
    int motion_end() const { return static_cast<int>(timeline().motion_end()); }
    // 票 18：本会话现在停在哪一帧（= 时间轴会话最后一次求值的那一帧；-1 = 还没求值过）。
    // 上传账（"跑完之后会话在哪一帧"）与真窗口那条路的重装配都要它。
    int display_frame() const { return timeline().display_frame(); }
    int timeline_end() const { return static_cast<int>(timeline().timeline_end()); }
    const Scene &scene() const { return timeline().scene(); }
    // ★ 票 17 提交 1：会话级的编辑状态摘要 —— 本类**转发**给内层 TimelineSession::edit_digest()
    // （唯一实现；不是第二份摘要）。run_gizmo_session 的 before/after 两格就是取它。
    std::string edit_digest() const { return timeline().edit_digest(); }
    // ★ 票 40：会话持有的约束图（只读的那几格 —— 判据与宿主保存产物用它；唯一的写者仍是算子）★
    bool has_ik_graph() const { return timeline().has_ik_graph(); }
    std::size_t ik_graph_constraints() const { return timeline().has_ik_graph() ? timeline().ik_graph().constraints.size() : 0; }
    std::size_t ik_graph_taken_over() const { return timeline().has_ik_graph() ? timeline().ik_graph().takeover.size() : 0; }
    std::string ik_graph_text() const { return timeline().ik_graph_text(); }
    std::string ik_graph_sha256() const { return timeline().ik_graph_sha256(); }
    std::string ik_graph_slot() const { return timeline().edit_graph_slot(); }
    // ★ 票 17：撤销栈的只读视图（判据 6 直接读栈；**不**拿摘要当代理）+ 一步 undo/redo ★
    const EditStack &undo_stack() const { return timeline().undo_stack(); }
    EditStack &undo_stack() { return timeline().undo_stack(); }
    UndoOutcome undo() { return timeline().undo(); }
    UndoOutcome redo() { return timeline().redo(); }
    // ★ 票 34：会话相机**按需算**（场景相机轨 + 本会话的帧）★ 返回**值**、不是引用：
    // 存下来就是第二份相机，而帧号一变它就过期（票面：不许存两份相机）。见 gui/session_camera.h。
    CameraParameters camera() const;
    std::string camera_source() const;
    bool camera_from_track() const;

    // ★★ 票 10：一根骨的**世界位置**投影到的像素（"导航之后在那根骨投影到的像素上拾取"那条判据的
    //   生产者）★★
    //
    // 为什么要有它：那条判据要一个**不在实现自己手里**的像素。票 07 的形状是"生产者 = 投影
    // （gui/gizmo.h 的 project_world_to_pixel）、消费者 = 像素->射线的**反解**（gui/selection.h 的
    // viewport_pixel_ray）"—— 两支独立实现。本函数保持那个形状：它只把**当前相机**（= camera_view()，
    // 也就是装配用的那一台）与该骨的世界位置喂给**同一个**投影实现，一个像素一个字节都不自己算。
    // 失败（没有会话 / 骨下标越界 / 像素为零 / 投影退化 / 点在相机背后）⇒ ok=false + 点名。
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

    // ★ 三条唯一的鼠标入口（控件与无头都走它们）★
    //   press   —— 先拾取像素下的骨（票面第 1 条），再按**已备好的手柄**开始拖拽（没备手柄 = 只是拾取）
    //   （★ 票 07：这三条与 hit_test 用的像素 = set_viewport_size() 交进来的那一对；0x0 ⇒ 点名拒绝 ★）
    //   move    —— 拖拽中的一次移动（把新像素喂成一条新射线）
    //   release —— 收尾：把拖拽的输出交给写回缝（算子），**不直接改数据**
    GizmoOpResult press(float px, float py);
    GizmoOpResult move(float px, float py);
    GizmoOpResult release();

    // 手柄（GUI 的 UI 决定"鼠标抓住了哪个手柄"；无头脚本在 op 里给）。
    void set_drag_spec(const GizmoDragSpec &spec) { drag_spec_ = spec; drag_armed_ = true; }
    void disarm_drag() { drag_armed_ = false; }
    bool dragging() const { return dragging_; }

    // ---- ★ 票 18：屏幕空间的手柄命中（"鼠标真的抓住了红箭头"）★ ----
    //
    // 票 16 的手柄是**由 UI/脚本点名**的（set_drag_spec）；本票把"点到哪一根"接上：
    //   ① hit_test(px, py, mode) —— 纯函数 gizmo_hit_handle() 的会话侧入口（相机 = 会话相机、
    //      枢轴 = **当前选中骨**的世界位置、轴系 = grab_spec_ 的 space）；
    //   ② press_grab(px, py) —— 按下：先按已选中的骨试抓手柄，抓住了就真的开始拖；没抓住 ⇒ 退回拾取。
    // 两条都不自己算数学：几何与判定全在 gui/gizmo.h 的 gizmo_hit_handle()（唯一一份）。
    GizmoHandleHit hit_test(float px, float py, GizmoHandleMode mode, std::string *error);

    // 这一次摆出来的是哪种手柄（translate / rotate），以及那一次的 space / constraint / snap。
    // handle 那一格**被忽略**：手柄由屏幕空间命中决定（这正是票 18 补上的那一段）。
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

    // ★ 票 18：把会话**当前**（frame）这一帧的求值结果装配成「要上传给渲染的那批字节」★
    // 内部：先把会话求值到 frame（= 同一帧重求值；refresh_after_edit 已经把帧缓存与世界作废 ⇒
    // 这一次真的会重算），再走 gui/viewport_scene.h 的 build_viewport_scene_from_session()（唯一装配）。
    ViewportScene assemble_upload_scene(int frame, int width, int height, std::string *error);
    // 上面那件事的"只要账"版本（dump 用）：失败时 attempted=true + ok=false + error 点名。
    GizmoUploadEvidence upload_evidence(int frame, int width, int height);
    // ★ 票 03：选中骨在某一帧的**键空间**位姿（属性面板现读它 —— 不是缓存的一份）★
    // 与 keypose / 拖拽用的是**同一份**换算（key_space_translation / key_space_rotation）。
    GizmoPoseFields pose_fields(int bone, int frame, std::string *error);
    // ★ 票 03：面板的「改一个数」★ —— 一条命令落在会话上的那一半（唯一写回点仍是写回缝）。
    GizmoOpResult edit_pose_component(const GizmoPoseEditRequest &request, int index);
    // 大纲点到**模型**那一行（不是骨）：骨的选择清空（选择状态住在**本类**，只有这一处）。
    void clear_selection();
    // 当前选中的骨名（"" = 没有选中；与 selected_bone() 同一份状态）。
    std::string selected_bone_name() const;
    const GizmoTransform &transform() const { return transform_; }
    // 选择状态（只读形状；票 32 的 InteractionContext 只借它的地址，不读它）
    const GizmoSelection &selection() const { return selection_; }
    int selected_bone() const { return selection_.bones.empty() ? -1 : selection_.bones.front(); }

    // 脚本 op 的执行（= 上面三条入口的组合；drag 是 press + move + release 三步）。
    GizmoOpResult run_op(const GizmoOp &op, int index);
    // ★ 票 33：把**时间轴**那一侧新产生的日志搬进本会话的日志 ★
    // 为什么需要它："编辑之后同一帧真的**重新求值**了"这件事的字据在时间轴那一侧
    //（cache=miss / 往回擦 / 重算范围），而 --gizmo-dump 打的是本会话的日志。
    // 每个 op 之后调一次（不重复搬已经搬过的：timeline_log_seen_ 记住位置）。
    void drain_timeline_log();

private:
    // ★ 票 17：run_op 的**实现**（run_op 只做一件外层的事：跑完之后把撤销栈的四个数填进结果）。
    GizmoOpResult run_op_inner(const GizmoOp &op, int index);
    // ★ 票 17：一步撤销 / 一步重做（数据路径的 op；不经过鼠标）。
    GizmoOpResult run_undo_op(const GizmoOp &op, int index);
    // 把撤销栈的四个只读出口填进结果（每一个 op 之后都填 —— 见 GizmoOpResult 的说明）。
    void fill_stack_fields(GizmoOpResult &result) const;
    bool ensure_frame(std::string *error);
    // 票 33：把会话求值到**指定帧**（ensure_frame 是它的 request_.frame 特例）。
    // 编辑之后要"同一帧重跑求值"，所以帧号必须能点名（不能只跟着 request_.frame 走）。
    bool evaluate_at(int frame, std::string *error);
    // 票 33：数据路径的 op（不经过鼠标；参数与 CLI 的 motion_set_key / motion_delete_key 逐字同源）。
    GizmoOpResult run_edit_op(const GizmoOp &op, int index);
    GizmoOpResult run_scrub_op(const GizmoOp &op, int index);
    // 票 18：屏幕空间命中 / 抓取两种 op 的实现（都走上面的唯一入口）。
    GizmoOpResult run_hit_op(const GizmoOp &op, int index);
    GizmoOpResult run_grab_op(const GizmoOp &op, int index);
    // 票 18：把**这一帧看见的姿态**写成键（"摆好姿势打键"）。
    GizmoOpResult run_keypose_op(const GizmoOp &op, int index);
    // ★ 票 18：开始一次拖拽（pick / 抓到手柄之后）★ —— press() 与 press_grab() 共用它，
    // 所以"拖拽的起点、枢轴、轴系、起始变换"只有一份实现。
    bool begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result);
    // 票 18：编辑**之前**那一帧要上传的那批字节（写回之前调；release 与 run_edit_op 都调它）。
    void capture_upload_before(GizmoOpResult &result);
    // ★ 票 40："这一抓/这一键是不是在接管一根 IK 骨"的**唯一**判定 ★
    //   * 骨那一边 = 模型自己的 **BoneIk**（Bone::ik.enabled：PMX 说它是不是一根 IK 骨）；
    //   * 这一帧那一边 = **motion_sampler.h 的 ik_switch_on**（"该帧这条 IK 是否使能"的唯一实现，
    //     票 37/40 导出，ADR-0010 的一份实现）—— GUI 不另写一份判定；
    //   * 图那一边 = 包一层"这条链在不在本会话的图里"（ik_takeover_resolve_subject：算子的那一份解析）。
    // 拒绝文本：有图时直接用算子那句（ik_takeover_ik_off_message，GUI 只转达）；没有图时用一句点名说清
    // "这一帧这条 IK 关着 + 本会话没有图"（同一条**判定**，两种**处境**）。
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
    // 点名拒绝一次接管手势（**什么都不写**：先把账填好，再让调用方早退）。
    void refuse_takeover(GizmoOpResult &result, const std::string &why);
    // 票 40：接管落第二处状态变化（图里一条标记）—— 与键**同一个事务**（调用方已开 EditGesture）。
    void run_takeover_for(GizmoOpResult &result, const TakeoverSubject &subject, int frame,
                          const mmdm::BoneSelection &view);
    // 票 32 的 InteractionContext.selection 那一格要的只读视图（形状在 operators/interaction_context.h）。
    // 两个编辑算子**不读**它（骨名走参数），但那一格不该是"没人接的 nullptr"。
    mmdm::BoneSelection selection_view() const;
    // 同一帧的姿态指纹（可顺带取那根骨的世界矩阵文本）。调用前那一帧必须已经求值过（go_to 缓存命中即可）。
    std::string pose_fingerprint_at(int frame, int bone, std::string *bone_world);
    // 票 33：编辑之后让会话重算派生量（max_frame / 时间轴末帧）+ 让帧缓存失效 + 同一帧重跑求值，
    // 并把"重算前后"的账填进 result（可见性那一条的原始输出就是它）。
    void fill_range_after_edit(GizmoOpResult &result);
    bool pixel_ray(float px, float py, Ray *out, std::string *error) const;
    SessionCamera camera_view() const;          // 上面三个 accessor 的唯一实现（票 34）
    float viewport_aspect() const { return static_cast<float>(request_.width) / static_cast<float>(request_.height); }
    GizmoOpResult prepare_result(const char *kind, int index) const;
    void note(const std::string &line);

    GizmoSessionRequest request_;
    // ★ 票 03：**只是一根指针**（不是第二份会话）★ —— 它指的那一份由调用方持有：窗口那条路指
    // AppSession::session_，命令行那两条路指 run_gizmo_session / gizmo_cli 栈上那一份。
    TimelineSession *timeline_ = nullptr;
    // 票 34：**没有** camera_ / view_forward_ 成员 —— 相机是按需算的（camera_view()），
    // 存下来的那份会随帧号过期（"两份必然漂"）。view_forward 同理（drag_request_ 里那一份是
    // 一次拖拽的**输入快照**，不是"当前相机"）。
    std::vector<std::string> log_;
    std::size_t timeline_log_seen_ = 0;
    int evaluated_frame_ = -1;
    GizmoSelection selection_;
    GizmoTransform transform_;           // 当前拖拽的输出（drag 期间）
    GizmoDragRequest drag_request_;
    GizmoTransform drag_start_;
    GizmoDragSpec drag_spec_;
    bool drag_armed_ = false;
    // 票 18：屏幕空间抓取的设置（手柄由命中决定 ⇒ handle 那一格是占位）。
    GizmoDragSpec grab_spec_;
    GizmoHandleMode grab_mode_ = GizmoHandleMode::Translate;
    bool grab_armed_ = false;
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

// 票 18：一次装配出来的 ViewportScene -> 账（字段与 --viewport-dump 的口径同一套）。
GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene);

// ★ 票 03：GizmoSessionRequest -> TimelineRequest 的**唯一**一份映射 ★
//（命令行那两条路自己那份会话就是按它开的；窗口那条路不经过它 —— 那份会话是 AppSession 开的）。
TimelineRequest timeline_request_of(const GizmoSessionRequest &request);

// ★ 票 03：命令行 / 无头那两条路的**唯一**入口 —— 会话由调用方在**栈上**持有（timeline），借用给 session。
// 窗口那条路**不走**它（它借用 AppSession 那一份）—— 于是"窗口里没有第二条 TimelineSession"。
bool open_own_gizmo_session(TimelineSession &timeline, GizmoSession &session,
                            const GizmoSessionRequest &request, std::string *error);

// 跑完 request.ops 里的全部 op（数据路径的唯一驱动）。
GizmoRun run_gizmo_session(const GizmoSessionRequest &request);

// 无头出口：把 GizmoRun **原样**写成 JSON（schema 固定；tests/test_16_selection.py 钉字段）。
std::string gizmo_run_json(const GizmoRun &run);
// 每个 op 一行（[OK]/[FAIL]/[INFO]），调用方原样打出来。
std::string gizmo_run_summary(const GizmoRun &run);

}  // namespace gui
}  // namespace mmdm
