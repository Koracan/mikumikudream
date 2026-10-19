#include "session/session_decls.h"

#include "session/session_rows.h"   // 每一行那两个实施格（跑什么 / 会不会被拒）

#include "eval/pose_components.h"        // 七个姿态分量名（唯一一份）：edit_pose 那一格的闭集就是它
#include "session/app_session.h"        // 面板那四格的名字
#include "session/editor_camera.h"      // editor_camera_gesture_names_text：move_camera 的闭集
#include "session/content_digest.h"     // 摘要算子的三个作用域（唯一一份）：digest 的 scope
#include "operators/registry.h"
#include "session/session_state.h"     // 两个预览名字（唯一一份）：set_preview 的闭集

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
    //   表里**没有**"这一行要不要宿主能力"那一列：这里收的每一行只碰会话，而那种能力（眼前那个
    //   真窗口）会话库根本看不见。要窗口的算子由界面层自己那份清单声明（见
    //   operators/interface_layer_operators.h）—— 于是"这一版程序有没有它"由链接说，不由一行声明说。
    static const std::string pose_components = pose_component_names_text(",");
    static const std::string preview_names =
        std::string(kPreviewExport) + "," + kPreviewRealTime;
    static const std::string digest_scopes = digest_scope_names_text(",");
    //   上下文那一格的用法与 keypose 的 "None" 同一个约定：None = 这一格没点名（用会话此刻那一份）。
    static const std::string digest_preview_names = preview_names + ",None";
    static const std::string gesture_names = gui::editor_camera_gesture_names_text(",");
    //   这一跑用哪个渲染器的闭集：两个名字的拼法住在渲染那一侧（cpu_render/renderer.h），这里只借它。
    static const std::string render_device_names = render_device_names_text(",");
    static const std::string panel_names = gui::app_panel_names_text(",");
    static const std::vector<SessionDecl> table = {
        //   四条点名读数各一条算子：名字就是这一行的 name —— "点名"就是点这条算子的名字，不给算子
        //   结果加"可选块"那一维。名字住在**这一列**（注册、上下文规则里的具名拒绝与机读出口都从同一张
        //   表长出来），所以"有哪几条读数"没有第二份名单。读状态那一条的上下文是 None：它答的是
        //   那份会话状态文档本身，不必先有一个现成的会话（"还没有会话"也在那份文档里）。
        {"state", {}, "the live state of this session, read now (not a cached copy)",
         SessionDeclKind::NamedReading, SessionDeclContext::None, false, "", SessionDeclFaceKind::Interactive, gui::kStateRow},
        //   这一行的 doc 说的是那一格计数交出来的东西：会话自己那本账，真的动了会话的动作各一行
        //   （拒绝与"没碰会话的那些"不在里面）。它没有算子面 —— 为什么，就写在 face_note 那一格。
        {"log", {}, "the session's own account so far, one line per action that really acted on it",
         SessionDeclKind::Count, SessionDeclContext::None, false, kCountFaceNote, SessionDeclFaceKind::Interactive, gui::kLogRow},
        {"evidence", {},
         "the product this session's motion encodes to right now, produced because this request names it:"
         " its byte count and the sha256 of those bytes (the edit data's own content digest is a separate"
         " named request: digest)",
         SessionDeclKind::NamedReading, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kEvidenceRow},
        {"appearance", {},
         "the batch of bytes the viewport would upload right now, assembled because this request names"
         " it: the assembly's identity, the frame it is for, and its vertex and index counts",
         SessionDeclKind::NamedReading, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kAppearanceRow},
        //   摘要那一条：作用域是**闭集**，另外三格是**钉子** —— 点名了就必须与会话说的一致，对不上
        //   具名拒绝；没点名（None）就用会话此刻那一份。
        {"digest", {
             {"scope", "which bytes of this session to digest (the content digest = sha256, 64 hex digits)"
                       " - the same three scopes the content_digest operator declares",
              digest_scopes, "", true, kWayInvoke, ParamType::Text},
             {"frame", "the frame this digest is about, as a whole number, or None for the frame this"
                       " session stands on (a frame the session does not stand on is refused by name)", "", "",
              true, kWayInvoke, ParamType::Integer},
             {"start_frame", "the start frame this digest is about, as a whole number, or None for this"
                             " session's own start frame (a different one is refused by name)", "", "", true,
              kWayInvoke, ParamType::Integer},
             {"preview", "the preview this digest is about, or None for the preview this session is in"
                         " (the other one is refused by name)", digest_preview_names, "", true,
              kWayInvoke, ParamType::Text},
         },
         "the content digest (sha256) of the bytes of one scope of this session, computed by the"
         " content_digest operator because this request names it: digest(scope, frame, start_frame,"
         " preview)",
         SessionDeclKind::NamedReading, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kDigestRow},
        //   下面那四条**造**一个会话：所以"还没有会话"不是它们的拒绝理由（那是静默拒绝 —— 新建工程
        //   之后当然还没有会话）。它们也不需要现成的会话，只要在一个交互上下文里。
        {"new_project", {}, "clear the session, the undo stack and the selection",
         SessionDeclKind::Action, SessionDeclContext::None,
         true, "", SessionDeclFaceKind::Interactive, gui::kNewProjectRow},
        {"open_model",
         {{"path", "the PMX file to open as the session model", "", "", true, kWayInvoke, ParamType::Text}},
         "open a PMX as the session model: open_model(path)",
         SessionDeclKind::Action, SessionDeclContext::None,
         true, "", SessionDeclFaceKind::Interactive, gui::kOpenModelRow},
        {"open_motion",
         {{"path", "the VMD file to load into the session", "", "", true, kWayInvoke, ParamType::Text}},
         "load a VMD into the session: open_motion(path)",
         SessionDeclKind::Action, SessionDeclContext::None,
         true, "", SessionDeclFaceKind::Interactive, gui::kOpenMotionRow},
        {"open_project",
         {{"path", "the project file to open as the session", "", "", true, kWayInvoke, ParamType::Text}},
         "open a project file as the session: open_project(path)",
         SessionDeclKind::Action, SessionDeclContext::None,
         true, "", SessionDeclFaceKind::Interactive, gui::kOpenProjectRow},
        {"save_project",
         {{"path", "where to write the project file", "", "", true, kWayInvoke, ParamType::Text}},
         "write the session to a project file: save_project(path)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kSaveProjectRow},
        {"export_baked_vmd",
         {{"path", "where to write the baked VMD", "", "", true, kWayInvoke, ParamType::Text}},
         "bake the session motion and write it as a VMD: export_baked_vmd(path)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kExportBakedVmdRow},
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
              "", "", false, kWayExecute | kAsAPinOnTheSessionWay, ParamType::Text},
             {"motion",
              "VMD motion file to read (optional; without it the model stays at its rest pose). The headless"
              " entry only: the interactive entry writes the frame this session stands on, so it refuses"
              " --motion by name instead of ignoring it",
              "", "", false, kWayExecute, ParamType::Text},
             {"start",
              "first frame to simulate from (default 0): the physics world is seeded for this frame and this"
              " frame then advances its substeps like every other visible frame, so it means start simulating"
              " here, not clip out a range -- to clip, evaluate 0..end and cut afterwards. How it is seeded"
              " depends on the pre-roll: with the pre-roll on, the world is seeded at the modeling rest pose,"
              " eased to this frame's animated pose and held for the profile's hold steps; with it off (0,0),"
              " the world is built straight from this frame's pose with zero velocities. The headless entry"
              " only: the interactive entry writes the one frame this session stands on, so it refuses --start"
              " by name instead of ignoring it",
              "", "", false, kWayExecute, ParamType::Integer},
             {"end",
              "last frame to write (default: the motion's last key). The headless entry only: the interactive"
              " entry writes the one frame this session stands on, so it refuses --end by name instead of"
              " ignoring it",
              "", "", false, kWayExecute, ParamType::Integer},
             {"output",
              "output file (JSONL for --format json, CSV for --format csv). Both entries write it: the headless"
              " entry writes every frame of the run, the interactive entry writes the frame this session"
              " stands on",
              "", "", true, kWayInvoke | kWayExecute, ParamType::Text},
             {"format",
              "json (the shape the interactive entry writes) or csv (the command line's other shape; any other"
              " value is refused by name on the interactive entry)",
              "json,csv", "json", false, kWayInvoke | kWayExecute, ParamType::Text},
             {"profile",
              "physics profile name or path; with it the rigid bodies and joints are advanced and the physics"
              " bones are written back, without it the model is evaluated with FK/IK only. The headless entry"
              " only: the interactive entry advances the physics this session has, so it refuses --profile by"
              " name instead of ignoring it",
              "", "", false, kWayExecute, ParamType::Text},
             {"substeps",
              "physics substeps per frame (default: the profile's own default -- the substep count is the"
              " physical discretisation, so every entry point has to take the same one from the same profile);"
              " needs a physics profile, and the value must be one that profile allows. The headless entry"
              " only: the interactive entry takes its discretisation from the session, so it refuses --substeps"
              " by name instead of ignoring it",
              "", "", false, kWayExecute, ParamType::Integer},
             {"vertices",
              "optional: also dump per-frame skinned vertices as JSONL ({\"frame\":N,\"count\":V,\"v\":[[x,y,z],...]})."
              " The headless entry only: the interactive entry writes the bones of the one frame it stands on,"
              " not a vertex stream, so it refuses --vertices by name instead of ignoring it",
              "", "", false, kWayExecute, ParamType::Text},
         },
         "walk one model file through a motion and write every bone's world matrix for every frame (the"
         " headless entry), or write the bones of the frame this session stands on, computed by this session's"
         " own evaluator (the interactive entry):"
         " dump_bones(model, motion, start, end, output, format, profile, substeps, vertices)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::TwoWays, gui::kDumpBonesRow},
        {"set_frame",
         {{"frame", "the frame to scrub to, as a whole number", "", "", true, kWayInvoke,
           ParamType::Integer}},
         "scrub the session to a frame: set_frame(frame)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kSetFrameRow},
        {"select_bone", {
             {"index", "the bone index to select, as a whole number (0 is the first bone in the model)", "", "",
              true, kWayInvoke, ParamType::Integer},
         },
         "select a bone by index: select_bone(index)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kSelectBoneRow},
        //   视口里点一下：用户点的那一下与脚本说"点这个像素"说的是同一条算子（窗口那条逐 op 的路读
        //   的就是这一行）。两格像素都是必填的**数**，所以它和 set_frame 那一档同形：需要一份现成的
        //   会话，参数缺一格或不是数由框架那一句拒绝。
        {"pick", {
             {"x", "the x coordinate of the viewport pixel to click, in the viewport widget's own pixels"
                   " (origin at the top left, the same pair the click itself reports)", "", "", true,
              kWayInvoke, ParamType::Number},
             {"y", "the y coordinate of the viewport pixel to click, in the viewport widget's own pixels"
                   " (origin at the top left, y downwards, the same pair the click itself reports)", "",
              "", true, kWayInvoke, ParamType::Number},
         },
         "click one viewport pixel: the bone under it becomes the selection, and a click that hits no"
         " bone clears the selection: pick(x, y)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kPickRow},
        {"select_model", {}, "select the model itself (no bone)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kSelectModelRow},
        {"edit_pose", {
             {"component", "which pose component of the selected bone to set", pose_components, "", true,
              kWayInvoke, ParamType::Text},
             {"value", "the new value of that component, as a decimal number", "", "", true, kWayInvoke,
              ParamType::Number},
         },
         "set one pose component of the selected bone: edit_pose(component, value)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kEditPoseRow},
        {"keypose", {
             {"bone", "the bone name to write the key on, or None for the bone selected in the session", "", "",
              true, kWayInvoke, ParamType::Text},
             {"frame", "the frame to write the key at, as a whole number", "", "", true, kWayInvoke,
              ParamType::Integer},
         },
         "write the pose at a frame as a key: keypose(bone, frame)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kKeyposeRow},
        {"undo", {}, "undo one step of the session undo stack",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kUndoRow},
        {"redo", {}, "redo one step of the session undo stack",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kRedoRow},
        {"set_preview",
         {{"name", "which preview this session is in: export (bit-for-bit "
                   "reproducible, what delivery and criteria read) or real-time (the one "
                   "you look at, it keeps going and is not reproducible)",
           preview_names, "", true, kWayInvoke, ParamType::Text}},
         "set which preview this session is in: set_preview(name)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kSetPreviewRow},
        //   这一跑用哪个渲染器：闭集两个名字，兑现不了的值当场具名拒绝。它改会话自己那一格，
        //   不是编辑数据（不进撤销栈、不动存盘点、不跟工程文件走）。
        {"set_render_device",
         {{"device", "the renderer this session draws its frames with, one of the values cell (cpu or"
                     " gpu); a name this build of the program does not carry, or cannot bring up right"
                     " now, is refused by name",
           render_device_names, "", true, kWayInvoke, ParamType::Text}},
         "choose the renderer this session draws its frames with: set_render_device(device). It is not"
         " an edit (no undo-stack entry, no dirty flag) and it does not travel with the project file",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kSetRenderDeviceRow},
        //   重置物理：人点菜单与 agent 发命令是同一处实现。它只在实时预览下做事 —— 导出预览下具名
        //   拒绝，所以这里不必再声明一个"什么时候可用"的格子。
        {"reset_physics", {},
         "discard the physics world's history and reseed it on the frame the session stands on, then carry on:"
         " the frame number does not move, the motion is untouched, and it is not an edit (no undo entry)."
         " It only does anything in the real-time preview: the export preview replays from the start frame on"
         " every read, so it has no history to discard there (reset_physics)",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kResetPhysicsRow},
        //   切会话的物理 profile：它**不是**取反，而是把会话按新 profile 重建（"窗口里看见的"与
        //   "导出的"永远是同一份）。它改的是会话自己那一格，所以它是一条会话语义的动作 —— 它的算
        //   子面就是名字本身（菜单上那一项与脚本说的是同一处实现）。
        {"toggle_physics", {},
         "switch the session's physics profile and REBUILD the session with it: on = the named profile"
         " (physics really steps), off = none (pure FK/IK); the profile the preview uses and the profile"
         " the export uses are therefore the same one. The cost stated plainly: a rebuild clears the undo"
         " stack and the selection and the cursor goes back to the start frame",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kTogglePhysicsRow},
        {"move_camera", {
             {"gesture", "which navigation this is (the values cell lists the four); the pixel delta"
                         " belongs to orbit and to pan, the wheel notches belong to zoom, and align takes"
                         " neither of them",
              gesture_names, "", true, kWayInvoke, ParamType::Text},
             {"dx", "the horizontal pixel delta of an orbit or a pan (those two gestures only: it is"
                    " refused by name for zoom and for align)", "", "", false, kWayInvoke, ParamType::Number},
             {"dy", "the vertical pixel delta of an orbit or a pan (those two gestures only: it is refused"
                    " by name for zoom and for align)", "", "", false, kWayInvoke, ParamType::Number},
             {"steps", "the wheel notch count of a zoom (that gesture only, and it may be negative: down"
                       " scrolled = further away; it is refused by name for orbit, pan and align)",
              "", "", false, kWayInvoke, ParamType::Integer},
         },
         "move the editor camera by one navigation and say what it did: move_camera(gesture, dx, dy,"
         " steps). It changes a way of looking, not the edit data: not one entry of the undo stack, not"
         " one byte of the project file",
         SessionDeclKind::Action, SessionDeclContext::Session,
         false, "", SessionDeclFaceKind::Interactive, gui::kMoveCameraRow},
        {"toggle_panel", {
             {"panel", "which panel to show or hide (the values cell lists the four cells a panel can be)",
              panel_names, "", true, kWayInvoke, ParamType::Text},
         },
         "show that panel if it is hidden and hide it if it is shown: toggle_panel(panel). It changes a way"
         " of looking, not the edit data: not one entry of the undo stack, not one byte of the project file",
         SessionDeclKind::Action, SessionDeclContext::None,
         false, "", SessionDeclFaceKind::Interactive, gui::kTogglePanelRow},
    };
    return table;
}

const SessionDecl* find_session_decl(const std::string& name) {
    for (const SessionDecl& row : session_decls()) {
        if (row.name == name) return &row;
    }
    return nullptr;
}

}  // namespace mmdm
