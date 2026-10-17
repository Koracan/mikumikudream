#include "operators/session_decls.h"

#include "eval/pose_components.h"        // 七个姿态分量名（唯一一份）：edit_pose 那一格的闭集就是它
#include "operators/content_digest.h"     // 摘要算子的三个作用域（唯一一份）：digest 的 scope
#include "operators/registry.h"
#include "operators/session_state.h"     // 两个预览名字（唯一一份）：set_preview 的闭集

namespace mmdm {
namespace {

//   「它没有算子面」那一格说的话。撞名那一条写在**表里**（不是等注册的时候才发现注册表留下了
//   先注册者）：注册表里已经有的那个 dump_bones 是另一件事，两者不是同一个产品。
const char* const kCountFaceNote =
    "the count of this session's own account: it has no reader on the script side (only that one number),"
    " so it never becomes an operator";

}  // namespace

const std::vector<SessionDecl>& session_decls() {
    //   每一条参数那一格的三样：名字 / 一句说明 / 闭集的合法取值（空 = 不是闭集）。收参数的那几行在
    //   doc 里写出的签名必须与这里的参数名**逐字对上**（机读出口那一块与它自己的摘要按名字对账）。
    //
    //   行的最后一格是这一行**要什么**（SessionDeclRequirement）：只碰会话的那些行两台宿主共用
    //   同一份实现（会话库那一侧给得起），要宿主能力的那两行（读眼前那个窗口 / 把它写成 PNG）
    //   只有带界面层的宿主给得起 —— 没有那种能力的宿主上它们具名拒绝（四类前端同码同句）。
    static const std::string pose_components = pose_component_names_text(",");
    static const std::string preview_names =
        std::string(kPreviewExport) + "," + kPreviewRealTime;
    static const std::string digest_scopes = digest_scope_names_text(",");
    //   上下文那一格的用法与 keypose 的 "None" 同一个约定：None = 这一格没点名（用会话此刻那一份）。
    static const std::string digest_preview_names = preview_names + ",None";
    static const std::vector<SessionDecl> table = {
        //   四条点名读数各一条算子：名字就是这一行的 name —— "点名"就是点这条算子的名字，不给算子
        //   结果加"可选块"那一维。名字住在**这一列**（注册、poll 里的具名拒绝与机读出口都从同一张
        //   表长出来），所以"有哪几条读数"没有第二份名单。读状态那一条的上下文是 None：它答的是
        //   那份会话状态文档本身，不必先有一个现成的会话（"还没有会话"也在那份文档里）。
        {"state", {}, "the live state of this session, read now (not a cached copy)",
         SessionDeclKind::NamedReading, SessionDeclContext::None, SessionDeclRequirement::NeedsTheSession,
         false, ""},
        //   这一行的 doc 说的是那一格计数交出来的东西：会话自己那本账，真的动了会话的动作各一行
        //   （拒绝与"没碰会话的那些"不在里面）。它没有算子面 —— 为什么，就写在 face_note 那一格。
        {"log", {}, "the session's own account so far, one line per action that really acted on it",
         SessionDeclKind::Count, SessionDeclContext::None, SessionDeclRequirement::NeedsTheSession,
         false, kCountFaceNote},
        {"evidence", {},
         "the product this session's motion encodes to right now, produced because this request names it:"
         " its byte count and the sha256 of those bytes (the edit data's own content digest is a separate"
         " named request: digest)",
         SessionDeclKind::NamedReading, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"appearance", {},
         "the batch of bytes the viewport would upload right now, assembled because this request names"
         " it: the assembly's identity, the frame it is for, and its vertex and index counts",
         SessionDeclKind::NamedReading, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        //   摘要那一条：作用域是**闭集**，另外三格是**钉子** —— 点名了就必须与会话说的一致，对不上
        //   具名拒绝；没点名（None）就用会话此刻那一份。
        {"digest", {
             {"scope", "which bytes of this session to digest (the content digest = sha256, 64 hex digits)"
                       " - the same three scopes the content_digest operator declares",
              digest_scopes, "", true, kOnTheSessionWay, ParamType::Text},
             {"frame", "the frame this digest is about, as a whole number, or None for the frame this"
                       " session stands on (a frame the session does not stand on is refused by name)", "", "",
              true, kOnTheSessionWay, ParamType::Integer},
             {"start_frame", "the start frame this digest is about, as a whole number, or None for this"
                             " session's own start frame (a different one is refused by name)", "", "", true,
              kOnTheSessionWay, ParamType::Integer},
             {"preview", "the preview this digest is about, or None for the preview this session is in"
                         " (the other one is refused by name)", digest_preview_names, "", true,
              kOnTheSessionWay, ParamType::Text},
         },
         "the content digest (sha256) of the bytes of one scope of this session, computed by the"
         " content_digest operator because this request names it: digest(scope, frame, start_frame,"
         " preview)",
         SessionDeclKind::NamedReading, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        //   下面那四条**造**一个会话：所以"还没有会话"不是它们的拒绝理由（那是静默拒绝 —— 新建工程
        //   之后当然还没有会话）。它们也不需要现成的会话，只要在一个交互上下文里。
        {"new_project", {}, "clear the session, the undo stack and the selection",
         SessionDeclKind::Action, SessionDeclContext::None,
         SessionDeclRequirement::NeedsTheSession, true, ""},
        {"open_model",
         {{"path", "the PMX file to open as the session model", "", "", true, kOnTheSessionWay, ParamType::Text}},
         "open a PMX as the session model: open_model(path)",
         SessionDeclKind::Action, SessionDeclContext::None,
         SessionDeclRequirement::NeedsTheSession, true, ""},
        {"open_motion",
         {{"path", "the VMD file to load into the session", "", "", true, kOnTheSessionWay, ParamType::Text}},
         "load a VMD into the session: open_motion(path)",
         SessionDeclKind::Action, SessionDeclContext::None,
         SessionDeclRequirement::NeedsTheSession, true, ""},
        {"open_project",
         {{"path", "the project file to open as the session", "", "", true, kOnTheSessionWay, ParamType::Text}},
         "open a project file as the session: open_project(path)",
         SessionDeclKind::Action, SessionDeclContext::None,
         SessionDeclRequirement::NeedsTheSession, true, ""},
        {"save_project",
         {{"path", "where to write the project file", "", "", true, kOnTheSessionWay, ParamType::Text}},
         "write the session to a project file: save_project(path)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"export_baked_vmd",
         {{"path", "where to write the baked VMD", "", "", true, kOnTheSessionWay, ParamType::Text}},
         "bake the session motion and write it as a VMD: export_baked_vmd(path)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        //   **一个名字两条路**：这一行的名字就是注册表里那条既有可见算子的名字，而它今天长出了
        //   第二条路 —— 交互那条路（写这个会话此刻那一帧）。参数表是一张**并集**表：哪一个参数在
        //   哪一条路上真的会被履行由参数自己那一格说（ways），"两条路都真的需要"只写在 required
        //   （于是 --model 不再是必填：命令行那条路自己的要求由它自己的实现具名拒绝）。
        //
        //   行序照命令行那条路今天那张表（命令行的帮助与机读出口的行序因此不动）；交互那条路收的
        //   是 output（位置参数也填它）、可省的那根钉子 model、以及 format。
        {"dump_bones", {
             {"model",
              "PMX/PMD file to read. The headless entry needs it: it reads that file and walks it through the"
              " motion. The interactive entry takes the model from the session and only accepts this parameter"
              " as a pin: a value that is not the model this session stands on is refused by name",
              "", "", false, kOnTheHeadlessWay | kAsAPinOnTheSessionWay, ParamType::Text},
             {"motion",
              "VMD motion file to read (optional; without it the model stays at its rest pose). The headless"
              " entry only: the interactive entry writes the frame this session stands on, so it refuses"
              " --motion by name instead of ignoring it",
              "", "", false, kOnTheHeadlessWay, ParamType::Text},
             {"start",
              "first frame to simulate from (default 0): the physics world is seeded for this frame and this"
              " frame then advances its substeps like every other visible frame, so it means start simulating"
              " here, not clip out a range -- to clip, evaluate 0..end and cut afterwards. How it is seeded"
              " depends on the pre-roll: with the pre-roll on, the world is seeded at the modeling rest pose,"
              " eased to this frame's animated pose and held for the profile's hold steps; with it off (0,0),"
              " the world is built straight from this frame's pose with zero velocities. The headless entry"
              " only: the interactive entry writes the one frame this session stands on, so it refuses --start"
              " by name instead of ignoring it",
              "", "", false, kOnTheHeadlessWay, ParamType::Integer},
             {"end",
              "last frame to write (default: the motion's last key). The headless entry only: the interactive"
              " entry writes the one frame this session stands on, so it refuses --end by name instead of"
              " ignoring it",
              "", "", false, kOnTheHeadlessWay, ParamType::Integer},
             {"output",
              "output file (JSONL for --format json, CSV for --format csv). Both entries write it: the headless"
              " entry writes every frame of the run, the interactive entry writes the frame this session"
              " stands on",
              "", "", true, kOnTheSessionWay | kOnTheHeadlessWay, ParamType::Text},
             {"format",
              "json (the shape the interactive entry writes) or csv (the command line's other shape; any other"
              " value is refused by name on the interactive entry)",
              "json,csv", "json", false, kOnTheSessionWay | kOnTheHeadlessWay, ParamType::Text},
             {"profile",
              "physics profile name or path; with it the rigid bodies and joints are advanced and the physics"
              " bones are written back, without it the model is evaluated with FK/IK only. The headless entry"
              " only: the interactive entry advances the physics this session has, so it refuses --profile by"
              " name instead of ignoring it",
              "", "", false, kOnTheHeadlessWay, ParamType::Text},
             {"substeps",
              "physics substeps per frame (default: the profile's own default -- the substep count is the"
              " physical discretisation, so every entry point has to take the same one from the same profile);"
              " needs a physics profile, and the value must be one that profile allows. The headless entry"
              " only: the interactive entry takes its discretisation from the session, so it refuses --substeps"
              " by name instead of ignoring it",
              "", "", false, kOnTheHeadlessWay, ParamType::Integer},
             {"vertices",
              "optional: also dump per-frame skinned vertices as JSONL ({\"frame\":N,\"count\":V,\"v\":[[x,y,z],...]})."
              " The headless entry only: the interactive entry writes the bones of the one frame it stands on,"
              " not a vertex stream, so it refuses --vertices by name instead of ignoring it",
              "", "", false, kOnTheHeadlessWay, ParamType::Text},
         },
         "walk one model file through a motion and write every bone's world matrix for every frame (the"
         " headless entry), or write the bones of the frame this session stands on, computed by this session's"
         " own evaluator (the interactive entry):"
         " dump_bones(model, motion, start, end, output, format, profile, substeps, vertices)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, "", SessionDeclFaceKind::TwoWays},
        {"set_frame",
         {{"frame", "the frame to scrub to, as a whole number", "", "", true, kOnTheSessionWay,
           ParamType::Integer}},
         "scrub the session to a frame: set_frame(frame)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"select_bone", {
             {"index", "the bone index to select, as a whole number (0 is the first bone in the model)", "", "",
              true, kOnTheSessionWay, ParamType::Integer},
         },
         "select a bone by index: select_bone(index)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"select_model", {}, "select the model itself (no bone)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"edit_pose", {
             {"component", "which pose component of the selected bone to set", pose_components, "", true,
              kOnTheSessionWay, ParamType::Text},
             {"value", "the new value of that component, as a decimal number", "", "", true, kOnTheSessionWay,
              ParamType::Number},
         },
         "set one pose component of the selected bone: edit_pose(component, value)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"keypose", {
             {"bone", "the bone name to write the key on, or None for the bone selected in the session", "", "",
              true, kOnTheSessionWay, ParamType::Text},
             {"frame", "the frame to write the key at, as a whole number", "", "", true, kOnTheSessionWay,
              ParamType::Integer},
         },
         "write the pose at a frame as a key: keypose(bone, frame)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"undo", {}, "undo one step of the session undo stack",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        {"redo", {}, "redo one step of the session undo stack",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        //   下面两条答的是**眼前那个窗口**：没有真窗口就是具名拒绝（离屏那个空壳不算，这一条是个
        //   动态事实，见 SessionDeclContext::Window）。
        {"window", {}, "what the window in front of this session shows; refused by name when there is none",
         SessionDeclKind::Action, SessionDeclContext::Window,
         SessionDeclRequirement::NeedsHostCapability, false, ""},
        {"screenshot",
         {{"path", "where to write the PNG of the whole window", "", "", true, kOnTheSessionWay,
           ParamType::Text}},
         "write the whole window in front of this session as a PNG: screenshot(path)",
         SessionDeclKind::Action, SessionDeclContext::Window,
         SessionDeclRequirement::NeedsHostCapability, false, ""},
        {"set_preview",
         {{"name", "which preview this session is in: export (bit-for-bit "
                   "reproducible, what delivery and criteria read) or real-time (the one "
                   "you look at, it keeps going and is not reproducible)",
           preview_names, "", true, kOnTheSessionWay, ParamType::Text}},
         "set which preview this session is in: set_preview(name)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        //   重置物理：人点菜单与 agent 发命令是同一处实现。它只在实时预览下做事 —— 导出预览下具名
        //   拒绝，所以这里不必再声明一个"什么时候可用"的格子。
        {"reset_physics", {},
         "discard the physics world's history and reseed it on the frame the session stands on, then carry on:"
         " the frame number does not move, the motion is untouched, and it is not an edit (no undo entry)."
         " It only does anything in the real-time preview: the export preview replays from the start frame on"
         " every read, so it has no history to discard there (reset_physics)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
        //   切会话的物理 profile：它**不是**取反，而是把会话按新 profile 重建（"窗口里看见的"与
        //   "导出的"永远是同一份）。它改的是会话自己那一格，所以它是一条会话语义的动作 —— 它的算
        //   子面就是名字本身（菜单上那一项与脚本说的是同一处实现）。
        {"toggle_physics", {},
         "switch the session's physics profile and REBUILD the session with it: on = the named profile"
         " (physics really steps), off = none (pure FK/IK); the profile the preview uses and the profile"
         " the export uses are therefore the same one. The cost stated plainly: a rebuild clears the undo"
         " stack and the selection and the cursor goes back to the start frame",
         SessionDeclKind::Action, SessionDeclContext::Session,
         SessionDeclRequirement::NeedsTheSession, false, ""},
    };
    return table;
}

const SessionDecl* find_session_decl(const std::string& name) {
    for (const SessionDecl& row : session_decls()) {
        if (row.name == name) return &row;
    }
    return nullptr;
}

//   「这一行要的那件事在哪一侧」：读的就是声明里那一格（唯一一处）。叫不出名字的那一行按"不要宿主
//   能力"答 —— 它本来就没有那一行，叫它的那一次由调用方自己按名字拒绝。
bool needs_the_host_capability(const SessionDecl* row) {
    return row != nullptr && row->requirement == SessionDeclRequirement::NeedsHostCapability;
}

}  // namespace mmdm
