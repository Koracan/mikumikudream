#include "session/session_rows.h"

#include "operators/interaction_context.h"   // SessionMarker：这一层的实现就是它（会话那一格）
#include "operators/registry.h"             // missing_context_reason / param_* / one_line
#include "session/app_session.h"
#include "session/editor_camera.h"          // 四条导航手势的名字（move_camera 那一格的闭集）
#include "session/session_action_door_internal.h"   // 会话操作那一族唯一的门（app_session.h 那一处 friend）
#include "session/session_state_json.h"     // 那份文档唯一的渲染（这一族每条答案都交它）

#include <string>

namespace mmdm {
namespace gui {
namespace {

//   「没有会话」那一句具名拒绝问的是注册表那**唯一**一份实现（算子自己那条上下文规则也问它），
//   所以同一件拒绝在命令行、在窗口、在控制端口与脚本出口上逐字相同。名字由**这一行**给（它就是
//   那条算子的名字）—— 这一层不自己拼第二句措辞。
std::string no_session(const char* name) {
    return mmdm::missing_context_reason(kNeedsSession, name);
}

//   这一行要不要一份**现成**的会话：读声明表那一列（唯一一处），不在每一行里再抄一份名单。
//     * 写着 Session 的那些（改会话的动作与三条贵读数）：要；
//     * 自己**造**会话的那四条：不要 —— 新建工程之后当然还没有会话（那是静默拒绝）；
//     * 读状态那一条：不要 —— 它答的就是那份文档本身，而"还没有会话"正是它里面的一格。
bool wants_a_live_session(const char* name) {
    const SessionDecl* row = find_session_decl(name);
    return row != nullptr && row->context == SessionDeclContext::Session;
}

//   一行会话动作在**碰会话之前**的那一段（空串 = 会跑）：一处实现、两个问法 —— 这一行的 refusal
//   那一格与它自己的 run 头一句都是它，所以"拒绝 = 什么都没做"对每一行都成立。
std::string before_touching_the_session(const SessionMarker* session, const char* name) {
    if (session == nullptr) return no_session(name);
    if (wants_a_live_session(name) && !static_cast<const AppSession*>(session)->has_session()) {
        return no_session(name);
    }
    return {};
}

//   算子层那一格是**不透明标记**：这一层就是它的实现，所以这一处静态向下转换是这件事的唯一一处。
AppSession& the_session(SessionMarker& marker) { return static_cast<AppSession&>(marker); }
const AppSession* the_session(const SessionMarker* marker) {
    return static_cast<const AppSession*>(marker);
}

//   一行会话动作的答案：结论那一句（折成一行）+ **这一次运行产出的那份文档**（点名要了哪一族读数，
//   这一份就多出那一族的格子；别的族一格都不带 —— 那几格什么时候在只由那唯一一个序列化点说）。
//   拒绝的那一次照样带着它：那份文档说的是"这个会话现在长这样"，而这一次一个字节都没动。
OperatorResult the_answer(AppSession& session, const char* name, const AppOutcome& outcome,
                          const std::string& surface, const AppEvidence* evidence = nullptr,
                          const AppAppearance* appearance = nullptr,
                          const AppDigest* digest = nullptr) {
    OperatorResult result;
    if (!outcome.ok) {
        result.refuse(outcome.message.empty()
                          ? std::string(name) +
                                ": the action on this session refused it (status " + outcome.status +
                                "); nothing was done"
                          : mmdm::one_line(outcome.message));
    } else {
        result.ok = true;
        result.log.assign(1, mmdm::log_line(LogLevel::Ok, mmdm::one_line(outcome.message)));
    }
    result.data_json = session_state_json(
        session, surface, (evidence != nullptr && outcome.ok) ? evidence : nullptr,
        (appearance != nullptr && outcome.ok) ? appearance : nullptr,
        (digest != nullptr && outcome.ok) ? digest : nullptr);
    return result;
}

//   拒绝的那一份答案：与 the_answer 同一处写（结论那一格折成一行），但没有会话可以现读 ——
//   这一支只被"碰会话之前那一段"用到，那时连会话对象都可能是空的。
OperatorResult the_refusal(const std::string& why) {
    OperatorResult result;
    result.refuse(mmdm::one_line(why));
    return result;
}

// ---- 四条点名读数 ----

std::string refusal_state(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "state");
}
OperatorResult run_state(SessionMarker& marker, const Params&, const std::string& surface) {
    //   读状态那一条：它答的就是那份会话状态文档**本身**（下面那一处收尾交的就是它），所以这一行
    //   没有第二件要算的事，也不在会话那本账上留一行。结论那一句**读声明表里那一句人话**（算子面
    //   的 summary 与它是同一份），这里不写第二遍。
    const std::string early = refusal_state(&marker, Params(), surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    const SessionDecl* row = find_session_decl("state");
    AppOutcome outcome;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.command = "state";
    outcome.message = std::string("state") + ": " + (row != nullptr ? row->doc : std::string());
    return the_answer(session, "state", outcome, surface);
}

//   那一格计数：这一行**没有算子面**（face_note 说了为什么：它只有一个数，没有脚本侧的读者）。
//   谁来问都得到一次具名拒绝 —— 一个看起来成功的读数比一句拒绝更坏。
std::string refusal_log(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "log");
}
OperatorResult run_log(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_log(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    return the_refusal("log: this row has no operator face (it is only that one count of the "
                       "session's own account); nothing was done");
}

std::string refusal_evidence(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "evidence");
}
OperatorResult run_evidence(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_evidence(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    AppEvidence evidence;
    const AppOutcome outcome = session.evidence_command(&evidence);
    return the_answer(session, "evidence", outcome, surface, &evidence);
}

std::string refusal_appearance(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "appearance");
}
OperatorResult run_appearance(SessionMarker& marker, const Params& params,
                              const std::string& surface) {
    const std::string early = refusal_appearance(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    AppAppearance appearance;
    const AppOutcome outcome = session.appearance_command(&appearance);
    return the_answer(session, "appearance", outcome, surface, nullptr, &appearance);
}

//   摘要那一条：四格按声明取，原样交给摘要算子（作用域与三根钉子是**算子声明里的事实**，这条命令
//   不算摘要、也不做形状判定）。点名的三根钉子对不上会话那一份时由会话自己具名拒绝。
std::string refusal_digest(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "digest");
}
OperatorResult run_digest(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_digest(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    AppDigest digest;
    const AppOutcome outcome =
        session.digest_command(mmdm::param_text(params, "scope"), mmdm::param_text(params, "frame"),
                               mmdm::param_text(params, "start_frame"),
                               mmdm::param_text(params, "preview"), &digest);
    return the_answer(session, "digest", outcome, surface, nullptr, nullptr, &digest);
}

// ---- 造一个会话的那四条 ----

std::string refusal_new_project(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "new_project");
}
OperatorResult run_new_project(SessionMarker& marker, const Params& params,
                               const std::string& surface) {
    const std::string early = refusal_new_project(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "new_project", SessionLibraryDoor::new_project(session), surface);
}

std::string refusal_open_model(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "open_model");
}
OperatorResult run_open_model(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_open_model(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "open_model",
                      SessionLibraryDoor::open_model(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_open_motion(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "open_motion");
}
OperatorResult run_open_motion(SessionMarker& marker, const Params& params,
                               const std::string& surface) {
    const std::string early = refusal_open_motion(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "open_motion",
                      SessionLibraryDoor::open_motion(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_open_project(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "open_project");
}
OperatorResult run_open_project(SessionMarker& marker, const Params& params,
                                const std::string& surface) {
    const std::string early = refusal_open_project(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "open_project",
                      SessionLibraryDoor::open_project(session, mmdm::param_text(params, "path")), surface);
}

// ---- 写文件的那两条 ----

std::string refusal_save_project(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "save_project");
}
OperatorResult run_save_project(SessionMarker& marker, const Params& params,
                                const std::string& surface) {
    const std::string early = refusal_save_project(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "save_project",
                      SessionLibraryDoor::save_project(session, mmdm::param_text(params, "path")), surface);
}

std::string refusal_export_baked_vmd(const SessionMarker* session, const Params&,
                                     const std::string&) {
    return before_touching_the_session(session, "export_baked_vmd");
}
OperatorResult run_export_baked_vmd(SessionMarker& marker, const Params& params,
                                    const std::string& surface) {
    const std::string early = refusal_export_baked_vmd(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "export_baked_vmd",
                      SessionLibraryDoor::export_baked_vmd(session, mmdm::param_text(params, "path")),
                      surface);
}

//   一个名字两条路那一行：位置参数落在 output 上，而 --model 在这一条路上是一根**钉子**（省略 =
//   用会话此刻那个模型）：点名了就必须是它，对不上具名拒绝、一个字节都不写。那一格由实现自己判 ——
//   只有宿主看得见"这个会话此刻那个模型"（算子层看不见会话），与摘要那几根钉子同一个位置、同一个理由。
//   两条路的闭集**不同**的那一格（今天只有 --format）：这一条路只写 json 那个形状。
std::string refusal_dump_bones(const SessionMarker* session, const Params& params,
                               const std::string&) {
    if (const std::string early = before_touching_the_session(session, "dump_bones"); !early.empty()) {
        return early;
    }
    const std::string format = mmdm::param_text(params, "format");
    if (!format.empty() && format != "json") {
        return std::string("dump_bones: refusing: --format '") + format +
               "' is not one this entry writes (it writes json); '" + format +
               "' is the headless entry's other shape, and this entry writes the shape json writes"
               " - not one byte was written";
    }
    return {};
}
OperatorResult run_dump_bones(SessionMarker& marker, const Params& params,
                              const std::string& surface) {
    const std::string early = refusal_dump_bones(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "dump_bones",
                      SessionLibraryDoor::dump_bones(session, mmdm::param_text(params, "output"),
                                                     mmdm::param_text(params, "model")),
                      surface);
}

// ---- 擦洗 / 选择 / 编辑 / 撤销 ----

std::string refusal_set_frame(const SessionMarker* session, const Params& params,
                              const std::string&) {
    if (const std::string early = before_touching_the_session(session, "set_frame"); !early.empty()) {
        return early;
    }
    int frame = 0;
    return mmdm::param_integer(params, "set_frame", "frame", &frame);
}
OperatorResult run_set_frame(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_set_frame(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "set_frame", "frame", &frame);
    AppSession& session = the_session(marker);
    return the_answer(session, "set_frame", SessionLibraryDoor::set_frame(session, frame), surface);
}

std::string refusal_select_bone(const SessionMarker* session, const Params& params,
                                const std::string&) {
    if (const std::string early = before_touching_the_session(session, "select_bone");
        !early.empty()) {
        return early;
    }
    int index = 0;
    if (const std::string bad = mmdm::param_integer(params, "select_bone", "index", &index);
        !bad.empty()) {
        return bad;
    }
    //   骨下标是**非负**的：负数不是下标的另一种写法（它连一根骨都不是）。
    if (index < 0) {
        return std::string("operator 'select_bone': refusing: --index must be a non-negative integer"
                           " (got '") + mmdm::param_text(params, "index") +
               "'); nothing was done";
    }
    return {};
}
OperatorResult run_select_bone(SessionMarker& marker, const Params& params,
                               const std::string& surface) {
    const std::string early = refusal_select_bone(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    int index = 0;
    (void)mmdm::param_integer(params, "select_bone", "index", &index);
    AppSession& session = the_session(marker);
    return the_answer(session, "select_bone", SessionLibraryDoor::select_bone(session, index), surface);
}

//   视口里点一下那一条：两格像素是它的**全部**输入，而"命中选骨 / 点空清选择"那句结论与人读的账行
//   都由会话自己那条命令说（这一行只把它折成算子层的答案）。那两格数按声明由框架收好（形状判定在
//   算子层那一处），这里只把它们读成数 —— 结论里印出来的像素与这里读回来的是同一对值。
float pick_pixel_of(const Params& params, const char* name) {
    double value = 0.0;
    (void)mmdm::param_number(params, "pick", name, &value);
    return static_cast<float>(value);
}

std::string refusal_pick(const SessionMarker* session, const Params& params, const std::string&) {
    if (const std::string early = before_touching_the_session(session, "pick"); !early.empty()) {
        return early;
    }
    double x = 0.0;
    if (const std::string bad = mmdm::param_number(params, "pick", "x", &x); !bad.empty()) return bad;
    double y = 0.0;
    return mmdm::param_number(params, "pick", "y", &y);
}
OperatorResult run_pick(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_pick(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "pick",
                      SessionLibraryDoor::pick(session, pick_pixel_of(params, "x"),
                                               pick_pixel_of(params, "y")),
                      surface);
}

std::string refusal_select_model(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "select_model");
}
OperatorResult run_select_model(SessionMarker& marker, const Params& params,
                                const std::string& surface) {
    const std::string early = refusal_select_model(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "select_model", SessionLibraryDoor::select_model(session), surface);
}

std::string refusal_edit_pose(const SessionMarker* session, const Params& params,
                              const std::string&) {
    if (const std::string early = before_touching_the_session(session, "edit_pose"); !early.empty()) {
        return early;
    }
    double value = 0.0;
    return mmdm::param_number(params, "edit_pose", "value", &value);
}
OperatorResult run_edit_pose(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_edit_pose(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    double value = 0.0;
    (void)mmdm::param_number(params, "edit_pose", "value", &value);
    AppSession& session = the_session(marker);
    return the_answer(session, "edit_pose",
                      SessionLibraryDoor::edit_pose(session, mmdm::param_text(params, "component"),
                                                   value),
                      surface);
}

std::string refusal_keypose(const SessionMarker* session, const Params& params,
                            const std::string&) {
    if (const std::string early = before_touching_the_session(session, "keypose"); !early.empty()) {
        return early;
    }
    int frame = 0;
    return mmdm::param_integer(params, "keypose", "frame", &frame);
}
OperatorResult run_keypose(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_keypose(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    int frame = 0;
    (void)mmdm::param_integer(params, "keypose", "frame", &frame);
    AppSession& session = the_session(marker);
    //   "None" / "" = 用会话当前选中那根骨（与菜单那条路同一个约定）。
    const std::string bone = mmdm::param_text(params, "bone");
    return the_answer(session, "keypose",
                      SessionLibraryDoor::keypose(session, bone == "None" ? std::string() : bone, frame),
                      surface);
}

std::string refusal_undo(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "undo");
}
OperatorResult run_undo(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_undo(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "undo", SessionLibraryDoor::undo(session), surface);
}

std::string refusal_redo(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "redo");
}
OperatorResult run_redo(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_redo(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "redo", SessionLibraryDoor::redo(session), surface);
}

// ---- 会话自己那两格（预览 / 物理）----

std::string refusal_set_preview(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "set_preview");
}
OperatorResult run_set_preview(SessionMarker& marker, const Params& params,
                               const std::string& surface) {
    const std::string early = refusal_set_preview(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    //   值不合法 ⇒ 具名拒绝，什么都不做（与菜单同一个命令名、同一处实现）。
    return the_answer(session, "set_preview",
                      SessionLibraryDoor::set_preview(session, mmdm::param_text(params, "name")), surface);
}

//   这一跑用哪个渲染器（设值，不是取反）：落不落得下去由会话那一侧问渲染器表，这一行只转名字。
std::string refusal_set_render_device(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "set_render_device");
}
OperatorResult run_set_render_device(SessionMarker& marker, const Params& params,
                                     const std::string& surface) {
    const std::string early = refusal_set_render_device(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    return the_answer(session, "set_render_device",
                      SessionLibraryDoor::set_render_device(session, mmdm::param_text(params, "device")),
                      surface);
}

std::string refusal_reset_physics(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "reset_physics");
}
OperatorResult run_reset_physics(SessionMarker& marker, const Params& params,
                                 const std::string& surface) {
    const std::string early = refusal_reset_physics(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    //   只在实时预览下做事，别处具名拒绝（那是会话自己的话）。
    return the_answer(session, "reset_physics", SessionLibraryDoor::reset_physics(session), surface);
}

std::string refusal_toggle_physics(const SessionMarker* session, const Params&, const std::string&) {
    return before_touching_the_session(session, "toggle_physics");
}
OperatorResult run_toggle_physics(SessionMarker& marker, const Params& params,
                                  const std::string& surface) {
    const std::string early = refusal_toggle_physics(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    //   切的是会话的 profile，切一次 = 用新 profile 重建会话（没有会话时具名拒绝）。
    return the_answer(session, "toggle_physics", SessionLibraryDoor::toggle_physics(session), surface);
}


bool param_is_given(const Params& params, const char* name) {
    return params.find(name) != params.end();
}

std::string refusal_move_camera(const SessionMarker* session, const Params& params, const std::string&) {
    if (const std::string early = before_touching_the_session(session, "move_camera"); !early.empty()) {
        return early;
    }
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    if (!editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture)) {
        return std::string("move_camera: refusing: --gesture '") + mmdm::param_text(params, "gesture") +
               "' is not one of " + editor_camera_gesture_names_text(" / ") +
               "; nothing was done";
    }
    const std::string which = editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = editor_camera_gesture_numbers(gesture);
    const bool has_dx = param_is_given(params, "dx");
    const bool has_dy = param_is_given(params, "dy");
    const bool has_steps = param_is_given(params, "steps");
    if (!wanted.dx && has_dx) {
        return "move_camera: refusing: --dx belongs to orbit and to pan, and this is " + which +
               "; nothing was done";
    }
    if (!wanted.dy && has_dy) {
        return "move_camera: refusing: --dy belongs to orbit and to pan, and this is " + which +
               "; nothing was done";
    }
    if (!wanted.steps && has_steps) {
        return "move_camera: refusing: --steps belongs to zoom, and this is " + which +
               "; nothing was done";
    }
    if (wanted.dx && !has_dx) {
        return "move_camera: refusing: --gesture " + which + " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.dy && !has_dy) {
        return "move_camera: refusing: --gesture " + which + " needs --dx and --dy (the pixel delta that"
               " was dragged); nothing was done";
    }
    if (wanted.steps && !has_steps) {
        return "move_camera: refusing: --gesture zoom needs --steps (the wheel notch count); nothing was"
               " done";
    }
    double number = 0.0;
    if (const std::string bad = mmdm::param_number(params, "move_camera", "dx", &number); !bad.empty()) {
        return bad;
    }
    if (const std::string bad = mmdm::param_number(params, "move_camera", "dy", &number); !bad.empty()) {
        return bad;
    }
    int steps = 0;
    if (const std::string bad = mmdm::param_integer(params, "move_camera", "steps", &steps); !bad.empty()) {
        return bad;
    }
    if (wanted.steps && steps == 0) {
        return "move_camera: refusing: --steps 0 scrolls nowhere (a zero notch count is not a dolly);"
               " nothing was done";
    }
    return {};
}

OperatorResult run_move_camera(SessionMarker& marker, const Params& params, const std::string& surface) {
    const std::string early = refusal_move_camera(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    (void)editor_camera_gesture_from(mmdm::param_text(params, "gesture"), &gesture);
    double dx = 0.0;
    double dy = 0.0;
    int steps = 0;
    (void)mmdm::param_number(params, "move_camera", "dx", &dx);
    (void)mmdm::param_number(params, "move_camera", "dy", &dy);
    (void)mmdm::param_integer(params, "move_camera", "steps", &steps);
    return the_answer(session, "move_camera",
                      SessionLibraryDoor::move_camera(session, gesture, static_cast<float>(dx),
                                                      static_cast<float>(dy), steps),
                      surface);
}

std::string refusal_toggle_panel(const SessionMarker* session, const Params& params, const std::string&) {
    if (const std::string early = before_touching_the_session(session, "toggle_panel"); !early.empty()) {
        return early;
    }
    AppPanel panel;
    if (!app_panel_from_name(mmdm::param_text(params, "panel"), &panel)) {
        return std::string("toggle_panel: refusing: --panel '") + mmdm::param_text(params, "panel") +
               "' is not one of " + app_panel_names_text(" / ") + "; nothing was done";
    }
    return {};
}

OperatorResult run_toggle_panel(SessionMarker& marker, const Params& params,
                                const std::string& surface) {
    const std::string early = refusal_toggle_panel(&marker, params, surface);
    if (!early.empty()) return the_refusal(early);
    AppSession& session = the_session(marker);
    AppPanel panel = AppPanel::Viewport;
    (void)app_panel_from_name(mmdm::param_text(params, "panel"), &panel);
    return the_answer(session, "toggle_panel", SessionLibraryDoor::toggle_panel(session, panel),
                      surface);
}

}  // namespace

const SessionDeclImpl kStateRow{run_state, refusal_state};
const SessionDeclImpl kLogRow{run_log, refusal_log};
const SessionDeclImpl kEvidenceRow{run_evidence, refusal_evidence};
const SessionDeclImpl kAppearanceRow{run_appearance, refusal_appearance};
const SessionDeclImpl kDigestRow{run_digest, refusal_digest};
const SessionDeclImpl kNewProjectRow{run_new_project, refusal_new_project};
const SessionDeclImpl kOpenModelRow{run_open_model, refusal_open_model};
const SessionDeclImpl kOpenMotionRow{run_open_motion, refusal_open_motion};
const SessionDeclImpl kOpenProjectRow{run_open_project, refusal_open_project};
const SessionDeclImpl kSaveProjectRow{run_save_project, refusal_save_project};
const SessionDeclImpl kExportBakedVmdRow{run_export_baked_vmd, refusal_export_baked_vmd};
const SessionDeclImpl kDumpBonesRow{run_dump_bones, refusal_dump_bones};
const SessionDeclImpl kSetFrameRow{run_set_frame, refusal_set_frame};
const SessionDeclImpl kSelectBoneRow{run_select_bone, refusal_select_bone};
const SessionDeclImpl kPickRow{run_pick, refusal_pick};
const SessionDeclImpl kSelectModelRow{run_select_model, refusal_select_model};
const SessionDeclImpl kEditPoseRow{run_edit_pose, refusal_edit_pose};
const SessionDeclImpl kKeyposeRow{run_keypose, refusal_keypose};
const SessionDeclImpl kUndoRow{run_undo, refusal_undo};
const SessionDeclImpl kRedoRow{run_redo, refusal_redo};
const SessionDeclImpl kSetPreviewRow{run_set_preview, refusal_set_preview};
const SessionDeclImpl kSetRenderDeviceRow{run_set_render_device, refusal_set_render_device};
const SessionDeclImpl kResetPhysicsRow{run_reset_physics, refusal_reset_physics};
const SessionDeclImpl kTogglePhysicsRow{run_toggle_physics, refusal_toggle_physics};
const SessionDeclImpl kMoveCameraRow{run_move_camera, refusal_move_camera};
const SessionDeclImpl kTogglePanelRow{run_toggle_panel, refusal_toggle_panel};

}  // namespace gui
}  // namespace mmdm
