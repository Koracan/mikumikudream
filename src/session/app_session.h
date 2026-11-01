#pragma once

#include "cpu_render/display_options.h"
#include "operators/interaction_context.h"
#include "session/file_dialogs.h"
#include "session/gizmo_session.h"
#include "session/model_address.h"
#include "session/row_model.h"
#include "session/session_state.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <atomic>
#include <cstddef>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class SessionBorrow;
struct SessionLibraryDoor;

extern const char *const kAppSessionProfileDefault;

enum class AppActionLanding { Operator, Script, Window };

//   DisplaySwitch: the value comes from the session's own display switches, turned around - a menu
//   row that names one of them flips it instead of writing a fixed on / off.
enum class AppArgFrom { Literal, Path, Frame, DisplaySwitch };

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

struct AppState {
    bool has_session = false;
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;
    std::string motion_path;
    std::string model_name;
    //   当前模型就是选择里那一格：present=false 就是"没有"，这一格自己说，不留一个并行的 bool。
    CurrentModel current_model;
    //   它的身份（#3 那种形式，与下标是两件事）：窗口、结构视图与读数报的是同一串。
    std::string model_identity;
    std::string model_reference;
    //   场景里有几份模型：装载与追加的读数与这一格读的是同一个数（Scene::models 的大小）。
    std::size_t instances = 0;
    //   场景的顺序（每一份的身份，位置序）：顺序是编辑数据，所以在读数里它自己是一格，不由下标反推。
    std::vector<std::string> model_order;
    int frame = -1;
    int world_frame = -1;
    //   世界自己那一份结果旧了没有：与 world_frame 是两件事（编辑之后世界还站在那一帧，结果已经旧了）。
    bool world_results_stale = false;
    int start_frame = 0;
    int end_frame = 0;
    int load_end_frame = 0;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    int selected_bone = -1;
    std::string selected_bone_name;
    //   整组选中的骨（身份 = 骨的名字，按点击顺序，最后一个就是主选中）：单值那一格是它的最后一个。
    std::vector<std::string> selected_bones;
    //   同一组的骨下标（窗口那一侧的读者用它把身份数组翻成行身份；不进机读状态）。
    std::vector<int> selected_bone_indices;
    //   整组选中的形态（身份 = 形态的名字，按点击顺序，最后一个就是主选中）：与骨那一对同形。
    std::vector<std::string> selected_morphs;
    std::string selected_morph;
    //   同一组的形态下标（窗口那一侧的行身份读它；不进机读状态）。
    std::vector<int> selected_morph_indices;
    std::size_t bones = 0;
    std::size_t account_lines = 0;
    bool from_project = false;
    std::string project_path;
    std::string profile;
    std::string profile_origin;
    int substeps = 0;
    double step_seconds = 0.0;
    bool physics = false;
    std::string preview;
    std::string render_device;
    //   手势覆盖握着的那几根骨（身份 = 骨的名字；空 = 手上没有候选姿态），候选的帧不在这里。
    std::vector<std::string> gesture_bones;
    //   此刻有几根骨握着候选姿态（0 = 没有候选）：状态行那一格读它，身份数组由 gesture_bones 说。
    int candidate_poses = 0;
    //   候选姿态里形态权重那几格（身份 = 形态的名字），与骨头那一对同形：一个数组说身份，一格说个数。
    std::vector<std::string> gesture_morphs;
    int candidate_morphs = 0;
    bool dirty = false;
};

//   形态的一个权重落在哪里：preview 只是候选姿态（求值与画面读它，一个字节都不写），commit 是这一帧
//   的一个形态键（一次事务，一条撤销项）。
enum class MorphPhase { Preview, Commit };

//   选中的那个键：行身份 + 帧。它归会话持有：算子可读写、不进撤销栈、不进工程文件、也不跨会话。
struct AppSelectedKey {
    bool present = false;
    std::string row;
    int frame = -1;
};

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
    bool has_session = false;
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
    bool clamped = false;
    std::string clamp;
    std::string clamp_text;
};

struct AppViewCamera {
    bool has_session = false;
    bool editor_camera = false;
    std::string camera_source;
    std::string session_camera_source;
    int frame = -1;
    Vec3 pivot;
    float yaw = 0.0f, pitch = 0.0f, distance = 0.0f;
    int width = 0, height = 0;
    std::string assembly_camera_sha256;
    std::string picking_camera_sha256;
    std::string session_camera_sha256;
    bool cameras_matched = false;
};

struct AppExportProgress {
    bool frame_kind = true;
    long long done = 0;
    long long total = 0;
    std::string stage;
    long long step = 0;
    long long steps = 0;
};

struct AppExportProgressReport {
    long long frame_events = 0;
    long long frame_first = 0;
    long long frame_done = 0;
    long long frame_total = 0;
    bool frame_per_frame = true;
    bool frame_monotone = true;
    long long stage_events = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long callback_errors = 0;
    std::string callback_error;
    long long pumps = 0;
};

struct AppIkGraph {
    bool has_session = false;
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
    bool has_session = false;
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
    bool has_session = false;
    std::string scope;
    std::string value;
    int frame = -1;
    long long content_digests = 0;
    std::string problem;
};

//   一个名字此刻是谁（bone / controller / missing）、值住在哪、这一帧的值是多少：
//   这一格就是「这个名字是不是一根骨」那条判定的答案面。
struct AppControllerValue {
    bool has_session = false;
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
    bool has_session = false;
    bool attempted = false;
    bool ok = false;
    int frame = 0;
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
    std::string problem;
};

//   选中的那一条形态（主选中）在这一帧的权重：读的是求值交出来的那一份（与画面同一个来源）；
//   这一帧还没算过时 ok=false 并说清，绝不为了读它把世界推一帧。
struct AppMorphWeight {
    bool has_session = false;
    bool selected = false;
    int index = -1;
    std::string morph;
    int frame = -1;
    bool ok = false;
    double weight = 0.0;
    std::string problem;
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
    std::string edit_pose_before_sha256, edit_pose_after_sha256;
    bool edit_upload_changed = false;

    bool pick_hit = false;
    int pick_bone = -1;
    std::string pick_bone_name;
    std::string pick_source;
    double pick_t = -1.0;
    std::size_t pick_candidates = 0, pick_hits = 0;

    std::size_t upload_records = 0;
    std::string upload_first_identity;
    std::string upload_last_identity;
    int upload_last_scene_frame = 0;
    std::size_t upload_last_vertex_bytes = 0;
    std::string upload_platform;
    UploadFacts upload_last_facts;
    int playback_ticks = 0;
    int playback_from_frame = 0;
    int playback_to_frame = 0;
    bool playback_widget_matches_session = false;

    AppView view_nav;
    GizmoSession::BonePixelProjection bone_pixel;

    bool export_attempted = false;
    bool export_ok = false;
    bool export_ran_operator = false;
    //   这一次导出点名的是哪一份模型（下标 + 身份）：产物与这一格说的是同一份。
    std::size_t export_model = 0;
    std::string export_model_identity;
    std::string export_operator;
    std::string export_params;
    std::string export_motion_path;
    std::size_t export_motion_bytes = 0;
    std::string export_motion_sha256;
    std::string export_scratch;
    std::size_t export_operator_lines = 0;
    std::string export_product_path;
    std::size_t export_product_bytes = 0;
    std::string export_product_sha256;
    std::string export_problem;
    AppExportProgressReport export_progress;
    bool export_cancelled = false;
    long long export_cancel_frame = 0;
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
};

class FileDialogAnswers {
  public:
    FileDialogAnswers();
    bool armed() const { return armed_; }
    std::size_t remaining() const { return queue_.size() - taken_; }
    std::size_t total() const { return queue_.size(); }
    const std::string &raw() const { return raw_; }
    bool next_answer(const std::string &label, const std::string &what, std::string *answer, std::string *note,
                     std::string *error);

  private:
    bool armed_ = false;
    std::string raw_;
    std::vector<std::string> queue_;
    std::size_t taken_ = 0;
};

struct HostFacts {
    std::function<std::string()> usage_text;
    std::function<std::string()> about_environment_lines;
    AskAPerson ask_a_path;
};

class AppSession : public mmdm::SessionMarker {
  public:
    explicit AppSession(HostFacts host = HostFacts());
    ~AppSession();

    FileDialogResult ask_the_user_for_a_path(FileDialogKind kind);
    AppOutcome open_request(const TimelineRequest &request, const std::string &action = std::string());
    using ExportProgressCallback = std::function<void(const AppExportProgress &)>;
    void set_export_progress_callback(ExportProgressCallback callback);
    void set_event_loop_pump(std::function<void()> pump);
    bool export_in_progress() const { return export_in_progress_; }
    void request_export_cancel();
    void carry_session_log(AppOutcome &outcome);
    AppOutcome mouse_op(const GizmoOp &op, const std::string &action = std::string());
    //   视口那条指针 / 键盘输入路：一次点击、一次移动、一次松开各是一条（不攒成一个 GizmoOp）。
    AppOutcome note_gizmo_outcome(const GizmoOpResult &result, const std::string &command,
                                  const std::string &action = std::string());
    //   鼠标那条输入路：按下 / 拖动 / 滚轮是输入，不是能力，所以它留在公共面上；改相机与改面板
    //   那两条是会话操作（声明表里 move_camera / toggle_panel 两行的实现），已经搬到私有那一侧。
    AppOutcome navigate_view(const ViewNavigationEvent &event, const std::string &action = std::string());
    AppOutcome note_refusal(const std::string &command, const std::string &action, const std::string &message);
    //   一条借了会话写回编辑数据的算子（motion_set_key / motion_delete_key / motion_restore_record /
    //   ik_takeover / set_language）没有别的地方落账：会话自己记下这一行，判词才有东西可数。
    void note_what_this_call_did(const std::string &command, const mmdm::OperatorResult &answer) override;
    AppOutcome note_bone_pixel(int bone, const std::string &action = std::string());
    AppOutcome note_help_usage(const std::string &action = std::string());
    AppOutcome note_help_about(const std::string &action = std::string());
    AppOutcome note_quit(bool closes, const std::string &note, const std::string &action = std::string());

    AppState state() const;
    //   这一份会话手里那一份行模型：全部模型与镜头都在里面，两块视图读的是同一格。键是"哪一份会话、这几份
    //   模型"（每一份的号与身份、每一份自己的编辑版本、模型数、装载代数）——那张表读的正是它们，所以一份模型
    //   动一下，这一整版就作废；一次装配仍然只拼一次。
    const RowModel &the_row_model() const;
    //   那一份行模型是第几次拼出来的（命中不换号，真拼一次才换）：读者靠它认出手里那一份是不是还站着。
    long long the_row_model_version() const;
    //   当前模型就是选择里那一格；没有会话、或者会话里一份模型也没有时 present=false（0 不冒充"没有"）。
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
    AppAppearance appearance();
    AppOutcome appearance_command(AppAppearance *reading, const std::string &action = std::string());
    AppOutcome digest_command(const std::string &scope, const std::string &frame, const std::string &start_frame,
                              const std::string &preview, AppDigest *reading,
                              const std::string &action = std::string());
    AppViewCamera view_camera() const;
    void set_profile(const std::string &name);
    const std::string &profile_choice() const { return profile_choice_; }
    const std::string &preview_cell() const { return preview_; }
    const std::string &render_device_cell() const { return render_device_; }
    void the_host_starts_the_session_in(const std::string &preview);
    void the_host_draws_with(const std::string &render_device);
    void use_the_host(mmdm::HostMarker *host, std::string surface);
    void borrow_interaction_context(const std::string &operator_name, mmdm::InteractionContext *context);
    bool resident_world_beat();
    bool resident_loop_wanted() const;
    //   播放这一格：开播 / 停播由播放那条算子写，走到末帧由走一拍的那一处写 —— 写它的只有这一个函数。
    //   落笔与起手势都读它（播放中那两件事各有一条点名拒绝）。
    bool playing() const { return playing_; }
    void note_the_playback(bool playing) { playing_ = playing; }
    //   播放走一拍：游标与世界往前一格，走到末帧就让播放这一格停下（不绕回、不越界），并且那一拍答 nullptr
    //   —— 这一拍没有帧可交。钟在窗口手里，走哪一拍由它问，所以末帧这件事只有这一处算。
    const TimelineFrameSample *the_playback_walks_a_beat();
    std::string state_text() const;
    const std::vector<std::string> &session_account() const { return account_; }
    const std::vector<std::string> &front_end_record() const { return record_; }
    AppViewFlags views() const { return views_; }
    //   三个显示开关的读法（不进状态那几格）。
    const cpu_render::DisplayOptions &display_options() const { return display_; }
    //   骨骼叠加层那个开关不在一份显示声明里：它问的是画不画这一层，而这一层由 gpu 渲染器画。
    bool bones() const { return bones_; }
    bool has_session() const { return session_ != nullptr; }
    TimelineSession *timeline_session() { return session_.get(); }
    const AppWriteBack &last_write_back() const { return write_back_; }
    const AppCarriedEvidence &carried_evidence() const { return carried_; }
    GizmoSession &gizmo() { return gizmo_; }
    const GizmoSession &gizmo() const { return gizmo_; }
    AppSelectedKey selected_key() const { return selected_key_; }
    AppPose selected_pose();
    //   读已经算好的那一帧的姿势：没算过就答 ok=false 并说清这一帧还没算，不去把世界推一帧。
    AppPose pose_if_computed();
    //   选中的那一条形态在这一帧的权重（同一个形状：没算过就答 ok=false，不去推世界）。
    AppMorphWeight morph_weight() const;
    void set_viewport_size(int width, int height);
    //  窗口的缩放：标记的尺寸定义在逻辑像素里，设备像素那一份是它乘上这个数（读数报两份）。
    void set_viewport_pixel_ratio(float ratio);
    int viewport_width() const { return viewport_width_; }
    int viewport_height() const { return viewport_height_; }
    bool viewport_size_known() const { return viewport_width_ > 0 && viewport_height_ > 0; }

    //   会话手里那一批字节（一张画面）：装配那一处写它，交画面与它的读数都读它 —— 窗口与答案都不再各持一份。
    struct AppViewport {
        bool attempted = false;
        bool ok = false;
        bool nothing_to_draw = false;
        std::string problem;
        int frame = 0;
        int width = 0, height = 0;
        ViewportScene scene;
    };
    //   现在这一张画面：装配一次并留在会话里。常驻拍那一拍与手给的"要这一帧的画面"走这一条 —— 它们不是一次
    //   会话调用，不该读到上一次调用留下的那一张。
    const AppViewport &assemble_the_view();
    //   这一次调用的那一张画面：一次调用只装一次，装过之后谁来问都是同一张，于是"一次调用恰好一幅"是结构。
    const AppViewport &the_view_of_this_call();
    //   会话此刻手里那一张画面（探针与答案的那几格读它，装不装由上面两条决定）。
    const AppViewport &the_view() const { return the_view_; }

    //   外面装配好、交给会话的那一批（数据路径那一批）：会话自己没有会话时，交出去的就是它。
    //   交进来而不是直接塞给控件，是因为会话是唯一交画面的来源：窗口下一次重交画面时
    //   交出来的还是这一批，不会被一份空装配盖掉。
    void hand_the_batch_in(ViewportScene batch);

    //   资产几何按资产身份各留一份：这一批指向的每一份都在批次自己的实例里（AppAppearance::geometries）。
    std::size_t asset_geometry_slots() const { return resident_assembly_.assets.slot_count(); }
    //   顶点流缓冲那几格：写了几次、新分配了几块、写进了别人还拿着的那一块的几次（不变量：永远是 0）。
    std::size_t vertex_buffer_writes() const { return resident_assembly_.vertex_buffer_writes(); }
    std::size_t vertex_buffer_allocations() const { return resident_assembly_.vertex_buffer_allocations(); }
    std::size_t vertex_buffer_writes_on_a_held_buffer() const {
        return resident_assembly_.vertex_buffer_writes_on_a_held_buffer();
    }

    AppOutcome note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                             const std::string &action = std::string());

    AppOutcome note_console(const std::string &code, const std::string &verdict, bool ok,
                            const std::string &action = std::string());

    AppOutcome note_viewport_ledger(std::size_t uploads, const std::string &first_identity,
                                    const std::string &last_identity, int last_scene_frame,
                                    std::size_t last_vertex_bytes, const std::string &platform,
                                    const UploadFacts &facts = UploadFacts(),
                                    const std::string &action = std::string());

    const std::string &last_error() const { return last_error_; }
    FileDialogAnswers &dialogs() { return dialogs_; }
    const std::string &project_path() const { return project_path_; }
    //   换一份会话（装载 / 打开工程 / 新建工程）这一格就长一格：控件靠它认出"我挂的那一份已经不是现在这一份"。
    //   指针不够：新建与装载都在旧的那一份还活着的时候申请新的，而控件手里那一份可能已经被换掉了。
    long long session_generation() const { return session_generation_; }
    //   结构视图里工程那一行的名字：它有文件时是那个文件的名字，还没有文件时就是存盘会建议的那个名字。
    std::string suggested_project_name() const;

    std::string refresh_after_edit();

  private:
    friend struct SessionLibraryDoor;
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
    AppOutcome pick(float px, float py, const std::string &action = std::string());
    AppOutcome select_model(const std::string &action = std::string());
    //   没点名（或 None）：落在当前模型那一格上；点了一个名字就落在它上面（认不出与越界按名拒绝，不读成末位）。
    AppOutcome delete_model(const ModelAddress &model, const std::string &action = std::string());
    AppOutcome build_ik_graph(bool force, const ModelAddress &model = ModelAddress(),
                              const std::string &action = std::string());
    AppOutcome build_controllers(bool force, const ModelAddress &model = ModelAddress(),
                                 const std::string &action = std::string());
    AppOutcome collapse_controllers(const ModelAddress &model = ModelAddress(),
                                    const std::string &action = std::string());
    AppOutcome edit_pose(const std::string &component, double value, const std::string &action = std::string());
    //   丢掉候选姿态：这一帧回到编辑数据那一份，一个键都不写、撤销栈不动。
    AppOutcome discard_candidate_pose(const std::string &action = std::string());
    AppOutcome keypose(const std::string &bone_name, int frame, const std::string &action = std::string());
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
    AppOutcome toggle_physics(const std::string &action = std::string());
    //   move_camera 是四条手势的一处分派，四个 *_view 是它自己的分支（只看的方式，不看编辑数据）。
    AppOutcome move_camera(EditorCameraGesture gesture, float dx, float dy, int steps,
                           const std::string &action = std::string());
    AppOutcome orbit_view(float dx, float dy, const std::string &action = std::string());
    AppOutcome pan_view(float dx, float dy, const std::string &action = std::string());
    AppOutcome zoom_view(int steps, const std::string &action = std::string());
    AppOutcome align_view(const std::string &action = std::string());
    AppOutcome toggle_panel(AppPanel panel, const std::string &action = std::string());
    AppOutcome render_display(const cpu_render::DisplayOptions &wanted, bool bones,
                              const std::string &action = std::string());

    AppOutcome begin(const char *command, const std::string &action) const;
    //   一次调用落几行账：做一次恰好一行，读一次一行都不写。判词在窗口那一处唯一的算子调用点上数它，
    //   这里只是把那一格落下去；缺省是"落一行"，因为落账的是动作，漏写一格的动作会当场被那一处拒绝。
    enum class TheCallWrites { OneLine, NoLine };
    AppOutcome finish(AppOutcome outcome, TheCallWrites it_writes = TheCallWrites::OneLine);
    //   读数那几条算子自己那一句：它把此刻的读数交出去，一行账都不写。
    AppOutcome finish_a_reading(AppOutcome outcome) { return finish(std::move(outcome), TheCallWrites::NoLine); }
    FileDialogResult ask_for_a_path(const FileDialogRequest &request);
    AppOutcome undo_or_redo(bool undo_direction, const std::string &action);
    bool reload_with_profile(const std::string &profile, std::string *error);
    bool load_project(const std::string &path, std::string *error, const std::string &profile_override = std::string());
    //   一份空工程（有会话、有工程、没有模型）：启动窗口、新建工程与装载一份 0 份模型的工程都落到这一处。
    //   带 shape 的那一份从参数里取起止帧与 aspect，其余仍取会话自己的那两格（profile / preview）。
    bool open_an_empty_project(std::string *error);
    bool open_an_empty_project(const TimelineRequest &shape, std::string *error);
    AppOutcome do_add_model(const std::string &resolved, const std::string &action, const FileDialogResult &origin);
    AppOutcome do_open_motion(const std::string &resolved, const std::string &action, const FileDialogResult &origin);
    AppOutcome do_open_camera(const std::string &resolved, const std::string &action, const FileDialogResult &origin);
    AppOutcome dialog_outcome(const char *command, const std::string &action, const struct FileDialogResult &answer);
    AppOutcome do_export_baked_vmd(std::size_t model, const std::string &resolved, const std::string &action,
                                   const FileDialogResult &origin);
    AppOutcome do_export_camera(const std::string &resolved, const std::string &action);
    std::string suggested_export_name(std::size_t model) const;
    std::string reevaluate_at_the_live_frame();
    void reevaluate_after_edit(AppOutcome *outcome);
    void fill_edit(AppOutcome *outcome, const GizmoOpResult &result);
    //   当前模型按身份认：场景重排之后它跟着自己那一份实例换位置，找不到那一份时落到 fallback 上。
    //   答它这一步落在哪一份上。
    std::size_t follow_the_current_model_identity(int identity, std::size_t fallback);
    //   此刻站着的正是哪一份实例（没有会话或没有当前模型时是 0）。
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
    float viewport_aspect() const {
        return viewport_size_known() ? static_cast<float>(viewport_width_) / static_cast<float>(viewport_height_)
                                     : 0.0f;
    }
    bool view_gesture_ready(AppOutcome *outcome, const std::string &what);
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

    //   这份状态快照由哪几个号做出来：每一格都是它那个主人已有的版本号（谁推进、谁读都写在那个人身上），
    //   所以这里不另立第二个计数器。保存点与账行数是会话自己那两格，它们一改，下一次状态就是新的一份。
    struct AppStateStamp {
        bool has_session = false;
        long long session_generation = 0;
        long long save_point = 0;
        std::size_t account_lines = 0;
        std::size_t models = 0;
        long long edit_version = 0;
        long long session_sequence = 0;
        long long gesture_version = 0;
        int display_frame = -1;
        int world_frame = -1;
        bool world_results_stale = false;
        std::size_t undo_depth = 0;
        std::size_t undo_cursor = 0;
        bool gizmo_has_session = false;
        std::size_t gizmo_model = 0;
        std::vector<BoneIndex> selected_bones;
        std::vector<std::string> selected_morphs;
        std::string preview;
        std::string render_device;
        std::string project_path;
    };
    AppStateStamp the_state_stamp() const;
    bool the_held_state_still_answers() const;
    AppState make_the_state() const;
    void hold_the_state(AppState snapshot) const;
    //   这一次调用刚写下的一行账就是它自己那一格：快照上那一格跟着长一格，下一次读者读到的是新值。
    void note_the_account_line_this_call_wrote() const;

    const std::string &the_sessions_default_preview() const { return default_preview_; }
    //   会话在哪一份预览里只有这一处写：格子与世界的起点一起落，世界由 switch_preview 告知（它唯一那扇门）。
    bool the_preview_is_now(const std::string &name, PreviewSwitchReadings *moved, std::string *problem);

    HostFacts host_;
    std::string default_preview_;
    mmdm::HostMarker *host_marker_ = nullptr;
    bool playing_ = false;
    std::string surface_;
    std::unique_ptr<SessionBorrow> borrow_;
    std::unique_ptr<TimelineSession> session_;
    GizmoSession gizmo_;
    AppWriteBack write_back_;
    AppCarriedEvidence carried_;
    std::string profile_choice_;
    std::string physics_profile_;
    std::string preview_;
    std::string render_device_;
    std::string project_path_;
    long long session_generation_ = 0;
    long long save_point_edit_version_ = 0;
    std::string project_format_note_;
    std::string project_reference_note_;
    std::string project_frame_note_;
    struct ViewNavigationDrag {
        bool active = false;
        ViewPointerButton button = ViewPointerButton::Other;
        float x = 0.0f, y = 0.0f;
    } nav_drag_;
    int viewport_width_ = 0;
    int viewport_height_ = 0;
    float viewport_pixel_ratio_ = 1.0f;
    ExportProgressCallback export_progress_callback_;
    std::function<void()> pump_;
    bool export_in_progress_ = false;
    std::atomic<bool> export_cancel_requested_{false};
    AppViewFlags views_;
    //   会话侧常驻的装配输出：顶点流的缓冲与资产几何都在这里，每一拍覆写，不每拍重新分配。
    ViewportAssembly resident_assembly_;
    //   装配的产物就住在这里：交画面与它的读数都读这一格，答案里不再夹带一份。
    AppViewport the_view_;
    //   手里那一张是不是这一次调用的：一次调用开始时清掉（begin），装配那一处写它。一次调用只装一次。
    mutable bool the_view_belongs_to_this_call_ = false;
    ViewportScene handed_batch_;
    bool has_handed_batch_ = false;
    cpu_render::DisplayOptions display_;
    bool bones_ = false;
    std::string last_error_;
    FileDialogAnswers dialogs_;
    std::vector<std::string> account_;
    std::vector<std::string> record_;
    mutable AppState held_state_;
    mutable AppStateStamp held_state_stamp_;
    mutable bool held_state_holds_ = false;
    //   一版一格：那一格装着拼好的表与拼它时的那一脚键。键是"这几份模型"——每一份的号与身份、每一份自己的
    //   编辑版本、模型数（两列的长度）与装载代数；哪一份动一下，这一版的那一格就作废。
    struct RowModelSlot {
        RowModel rows;
        bool holds = false;
        long long version = 0;
        long long session_generation = -1;
        std::vector<int> model_identities;
        std::vector<long long> model_edit_versions;
    };
    //   那一格是不是还站着、站着时把哪一份交出去：两处读者（表与它的版号）都走这一处，所以键只比一遍。
    const RowModelSlot *the_row_model_slot() const;
    mutable RowModelSlot row_model_slot_;
    mutable long long row_model_version_cursor_ = 0;
    AppOutcome select_row(const std::string &row, SelectMode mode = SelectMode::Replace,
                          const std::string &action = std::string());
    AppSelectedKey selected_key_;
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
