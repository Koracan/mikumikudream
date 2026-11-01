#include "session/session_decls.h"

#include "session/session_rows.h"

#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "session/app_session.h"
#include "session/content_digest.h"
#include "session/editor_camera.h"
#include "operators/registry.h"
#include "session/session_state.h"

namespace mmdm {
namespace {

const char *const kCountFaceNote =
    "the count of this session's own account: it has no reader on the script side (only that one number),"
    " so it never becomes an operator";

}

const std::vector<SessionDecl> &session_decls() {
    static const std::string pose_components = pose_component_names_text(",");
    static const std::string preview_names = std::string(kPreviewExport) + "," + kPreviewRealTime;
    static const std::string digest_scopes = digest_scope_names_text(",");
    static const std::string digest_preview_names = preview_names + ",None";
    static const std::string gesture_names = gui::editor_camera_gesture_names_text(",");
    //   这一跑用哪个渲染器的闭集：两个名字的拼法住在渲染那一侧（cpu_render/renderer.h），这里只借它。
    static const std::string render_device_names = render_device_names_text(",");
    //   追加一份模型那两行（导入 / 追加）共用的参数表：一个文件路径，两条入口读同一份。
    static const std::vector<SessionDeclParam> the_model_file = {
        {"path", "the PMX file this entry opens", "", "", true, kWayInvoke, ParamType::Text},
    };
    //   点名那一格的写法只有一处：没写这一格就是当前模型，写了名字就按身份（#3）认，认不出按名拒绝。
    static const std::string the_model_named =
        "which model this call is about, by the identity the readings report (#3); left out (or None) means the"
        " model this session is on. A position is not an identity, and a name no model of this scene carries is"
        " refused by name";
    static const std::string panel_names = gui::app_panel_names_text(",");
    static const std::vector<SessionDecl> table = {
        {"state",
         {},
         "the live state of this session, read now (not a cached copy)",
         SessionDeclKind::NamedReading,
         SessionDeclContext::None,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kStateRow},
        {"log",
         {},
         "the session's own account so far, one line per action that really acted on it",
         SessionDeclKind::Count,
         SessionDeclContext::None,
         false,
         kCountFaceNote,
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kLogRow},
        {"evidence",
         {{"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text}},
         "the product the motion of the model this call names encodes to right now, named by this request: which"
         " model it is (index, identity, name, bones), its byte count, the sha256 of those bytes, and how many bone"
         " / morph / camera keys are in them (a model's product carries no camera key: the scene's track is the"
         " scene's). One version of that motion is encoded once: a version this session has already handed over is"
         " answered without encoding it again. Left out (or None) means the current model (the edit data's own"
         " content digest is a separate named request: digest)",
         SessionDeclKind::NamedReading,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kEvidenceRow},
        {"appearance",
         {},
         "the batch of bytes the viewport would upload right now, assembled because this request names"
         " it: the assembly's identity, the frame it is for, and its vertex and index counts",
         SessionDeclKind::NamedReading,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kAppearanceRow},
        {"model_usage",
         {},
         "what rebuilding each model of this scene cost so far, read now: the state it was built with and the"
         " sampler bound to its motion, one row per model in scene order, with the two batch sums of those rows. The"
         " rows are the evaluator's own account, the same ones the timeline report writes into its model_usage"
         " block; the skin path's count is the assembly's own reading (appearance), not this one's: model_usage()",
         SessionDeclKind::NamedReading,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kModelUsageRow},
        {"digest",
         {
             {"scope",
              "which bytes of this session to digest (the content digest = sha256, 64 hex digits)"
              " - the same three scopes the content_digest operator declares",
              digest_scopes, "", true, kWayInvoke, ParamType::Text},
             {"frame",
              "the frame this digest is about, as a whole number, or None for the frame this"
              " session stands on (a frame the session does not stand on is refused by name)",
              "", "", true, kWayInvoke, ParamType::Integer},
             {"start_frame",
              "the start frame this digest is about, as a whole number, or None for this"
              " session's own start frame (a different one is refused by name)",
              "", "", true, kWayInvoke, ParamType::Integer},
             {"preview",
              "the preview this digest is about, or None for the preview this session is in"
              " (the other one is refused by name)",
              digest_preview_names, "", true, kWayInvoke, ParamType::Text},
         },
         "the content digest (sha256) of the bytes of one scope of this session, computed by the"
         " content_digest operator because this request names it: digest(scope, frame, start_frame,"
         " preview)",
         SessionDeclKind::NamedReading,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kDigestRow},
        {"ik_graph",
         {{"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text}},
         "the constraint graph this session holds right now, read now: how many constraints it has, how many of"
         " them came from the model's own PMX IK, how many were generated from controllers, how many frames this"
         " motion drives through one of the graph's controllers, and where this session got the graph from"
         " (none / model / project / file / controller)",
         SessionDeclKind::NamedReading,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kIkGraphRow},
        {"controller_value",
         {
             {"name",
              "the controller name to ask about: a bone's own name, or the name of a controller the motion holds."
              " An empty name (or None) is answered as missing - nothing answers to a name nobody named",
              "", "", true, kWayInvoke, ParamType::Text},
             {"frame",
              "the frame this answer is about, as a whole number, or None for the frame this session stands on", "", "",
              true, kWayInvoke, ParamType::Integer},
             {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text},
         },
         "what a name is and where its value lives, read now: bone / controller / missing, whether this frame"
         " carries that controller's own key, the value this frame (for a controller: the offset from its captured"
         " rest, in the parent bone's space; for a bone: the bone key's translation), its rotation, the parent bone"
         " the captured position lives in, the rest itself, whether the name is a bone that also carries a"
         " controller track (two sources - the bone key is the one read), and whether this motion has any key at"
         " all (a controller key counts): controller_value(name, frame, model)",
         SessionDeclKind::NamedReading,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kControllerValueRow},
        {"new_project",
         {},
         "clear the session, the undo stack and the selection",
         SessionDeclKind::Action,
         SessionDeclContext::None,
         true,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kNewProjectRow},
        {"build_ik_graph",
         {{"force",
           "on = replace, as part of this action, a graph this session holds that is not the one this derivation"
           " produces (the user has changed it); off = the default: that graph is refused by name and nothing is"
           " written",
           "on,off", "", false, kWayInvoke, ParamType::Switch},
          {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text}},
         "derive this session's IK constraint graph from the named model's own PMX IK: every bone with an"
         " enabled IK becomes exactly one constraint, and one undo step puts back what the session held before"
         " (graph and source together): build_ik_graph(force, model). It says where the graph comes from; it says"
         " nothing about whether the solver's order matches MikuMikuDance's. It is internal: this one fills the"
         " session, the menu row that derives a graph is build_controllers, and the entry that writes a whole"
         " graph file is ik_graph_from_model",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Internal,
         gui::kBuildIkGraphRow},
        {"build_controllers",
         {{"force",
           "on = replace, as part of this action, a graph this session holds that is not the one this action"
           " produces (and a controller track captured somewhere else); off = the default: both are refused by name"
           " and nothing is written",
           "on,off", "", false, kWayInvoke, ParamType::Switch},
          {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text}},
         "build IK controllers for this model's arms: the MMD standard bone names and the hierarchy say which chain"
         " is there (the wrist is the end, the elbow is its middle, a twist bone stays out of the chain and the"
         " shoulder is outside it), left and right are derived from the names, and one constraint (source=controller)"
         " with a target controller and a pole vector controller is synthesized per chain. Both controllers capture"
         " the position they were generated at in the chain root's parent bone space, and no key is written. Chains"
         " the model's own IK already covers are left alone; a model whose arm bones cannot be recognized is refused"
         " by name, and a controller name that is also a bone's name is refused rather than renamed. One undo step"
         " puts back the graph and the controller tracks: build_controllers(force, model)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kBuildControllersRow},
        {"collapse_controllers",
         {{"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text}},
         "collapse every controller this session's constraint graph drives into plain FK, in ONE transaction: at"
         " each frame where one of the graph's controllers carries a key, the goal is read from the controller's own"
         " value (a controller goal: the value and the place it was captured in, resolved to the world; a bone goal:"
         " that bone's world position; a point goal: its own point), a pole controller becomes the solver's pole, the"
         " chain links get the rotation the solver answers for, and the controller keys of the folded frames are"
         " dropped. A frame where the model's own IK is switched off is left alone (that IK drives nothing there)."
         " Idempotent: collapsing twice is collapsing once, byte for byte. One undo step puts the bone keys and the"
         " controller keys back together: collapse_controllers(model)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kCollapseControllersRow},
        {"add_model", the_model_file,
         "append one PMX to the scene and make it the current model: an empty project (0 model instances) gains"
         " its first model through this same door, and that one is the current model too - nothing is removed,"
         " reordered or swapped (models are only ever appended), and one undo step takes the added model back"
         " out: add_model(path)",
         SessionDeclKind::Action, SessionDeclContext::Session, false, "", SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible, gui::kAddModelRow},
        {"move_model",
         {
             {"identity",
              "the model to move, by the identity the readings report (#3): a position is not an identity, so a"
              " number without the #, or one no model of this scene carries, is refused by name",
              "", "", true, kWayInvoke, ParamType::Text},
             {"to",
              "the position in the scene's order that model moves to, as a whole number (0 is the first); a"
              " position this scene does not have, and the one the model already stands on, are refused by name",
              "", "", true, kWayInvoke, ParamType::Integer},
         },
         "move one model instance to another position in the scene's order: the order is edit data, so one call is"
         " one gesture = one undo entry, the order is what the project file saves, and undo puts it back. Nothing"
         " but the order moves: every model keeps its own identity, its own motion, its own transform and its own"
         " constraint graph, and the current model stays the model it was - an instance, not a position - even when"
         " it is the one that moved. A swap is this same operator: two neighbouring models swap in ONE call (from"
         " either side of the pair, with one order and one document), two models far apart swap in two calls. The"
         " assembly and the physics world are built in this order, so a new order is a new world:"
         " move_model(identity, to)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kMoveModelRow},
        {"open_motion",
         {{"path",
           "the VMD whose bone and morph keys land on the model this scene is on; the camera keys it carries are"
           " left out, and the answer names how many",
           "", "", true, kWayInvoke, ParamType::Text}},
         "load a VMD's bone and morph keys into the current model: the models around it keep their own motions,"
         " and the camera keys the file carries are left out and counted (a camera track belongs to the scene and"
         " has its own door, open_camera): open_motion(path)",
         SessionDeclKind::Action,
         SessionDeclContext::None,
         true,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kOpenMotionRow},
        {"open_camera",
         {{"path",
           "the VMD whose camera track this scene takes; the file's bone and morph keys are left out, and the"
           " answer names how many of each",
           "", "", true, kWayInvoke, ParamType::Text}},
         "open the camera track of a VMD as this scene's camera track: the keys land on the SCENE, which is what"
         " the viewport and the pick sample, so this works in a scene that holds no model at all and not one key of"
         " any model is touched. A scene has one camera track, so this one replaces the track that was there (the"
         " answer names the frames it now covers). A file that also carries bone and morph keys drops them and the"
         " answer names how many - the door for those is open_motion. One call is one load, not an edit: no undo"
         " entry is written: open_camera(path)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kOpenCameraRow},
        {"open_project",
         {{"path", "the project file to open as the session", "", "", true, kWayInvoke, ParamType::Text}},
         "open a project file as the session: open_project(path)",
         SessionDeclKind::Action,
         SessionDeclContext::None,
         true,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kOpenProjectRow},
        {"save_project",
         {{"path", "where to write the project file", "", "", true, kWayInvoke, ParamType::Text}},
         "write the session to a project file: save_project(path)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSaveProjectRow},
        {"export_baked_vmd",
         {{"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text},
          {"path", "where to write the baked VMD", "", "", true, kWayInvoke, ParamType::Text}},
         "bake the motion of the model this call names and write it as a VMD: the product carries that model's bones"
         " and shapes and no camera key at all (the scene's camera track has its own door, export_camera). Left out"
         " (or None) means the current model: export_baked_vmd(model, path)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kExportBakedVmdRow},
        {"export_camera",
         {{"path", "where to write the scene's camera track as a VMD", "", "", true, kWayInvoke, ParamType::Text}},
         "export the scene's camera track as a VMD whose keys are camera keys only (0 bone keys, 0 morph keys): a"
         " camera track belongs to the SCENE and not to a model, so this names no model and works in a scene that"
         " holds none. A model's own product is export_baked_vmd's business: export_camera(path)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kExportCameraRow},
        {"dump_bones",
         {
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
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::TwoWays,
         OperatorVisibility::Visible,
         gui::kDumpBonesRow},
        {"set_frame",
         {{"frame", "the frame to scrub to, as a whole number", "", "", true, kWayInvoke, ParamType::Integer}},
         "scrub the session to a frame: set_frame(frame)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSetFrameRow},
        {"select_bone",
         {
             {"index", "the bone index to select, as a whole number (0 is the first bone in the model)", "", "", true,
              kWayInvoke, ParamType::Integer},
             {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text},
         },
         "select a bone by index: select_bone(index, model)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSelectBoneRow},
        {"pick",
         {
             {"x",
              "the x coordinate of the viewport pixel to click, in the viewport widget's own pixels"
              " (origin at the top left, the same pair the click itself reports)",
              "", "", true, kWayInvoke, ParamType::Number},
             {"y",
              "the y coordinate of the viewport pixel to click, in the viewport widget's own pixels"
              " (origin at the top left, y downwards, the same pair the click itself reports)",
              "", "", true, kWayInvoke, ParamType::Number},
         },
         "click one viewport pixel: the bone under it becomes the selection, and a click that hits no"
         " bone clears the selection: pick(x, y)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kPickRow},
        {"select_model",
         {},
         "select the model itself (no bone)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSelectModelRow},
        {"delete_model",
         {{"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text}},
         "take exactly ONE model instance out of the scene, together with its motion, its morph weights, its own"
         " constraint graph and its own segment of the project file: one gesture, one transaction, one undo entry."
         " The models after it move up by one index and keep their identity, their motion and their graph; the"
         " identity of the one that was taken out is RETIRED (the pool never hands it out again). When it was the"
         " current model, the current model becomes the instance that took its index (the one after it, or the"
         " previous one when the last was taken out); when no model is left the scene holds 0 models and there is"
         " no current model, which is a legal project (the session stands and the project saves and opens). The"
         " answer names the identity that was taken out, how many models remain and which one is current now:"
         " delete_model(model)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kDeleteModelRow},
        {"edit_pose",
         {
             {"component", "which pose component of the selected bone to set", pose_components, "", true, kWayInvoke,
              ParamType::Text},
             {"value", "the new value of that component, as a decimal number", "", "", true, kWayInvoke,
              ParamType::Number},
             {"phase",
              "commit (the default) writes the key and lands one undo entry; preview holds the number as the gesture"
              " override while the field is being typed (no key, no undo entry, no replay)",
              "commit,preview", "", false, kWayInvoke, ParamType::Text},
         },
         "set one pose component of the selected bone: edit_pose(component, value, phase)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kEditPoseRow},
        {"edit_morph",
         {
             {"morph", "the morph whose weight is held, by the name this model wrote down", "", "", true, kWayInvoke,
              ParamType::Text},
             {"weight", "the weight to hold, a decimal number in [0, 1]", "", "", true, kWayInvoke, ParamType::Number},
             {"phase",
              "preview (the default) holds the weight as the gesture candidate while the field is being typed (no"
              " key, no undo entry, no replay); commit writes it as this frame's morph key and lands one undo entry"
              " through the same write-back seam the Return uses",
              "preview,commit", "", false, kWayInvoke, ParamType::Text},
             {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text},
         },
         "hold one morph weight as the gesture candidate: edit_morph(morph, weight, phase, model). The picture is the one"
         " those keys make, and Return writes it into a morph key through motion_set_morph_key; with phase=commit"
         " the key is written by that same operator in one transaction",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kEditMorphRow},
        {"keypose",
         {
             {"bone", "the bone name to write the key on, or None for the bone selected in the session", "", "", true,
              kWayInvoke, ParamType::Text},
             {"frame", "the frame to write the key at, as a whole number", "", "", true, kWayInvoke,
              ParamType::Integer},
         },
         "write the pose at a frame as a key: keypose(bone, frame)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kKeyposeRow},
        {"set_controller_value",
         {
             {"name",
              "the controller (or the bone) whose value is written; a name this model and motion do not hold is"
              " refused by name - a write never creates a controller",
              "", "", true, kWayInvoke, ParamType::Text},
             {"frame", "the frame to write, as a whole number", "", "", true, kWayInvoke, ParamType::Integer},
             {"position",
              "x,y,z: the value relative to the captured rest position, in the parent bone's space (when the name"
              " is a bone: the bone key's translation, in MMD units). On an existing key only this part changes",
              "", "", false, kWayInvoke, ParamType::Numbers},
             {"rotation",
              "x,y,z,w quaternion in VMD order (relative to the captured rest rotation); a degenerate quaternion is"
              " refused. On an existing key only this part changes",
              "", "", false, kWayInvoke, ParamType::Numbers},
             {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text},
         },
         "write one frame of a controller's value: when the name is a bone of this model the value is that bone's"
         " key (one bone, one source - a same-named controller track is dropped), otherwise it is the controller's"
         " own key in its own track. A name that is neither is refused by name and nothing is written; the write"
         " point is not touched at all: set_controller_value(name, frame, position, rotation, model)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSetControllerValueRow},
        {"set_key_curve",
         {
             {"bone",
              "the bone whose key is rewritten, matched the way MMD matches it; a name this model does not carry is"
              " refused by name",
              "", "", true, kWayInvoke, ParamType::Text},
             {"frame",
              "the frame of the key whose curve is rewritten: this writer never creates a key, so a frame this bone"
              " has no key on is refused by name",
              "", "", true, kWayInvoke, ParamType::Integer},
             {"channel",
              "which of the key's four curves is written - one channel one curve, one per call (a key has no fifth"
              " curve, and camera keys / morph keys are not this entry's)",
              kBoneCurveChannelNames, "", true, kWayInvoke, ParamType::Text},
             {"curve",
              "the four whole numbers x1,y1,x2,y2 of that channel's bezier curve, each in 0..255 (20,20,107,107 is"
              " MMD's linear curve). Writing exactly the four numbers this key already carries is refused whole",
              "", "", true, kWayInvoke, ParamType::Numbers},
             {"model", the_model_named, "", "", false, kWayInvoke, ParamType::Text},
         },
         "rewrite ONE interpolation curve of ONE bone key that already exists: the four numbers of that channel,"
         " one channel at a time. The key drops the VMD interpolation block it was read with, so the export writes"
         " the canonical encoding of the curve (an untouched key keeps its own block and round-trips byte for"
         " byte); exactly one undo entry, and undo puts the whole recorded key back - its block included. While the"
         " resident playback beat runs the whole write is refused: set_key_curve(bone, frame, channel, curve, model)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSetKeyCurveRow},
        {"undo",
         {},
         "undo one step of the session undo stack",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kUndoRow},
        {"redo",
         {},
         "redo one step of the session undo stack",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kRedoRow},
        {"set_preview",
         {{"name",
           "which preview this session is in: export (bit-for-bit "
           "reproducible, what delivery and criteria read) or real-time (the one "
           "you look at, it keeps going and is not reproducible)",
           preview_names, "", true, kWayInvoke, ParamType::Text}},
         "set which preview this session is in: set_preview(name)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSetPreviewRow},
        //   这一跑用哪个渲染器：闭集两个名字，兑现不了的值当场具名拒绝。它改会话自己那一格，
        //   不是编辑数据（不进撤销栈、不动存盘点、不跟工程文件走）。
        {"set_render_device",
         {{"device",
           "the renderer this session draws its frames with, one of the values cell (cpu or"
           " gpu); a name this build of the program does not carry, or cannot bring up right"
           " now, is refused by name",
           render_device_names, "", true, kWayInvoke, ParamType::Text}},
         "choose the renderer this session draws its frames with: set_render_device(device). It is not"
         " an edit (no undo-stack entry, no dirty flag) and it does not travel with the project file",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSetRenderDeviceRow},
        {"reset_physics",
         {},
         "discard the physics world's history and reseed it on the frame the session stands on, then carry on:"
         " the frame number does not move, the motion is untouched, and it is not an edit (no undo entry)."
         " It only does anything in the real-time preview: the export preview replays from the start frame on"
         " every read, so it has no history to discard there (reset_physics)",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kResetPhysicsRow},
        {"toggle_physics",
         {},
         "switch the session's physics profile IN PLACE: on = the named profile (physics really steps), off ="
         " none (pure FK/IK); the profile the preview uses and the profile the export uses are therefore the same"
         " one. The cost stated plainly: nothing is rebuilt, so the models, their motions, their identities, the"
         " scene order, the undo stack, the selection and the cursor all stay exactly as they were",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kTogglePhysicsRow},
        {"move_camera",
         {
             {"gesture",
              "which navigation this is (the values cell lists the four); the pixel delta"
              " belongs to orbit and to pan, the wheel notches belong to zoom, and align takes"
              " neither of them",
              gesture_names, "", true, kWayInvoke, ParamType::Text},
             {"dx",
              "the horizontal pixel delta of an orbit or a pan (those two gestures only: it is"
              " refused by name for zoom and for align)",
              "", "", false, kWayInvoke, ParamType::Number},
             {"dy",
              "the vertical pixel delta of an orbit or a pan (those two gestures only: it is refused"
              " by name for zoom and for align)",
              "", "", false, kWayInvoke, ParamType::Number},
             {"steps",
              "the wheel notch count of a zoom (that gesture only, and it may be negative: down"
              " scrolled = further away; it is refused by name for orbit, pan and align)",
              "", "", false, kWayInvoke, ParamType::Integer},
         },
         "move the editor camera by one navigation and say what it did: move_camera(gesture, dx, dy,"
         " steps). It changes a way of looking, not the edit data: not one entry of the undo stack, not"
         " one byte of the project file",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kMoveCameraRow},
        {"toggle_panel",
         {
             {"panel", "which panel to show or hide (the values cell lists the four cells a panel can be)", panel_names,
              "", true, kWayInvoke, ParamType::Text},
         },
         "show that panel if it is hidden and hide it if it is shown: toggle_panel(panel). It changes a way"
         " of looking, not the edit data: not one entry of the undo stack, not one byte of the project file",
         SessionDeclKind::Action,
         SessionDeclContext::None,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kTogglePanelRow},
        {"render_display",
         {
             {"gizmo",
              "on = draw the handles over the selected bone, off = leave them out, and not naming"
              " it leaves the switch as it is; name at least one of the four",
              "", "", false, kWayInvoke, ParamType::Switch},
             {"grid",
              "on = draw the world grid, off = leave it out, and not naming it leaves the switch"
              " as it is; name at least one of the four",
              "", "", false, kWayInvoke, ParamType::Switch},
             {"axes",
              "on = draw the three world axes (red x, green y, blue z), off = leave them out, and"
              " not naming it leaves the switch as it is; name at least one of the four",
              "", "", false, kWayInvoke, ParamType::Switch},
             {"bones",
              "on = draw the selected model's bone overlay (one marker per bone - a circle for a bone"
              " that cannot translate, a square for one that can, both facing the camera - a line to"
              " each child and the IK bone's gap filled), off = leave that layer out (it is off unless"
              " somebody names it), and not naming it leaves the switch as it is; the gpu renderer draws"
              " it, the cpu renderer does not; name at least one of the four",
              "", "", false, kWayInvoke, ParamType::Switch},
         },
         "switch the four display switches - the handles over the selected bone, the world grid, the"
         " world axes and the bone overlay of the selected model (the gpu renderer draws that one) -"
         " which is what drawing a frame looks like and not what the edit data is:"
         " render_display(gizmo, grid, axes, bones), where naming none"
         " of them is refused. It changes a way of looking, not the edit data: not one entry of the undo"
         " stack, not one byte of the project file",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kRenderDisplayRow},
        {"select_row",
         {
             {"row",
              "the row to select, by the identity the row model gives it (bone:<bone index>, ik:<bone index>,"
              " model:0). A group, a morph or the camera row stands for no selection in this session and is"
              " refused by name",
              "", "", true, kWayInvoke, ParamType::Text},
             {"mode",
              "how this click changes the selection: replace clears the set and selects this one, add puts it into"
              " the set (the last one clicked becomes the main selection), remove takes it out. The default is"
              " replace",
              "replace,add,remove", "", false, kWayInvoke, ParamType::Text},
         },
         "select the bone or the model one row of the row model stands for: select_row(row, mode). The selection is"
         " a set of bones in the order they were clicked, and the last one is the main selection (the one the handle"
         " is drawn over and the properties panel shows). It is the session's own (no undo entry, not a byte of the"
         " project file); a row that stands for no selection is refused by name instead of clearing it",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSelectRowRow},
        {"select_key",
         {
             {"row",
              "the row the key belongs to, by the identity the row model gives it (bone:<bone index>,"
              " ik:<bone index>, morph:<index>, camera:0). The model row and the display-frame groups are"
              " aggregates: a diamond on them says 'this frame has keys' and is refused here",
              "", "", true, kWayInvoke, ParamType::Text},
             {"frame",
              "the frame the key stands on, as a whole number; the row has to have a key on exactly that frame", "", "",
              true, kWayInvoke, ParamType::Integer},
         },
         "select the one key that row holds at that frame and move the cursor to it: select_key(row, frame)."
         " The selected key is the session's own (no undo entry, not a byte of the project file), and it is what"
         " delete_key deletes - a click on a diamond in the time view is this same call",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kSelectKeyRow},
        {"delete_key",
         {},
         "delete the one key this session has selected (through motion_delete_key, the only key writer this"
         " layer has), as exactly ONE undo step: undo once puts that key back and touches no other key."
         " With no key selected, or with a morph / camera / ik key selected (that writer deletes bone keys"
         " only), it is refused by name and nothing is written",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kDeleteKeyRow},
        {"step_frame",
         {{"frames",
           "how many frames to move the cursor by, as a whole number (negative moves back); a step past either"
           " end is clamped to the first / last frame and says so, and zero is refused by name",
           "", "", true, kWayInvoke, ParamType::Integer}},
         "move the cursor by a relative number of frames: step_frame(frames). It clamps at the first and the last"
         " frame and brings the world to the frame it lands on; a frame the cache answers leaves the world where"
         " it stands, and the verdict says which of the two happened",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Visible,
         gui::kStepFrameRow},
        {"cancel_export",
         {},
         "ask the export that is running to stop: it stops at the next frame boundary, installs nothing (the file"
         " that was already there keeps its bytes) and the export's own verdict names where the cancel landed. With"
         " no export running there is nothing to cancel, and the call is refused by name",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Internal,
         gui::kCancelExportRow},
        {"discard_candidate_pose",
         {},
         "throw away the candidate pose a drag or a numeric field is holding: no key is written, the undo stack does"
         " not move, and the frame goes back to the pose the keys put there. With no candidate pose held it says so"
         " and changes nothing",
         SessionDeclKind::Action,
         SessionDeclContext::Session,
         false,
         "",
         SessionDeclFaceKind::Interactive,
         OperatorVisibility::Internal,
         gui::kDiscardCandidatePoseRow},
    };
    return table;
}

const SessionDecl *find_session_decl(const std::string &name) {
    for (const SessionDecl &row : session_decls()) {
        if (row.name == name)
            return &row;
    }
    return nullptr;
}

}
