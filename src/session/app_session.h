#pragma once

#include "cpu_render/display_options.h"
#include "operators/interaction_context.h"
#include "session/app_export.h"
#include "session/derived_store.h"
#include "session/app_state.h"
#include "session/file_dialogs.h"
#include "session/gizmo_session.h"
#include "session/model_address.h"
#include "session/project_layer.h"
#include "session/row_model.h"
#include "session/session_cache.h"
#include "session/session_state.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <atomic>
#include <cstddef>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

class SessionBorrow;
struct SessionLibraryDoor;

extern const char *const kAppSessionProfileDefault;
//   档位那一格的另一半：'none' 就是纯 FK/IK（没有步进器），物理开关关掉时它落在这一格上。
extern const char *const kAppSessionProfileNone;

enum class AppActionLanding { Operator, Script };

//   DisplaySwitch / PanelSwitch / PhysicsSwitch: the value comes from the session's own cell of that
//   name, turned around - a menu row that names one of them flips it instead of writing a fixed
//   on / off. PanelSwitch reads the panel cell the same row named before it.
enum class AppArgFrom { Literal, Path, Frame, DisplaySwitch, PanelSwitch, PhysicsSwitch };

struct AppActionArg {
    const char *name;
    AppArgFrom from = AppArgFrom::Literal;
    const char *value = "";
};

struct AppAction {
    const char *name;
    const char *menu;
    AppActionLanding landing;
    const char *command;
    int ticket;
    bool separator_before;
    std::vector<AppActionArg> args;
};

const std::vector<AppAction> &app_actions();
const AppAction *find_app_action(const std::string &name);
std::string not_implemented_text(const AppAction &action);

std::string one_line_verdict(const std::vector<std::string> &lines);

struct PanelToggle {
    const char *name;
    const char *menu;
};
const std::vector<PanelToggle> &panel_toggles();
const PanelToggle *find_panel_toggle(const std::string &name);

struct AppViewFlags {
    bool viewport = true;
    bool timeline = true;
    bool panels = true;
    bool console = false;
};

//   算子的闭集与分派读的是这一份表，于是"这一段文本翻哪一格"只有一处。
enum class AppPanel { Viewport, Timeline, Panels, Console };
const char *app_panel_name(AppPanel panel);
bool app_panel_from_name(const std::string &name, AppPanel *out);
std::string app_panel_names_text(const std::string &separator);
//   一个面板名字在哪一格：读的人与翻的人都从这里问，第四次写那张对照表就是第二处来源。
const bool *the_panel_cell(const AppViewFlags *views, AppPanel panel);
bool *the_panel_cell(AppViewFlags *views, AppPanel panel);
std::string the_view_flags_text(const AppViewFlags &views);

//   形态的一个权重落在哪里：preview 只是候选姿态（求值与画面读它，一个字节都不写），commit 是这一帧
//   的一个形态键（一次事务，一条撤销项）。
enum class MorphPhase { Preview, Commit };

struct AppPose {
    bool ok = false;
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;
    //   这一帧的这七格开不开：平移三格读"能平移"、旋转四格读"能旋转"，与按 g / r 那条手势同一处判定。
    bool can_translate = false;
    bool can_rotate = false;
    std::string problem;
    std::vector<std::pair<std::string, double>> components() const;
};

struct AppPhysics {
    std::string profile;
    std::string profile_origin;
    int substeps = 0;
    double step_seconds = 0.0;
    bool stepper = false;
    bool advanced = false;
    int frame = -1;
    std::size_t bones = 0;
    //   这一帧的姿态水印（廉价水印：它答"姿态变了没有"，不答"内容是多少"；内容摘要只能点名求）。
    std::string pose_sha256;
};

struct AppView {
    bool attempted = false;
    bool changed = false;
    bool handled = false;
    std::string gesture;
    std::string phase;
    std::string button;
    float dx = 0.0f, dy = 0.0f;
    int steps = 0;
};

struct AppViewCamera {
    bool editor_camera = false;
    bool view_attached = false;
    std::string camera_source;
    std::string scene_camera_source;
    int frame = -1;
    Vec3 pivot;
    float yaw = 0.0f, pitch = 0.0f, distance = 0.0f;
    int width = 0, height = 0;
    std::string assembly_camera_sha256;
    std::string picking_camera_sha256;
    std::string scene_camera_sha256;
    bool cameras_matched = false;
};

struct AppIkGraph {
    //   这一份读数有没有主语：0 份模型（或当前模型那一格缺席）时它是假，读者按名拒绝。
    bool has_model = false;
    bool has_graph = false;
    //   这一读数说的是哪一份模型（当前模型那一格）与它自己的名字：图按模型各留一份，读数必须有主语。
    std::size_t model = 0;
    std::string model_reference;
    std::string model_name;
    std::size_t constraints = 0;
    std::size_t derived = 0;
    std::size_t generated = 0;
    std::size_t driven_frames = 0;
    std::string source;
    std::string sha256;
    //   手上这一张图是不是这一份模型的（按名字加骨数）：不是的话它一个字也不驱动这一份。
    bool matches_model = false;
    std::string mismatch;
};

struct AppEvidence {
    //   这一份产物是哪一份模型的：下标与身份，与产物里那几个数字说的是同一份。
    std::size_t model = 0;
    std::string model_identity;
    std::size_t bones = 0;
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    bool product_ok = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::string problem;
};

struct AppDigest {
    std::string scope;
    std::string value;
    int frame = -1;
    long long content_digests = 0;
    std::string problem;
};

//   一个名字此刻是谁（bone / controller / missing）、值住在哪、这一帧的值是多少：
//   这一格就是「这个名字是不是一根骨」那条判定的答案面。
struct AppControllerValue {
    bool has_model = false;
    std::string kind = "missing";
    std::string name;
    long long frame = 0;
    bool key = false;
    Vec3 value;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
    std::string parent;
    Vec3 rest;
    bool shadowed = false;
    bool motion_empty = true;
};

//   这一拍上传的那几格：新建了几个缓冲、传了多少字节、凭什么跳过。字节按这一批的两半分开：
//   静置网格与索引流是只传一次的那一半，骨矩阵与形态权重是每拍都传的那一半 —— 两者的量级差就是省下的活。
struct UploadFacts {
    std::size_t created_vertex_buffers = 0;
    std::size_t created_skin_attribute_buffers = 0;
    std::size_t created_index_buffers = 0;
    std::size_t created_material_buffers = 0;
    std::size_t created_world_line_buffers = 0;
    std::size_t created_bone_matrix_buffers = 0;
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

//   一条实例的资产几何：缓存里哪一份对象，以及这一批是不是命中了已有的那一份。
struct AppAssetGeometry {
    std::size_t id = 0;
    bool reused = false;
};

struct AppAppearance {
    bool attempted = false;
    bool ok = false;
    int frame = 0;
    //  这一张是照哪一对像素装的、按哪一个宽高比：装配自己记下的那一对，读者凭它判"控件手里那一对还是不是它"。
    int width = 0;
    int height = 0;
    float aspect = 0.0f;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::string identity;
    std::string batch_sha256;
    //   这一批每一条实例各一份（切换当前模型不该换掉别人的那一份），以及这一拍蒙了几次。
    std::vector<AppAssetGeometry> geometries;
    std::size_t skins = 0;
    //   这一拍蒙了几次，逐模型各一格；合计就是 skins 那一格。
    std::vector<std::size_t> skins_by_model;
    //   这一拍写了几份实例的顶点流（装配那条记录的长度，与 skins 同一个来源）。
    std::size_t written_streams = 0;
    //   同一件事的逐实例说明，按场景次序（每一份写了没有、凭什么）。
    std::vector<InstanceStreamStanding> stream_standings;
    //   这一拍交出去的那一半：骨矩阵流（每实例骨数 + 1 行）与形态权重，以及它们的摘要与摘要的版本。
    std::size_t bone_matrix_rows = 0;
    std::size_t bone_matrix_bytes = 0;
    std::size_t morph_weight_bytes = 0;
    //   这一拍算版本读了多少行骨矩阵（逐实例版本只读姿态动过的那几份）。
    std::size_t version_bone_matrix_rows = 0;
    std::string bone_matrix_sha256;
    std::string digest_version;
    //  这一张是照哪一版装的：它的相机摘要，以及它是不是会话此刻那一版（按这一次调用带进来的那对像素问）。
    std::string camera_matrix_sha256;
    bool is_the_session_version = false;
    std::string problem;
};

//   选中的那一条形态（主选中）在这一帧的权重：读的是求值交出来的那一份（与画面同一个来源）；
//   这一帧还没算过时 ok=false 并说清，绝不为了读它把世界推一帧。
//   相机图形在这一对像素上的读数：画不画、选中没有、这一帧的注视点落在哪个像素、圆点画多大（与标记同一处
//   尺寸声明）。拾取读的是同两条事实（session/selection.h），于是"画多大、点多大、读多大"是同一个数。
struct AppCameraGizmo {
    bool ok = false;
    bool drawn = false;
    bool selected = false;
    int frame = -1;
    std::string camera_source;
    Vec3 eye;
    Vec3 look_at;
    int width = 0, height = 0;
    Vec2 pixel;
    float radius = 0.0f;
    std::string problem;
};

//  手柄那一层在这一次调用的那一对像素上的整份读数：它画的手柄、它画的相机图形、它按哪一份取景布局
//  （编辑器相机那四个数、装配 / 拾取 / 场景三个相机摘要与它们是否同源），以及它手上那一份编辑数据。
//  这一层画什么、点得中什么、读得到什么都从这一处取，读者不另拼一份。
struct AppGizmoReading {
    GizmoHandleDrawing handles;
    AppViewCamera view;
    AppCameraGizmo camera;
    std::string edit_digest;
    //  手上那一条手柄拖拽在不在：视口松开那一下照它决定要不要交出去（它读的是这一份答案，不是会话）。
    bool dragging = false;
};

//   场景相机这一帧的取景：注视点、角度（弧度）、距离（负数 = 眼点在前面）、视场角、透视。数据层的语言，
//   面板给人看的那一套（度、正的距离）由窗口换算一次。
struct AppCameraFraming {
    bool selected = false;
    int frame = -1;
    std::string source;
    Vec3 look_at;
    Vec3 angle;
    float distance = 0.0f;
    float fov_degrees = 0.0f;
    bool perspective = true;
};

//   时间线自己那一份：它属于哪一层工程（换一份工程才长一格的号，一份工程一条时间线），以及它此刻真的
//   排到第几帧。时间视图的右端与"挂的是不是同一份"读的就是这两格。
struct AppTimeline {
    long long generation = 0;
    int end_frame = 0;
};

struct AppMorphWeight {
    bool selected = false;
    int index = -1;
    std::string morph;
    int frame = -1;
    bool ok = false;
    double weight = 0.0;
    std::string problem;
};

//   选择站在这一帧的几格：选中的那根骨的七格（这一帧算没算过各一份）、选中的那条形态的权重、场景相机这一帧
//   的取景。属性面板读它们，一次调用收尾时那一份答案也读姿势那一格。
struct AppProperties {
    AppPose pose;
    AppPose computed;
    AppMorphWeight morph;
    AppCameraFraming camera;
};

//   会话带在身上的最后一句：判词那一格与它的正文（状态行读这两格，读的是会话自己那一份）。
struct AppStatus {
    std::string status;
    std::string message;
};

struct AppOutcome {
    bool ok = false;
    std::string action;
    std::string command;
    std::string status;
    std::string message;
    std::string log_line;
    bool window_closes = false;
    std::vector<std::string> notes;
    std::string file_path;
    bool file_from_queue = false;
    std::string file_source;
    AppState state;
    AppViewFlags views;

    AppPose pose;

    bool edit_attempted = false;
    bool edit_ok = false;
    bool edit_wrote = false;
    std::string edit_bone;
    int edit_bone_index = -1;
    int edit_frame = 0;
    std::string edit_component;
    double edit_value = 0.0;
    bool edit_has_translation = false;
    bool edit_has_rotation = false;
    std::string edit_operator;
    std::string edit_status;
    std::string edit_problem;
    //   这一次写回的那一份数值输入投影：预览那一拍不写账，它只在答案里说这一格。
    FixedAxisProjection edit_projection;
    std::string edit_pose_before_sha256, edit_pose_after_sha256;
    bool edit_upload_changed = false;

    bool pick_hit = false;
    int pick_bone = -1;
    std::string pick_bone_name;
    std::string pick_source;
    double pick_t = -1.0;
    std::size_t pick_candidates = 0, pick_hits = 0;

    int playback_ticks = 0;
    int playback_from_frame = 0;
    int playback_to_frame = 0;
    bool playback_widget_matches_session = false;

    AppView view_nav;
    GizmoSession::BonePixelProjection bone_pixel;

    bool export_attempted = false;
    bool export_ok = false;
    //   这一次导出点名的是哪一份模型（下标 + 身份）：产物与这一格说的是同一份。
    std::size_t export_model = 0;
    std::string export_model_identity;
    std::string export_operator;
    std::string export_params;
    std::string export_motion_path;
    std::size_t export_motion_bytes = 0;
    std::string export_motion_sha256;
    std::string export_scratch;
    std::string export_product_path;
    std::size_t export_product_bytes = 0;
    std::string export_product_sha256;
    std::string export_problem;
    AppExportProgressReport export_progress;
    std::string product_summary;

    std::string help_payload;
    std::string help_kind;

    bool bones_dump_attempted = false;
    bool bones_dump_ok = false;
    int bones_dump_frame = -1;
    std::size_t bones_dump_bones = 0;
    std::string bones_dump_path;
    std::size_t bones_dump_bytes = 0;
    std::string bones_dump_sha256;
    std::string bones_dump_problem;

    bool undo_attempted = false;
    std::size_t undo_depth_before = 0, undo_depth_after = 0;
    std::size_t undo_cursor_before = 0, undo_cursor_after = 0;
    std::string undo_label;
    std::size_t undo_deltas = 0;
    std::string undo_problem;
};

struct AppWriteBack {
    std::size_t generation = 0;
    //  这一笔写回落在口的那一个作用域里（0 = 不在任何一次调用里）：读者凭号认"这一次调用留下的"。
    long long door_scope = 0;
    bool attempted = false;
    bool wrote = false;
    std::string operator_name;
    bool has_translation = false;
    bool has_rotation = false;
    //   这一次写回之前那一次数值输入的投影（预览那一拍不写账，它只在答案里说）。
    FixedAxisProjection projection;
};

struct AppCarriedEvidence {
    long long generation = 0;
    //  这一份证据落在口的那一个作用域里（0 = 不在任何一次调用里）：读者凭号认"这一次调用留下的"。
    long long door_scope = 0;
    std::vector<std::string> notes;
    std::string product_summary;
    AppExportProgressReport export_progress;
    std::string file_path;
    std::string file_source;
    bool file_from_queue = false;
    std::string log_line;
    std::string status;
    //   这一条判词正文：状态行那一格从会话这一份证据里取它，不从答案取（一次调用只有一处写这一行）。
    std::string message;
    //   这一步是哪条手势、挪了多少、有没有夹到界：算子面只有文本与数据两半，带不走它。
    AppView view_nav;
    //   帮助那一条写进状态行的那一段与它的类别：同一个理由，带不走它。
    std::string help_kind;
    std::string help_payload;
};

struct HostFacts {
    //   这一台宿主有没有自己的一扇窗（窗口那一跑有，背景宿主没有），那扇窗是不是真的画得出来（离屏平台的
    //   那一扇画不出来）。运行方式那三格由这两格推导，不逐格喂值：物理档与预览要的是"真窗口"，渲染设备
    //   只要有窗就问 gpu —— 兑现不了时由会话自己问出答案，并点名说它留在了哪一个上。
    bool has_a_window = false;
    bool real_window = false;
    std::function<std::string()> usage_text;
    std::function<std::string()> about_environment_lines;
    AskAPerson ask_a_path;
};

//   一张画面的版本：装配这一次会拿到的那一份请求（帧与叠加层那几格），加上它要的姿势、世界与编辑数据，
//   以及它被看着时的那一份相机。每一格都是它那个主人已有的号 —— 帧在会话的游标上，姿态号与步数在求值器
//   与物理世界上，编辑版本在编辑数据上，相机摘要是相机那一处算的 —— 所以"这一张会不会变"不另记一格计数器，
//   这里只是把它们一起读一遍。宽高比不在里面：它属于交画面那一半（见 the_viewport_pixels_moved）。
struct AppPictureVersion {
    //   这一张图是照着哪一份视图画的：视图的投影（游标、选择、候选、附着与编辑器相机），不是抄下来的几格。
    Identity view;
    //   这个开关是机器层的偏好，不是视图的一格，所以它与上面那一份并排说。
    bool overlay = false;
    long long pose = 0;
    long long world_steps = 0;
    //   这一张图是哪一份编辑数据画出来的：那份值的身份。
    Identity edit;
    std::string camera;
    bool the_same_version(const AppPictureVersion &other) const;
};

class AppSession : public mmdm::Session {
  public:
    //   派生存储由宿主持有一份，会话从出生起就把它接下来：它不属于任何一份输入，也不被它们可达。
    explicit AppSession(const DerivedStore &derived, HostFacts host = HostFacts());
    ~AppSession();

    FileDialogResult ask_the_user_for_a_path(FileDialogKind kind);
    AppOutcome open_request(const TimelineRequest &request, const std::string &action = std::string());
    //  这一跑有没有一次导出还开着（取消过的那一次也算：烘焙要走完自己的最后那一帧，读数才说 finished）。
    bool export_in_progress() const;
    //  导出的读数：一次只读快照，不写会话的任何一格。
    AppExportProgressReport export_progress() const;
    //  端口那一侧杀掉一个请求时顺手落的那一下：它只把作业的旗子立起来，不装任何产物。
    void request_export_cancel();
    AppOutcome mouse_op(const GizmoOp &op, ViewportSite site, const std::string &action = std::string());
    //   视口那条指针 / 键盘输入路：一次点击、一次移动、一次松开各是一条（不攒成一个 GizmoOp）。
    AppOutcome note_gizmo_outcome(const GizmoOpResult &result, const std::string &command,
                                  const std::string &action = std::string());
    //   鼠标那条输入路：按下 / 拖动 / 滚轮是输入，不是能力，所以它留在公共面上；改相机与改面板
    //   那两条是会话操作（声明表里 move_view / switch_panel 两行的实现），已经搬到私有那一侧。
    AppOutcome navigate_view(const ViewNavigationEvent &event, ViewportSite site,
                             const std::string &action = std::string());
    AppOutcome note_refusal(const std::string &command, const std::string &action, const std::string &message);
    //   一条由界面层转手过来的算子走这一句收尾：它的答案说的是这一次调用做了什么。
    void note_what_this_call_did(const std::string &command, const mmdm::OperatorResult &answer) override;
    //   一条带着写那一半的调用就是一次撤销：口在这一次调用的两头说一声，事务由这里的撤销栈开合。
    void begin_an_edit_gesture(const std::string &operator_name) override;
    //   \u4e00\u7b14\u7f16\u8f91\u843d\u5728\u65f6\u95f4\u7ebf\u90a3\u4e00\u4efd\u7f16\u8f91\u6570\u636e\u4e0a\uff1a\u4f1a\u8bdd\u6301\u6709\u5b83\uff0c\u6240\u4ee5\u8fd9\u4e00\u683c\u53ea\u8f6c\u4ea4\u3002
    void take_the_edit(EditData edit, const EditDelta &delta) override;
    void end_an_edit_gesture() override;
    //   这一段最外层作用域写过会话：派生格重算一次（一次作用域至多一次）。

    AppOutcome note_bone_pixel(int bone, ViewportSite site, const std::string &action = std::string());
    AppOutcome note_help_usage(const std::string &action = std::string());
    AppOutcome note_help_about(const std::string &action = std::string());
    AppOutcome note_quit(bool closes, const std::string &note, const std::string &action = std::string());

    AppState state() const;
    //   这一份会话手里那一份行模型：全部模型与镜头都在里面，两块视图读的是同一格。键是"哪一份会话、这几份
    //   模型"（每一份的号与身份、每一份自己的编辑版本、模型数、装载代数）——那张表读的正是它们，所以一份模型
    //   动一下，这一整版就作废；一次装配仍然只拼一次。
    const RowModel &the_row_model() const;
    //   当前模型就是选择里那一格；会话里一份模型也没有时 present=false（0 不冒充"没有"）。
    CurrentModel current_model() const;
    //   当前模型那一份 reference（工程里写下的那一段，或者读进来的那个文件）。
    std::string current_model_reference() const;
    //   这一格点名的那一份模型此刻在场景里的下标（没点名就是当前模型）：认不出时答 false，不动 index。
    //   读者要的是"这个答案说的是哪一份"（附在答案上的读数），拒绝的话由算子自己说。
    bool model_index_of(const ModelAddress &address, std::size_t *index) const;
    AppPhysics physics();
    AppEvidence evidence(std::size_t model) const;
    AppIkGraph ik_graph(std::size_t model) const;
    AppOutcome ik_graph_command(AppIkGraph *reading, const ModelAddress &model = ModelAddress(),
                                const std::string &action = std::string());
    AppControllerValue controller_value(const std::string &name, FrameIndex frame, std::size_t model) const;
    AppOutcome controller_value_command(AppControllerValue *reading, const std::string &name, const std::string &frame,
                                        const ModelAddress &model = ModelAddress(),
                                        const std::string &action = std::string());
    AppOutcome evidence_command(AppEvidence *reading, const ModelAddress &model = ModelAddress(),
                                const std::string &action = std::string());
    AppAppearance appearance(ViewportSite site);
    AppOutcome appearance_command(AppAppearance *reading, ViewportSite site, const std::string &action = std::string());
    AppOutcome digest_command(const std::string &scope, const std::string &frame, const std::string &start_frame,
                              const std::string &preview, ViewportSite site, AppDigest *reading,
                              const std::string &action = std::string());
    AppViewCamera view_camera(ViewportSite site) const;
    //   视角附着这一格（会话持有、算子可读写、不进撤销栈、不进工程文件）：View 菜单与状态读数读它。
    bool view_attached() const;
    //   这台机器看的方式（视角附着）：它是会话此刻那一份视图里的一格，换文档时由宿主搬过去。
    bool the_way_of_looking() const;
    void set_profile(const std::string &name);
    const std::string &profile_choice() const { return profile_choice_; }
    const std::string &preview_cell() const { return preview_; }
    const std::string &render_device_cell() const { return the_render_device(); }
    //   借条上那两格（现场与前台词）由调用者这一次说：一次调用一张借条，借条本身不重建。
    mmdm::InteractionContext &borrow_interaction_context(const std::string &operator_name, ViewportSite site,
                                                         const std::string &surface);
    //   一条调用走完：存储按自己的预算结算一次。口在每一次调用的两头各说一声，与撤销手势那两声同一条路。
    void the_call_ended() override;
    void settle_the_derived_budget();
    //   存储自己的账：占了多少、丢过几格、帧缓存问过几次答过几次。它是读数，不是答案的一部分。
    std::string derived_store_ledger_json() const;
    std::string derived_store_ledger_text() const;
    //   存储的字节预算：只收一个正数（"没有上限"不是一个预算，0 与负数按名拒绝）。
    bool set_the_derived_store_budget(long long bytes, std::string *problem);
    //   实时预览那一拍照推世界：这一句就是那份预览门，推不推世界只有这一个答案（装配不装配与它无关）。
    bool the_world_goes_on_one_beat();
    //   这一张画面的版本（读的是各自主人已有的号，不装配）：常驻拍靠它答"这一拍要不要装配"。
    AppPictureVersion the_picture_version(float aspect) const;
    //   上一拍装配出来的那一张，还是这一拍会装配出来的那一张（按这一次调用带进来的那一对像素问）。
    bool the_picture_is_the_one_in_hand(ViewportSite site) const;
    //   播放这一格：开播 / 停播由播放那条算子写，走到末帧由走一拍的那一处写 —— 写它的只有这一个函数。
    //   落笔与起手势都读它（播放中那两件事各有一条点名拒绝）。
    bool playing() const { return the_project_->playing(); }
    void note_the_playback(bool playing) { the_project_->note_the_playback(playing); }
    //   播放走一拍：游标与世界往前一格，走到末帧就让播放这一格停下（不绕回、不越界），并且那一拍答 nullptr
    //   —— 这一拍没有帧可交。钟在窗口手里，走哪一拍由它问，所以末帧这件事只有这一处算。
    const TimelineFrameSample *the_playback_walks_a_beat();
    std::string state_text() const;
    AppViewFlags views() const { return views_; }
    //   三个显示开关的读法（不进状态那几格）。
    const cpu_render::DisplayOptions &display_options() const { return display_; }
    //   叠加层那个开关不在一份显示声明里：它问的是画不画这一层（骨标记与相机图形），而这一层由 gpu 渲染器画。
    bool overlay() const { return overlay_; }
    //  层永远有一份时间线会话，所以这里交出去的是引用："有没有项目"不再是一个可以问的问题。
    TimelineSession &timeline_session() const { return the_project_->timeline(); }
    const AppWriteBack &last_write_back() const { return write_back_; }
    const AppCarriedEvidence &carried_evidence() const { return carried_; }
    GizmoSession &gizmo() { return the_project_->gizmo(); }
    const GizmoSession &gizmo() const { return the_project_->gizmo(); }
    AppSelectedKey selected_key() const { return the_project_->selected_key(); }
    AppPose selected_pose();
    //   读已经算好的那一帧的姿势：没算过就答 ok=false 并说清这一帧还没算，不去把世界推一帧。
    AppPose pose_if_computed();
    //   选中的那一条形态在这一帧的权重（同一个形状：没算过就答 ok=false，不去推世界）。
    AppMorphWeight morph_weight() const;
    //   场景相机这一帧的取景（选中相机时属性面板显示的那五个数就是它）。
    AppCameraFraming camera_framing() const;
    //   相机图形在这一对像素上的读数（画不画、选中没有、注视点的像素、圆点多大）。
    AppCameraGizmo camera_gizmo(ViewportSite site) const;
    //   现在这一张画面：装配一次、留在会话里，并且记成"手里这一张" —— 这一条是交接那一路（常驻拍那一拍与
    //   手给的"要这一帧的画面"），它交出去的就是刚装出来的那一张。像素那一对随调用来（它不住在会话上）。
    const AppViewport &assemble_the_view(ViewportSite site);
    //   这一次调用的那一张画面：一次调用只装一次，装过之后谁来问都是同一张，于是"一次调用恰好一幅"是结构。
    //   它为答案装配，控件没有收到这一张，所以它不动"手里这一张"那一格记账。
    const AppViewport &the_view_of_this_call(ViewportSite site) const;
    //   会话此刻手里那一张画面（探针与答案的那几格读它，装不装由上面两条决定）。
    const AppViewport &the_view() const { return cache().view; }

    //   外面装配好、交给会话的那一批（数据路径那一批）：会话自己没有会话时，交出去的就是它。
    //   交进来而不是直接塞给控件，是因为会话是唯一交画面的来源：窗口下一次重交画面时
    //   交出来的还是这一批，不会被一份空装配盖掉。
    void hand_the_batch_in(ViewportScene batch);

    //   资产几何按资产身份各留一份：这一批指向的每一份都在批次自己的实例里（AppAppearance::geometries）。
    std::size_t asset_geometry_slots() const { return cache().assembly.assets.slot_count(); }
    //   顶点流缓冲那几格：写了几次、新分配了几块、写进了别人还拿着的那一块的几次（不变量：永远是 0）。
    std::size_t vertex_buffer_writes() const { return cache().assembly.vertex_buffer_writes(); }
    std::size_t vertex_buffer_allocations() const { return cache().assembly.vertex_buffer_allocations(); }
    std::size_t vertex_buffer_writes_on_a_held_buffer() const {
        return cache().assembly.vertex_buffer_writes_on_a_held_buffer();
    }

    AppOutcome note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                             const std::string &action = std::string());

    AppOutcome note_console(const std::string &code, const std::string &verdict, bool ok,
                            const std::string &action = std::string());

    const std::string &last_error() const { return last_error_; }
    const std::string &project_path() const { return the_project_->project_path(); }
    //   换一份会话（装载 / 打开工程 / 新建工程）这一格就长一格：控件靠它认出"我挂的那一份已经不是现在这一份"。
    //   指针不够：新建与装载都在旧的那一份还活着的时候申请新的，而控件手里那一份可能已经被换掉了。
    long long session_generation() const override { return the_project_->session_generation(); }
    //   结构视图里工程那一行的名字：它有文件时是那个文件的名字，还没有文件时就是存盘会建议的那个名字。
    std::string suggested_project_name() const;

    std::string refresh_after_edit();

  private:
    friend struct SessionLibraryDoor;
    //   装配那一格：把这一对像素照着会话此刻那一版装进手里那一格。它不问这一张有没有人收到 —— 记账在交接那一处。
    const AppViewport &assemble_the_scene(ViewportSite site) const;
    //   "手里那一张"的记账：这一张就要交给控件了，版本在交接这一刻记（读数为了答案装的那一张不算）。
    void note_the_picture_is_in_hand();
    //   换人：新层已经建好才走到这里。旧层留到新层与机器层那几格都落定之后才析构。
    void swap_the_project(std::unique_ptr<ProjectLayer> next);
    //   层里那几格的两个读者：拾取会话借的那一份会话与叠加层开关，都是机器层的。
    ProjectLayer::Hosting the_layer_hosting();
    //   读数那一格归宿主的派生存储：状态快照、行模型、装配出来的那一份、两份摘要与产物证据都在里面，
    //   每一格的键是它按着算出来的那份值的身份。
    SessionCache &cache() const { return derived_.readings; }
    //   项目换了那一声（单向）：机器层清掉自己手里那一份，再把这一声说给听见的人。
    void note_the_project_changed();
    AppOutcome new_project(const std::string &action = std::string());
    AppOutcome add_model(const std::string &path, const std::string &action = std::string());
    //   重排：把身份是 identity 的那一份挪到第 to 位（顺序是编辑数据：一次手势一条记录，可撤销、进工程文件）。
    AppOutcome move_model(const ModelAddress &identity, long long to, const std::string &action = std::string());
    AppOutcome open_motion(const std::string &path, const std::string &action = std::string());
    //   只装镜头轨那道门：它落在场景上（0 份模型的场景也照装），一份模型的键一个字节都不动。
    AppOutcome open_camera(const std::string &path, const std::string &action = std::string());
    AppOutcome open_project(const std::string &path, const std::string &action = std::string());
    AppOutcome save_project(const std::string &path, const std::string &action = std::string());
    //   烘焙导出的产物只带点名那一份的骨与形态（省略点名 = 当前模型）：镜头轨走它自己的那道门。
    AppOutcome export_baked_vmd(const ModelAddress &model, const std::string &path,
                                const std::string &action = std::string());
    //   场景那一条镜头轨自己的出口：产物里只有镜头键，一份模型的键都不在里面。
    AppOutcome export_camera(const std::string &path, const std::string &action = std::string());
    //   请求取消正在跑的那一次烘焙导出：它落在下一个帧边界上，不装任何产物（原本在那儿的文件一个字节都不动）。
    AppOutcome cancel_export(const std::string &action = std::string());
    AppOutcome dump_bones(const std::string &path, const std::string &action = std::string(),
                          const std::string &model_pin = std::string());
    AppOutcome set_frame(int frame, const std::string &action = std::string());
    //   没点名就落在当前模型那一格上；点了一个名字就落在它上面（认不出与越界按名拒绝，不读成 0）。
    AppOutcome select_bone(int index, SelectMode mode = SelectMode::Replace, const std::string &action = std::string(),
                           const ModelAddress &model = ModelAddress());
    AppOutcome pick(float px, float py, ViewportSite site, const std::string &action = std::string());
    //   点模型行：站到那一份上（选择清空、当前模型换成它），不动编辑数据。
    AppOutcome select_model(std::size_t model, const std::string &action = std::string());
    //   换当前模型的那一处：选择清空，游标那一侧的派生量跟着落到那一份上（不进撤销栈、不写编辑数据）。
    void stand_on_the_model(std::size_t model);
    //   没点名（或 None）：落在当前模型那一格上；点了一个名字就落在它上面（认不出与越界按名拒绝，不读成末位）。
    AppOutcome delete_model(const ModelAddress &model, const std::string &action = std::string());
    AppOutcome build_ik_graph(bool force, const ModelAddress &model = ModelAddress(),
                              const std::string &action = std::string());
    AppOutcome build_controllers(bool force, const ModelAddress &model = ModelAddress(),
                                 const std::string &action = std::string());
    AppOutcome collapse_controllers(const ModelAddress &model = ModelAddress(),
                                    const std::string &action = std::string());
    AppOutcome edit_pose(const std::string &component, double value, const std::string &action = std::string());
    //   相机那几个数：preview 只持候选（装配、拾取与相机图形读的就是这一份取景），commit 走回车那一条写入口。
    //   两条都只说数据层的语言：角度弧度、距离负数、视场角整数度。
    AppOutcome edit_camera(const std::string &component, double value, const std::string &action = std::string());
    AppOutcome preview_camera_component(const std::string &component, double value,
                                        const std::string &action = std::string());
    //   丢掉候选姿态：这一帧回到编辑数据那一份，一个键都不写、撤销栈不动。
    AppOutcome discard_candidate_pose(const std::string &action = std::string());
    AppOutcome keypose(const std::string &bone_name, int frame, const std::string &action = std::string());
    //   回车落在场景相机上：答案里说的是这一条镜头键（整键六个数、替换还是新增、写它的是哪条算子）。
    AppOutcome finish_the_camera_key(AppOutcome outcome, const GizmoOpResult &result, int frame);
    //   场景镜头轨上的一条键：写它的是同一条算子（camera_set_key），回车走的是这条路。
    AppOutcome camera_set_key(int frame, const Vec3 &look_at, const Vec3 &angle, float distance, float fov_degrees,
                              bool perspective, const std::string &action = std::string());
    AppOutcome set_controller_value(const std::string &name, int frame, bool has_position, const Vec3 &position,
                                    bool has_rotation, const Vec4 &rotation, const ModelAddress &model = ModelAddress(),
                                    const std::string &action = std::string());
    //   一条键的一条插值曲线：骨骼键的四条通道里的一条，一次写一条；这个写入者从不新建键。
    AppOutcome set_key_curve(const std::string &bone, int frame, const std::string &channel,
                             const InterpolationCurve &curve, const ModelAddress &model = ModelAddress(),
                             const std::string &action = std::string());
    AppOutcome select_key(const std::string &row, int frame, const std::string &action = std::string());
    AppOutcome delete_key(const std::string &action = std::string());
    AppOutcome undo(const std::string &action = std::string());
    AppOutcome redo(const std::string &action = std::string());
    AppOutcome set_preview(const std::string &name, const std::string &action = std::string());
    AppOutcome set_render_device(const std::string &name, const std::string &action = std::string());
    AppOutcome reset_physics(const std::string &action = std::string());
    AppOutcome switch_physics(bool on, const std::string &action = std::string());
    //   move_view 是三条手势的一处分派，三个 *_view 是它自己的分支（只看的方式，不看编辑数据）。
    AppOutcome move_view(EditorCameraGesture gesture, float dx, float dy, int steps, ViewportSite site,
                         const std::string &action = std::string());
    AppOutcome orbit_view(float dx, float dy, ViewportSite site, const std::string &action = std::string());
    AppOutcome pan_view(float dx, float dy, ViewportSite site, const std::string &action = std::string());
    AppOutcome zoom_view(int steps, ViewportSite site, const std::string &action = std::string());
    //   三格手势的唯一落点：视口那条指针路与 move_view 都从这里进，"此刻在看哪台相机"只在这处分派。
    AppOutcome apply_the_view_gesture(AppOutcome outcome, EditorCameraGesture gesture, float dx, float dy, int steps,
                                      ViewportSite site, const std::string &phase, const std::string &button);
    //   附着时那一路：手势写场景相机，持候选，夹取不生效；回车才落键。
    AppOutcome hold_the_scene_camera(AppOutcome outcome, EditorCameraGesture gesture, float dx, float dy, int steps,
                                     ViewportSite site);
    AppOutcome switch_panel(AppPanel panel, bool on, const std::string &action = std::string());
    //   视角附着那一格：named=false 时翻一下，named 时按 wanted 落定（on / off 两扇门读的是同一格）。
    AppOutcome attach_view(bool wanted, bool named, const std::string &action = std::string());
    AppOutcome render_display(const cpu_render::DisplayOptions &wanted, bool overlay,
                              const std::string &action = std::string());

    AppOutcome begin(const char *command, const std::string &action) const;
    //   收尾只有一条路径：读数与做一样从这里出去，这一次调用说了什么写在答案里，会话不记。
    AppOutcome finish(AppOutcome outcome);
    FileDialogResult ask_for_a_path(const FileDialogRequest &request);
    AppOutcome undo_or_redo(bool undo_direction, const std::string &action);
    bool reload_with_profile(const std::string &profile, std::string *error);
    bool load_project(const std::string &path, std::string *error, const std::string &profile_override = std::string());
    //   一份空工程（有会话、有工程、没有模型）：启动窗口、新建工程与装载一份 0 份模型的工程都落到这一处。
    //   带 shape 的那一份从参数里取起止帧与 aspect，其余仍取会话自己的那两格（profile / preview）。
    bool open_an_empty_project(std::string *error);
    bool open_an_empty_project(const TimelineRequest &shape, std::string *error);
    //   项目出生的唯一一条路：程序启动与新建项目都走它，它不记任何出生值。
    bool start_the_project(std::string *error);
    AppOutcome do_add_model(const std::string &resolved, const std::string &action, const FileDialogResult &origin);
    AppOutcome do_open_motion(const std::string &resolved, const std::string &action, const FileDialogResult &origin);
    AppOutcome do_open_camera(const std::string &resolved, const std::string &action, const FileDialogResult &origin);
    AppOutcome dialog_outcome(const char *command, const std::string &action, const struct FileDialogResult &answer);
    AppOutcome do_export_baked_vmd(std::size_t model, const std::string &resolved, const std::string &action,
                                   const FileDialogResult &origin);
    AppOutcome do_export_camera(const std::string &resolved, const std::string &action);
    //  作业的收尸与放手：走完的线程从表里摘掉；收尾时把表里剩下的都标成放弃并取消，再一个个 join。
    void reap_the_export_jobs() const;
    //  读数的那一份快照本身：不经过判据钩子（发起那一次自己读自己的读数，按住它会把自己锁死）。
    AppExportProgressReport export_progress_snapshot() const;
    void abandon_the_export_jobs();
    std::string suggested_export_name(std::size_t model) const;
    std::string reevaluate_at_the_live_frame();
    void reevaluate_after_edit(AppOutcome *outcome);
    void fill_edit(AppOutcome *outcome, const GizmoOpResult &result);
    //   当前模型按身份认：场景重排之后它跟着自己那一份实例换位置，找不到那一份时落到 fallback 上。
    //   答它这一步落在哪一份上。
    std::size_t follow_the_current_model_identity(int identity, std::size_t fallback);
    //   此刻站着的正是哪一份实例（没有当前模型时是 0）。
    int identity_of_the_current_model() const;
    //   当前那一份模型是从哪个文件读进来的：来源写在实例上，会话自己不留那两格。
    std::string source_of_the_current_model() const;
    //   没点名时落在哪一份：当前模型那一格；它不在时给一个场景里没有的下标，解析那一处因此按名拒绝而不是读成 0。
    std::size_t the_standing_model_or_none() const;
    //   这一格点名的那一份模型落在场景的哪个下标：没点名就是当前模型（名字认成下标只在一处）。
    //   认不出、越界时按名拒绝：答案与 last_error 在这里写好，答 false。
    bool the_model_this_call_names(const ModelAddress &address, const char *command, AppOutcome *outcome,
                                   std::size_t *index);
    AppOutcome select_index(int index, SelectMode mode, const char *command, const std::string &action,
                            const std::string &extra, const ModelAddress &model = ModelAddress());
    AppPose read_pose();
    std::string about_text();
    std::string physics_state_text();
    bool view_gesture_ready(AppOutcome *outcome, const std::string &what, ViewportSite site);
    EditorCamera editor_camera_seeded();
    AppOutcome apply_view_gesture(AppOutcome *outcome, const EditorCameraStep &step, const std::string &phase,
                                  const std::string &button);
    int selected_bone_index() const;
    std::string selected_bone_name() const;
    std::vector<std::string> selected_bone_names() const;
    std::vector<int> selected_bone_indices() const;
    //   候选姿态握着的那几根骨的身份（骨的名字）：机读状态那一格与状态行那句话都读它。
    std::vector<std::string> candidate_bone_names() const;
    //   候选姿态里形态权重那几格的身份（形态的名字）：与骨头那一格同形，按当前模型回答。
    std::vector<std::string> candidate_morph_names() const;
    //   选中的那一组形态（名字，按点击顺序）与它们的下标：不在当前模型里的那几条不算选中，与骨那一对同形。
    std::vector<std::string> selected_morph_names() const;
    std::vector<int> selected_morph_indices() const;
    std::vector<std::string> the_morph_names_of(const std::vector<int> &indices) const;

    AppStateStamp the_state_stamp() const;
    AppState make_the_state() const;
    //   画面要装配哪一帧、哪几格叠加层：这一份请求只有这一处拼（像素那一对不在这里，它随交接来）。
    SessionSceneRequest the_picture_request() const;

    //   会话在哪一份预览里只有这一处写：格子与世界的起点一起落，世界由 switch_preview 告知（它唯一那扇门）。
    bool the_preview_is_now(const std::string &name, PreviewSwitchReadings *moved, std::string *problem);

    //   运行方式那三格：一台宿主的形状说出它们该是什么，出生与新建项目都只问这一处。
    struct RunMode {
        std::string profile;
        std::string on_profile;
        std::string preview;
        std::string render_device;
    };
    RunMode the_run_mode_of_this_host() const;
    static RunMode the_offscreen_run_mode();
    void take_the_run_mode(const RunMode &mode);
    //   设备那一格：gpu 兑现不了就落在兑现得了的那一个上。这一问会去建一台住在这台宿主上的设备，
    //   所以它不在宿主还在装配的时候问 —— 第一次有人读这一格时问一次，答案落进这一格。
    const std::string &the_render_device() const;

    HostFacts host_;
    //   宿主那一份派生存储的 const 引用：会话不拥有它，换一份项目也不换它，也不能把它整份换掉。
    const DerivedStore &derived_;
    std::unique_ptr<SessionBorrow> borrow_;
    std::unique_ptr<ProjectLayer> the_project_;
    AppWriteBack write_back_;
    AppCarriedEvidence carried_;
    //  口开着几层手势，以及最外层那一层是不是这里开的（外面已经开着一层时并进去，不再开第二层）。
    int edit_gestures_ = 0;
    bool the_gesture_is_ours_ = false;
    std::string profile_choice_;
    std::string physics_profile_;
    std::string preview_;
    //   视角附着是这台机器的偏好（机器层）：层里的时间线会话只读它，换项目不动它。
    //   设备那一格是问出来的（见 the_render_device），所以读它的人可能是 const 的那几位。
    mutable std::string render_device_;
    mutable bool the_device_was_asked_ = false;
    struct ViewNavigationDrag {
        bool active = false;
        ViewPointerButton button = ViewPointerButton::Other;
        float x = 0.0f, y = 0.0f;
    } nav_drag_;
    //  这一次导出的读数与它的线程表：活作业那一份，和作业放手之后留下的上一份，都只在这三格里。
    mutable std::mutex export_mutex_;
    mutable std::shared_ptr<AppExportMailbox> export_last_;
    mutable std::vector<std::shared_ptr<AppExportJob>> export_jobs_;
    mutable bool export_hold_taken_ = false;
    AppViewFlags views_;
    ViewportScene handed_batch_;
    bool has_handed_batch_ = false;
    cpu_render::DisplayOptions display_;
    bool overlay_ = false;
    std::string last_error_;
    //   手里那一张画面是按哪一版装配出来的（装配那一处写它，常驻拍那一处读它）。
    AppPictureVersion picture_version_;
    bool the_picture_version_is_held_ = false;
    //   那一格是不是还站着、站着时把哪一份交出去：两处读者（表与它的版号）都走这一处，所以键只比一遍。
    const SessionCache::RowModelSlot *the_row_model_slot() const;
    AppOutcome select_row(const std::string &row, SelectMode mode = SelectMode::Replace,
                          const std::string &action = std::string());
    AppOutcome step_frame(int frames, const std::string &action = std::string());

  public:
    //   属性面板里的一个数字还没落笔：它走的是拖动那一条手势覆盖（求值读它，子骨、付与与 IK 跟着重解），
    //   不写键、不涨撤销栈、不重放、不进工程文件。
    AppOutcome preview_pose_component(const std::string &component, double value,
                                      const std::string &action = std::string());
    //   形态的一个权重还没落笔：它走的是同一条手势覆盖（求值在采样之后读它），不写键、不涨撤销栈、
    //   不重放、不进工程文件；回车那一下（keypose）才把它写成形态键。属性面板那一格落笔时直接给 Commit：
    //   同一个写回缝、同一条算子，一次事务写下这一帧的形态键。
    AppOutcome hold_morph_weight(const std::string &morph, double weight, MorphPhase phase = MorphPhase::Preview,
                                 const ModelAddress &model = ModelAddress(), const std::string &action = std::string());
};

}
}
