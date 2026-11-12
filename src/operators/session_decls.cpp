#include "operators/session_decls.h"

#include "operators/session_rows.h"

#include "eval/camera_components.h"
#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "session/app_session.h"
#include "session/content_digest.h"
#include "core/editor_camera.h"
#include "operators/registry.h"
#include "session_next/session_state.h"

namespace mmdm {
namespace session {
namespace {

const char *const kCountFaceNote =
    "the count of this session's own account: it has no reader on the script side (only that one number),"
    " so it never becomes an operator";

}

const std::vector<SessionDecl> &session_decls() {
    static const std::string pose_components = pose_component_names_text(",");
    static const std::string camera_components = camera_component_names_text(",");
    static const std::string preview_names = std::string(kPreviewExport) + "," + kPreviewRealTime;
    static const std::string digest_scopes = digest_scope_names_text(",");
    static const std::string digest_preview_names = preview_names + ",None";
    static const std::string gesture_names = editor_camera_gesture_names_text(",");
    //   这一跑用哪个渲染器的闭集：两个名字的拼法住在渲染那一侧（cpu_render/renderer.h），这里只借它。
    static const std::string render_device_names = render_device_names_text(",");
    //   追加一份模型那两行（导入 / 追加）共用的参数表：一个文件路径，两条入口读同一份。
    static const std::vector<SessionDeclParam> the_model_file = {
        {"path", "the PMX file this entry opens", "", true, ParamType::Text},
    };
    //   点名那一格的写法只有一处：没写这一格就是当前模型，写了名字就按身份（#3）认，认不出按名拒绝。
    static const std::string the_model_named =
        "which model this call is about, by the identity the readings report (#3); left out (or None) means the"
        " model this session is on. A position is not an identity, and a name no model of this scene carries is"
        " refused by name";
    static const std::string panel_names = session::app_panel_names_text(",");
    static const std::vector<SessionDecl> table = {
        {"state",
         {},
         "the live state of this session, read now (not a cached copy)",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kStateRow,
         AnswerShape::State},
        {"log",
         {},
         "the session's own account so far, one line per action that really acted on it",
         SessionDeclKind::Count,
         /*writes=*/kWritesNothing,
         kCountFaceNote,
         OperatorVisibility::Visible,
         session::kLogRow},
        {"evidence",
         {{"model", the_model_named, "", false, ParamType::Text}},
         "the product the motion of the model this call names encodes to right now, named by this request: which"
         " model it is (index, identity, name, bones), its byte count, the sha256 of those bytes, and how many bone"
         " / morph / camera keys are in them (a model's product carries no camera key: the scene's track is the"
         " scene's). One version of that motion is encoded once: a version this session has already handed over is"
         " answered without encoding it again. Left out (or None) means the current model (the edit data's own"
         " content digest is a separate named request: digest)",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kEvidenceRow},
        {"appearance",
         {},
         "the picture in hand: the batch of bytes the last assembly handed over, with the frame and the"
         " camera it was assembled for and whether it is the session's current version. This reading assembles"
         " nothing; a caller that wants the session as it is now calls beat_viewport first",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kAppearanceRow},
        {"model_usage",
         {},
         "what rebuilding each model of this scene cost so far, read now: the state it was built with and the"
         " sampler bound to its motion, one row per model in scene order, with the two batch sums of those rows. The"
         " rows are the evaluator's own account, the same ones the timeline report writes into its model_usage"
         " block; the skin path's count is the assembly's own reading (appearance), not this one's: model_usage()",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kModelUsageRow},
        {"digest",
         {
             {"scope",
              "which bytes of this session to digest (the content digest = sha256, 64 hex digits)"
              " - the same three scopes the content_digest operator declares",
              digest_scopes, true, ParamType::Text},
             {"frame",
              "the frame this digest is about, as a whole number, or None for the frame this"
              " session stands on (a frame the session does not stand on is refused by name)",
              "", true, ParamType::Integer},
             {"start_frame",
              "the start frame this digest is about, as a whole number, or None for this"
              " session's own start frame (a different one is refused by name)",
              "", true, ParamType::Integer},
             {"preview",
              "the preview this digest is about, or None for the preview this session is in"
              " (the other one is refused by name)",
              digest_preview_names, true, ParamType::Text},
         },
         "the content digest (sha256) of the bytes of one scope of this session, computed by the"
         " content_digest operator because this request names it: digest(scope, frame, start_frame,"
         " preview)",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kDigestRow,
         AnswerShape::Digest},
        {"ik_graph",
         {{"model", the_model_named, "", false, ParamType::Text}},
         "the constraint graph this session holds right now, read now: how many constraints it has, how many of"
         " them came from the model's own PMX IK, how many were generated from controllers, how many frames this"
         " motion drives through one of the graph's controllers, and where this session got the graph from"
         " (none / model / project / file / controller)",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kIkGraphRow},
        {"controller_value",
         {
             {"name",
              "the controller name to ask about: a bone's own name, or the name of a controller the motion holds."
              " An empty name (or None) is answered as missing - nothing answers to a name nobody named",
              "", true, ParamType::Text},
             {"frame",
              "the frame this answer is about, as a whole number, or None for the frame this session stands on", "",
              true, ParamType::Integer},
             {"model", the_model_named, "", false, ParamType::Text},
         },
         "what a name is and where its value lives, read now: bone / controller / missing, whether this frame"
         " carries that controller's own key, the value this frame (for a controller: the offset from its captured"
         " rest, in the parent bone's space; for a bone: the bone key's translation), its rotation, the parent bone"
         " the captured position lives in, the rest itself, whether the name is a bone that also carries a"
         " controller track (two sources - the bone key is the one read), and whether this motion has any key at"
         " all (a controller key counts): controller_value(name, frame, model)",
         SessionDeclKind::NamedReading,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kControllerValueRow},
        {
            "new_project",
            {},
            "clear the session, the undo stack and the selection",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kNewProjectRow,
            AnswerShape::Text,
        },
        {
            "build_ik_graph",
            {{"force",
              "on = replace, as part of this action, a graph this session holds that is not the one this derivation"
              " produces (the user has changed it); off = the default: that graph is refused by name and nothing is"
              " written",
              "on,off", false, ParamType::Switch},
             {"model", the_model_named, "", false, ParamType::Text}},
            "derive this session's IK constraint graph from the named model's own PMX IK: every bone with an"
            " enabled IK becomes exactly one constraint, and one undo step puts back what the session held before"
            " (graph and source together): build_ik_graph(force, model). It says where the graph comes from; it says"
            " nothing about whether the solver's order matches MikuMikuDance's. It is internal: this one fills the"
            " session, the menu row that derives a graph is build_controllers, and the graph travels with the"
            " project (save_project)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Internal,
            session::kBuildIkGraphRow,
            AnswerShape::Text,
        },
        {
            "build_controllers",
            {{"force",
              "on = replace, as part of this action, a graph this session holds that is not the one this action"
              " produces (and a controller track captured somewhere else); off = the default: both are refused by name"
              " and nothing is written",
              "on,off", false, ParamType::Switch},
             {"model", the_model_named, "", false, ParamType::Text}},
            "build IK controllers for this model's arms: the MMD standard bone names and the hierarchy say which chain"
            " is there (the wrist is the end, the elbow is its middle, a twist bone stays out of the chain and the"
            " shoulder is outside it), left and right are derived from the names, and one constraint (source=controller)"
            " with a target controller and a pole vector controller is synthesized per chain. Both controllers capture"
            " the position they were generated at in the chain root's parent bone space, and no key is written. Chains"
            " the model's own IK already covers are left alone; a model whose arm bones cannot be recognized is refused"
            " by name, and a controller name that is also a bone's name is refused rather than renamed. One undo step"
            " puts back the graph and the controller tracks: build_controllers(force, model)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kBuildControllersRow,
            AnswerShape::Text,
        },
        {
            "collapse_controllers",
            {{"model", the_model_named, "", false, ParamType::Text}},
            "collapse every controller this session's constraint graph drives into plain FK, in ONE transaction: at"
            " each frame where one of the graph's controllers carries a key, the goal is read from the controller's own"
            " value (a controller goal: the value and the place it was captured in, resolved to the world; a bone goal:"
            " that bone's world position; a point goal: its own point), a pole controller becomes the solver's pole, the"
            " chain links get the rotation the solver answers for, and the controller keys of the folded frames are"
            " dropped. A frame where the model's own IK is switched off is left alone (that IK drives nothing there)."
            " Idempotent: collapsing twice is collapsing once, byte for byte. One undo step puts the bone keys and the"
            " controller keys back together: collapse_controllers(model)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kCollapseControllersRow,
            AnswerShape::Text,
        },
        {"add_model", the_model_file,
         "append one PMX to the scene and make it the current model: an empty project (0 model instances) gains"
         " its first model through this same door, and that one is the current model too - nothing is removed,"
         " reordered or swapped (models are only ever appended), and one undo step takes the added model back"
         " out: add_model(path)",
         SessionDeclKind::Action, /*writes=*/kWritesTheDocument, "", OperatorVisibility::Visible, session::kAddModelRow,
         AnswerShape::Text},
        {
            "move_model",
            {
                {"identity",
                 "the model to move, by the identity the readings report (#3): a position is not an identity, so a"
                 " number without the #, or one no model of this scene carries, is refused by name",
                 "", true, ParamType::Text},
                {"to",
                 "the position in the scene's order that model moves to, as a whole number (0 is the first); a"
                 " position this scene does not have, and the one the model already stands on, are refused by name",
                 "", true, ParamType::Integer},
            },
            "move one model instance to another position in the scene's order: the order is edit data, so one call is"
            " one undo entry, the order is what the project file saves, and undo puts it back. Nothing"
            " but the order moves: every model keeps its own identity, its own motion, its own transform and its own"
            " constraint graph, and the current model stays the model it was - an instance, not a position - even when"
            " it is the one that moved. A swap is this same operator: two neighbouring models swap in ONE call (from"
            " either side of the pair, with one order and one document), two models far apart swap in two calls. The"
            " assembly and the physics world are built in this order, so a new order is a new world:"
            " move_model(identity, to)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kMoveModelRow,
            AnswerShape::Text,
        },
        {
            "open_motion",
            {{"path",
              "the VMD whose bone and morph keys land on the model this scene is on; the camera keys it carries are"
              " left out, and the answer names how many",
              "", true, ParamType::Text}},
            "load a VMD's bone and morph keys into the current model: the models around it keep their own motions,"
            " and the camera keys the file carries are left out and counted (a camera track belongs to the scene and"
            " has its own door, open_camera). One call is one step: undo takes the load back and lands on the value"
            " the model carried before it: open_motion(path)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kOpenMotionRow,
            AnswerShape::Text,
        },
        {
            "open_camera",
            {{"path",
              "the VMD whose camera track this scene takes; the file's bone and morph keys are left out, and the"
              " answer names how many of each",
              "", true, ParamType::Text}},
            "open the camera track of a VMD as this scene's camera track: the keys land on the SCENE, which is what"
            " the viewport and the pick sample, so this works in a scene that holds no model at all and not one key of"
            " any model is touched. A scene has one camera track, so this one replaces the track that was there (the"
            " answer names the frames it now covers). A file that also carries bone and morph keys drops them and the"
            " answer names how many - the door for those is open_motion. One call is one step: undo puts back the"
            " camera track the value carried before it: open_camera(path)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kOpenCameraRow,
            AnswerShape::Text,
        },
        {
            "open_project",
            {{"path", "the project file to open as the session", "", true, ParamType::Text}},
            "open a project file as the session: open_project(path)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kOpenProjectRow,
            AnswerShape::Text,
        },
        {
            "save_project",
            {{"path", "where to write the project file", "", true, ParamType::Text}},
            "write the session to a project file: save_project(path)",
            SessionDeclKind::Action,
            /*writes=*/kWritesNothing,
            "",
            OperatorVisibility::Visible,
            session::kSaveProjectRow,
            AnswerShape::Text,
        },
        {"export_baked_vmd",
         {{"model", the_model_named, "", false, ParamType::Text},
          {"path", "where to write the baked VMD", "", true, ParamType::Text}},
         "bake the motion of the model this call names and write it as a VMD: the product carries that model's bones"
         " and shapes and no camera key at all (the scene's camera track has its own door, export_camera). Left out"
         " (or None) means the current model: export_baked_vmd(model, path)",
         SessionDeclKind::Action,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kExportBakedVmdRow},
        {"export_camera",
         {{"path", "where to write the scene's camera track as a VMD", "", true, ParamType::Text}},
         "export the scene's camera track as a VMD whose keys are camera keys only (0 bone keys, 0 morph keys): a"
         " camera track belongs to the SCENE and not to a model, so this names no model and works in a scene that"
         " holds none. A model's own product is export_baked_vmd's business: export_camera(path)",
         SessionDeclKind::Action,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kExportCameraRow},
        {"dump_bones",
         {
             {"model",
              "the model this session stands on, as a pin: it only accepts a value that is that model, and a"
              " value that is not is refused by name",
              "", false, ParamType::Text},
             {"output",
              "output file (JSONL): the bones of the frame this session stands on, written by this session's"
              " own evaluator",
              "", true, ParamType::Text},
             {"format", "json, the one shape this entry writes; any other value is refused by name", "json", false,
              ParamType::Text},
         },
         "write the bones of the frame this session stands on, computed by this session's own evaluator:"
         " dump_bones(model, output, format)",
         SessionDeclKind::Action,
         /*writes=*/kWritesNothing,
         "",
         OperatorVisibility::Visible,
         session::kDumpBonesRow},
        {
            "set_frame",
            {{"frame", "the frame to scrub to, as a whole number", "", true, ParamType::Integer}},
            "scrub the session to a frame: set_frame(frame)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kSetFrameRow,
            AnswerShape::Text,
        },
        {
            "select_bone",
            {
                {"index", "the bone index to select, as a whole number (0 is the first bone in the model)", "", true,
                 ParamType::Integer},
                {"model", the_model_named, "", false, ParamType::Text},
            },
            "select a bone by index: select_bone(index, model)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kSelectBoneRow,
            AnswerShape::Text,
        },
        {
            "pick",
            {
                {"x",
                 "the x coordinate of the viewport pixel to click, in the viewport widget's own pixels"
                 " (origin at the top left, the same pair the click itself reports)",
                 "", true, ParamType::Number},
                {"y",
                 "the y coordinate of the viewport pixel to click, in the viewport widget's own pixels"
                 " (origin at the top left, y downwards, the same pair the click itself reports)",
                 "", true, ParamType::Number},
            },
            "click one viewport pixel: the bone under it becomes the selection, and a click that hits no"
            " bone clears the selection: pick(x, y)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kPickRow,
            AnswerShape::Text,
        },
        {
            "select_model",
            {},
            "select the model itself (no bone): the bone items are cleared and the current model stays where it is"
            " (cancelling a selection never changes the model you stand on)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kSelectModelRow,
            AnswerShape::Text,
        },
        {
            "delete_model",
            {{"model", the_model_named, "", false, ParamType::Text}},
            "take exactly ONE model instance out of the scene, together with its motion, its morph weights, its own"
            " constraint graph and its own segment of the project file: one call, one transaction, one undo entry."
            " The models after it move up by one index and keep their identity, their motion and their graph; the"
            " identity of the one that was taken out is RETIRED (the pool never hands it out again). When it was the"
            " current model, the current model becomes the instance that took its index (the one after it, or the"
            " previous one when the last was taken out); when no model is left the scene holds 0 models and there is"
            " no current model, which is a legal project (the session stands and the project saves and opens). The"
            " answer names the identity that was taken out, how many models remain and which one is current now:"
            " delete_model(model)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kDeleteModelRow,
            AnswerShape::Text,
        },
        {
            "edit_pose",
            {
                {"component", "which pose component of the selected bone to set", pose_components, true,
                 ParamType::Text},
                {"value", "the new value of that component, as a decimal number", "", true, ParamType::Number},
                {"phase",
                 "commit (the default) writes the key and lands one undo entry; preview holds the number as the gesture"
                 " override while the field is being typed (no key, no undo entry, no replay)",
                 "commit,preview", false, ParamType::Text},
            },
            "set one pose component of the selected bone: edit_pose(component, value, phase)",
            SessionDeclKind::Action,
            /*writes=*/kWritesBoth,
            "",
            OperatorVisibility::Visible,
            session::kEditPoseRow,
            AnswerShape::Text,
        },
        {
            "edit_morph",
            {
                {"morph", "the morph whose weight is held, by the name this model wrote down", "", true,
                 ParamType::Text},
                {"weight", "the weight to hold, a decimal number in [0, 1]", "", true, ParamType::Number},
                {"phase",
                 "preview (the default) holds the weight as the gesture candidate while the field is being typed (no"
                 " key, no undo entry, no replay); commit writes it as this frame's morph key and lands one undo entry"
                 " through the same write-back seam the Return uses",
                 "preview,commit", false, ParamType::Text},
                {"model", the_model_named, "", false, ParamType::Text},
            },
            "hold one morph weight as the gesture candidate: edit_morph(morph, weight, phase, model). The picture is the one"
            " those keys make, and Return writes it into a morph key through motion_set_morph_key; with phase=commit"
            " the key is written by that same operator in one transaction",
            SessionDeclKind::Action,
            /*writes=*/kWritesBoth,
            "",
            OperatorVisibility::Visible,
            session::kEditMorphRow,
            AnswerShape::Text,
        },
        {
            "camera_set_key",
            {
                {"frame", "the frame to write the camera key at, as a whole number", "", true, ParamType::Integer},
                {"look_at", "x,y,z: the point the camera looks at (the MMD camera's own units)", "", true,
                 ParamType::Numbers},
                {"angle", "x,y,z: the camera's own rotation in radians", "", true, ParamType::Numbers},
                {"distance", "the MMD camera's distance; NEGATIVE means the eye stands in front of the look-at point",
                 "", true, ParamType::Number},
                {"fov", "the field of view in degrees; the key carries it as whole degrees", "", true,
                 ParamType::Number},
                {"perspective", "on (the default) for the perspective camera, off for the orthographic one", "on,off",
                 false, ParamType::Switch},
            },
            "write one camera key of the scene's own track: camera_set_key(frame, look_at, angle, distance, fov,"
            " perspective). One key is the whole framing (six numbers) and the six curves are VMD's linear ones; a key"
            " at that frame is replaced whole. Return goes through this writer when the scene camera is the write"
            " target - it is selected, or the view is attached to it and no bone, controller or morph is selected - and"
            " one Return is one undo entry",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kCameraSetKeyRow,
            AnswerShape::Text,
        },
        {
            "edit_camera",
            {
                {"component", "which number of the scene camera's framing to set", camera_components, true,
                 ParamType::Text},
                {"value",
                 "the new value of that number, in the data layer's own language: radians for an angle (not degrees),"
                 " the MMD camera's own distance (NEGATIVE means the eye stands in front of the look-at point), whole"
                 " degrees for the field of view, 1 / 0 for the perspective switch",
                 "", true, ParamType::Number},
                {"phase",
                 "commit (the default) writes this frame's whole camera key through the same writer the Return uses and"
                 " lands one undo entry; preview holds the number as the gesture candidate (the framing the assembly,"
                 " the pick and the camera gizmo read) with no key and no undo entry",
                 "commit,preview", false, ParamType::Text},
            },
            "set one number of the scene camera's framing: edit_camera(component, value, phase). One key is the whole"
            " framing (six numbers), so a commit writes this frame's framing with that one number replaced, through"
            " camera_set_key (linear curves, a whole degree of field of view, a key at that frame replaced whole); a"
            " preview writes nothing. The conversion a person reads in the window (degrees, a positive distance) lives"
            " in the window: this entry speaks only the data layer's language",
            SessionDeclKind::Action,
            /*writes=*/kWritesBoth,
            "",
            OperatorVisibility::Visible,
            session::kEditCameraRow,
            AnswerShape::Text,
        },
        {
            "keypose",
            {
                {"bone",
                 "the bone name to write the key on, or None for the object selected in the session (and, with the view"
                 " attached to the scene camera, for that camera when nothing else is selected)",
                 "", true, ParamType::Text},
                {"frame", "the frame to write the key at, as a whole number", "", true, ParamType::Integer},
            },
            "write the framing the window is showing at a frame as one key: keypose(bone, frame). The target is what the"
            " selection stands on - a bone or controller (its pose), a held morph weight, or the scene camera (this"
            " frame's whole framing, written through camera_set_key); with the view attached to the scene camera, that"
            " camera is the target even when no bone, controller or morph is selected",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kKeyposeRow,
            AnswerShape::Text,
        },
        {
            "set_controller_value",
            {
                {"name",
                 "the controller (or the bone) whose value is written; a name this model and motion do not hold is"
                 " refused by name - a write never creates a controller",
                 "", true, ParamType::Text},
                {"frame", "the frame to write, as a whole number", "", true, ParamType::Integer},
                {"position",
                 "x,y,z: the value relative to the captured rest position, in the parent bone's space (when the name"
                 " is a bone: the bone key's translation, in MMD units). On an existing key only this part changes",
                 "", false, ParamType::Numbers},
                {"rotation",
                 "x,y,z,w quaternion in VMD order (an increment relative to the parent bone's current orientation, so"
                 " identity drives nothing); a degenerate quaternion is refused. On an existing key only this part"
                 " changes",
                 "", false, ParamType::Numbers},
                {"model", the_model_named, "", false, ParamType::Text},
            },
            "write one frame of a controller's value: when the name is a bone of this model the value is that bone's"
            " key (one bone, one source - a same-named controller track is dropped), otherwise it is the controller's"
            " own key in its own track. A name that is neither is refused by name and nothing is written; the write"
            " point is not touched at all: set_controller_value(name, frame, position, rotation, model)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kSetControllerValueRow,
            AnswerShape::Text,
        },
        {
            "set_key_curve",
            {
                {"bone",
                 "the bone whose key is rewritten, matched the way MMD matches it; a name this model does not carry is"
                 " refused by name",
                 "", true, ParamType::Text},
                {"frame",
                 "the frame of the key whose curve is rewritten: this writer never creates a key, so a frame this bone"
                 " has no key on is refused by name",
                 "", true, ParamType::Integer},
                {"channel",
                 "which of the key's four curves is written - one channel one curve, one per call (a key has no fifth"
                 " curve, and camera keys / morph keys are not this entry's)",
                 kBoneCurveChannelNames, true, ParamType::Text},
                {"curve",
                 "the four whole numbers x1,y1,x2,y2 of that channel's bezier curve, each in 0..255 (20,20,107,107 is"
                 " MMD's linear curve). Writing exactly the four numbers this key already carries is refused whole",
                 "", true, ParamType::Numbers},
                {"model", the_model_named, "", false, ParamType::Text},
            },
            "rewrite ONE interpolation curve of ONE bone key that already exists: the four numbers of that channel,"
            " one channel at a time. The key drops the VMD interpolation block it was read with, so the export writes"
            " the canonical encoding of the curve (an untouched key keeps its own block and round-trips byte for"
            " byte); exactly one undo entry, and undo puts the whole recorded key back - its block included. While the"
            " resident playback beat runs the whole write is refused: set_key_curve(bone, frame, channel, curve, model)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kSetKeyCurveRow,
            AnswerShape::Text,
        },
        {
            "push_checkpoint",
            {{"label",
              "what this cell is called in the history (the operator that wrote the value is the label the door hands"
              " over at the close of a scope); left out means 'checkpoint'",
              "", false, ParamType::Text}},
            "append the edit data this session holds to its history, with every delta written since the last"
            " checkpoint. It is the only writer of a history cell besides undo and redo: the door's listener calls it"
            " once when the outermost scope of a call or of a script closes, and a value that did not move is not a"
            " checkpoint (nothing is appended and the answer says so)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheHistory,
            "",
            OperatorVisibility::Visible,
            session::kPushCheckpointRow,
            AnswerShape::Text,
        },
        {
            "undo",
            {},
            "step the history's cursor back one cell and land that cell's value, with its view cells; the cursor is"
            " the third value this reads, and it is the only write that is not an edit",
            SessionDeclKind::Action,
            /*writes=*/kWritesBoth | kWritesTheHistory,
            "",
            OperatorVisibility::Visible,
            session::kUndoRow,
            AnswerShape::Text,
        },
        {
            "redo",
            {},
            "step the history's cursor forward one cell and land that cell's value; the other half of undo",
            SessionDeclKind::Action,
            /*writes=*/kWritesBoth | kWritesTheHistory,
            "",
            OperatorVisibility::Visible,
            session::kRedoRow,
            AnswerShape::Text,
        },
        {
            "set_preview",
            {{"name",
              "which preview this session is in: export (bit-for-bit "
              "reproducible, what delivery and criteria read) or real-time (the one "
              "you look at, it keeps going and is not reproducible)",
              preview_names, true, ParamType::Text}},
            "set which preview this session is in: set_preview(name)",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kSetPreviewRow,
            AnswerShape::Text,
        },
        //   这一跑用哪个渲染器：闭集两个名字，兑现不了的值当场具名拒绝。它改会话自己那一格，
        //   不是编辑数据（不进撤销栈、不动存盘点、不跟工程文件走）。
        {
            "set_render_device",
            {{"device",
              "the renderer this session draws its frames with, one of the values cell (cpu or"
              " gpu); a name this build of the program does not carry, or cannot bring up right"
              " now, is refused by name",
              render_device_names, true, ParamType::Text}},
            "choose the renderer this session draws its frames with: set_render_device(device). It is not"
            " an edit (no undo-stack entry, no dirty flag) and it does not travel with the project file",
            SessionDeclKind::Action,
            /*writes=*/kWritesNothing,
            "",
            OperatorVisibility::Visible,
            session::kSetRenderDeviceRow,
            AnswerShape::Text,
        },
        {
            "reset_physics",
            {},
            "discard the physics world's history and reseed it on the frame the session stands on, then carry on:"
            " the frame number does not move, the motion is untouched, and it is not an edit (no undo entry)."
            " It only does anything in the real-time preview: the export preview replays from the start frame on"
            " every read, so it has no history to discard there (reset_physics)",
            SessionDeclKind::Action,
            /*writes=*/kWritesNothing,
            "",
            OperatorVisibility::Visible,
            session::kResetPhysicsRow,
            AnswerShape::Text,
        },
        {
            "switch_physics",
            {{"on",
              "on = the session's named physics profile (physics really steps), off = no physics (pure FK/IK)"
              " - the target, not a change: asking for the state it already has is not an error",
              "", true, ParamType::Switch}},
            "put the session's physics profile where on names it, IN PLACE: switch_physics(on). The target is the"
            " target: on = the named profile (physics really steps), off = none (pure FK/IK), and asking for the one"
            " it already has changes nothing and is not an error. The profile the preview uses and the profile the"
            " export uses are therefore the same one. The cost stated plainly: nothing is rebuilt, so the models,"
            " their motions, their identities, the scene order, the undo stack, the selection and the cursor all stay"
            " exactly as they were; a target that cannot be honoured (its profile cannot be loaded) is refused by"
            " name and leaves the switch and the profile the session stands on as they were",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kSwitchPhysicsRow,
            AnswerShape::Text,
        },
        {
            "move_view",
            {
                {"gesture",
                 "which navigation this is (the values cell lists the three); the pixel delta"
                 " belongs to orbit and to pan and the wheel notches belong to zoom",
                 gesture_names, true, ParamType::Text},
                {"dx",
                 "the horizontal pixel delta of an orbit or a pan (those two gestures only: it is"
                 " refused by name for zoom)",
                 "", false, ParamType::Number},
                {"dy",
                 "the vertical pixel delta of an orbit or a pan (those two gestures only: it is refused"
                 " by name for zoom)",
                 "", false, ParamType::Number},
                {"steps",
                 "the wheel notch count of a zoom (that gesture only, and it may be negative: down"
                 " scrolled = further away; it is refused by name for orbit and pan)",
                 "", false, ParamType::Integer},
            },
            "move the camera the view is looking through by one navigation and say what it did: move_view(gesture,"
            " dx, dy, steps). Free, that is the editor camera: the gesture is a way of looking, immediate - not one"
            " entry of the undo stack, not one byte of the project file. Attached, that is the scene camera: the"
            " gesture is held as a candidate until Return lands that frame's whole camera key (one undo entry). Both"
            " turn the same way - a horizontal drag about the world up, a vertical one about the camera's own right"
            " axis - and neither of them stops at a bound: a drag past the top flips the picture. The dolly walks the"
            " eye along the view axis by a fixed step in MMD units per notch, and the distance it writes is the"
            " MMD-signed distance (negative while the eye is in front of the look-at), so the dolly passes through the"
            " look-at: the eye ends up in front of it and the picture shows the other side. A step that would land on"
            " the look-at lands just past it instead, so the eye never sits on it",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kMoveViewRow,
            AnswerShape::Text,
        },
        {
            "attach_view",
            {
                {"attached",
                 "on = the viewport looks through the scene camera's framing of this frame and the mouse gestures"
                 " write it, off = it goes back to the editor camera seated on that same framing; not naming it turns"
                 " the cell around",
                 "", false, ParamType::Switch},
            },
            "attach the preview view to the scene camera, or let it go: attach_view(attached). Attached, the viewport"
            " draws what the scene camera frames at this frame and the three mouse gestures write that camera - the"
            " look-at, the distance, and only the angle - holding a candidate until Return lands one camera key; the"
            " two cameras turn the same way and neither of them clamps a drag. Detached, the framing is handed back to the"
            " editor camera without a jump. Attaching itself is not an edit: not one entry of the undo stack, not one"
            " byte of the project file, and it does not survive the session; what it changes is which camera those"
            " gestures write",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kAttachViewRow,
            AnswerShape::Text,
        },
        {
            "play_pause",
            {},
            "start or stop the playback: one cell of the view, written here. The View menu row, the P key and the"
            " timeline's play button all land on this one operator, and so does a script - the cell a reader asks back"
            " is the same one on all three fronts. It writes no edit data, so it is not an undo entry and not one byte"
            " of the project file; a beat (the clock that walks the cursor while it runs) is the window's own fact and"
            " is not this call. Starting is refused by name while a gesture is still held: a beat would walk the cursor"
            " off the frame the gesture was started on and take the drag away under the pointer",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kPlayPauseRow,
            AnswerShape::Text,
        },
        {
            "switch_panel",
            {
                {"panel", "which panel this is about (the values cell lists the four cells a panel can be)",
                 panel_names, true, ParamType::Text},
                {"on",
                 "on = show that panel, off = hide it - the target, not a change: asking for the state it already"
                 " has is not an error",
                 "", true, ParamType::Switch},
            },
            "put that panel where on names it: switch_panel(panel, on). The target is the target: on shows the panel"
            " and off hides it, and asking for the state it already has changes nothing and is not an error; a panel"
            " name outside the closed set is refused by name instead of guessed. It changes a way of looking, not the"
            " edit data: not one entry of the undo stack, not one byte of the project file",
            SessionDeclKind::Action,
            /*writes=*/kWritesNothing,
            "",
            OperatorVisibility::Visible,
            session::kSwitchPanelRow,
            AnswerShape::Text,
        },
        {
            "render_display",
            {
                {"gizmo",
                 "on = draw the handles over the selected bone, off = leave them out, and not naming"
                 " it leaves the switch as it is; name at least one of the four",
                 "", false, ParamType::Switch},
                {"grid",
                 "on = draw the world grid, off = leave it out, and not naming it leaves the switch"
                 " as it is; name at least one of the four",
                 "", false, ParamType::Switch},
                {"axes",
                 "on = draw the three world axes (red x, green y, blue z), off = leave them out, and"
                 " not naming it leaves the switch as it is; name at least one of the four",
                 "", false, ParamType::Switch},
                {"overlay",
                 "on = draw the overlay layer of the selected model (one bone marker per bone - a circle"
                 " for a bone that cannot translate, a square for one that can, both facing the camera - a"
                 " line to each child and the IK bone's gap filled - together with the scene camera's"
                 " gizmo, the frustum at its eye and the gaze dot at its look-at), off = leave both out (it"
                 " is off unless somebody names it), and not naming it leaves the switch as it is; the gpu"
                 " renderer draws it, the cpu renderer does not; name at least one of the four",
                 "", false, ParamType::Switch},
            },
            "switch the four display switches - the handles over the selected bone, the world grid, the"
            " world axes and the overlay layer (the bone markers of the selected model and the scene"
            " camera's gizmo; the gpu renderer draws that one) - which is what drawing a frame looks like"
            " and not what the edit data is: render_display(gizmo, grid, axes, overlay), where naming none"
            " of them is refused. It changes a way of looking, not the edit data: not one entry of the undo"
            " stack, not one byte of the project file",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kRenderDisplayRow,
            AnswerShape::Text,
        },
        {
            "select_row",
            {
                {"row",
                 "the row to select, by the identity the row model gives it (bone:<bone index>, ik:<bone index>,"
                 " model:0). A group, a morph or the camera row stands for no selection in this session and is"
                 " refused by name",
                 "", true, ParamType::Text},
                {"mode",
                 "how this click changes the selection: replace clears the set and selects this one, add puts it into"
                 " the set (the last one clicked becomes the main selection), remove takes it out. The default is"
                 " replace",
                 "replace,add,remove", false, ParamType::Text},
            },
            "select the bone or the model one row of the row model stands for: select_row(row, mode). The selection is"
            " a set of bones in the order they were clicked, and the last one is the main selection (the one the handle"
            " is drawn over and the properties panel shows). It is the session's own (no undo entry, not a byte of the"
            " project file); a row that stands for no selection is refused by name instead of clearing it",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kSelectRowRow,
            AnswerShape::Text,
        },
        {
            "select_key",
            {
                {"row",
                 "the row the key belongs to, by the identity the row model gives it (bone:<bone index>,"
                 " ik:<bone index>, morph:<index>, camera:0). The model row and the display-frame groups are"
                 " aggregates: a diamond on them says 'this frame has keys' and is refused here",
                 "", true, ParamType::Text},
                {"frame",
                 "the frame the key stands on, as a whole number; the row has to have a key on exactly that frame", "",
                 true, ParamType::Integer},
            },
            "select the one key that row holds at that frame and move the cursor to it: select_key(row, frame)."
            " The selected key is the session's own (no undo entry, not a byte of the project file), and it is what"
            " delete_key deletes - a click on a diamond in the time view is this same call",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kSelectKeyRow,
            AnswerShape::Text,
        },
        {
            "delete_key",
            {},
            "delete the one key this session has selected (a bone key through motion_delete_key, a morph key through"
            " motion_restore_morph_record, a camera key of the scene's track through motion_delete_camera_key), as"
            " exactly ONE undo step: undo once puts that key back and touches no other key. With no key selected, or"
            " with an ik / controller key selected (those have no writer here), it is refused by name and nothing is"
            " written",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheDocument,
            "",
            OperatorVisibility::Visible,
            session::kDeleteKeyRow,
            AnswerShape::Text,
        },
        {
            "step_frame",
            {{"frames",
              "how many frames to move the cursor by, as a whole number (negative moves back); a step past either"
              " end is clamped to the first / last frame and says so, and zero is refused by name",
              "", true, ParamType::Integer}},
            "move the cursor by a relative number of frames: step_frame(frames). It clamps at the first and the last"
            " frame and brings the world to the frame it lands on; a frame the cache answers leaves the world where"
            " it stands, and the verdict says which of the two happened",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Visible,
            session::kStepFrameRow,
            AnswerShape::Text,
        },
        {
            "cancel_export",
            {},
            "ask the export that is running to stop: the worker notices at the next frame boundary, installs nothing"
            " (the file that was already there keeps its bytes) and deletes its temporary directory as it winds down,"
            " while the reading export_progress names where the cancel landed; the session is free for another export"
            " right away. With no export running there is nothing to cancel, and the call is refused by name",
            SessionDeclKind::Action,
            /*writes=*/kWritesNothing,
            "",
            OperatorVisibility::Internal,
            session::kCancelExportRow,
            AnswerShape::Text,
        },
        {
            "discard_candidate_pose",
            {},
            "throw away the candidate pose a drag or a numeric field is holding: no key is written, the undo stack does"
            " not move, and the frame goes back to the pose the keys put there. With no candidate pose held it says so"
            " and changes nothing",
            SessionDeclKind::Action,
            /*writes=*/kWritesTheView,
            "",
            OperatorVisibility::Internal,
            session::kDiscardCandidatePoseRow,
            AnswerShape::Text,
        },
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

} // namespace session
}
