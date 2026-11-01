// 不用 assert：Release 构建会把它优化掉，改用 check() 累计失败数加退出码。
#include "core/scene.h"
#include "eval/ik_constraint_graph.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/interface_layer_operators.h"   // 这个器械链的是空的那一份界面层算子清单。
#include "operators/registry.h"
#include "session/session_decls.h"
#include "registration/registration.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <string>
#include <vector>

namespace {

int checks = 0;
int failures = 0;

void check(bool ok, const std::string& what) {
    checks++;
    std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
    if (!ok) failures++;
}

std::string join(const std::vector<std::string>& lines) {
    std::string text;
    for (const std::string& line : lines) text += line + "\n";
    return text;
}

std::string joined_with_spaces(const std::vector<std::string>& lines) {
    std::string text;
    for (std::size_t i = 0; i < lines.size(); i++) {
        if (i > 0) text += " ";
        text += lines[i];
    }
    return text;
}

bool read_bytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream file(path, std::ios::binary);
    if (!file) return false;
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    if (size < 0) return false;
    out.resize(static_cast<std::size_t>(size));
    if (size > 0) file.read(reinterpret_cast<char*>(out.data()), size);
    return bool(file);
}

std::vector<std::uint8_t> session_bytes(const mmdm::ModelInstance& model, const mmdm::Motion& camera) {
    std::vector<std::uint8_t> out;
    std::string error;
    mmdm::io::write_vmd_bytes(mmdm::draft_from_motion(model, camera, mmdm::UnkeyedPlacement::Anchored).to_vmd_file(),
                              out, &error, nullptr);
    return out;
}

std::string bytes_report(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b) {
    std::size_t at = 0;
    const std::size_t common = a.size() < b.size() ? a.size() : b.size();
    while (at < common && a[at] == b[at]) ++at;
    char buffer[256];
    std::snprintf(buffer, sizeof(buffer), " (left=%zu bytes, right=%zu bytes, first difference at byte %zu)", a.size(),
                  b.size(), at);
    return buffer;
}

// 同一锚组内按帧号升序：draft_from_motion 按帧号喂入，stable_sort 保住这个序。
std::vector<unsigned> bone_frames_of(const std::string& bone, const std::vector<std::uint8_t>& blob) {
    std::vector<unsigned> frames;
    const std::string wanted = mmdm::io::utf8_to_ansi(bone);
    if (blob.size() < 54) return frames;
    const std::size_t count = static_cast<std::size_t>(blob[50] | (blob[51] << 8) | (blob[52] << 16) |
                                                      (static_cast<std::uint32_t>(blob[53]) << 24));
    for (std::size_t index = 0; index < count; index++) {
        const std::size_t offset = 54 + index * 111;
        if (offset + 111 > blob.size()) break;
        std::string name;
        for (std::size_t i = 0; i < 15 && blob[offset + i] != 0; i++) name.push_back(char(blob[offset + i]));
        if (name != wanted) continue;
        frames.push_back(static_cast<unsigned>(blob[offset + 15] | (blob[offset + 16] << 8) |
                                               (blob[offset + 17] << 16) | (blob[offset + 18] << 24)));
    }
    return frames;
}

bool the_declaration_honours(const std::string& operator_name, const std::string& param, mmdm::Way way) {
    const mmdm::Operator* op = mmdm::Registry::instance().find(operator_name);
    if (op == nullptr) return false;
    for (const mmdm::OperatorParam& spec : op->params) {
        if (spec.name != param) continue;
        mmdm::Ways honoured = spec.ways;
        if ((honoured & mmdm::kAsAPinOnTheSessionWay) != 0) honoured |= mmdm::kWayInvoke;
        return (honoured & (way == mmdm::Way::Invoke ? mmdm::kWayInvoke : mmdm::kWayExecute)) != 0;
    }
    return false;
}

std::string a_value_for(const std::string& param) {
    if (param == "frames") return "1-2";
    if (param == "goal") return "0.5,0.6,0.1";
    return "never/" + param;
}

void refused_here_and_not_declared_here(const std::string& operator_name, const std::string& param,
                                        const mmdm::Params& base, mmdm::Way way,
                                        mmdm::InteractionContext* context) {
    mmdm::Params params = base;
    params[param] = a_value_for(param);
    mmdm::OperatorResult result;
    std::string problem;
    const mmdm::CallStatus status = mmdm::call_operator(operator_name, params, result, way, context, &problem);
    const bool declared_here = the_declaration_honours(operator_name, param, way);
    const std::string where = (way == mmdm::Way::Invoke ? "interactive" : "headless");
    check(status == mmdm::CallStatus::FlagScopeRefused && !result.ok && result.refused &&
              result.refusal.find("--" + param) != std::string::npos && !declared_here &&
              problem == result.refusal,
          "the " + where + " entry refuses --" + param + " as a REFUSAL and the declaration does not claim that"
          " way either (rc=" + std::to_string(mmdm::exit_code_for(status, result)) + ", declared on that way=" +
              (declared_here ? "yes" : "no") + "): " + result.refusal);
}

class CountingJournal : public mmdm::EditJournal {
public:
    void record(const mmdm::EditDelta& delta) override { records.push_back(delta); }
    std::vector<mmdm::EditDelta> records;
};


void operator_declarations(const std::string& model_path, const std::string& motion_path,
                           const mmdm::Params& base_params, const std::string& out_dir) {
    mmdm::ModelInstance model;
    mmdm::Motion camera;
    std::string error;
    const bool loaded = mmdm::load_model_file(model_path, model, error) &&
                        mmdm::load_motion_file(motion_path, model, camera, error);
    check(loaded, "decl: the declaration checks get their own model + motion (" + error + ")");
    mmdm::Scene scene;
    scene.models.push_back(std::move(model));
    CountingJournal journal;
    mmdm::IkConstraintGraph graph;
    mmdm::ik_constraint_graph_capture_model(graph, scene.models[0]);

    mmdm::InteractionContext full;
    full.scene = &scene;
    full.active_model = 0;
    full.frame = static_cast<mmdm::FrameIndex>(std::stoi(base_params.at("frame")));
    full.journal = &journal;
    full.ik_graph = &graph;

    mmdm::Params edit_params;
    edit_params["bone"] = base_params.at("bone");
    edit_params["frame"] = base_params.at("frame");
    edit_params["translation"] = "0.25,-0.5,0.125";
    mmdm::Params takeover_params;
    takeover_params["chain"] = base_params.at("bone");
    takeover_params["frame"] = base_params.at("frame");
    const mmdm::Operator* set_key = mmdm::Registry::instance().find("motion_set_key");
    const mmdm::Operator* delete_key = mmdm::Registry::instance().find("motion_delete_key");
    const mmdm::Operator* takeover = mmdm::Registry::instance().find("ik_takeover");
    const mmdm::Operator* version = mmdm::Registry::instance().find("version");
    check(set_key != nullptr && delete_key != nullptr && takeover != nullptr && version != nullptr,
          "decl: the interactive entries are in the registry");

    std::vector<std::string> declared_context_rule;
    std::vector<std::string> declared_editors;
    std::vector<std::string> declared_internal;
    for (const std::string& name : mmdm::Registry::instance().names()) {
        const mmdm::Operator* op = mmdm::Registry::instance().find(name);
        if (op->preflight.rules_of_the_context) declared_context_rule.push_back(name);
        if (op->declaration.writes_edit_data) declared_editors.push_back(name);
        if (op->declaration.visibility == mmdm::OperatorVisibility::Internal) declared_internal.push_back(name);
    }
    //   render_frame 的两半都住在 src/render、row_model 住在 src/session（两条都不在会话那张表里）。
    std::vector<std::string> want_context_rule = {"add_model", "content_digest", "edit_morph", "ik_takeover",
                                                  "motion_delete_key", "motion_restore_morph_record",
                                                  "motion_restore_record", "motion_set_key",
                                                  "motion_set_morph_key", "render_frame", "row_model"};
    for (const mmdm::SessionDecl& row : mmdm::session_decls()) {
        if (row.face_note.empty()) want_context_rule.push_back(row.name);
    }
    for (const mmdm::Operator& op : mmdm::interface_layer_operators()) want_context_rule.push_back(op.name);
    std::sort(want_context_rule.begin(), want_context_rule.end());
    //   固定那几条与两张动态表可能点名同一条：这里判的是点名了哪些，重复不改变事实。
    want_context_rule.erase(std::unique(want_context_rule.begin(), want_context_rule.end()), want_context_rule.end());
    const std::vector<std::string> want_editors = {"ik_takeover", "motion_delete_key",
                                                   "motion_restore_morph_record", "motion_restore_record",
                                                   "motion_set_key", "motion_set_morph_key"};
    //   四族：验收器械，票 08 起那一条只活在会话里的派生动作（它不再占可见面，仍按名可调），
    //   会话层自己的读数（相位账那一条：端口那一格读的也是它），以及窗口自己的控件按名跑的那两条取消
    //   （它们在可见面上不露面，脚本仍可按名调用）。
    const std::vector<std::string> want_internal = {"abc_selftest",
                                                   "beat_schedule",
                                                   "build_ik_graph",
                                                   "camera_dump",
                                                   "cancel_export",
                                                   "discard_candidate_pose",
                                                   "dump_bones",
                                                   "eval_probe",
                                                   "generate_fixtures",
                                                   "gizmo_dump",
                                                   "ik_takeover_probe",
                                                   "internal_ik",
                                                   "phases",
                                                   "physics_fast_path_probe",
                                                   "physics_probe",
                                                   "physics_selftest",
                                                   "timeline_dump",
                                                   "viewport_dump"};
    check(declared_context_rule == want_context_rule,
          "decl: exactly these entries answer whether the context is enough ("
              + join(declared_context_rule) + ")");
    check(declared_editors == want_editors,
          "decl: exactly the entries that write edit data declare it (" + join(declared_editors) + ")");
    check(declared_internal == want_internal,
          "decl: exactly the acceptance instruments and the internal session face are internal (" +
              join(declared_internal) + "); this list says (" + joined_with_spaces(want_internal) + ")");

    // 判定否 rc=1、拒绝 rc=2，两者都让 ok 为 false。
    const mmdm::OperatorResult judged_yes;
    mmdm::OperatorResult judged_no;
    judged_no.ok = false;
    mmdm::OperatorResult refused_by_the_run;
    refused_by_the_run.ok = false;
    refused_by_the_run.refused = true;
    check(mmdm::exit_code_for(mmdm::CallStatus::Ran, judged_yes) == 0 &&
              mmdm::exit_code_for(mmdm::CallStatus::Ran, judged_no) == 1 &&
              mmdm::exit_code_for(mmdm::CallStatus::Ran, refused_by_the_run) == 2 &&
              mmdm::exit_code_for(mmdm::CallStatus::ContextRefused, judged_no) == 2 &&
              mmdm::exit_code_for(mmdm::CallStatus::NoInvoke, judged_no) == 3,
          "decl: one status -> exit code table (0 judged yes / 1 judged no / 2 refused / 3 no entry)");

    const std::string no_window = mmdm::poll_operator("motion_set_key", edit_params, mmdm::Way::Invoke,
                                                      nullptr);
    mmdm::InteractionContext no_scene;
    no_scene.journal = &journal;
    const std::string no_session =
        mmdm::poll_operator("motion_set_key", edit_params, mmdm::Way::Invoke, &no_scene);
    mmdm::InteractionContext no_graph = full;
    no_graph.ik_graph = nullptr;
    const std::string no_ik_graph =
        mmdm::poll_operator("ik_takeover", takeover_params, mmdm::Way::Invoke, &no_graph);
    check(no_window.find("motion_set_key") != std::string::npos && no_window.find("window") != std::string::npos,
          "decl: no window is a named reason of its own: " + no_window);
    check(no_session.find("motion_set_key") != std::string::npos &&
              no_session.find("no scene") != std::string::npos,
          "decl: no session is a named reason of its own: " + no_session);
    check(no_ik_graph.find("ik_takeover") != std::string::npos &&
              no_ik_graph.find("constraint graph") != std::string::npos,
          "decl: no constraint graph is a named reason of its own: " + no_ik_graph);
    check(no_window != no_session && no_session != no_ik_graph && no_window != no_ik_graph,
          "decl: the three missing-context reasons are three different sentences");
    check(mmdm::poll_operator("motion_set_key", edit_params, mmdm::Way::Invoke, &full).empty() &&
              mmdm::poll_operator("ik_takeover", takeover_params, mmdm::Way::Invoke, &full).empty(),
          "decl: a complete context makes both context rules say yes");

    const std::vector<std::uint8_t> before_refusal = session_bytes(scene.models[0], camera);
    mmdm::OperatorResult refused_result;
    std::string problem;
    const mmdm::CallStatus refused_status =
        mmdm::call_operator("motion_set_key", edit_params, refused_result, mmdm::Way::Invoke, &no_scene,
                            &problem);
    check(refused_status == mmdm::CallStatus::ContextRefused &&
              mmdm::exit_code_for(refused_status, refused_result) == 2 &&
              !refused_result.ok && refused_result.refused && refused_result.refusal == no_session &&
              refused_result.log.size() == 1 && refused_result.log.front() ==
              mmdm::log_line(mmdm::LogLevel::Fail, no_session) && problem == no_session,
          "decl: a context rule that says no exits 2 with exactly that one line: " + problem);
    check(journal.records.empty() && session_bytes(scene.models[0], camera) == before_refusal,
          "decl: the refused call recorded nothing and changed no byte of the session");

    const std::string set_output_default = out_dir + "/decl_default_path.vmd";
    mmdm::Params execute_params = edit_params;
    execute_params["model"] = model_path;
    execute_params["motion"] = motion_path;
    execute_params["output"] = set_output_default;
    mmdm::OperatorResult execute_out;
    const mmdm::CallStatus execute_status = mmdm::call_operator("motion_set_key", execute_params, execute_out);
    std::vector<std::uint8_t> execute_bytes;
    check(execute_status == mmdm::CallStatus::Ran && execute_out.ok &&
              read_bytes(set_output_default, execute_bytes),
          "decl: a call without an execution path runs the headless entry: " + join(execute_out.log));

    mmdm::InteractionContext invoke_view = full;
    invoke_view.journal = nullptr;
    mmdm::OperatorResult invoke_out;
    const mmdm::CallStatus invoke_status =
        mmdm::call_operator("motion_set_key", edit_params, invoke_out, mmdm::Way::Invoke, &invoke_view);
    check(invoke_status == mmdm::CallStatus::Ran && invoke_out.ok,
          "decl: the same call with path=invoke ran: " + join(invoke_out.log));
    check(session_bytes(scene.models[0], camera) == execute_bytes,
          "decl: execute and invoke through the one call API still produce the same bytes");

    {
        mmdm::Params restore_params;
        restore_params["bone"] = base_params.at("bone");
        restore_params["frame"] = base_params.at("frame");
        for (const char* param : {"model", "motion", "output"}) {
            refused_here_and_not_declared_here("motion_set_key", param, edit_params, mmdm::Way::Invoke, &full);
            refused_here_and_not_declared_here("motion_delete_key", param, restore_params, mmdm::Way::Invoke,
                                               &full);
            refused_here_and_not_declared_here("motion_restore_record", param, restore_params, mmdm::Way::Invoke,
                                               &full);
        }
        for (const char* param : {"model", "motion", "bindings", "frames", "goal"}) {
            refused_here_and_not_declared_here("ik_takeover", param, takeover_params, mmdm::Way::Invoke, &full);
        }
        refused_here_and_not_declared_here("ik_takeover", "chain", mmdm::Params(), mmdm::Way::Execute, nullptr);
        check(journal.records.empty() && session_bytes(scene.models[0], camera) == execute_bytes,
              "none of the 15 refused calls recorded an edit or changed a byte of the session"
              " (records=" + std::to_string(journal.records.size()) + ")");
    }

    const mmdm::FrameIndex host_frame = full.frame;
    mmdm::InteractionContext moved = mmdm::context_copy_at_frame(full, host_frame + 7);
    check(moved.frame == host_frame + 7 && full.frame == host_frame,
          "decl: a copied context carries the changed field and the host's context is untouched");
    mmdm::InteractionContext empty_copy = mmdm::context_copy_at_frame(no_scene, 3);
    check(empty_copy.scene == nullptr &&
              !mmdm::poll_operator("motion_set_key", edit_params, mmdm::Way::Invoke, &empty_copy).empty(),
          "decl: a copy of a session-less context is still refused (no override back door around the context rules)");
}

}

int main(int argc, char** argv) {
    mmdm::install_the_operators_or_stop();
    if (argc != 13) {
        std::printf("usage: %s <model.pmx> <motion.vmd> <outdir> <bone> <frame> <tx> <ty> <tz> <qx> <qy> <qz> <qw>\n"
                    "       (12 arguments after the program name; this binary never guesses asset paths)\n",
                    argv[0]);
        return 2;
    }
    const std::string model_path = argv[1];
    const std::string motion_path = argv[2];
    const std::string out_dir = argv[3];
    const std::string set_output = out_dir + "/invoke_identity_set.vmd";
    const std::string delete_output = out_dir + "/invoke_identity_delete.vmd";
    const std::string never_output = out_dir + "/invoke_must_not_write_this.vmd";
    mmdm::Params params;
    params["bone"] = argv[4];
    params["frame"] = argv[5];
    params["translation"] = std::string(argv[6]) + "," + argv[7] + "," + argv[8];
    params["rotation"] = std::string(argv[9]) + "," + argv[10] + "," + argv[11] + "," + argv[12];
    std::printf("motion_edit invoke identity: model='%s' motion='%s' bone='%s' frame=%s out='%s'\n", model_path.c_str(),
                motion_path.c_str(), argv[4], argv[5], out_dir.c_str());

    std::vector<std::uint8_t> source_bytes;
    check(read_bytes(motion_path, source_bytes), "source motion is readable: " + motion_path);

    mmdm::Params execute_params = params;
    execute_params["model"] = model_path;
    execute_params["motion"] = motion_path;
    execute_params["output"] = set_output;
    mmdm::OperatorResult execute_result;
    std::string problem;
    const mmdm::CallStatus execute_status = mmdm::call_operator("motion_set_key", execute_params, execute_result);
    check(execute_status == mmdm::CallStatus::Ran && execute_result.ok,
          "execute motion_set_key ran and judged ok (status=" + std::to_string(static_cast<int>(execute_status)) +
              ", problem='" + problem + "'):\n" + join(execute_result.log));
    std::vector<std::uint8_t> execute_bytes;
    check(read_bytes(set_output, execute_bytes), "execute wrote the product: " + set_output);
    check(execute_bytes.size() == source_bytes.size() + 111,
          "the product is exactly ONE 111 byte record longer than the source (" + std::to_string(execute_bytes.size()) +
              " vs " + std::to_string(source_bytes.size()) + ")");

    mmdm::ModelInstance instance0;
    mmdm::ModelInstance instance1;
    mmdm::Motion camera0;
    mmdm::Motion camera1;
    std::string load_error;
    check(mmdm::load_model_file(model_path, instance0, load_error), "instance 0 model read (" + load_error + ")");
    check(mmdm::load_motion_file(motion_path, instance0, camera0, load_error),
          "instance 0 motion read (" + load_error + ")");
    check(mmdm::load_model_file(model_path, instance1, load_error), "instance 1 model read (" + load_error + ")");
    check(mmdm::load_motion_file(motion_path, instance1, camera1, load_error),
          "instance 1 motion read (" + load_error + ")");
    mmdm::Scene scene;
    scene.models.push_back(std::move(instance0));
    scene.models.push_back(std::move(instance1));

    CountingJournal journal;
    mmdm::InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = 1;
    ctx.frame = std::stoi(params["frame"]);
    ctx.journal = &journal;

    mmdm::OperatorResult invoke_result;
    const mmdm::CallStatus invoke_status =
        mmdm::call_operator("motion_set_key", params, invoke_result, mmdm::Way::Invoke, &ctx, &problem);
    check(invoke_status == mmdm::CallStatus::Ran && invoke_result.ok,
          "invoke motion_set_key ran and judged ok (status=" + std::to_string(static_cast<int>(invoke_status)) +
              ", problem='" + problem + "'):\n" + join(invoke_result.log));

    const std::vector<std::uint8_t> invoked = session_bytes(scene.models[1], camera1);
    check(invoked == execute_bytes,
          "execute's bytes == invoke's session bytes (byte for byte)" + bytes_report(invoked, execute_bytes));
    const std::vector<std::uint8_t> untouched = session_bytes(scene.models[0], camera0);
    check(untouched == source_bytes, "the OTHER model instance was not touched at all" + bytes_report(untouched, source_bytes));
    check(journal.records.size() == 1,
          "the journal got exactly ONE record (got " + std::to_string(journal.records.size()) + ")");
    check(!journal.records.empty() && journal.records[0].kind == mmdm::EditDeltaKind::BoneKey &&
              journal.records[0].bone.model == 1 && !journal.records[0].bone.had_key &&
              journal.records[0].bone.has_key && journal.records[0].bone.after.file_record == -1,
          std::string("the delta says model=1 had_key=false has_key=true after.file_record=-1") +
              (journal.records.empty() ? " (no record at all)" : ""));
    mmdm::OperatorResult repeat_result;
    const mmdm::CallStatus repeat_status =
        mmdm::call_operator("motion_set_key", params, repeat_result, mmdm::Way::Invoke, &ctx, &problem);
    check(repeat_status == mmdm::CallStatus::Ran && repeat_result.ok,
          "repeating the same edit is a no-op that still judges ok (status=" +
              std::to_string(static_cast<int>(repeat_status)) + "):\n" + join(repeat_result.log));
    check(journal.records.size() == 1 && session_bytes(scene.models[1], camera1) == invoked,
          "the repeat did NOT call the journal and did not change a byte (records=" +
              std::to_string(journal.records.size()) + ")");

    {
        const unsigned second_frame = static_cast<unsigned>(std::stoul(params["frame"])) + 5;
        mmdm::Params second = params;
        second["frame"] = std::to_string(second_frame);
        mmdm::OperatorResult second_result;
        const mmdm::CallStatus second_status =
            mmdm::call_operator("motion_set_key", second, second_result, mmdm::Way::Invoke, &ctx, &problem);
        check(second_status == mmdm::CallStatus::Ran && second_result.ok,
              "a second insert on the SAME track ran and judged ok:\n" + join(second_result.log));
        const unsigned first_frame = static_cast<unsigned>(std::stoul(params["frame"]));
        const std::vector<unsigned> frames = bone_frames_of(params["bone"], session_bytes(scene.models[1], camera1));
        // 只判新插入那两条的先后：源文件自己那条轨本来就不按帧号升序。
        std::size_t first_at = frames.size(), second_at = frames.size();
        for (std::size_t i = 0; i < frames.size(); i++) {
            if (frames[i] == first_frame && first_at == frames.size()) first_at = i;
            if (frames[i] == second_frame && second_at == frames.size()) second_at = i;
        }
        std::string printed;
        for (unsigned frame : frames) printed += " " + std::to_string(frame);
        check(first_at < second_at,
              "the two inserted records sit in FRAME order (" + std::to_string(first_frame) + " at position " +
                  std::to_string(first_at) + ", " + std::to_string(second_frame) + " at position " +
                  std::to_string(second_at) + "; whole track:" + printed + ")");
        mmdm::Params undo = second;
        undo.erase("translation");
        undo.erase("rotation");
        mmdm::OperatorResult undo_result;
        const mmdm::CallStatus undo_status =
            mmdm::call_operator("motion_delete_key", undo, undo_result, mmdm::Way::Invoke, &ctx, &problem);
        check(undo_status == mmdm::CallStatus::Ran && undo_result.ok,
              "the undo of the second insert ran and judged ok (status=" +
                  std::to_string(static_cast<int>(undo_status)) + "):\n" + join(undo_result.log));
        check(session_bytes(scene.models[1], camera1) == invoked,
              "after the undo the session is back to the one-insert state" +
                  bytes_report(session_bytes(scene.models[1], camera1), invoked));
    }

    mmdm::Params with_output = params;
    with_output["output"] = never_output;
    mmdm::OperatorResult refused_result;
    const mmdm::CallStatus refused_status =
        mmdm::call_operator("motion_set_key", with_output, refused_result, mmdm::Way::Invoke, &ctx, &problem);
    check(refused_status == mmdm::CallStatus::FlagScopeRefused && !refused_result.ok && refused_result.refused &&
              refused_result.refusal.find("--output") != std::string::npos &&
              mmdm::exit_code_for(refused_status, refused_result) == 2,
          "invoke refuses --output instead of silently ignoring it, and it is a REFUSAL (rc=2, nothing was"
          " done):\n" + join(refused_result.log));
    {
        std::vector<std::uint8_t> must_not_exist;
        check(!read_bytes(never_output, must_not_exist), "the refused invoke left NO file behind: " + never_output);
    }

    mmdm::Params unknown_bone = params;
    unknown_bone["bone"] = "this-bone-does-not-exist-in-this-model";
    mmdm::OperatorResult unknown_result;
    mmdm::call_operator("motion_set_key", unknown_bone, unknown_result, mmdm::Way::Invoke, &ctx, &problem);
    const std::string unknown_text = join(unknown_result.log);
    check(!unknown_result.ok && unknown_text.find("this-bone-does-not-exist-in-this-model") != std::string::npos &&
              unknown_text.find("motion_set_key") != std::string::npos,
          "an unknown bone is a NAMED refusal (not a silent skip):\n" + unknown_text);

    mmdm::Params delete_params;
    delete_params["bone"] = params["bone"];
    delete_params["frame"] = params["frame"];
    mmdm::Params delete_execute = delete_params;
    delete_execute["model"] = model_path;
    delete_execute["motion"] = set_output;
    delete_execute["output"] = delete_output;
    mmdm::OperatorResult delete_result;
    const mmdm::CallStatus delete_status =
        mmdm::call_operator("motion_delete_key", delete_execute, delete_result);
    check(delete_status == mmdm::CallStatus::Ran && delete_result.ok,
          "execute motion_delete_key ran and judged ok:\n" + join(delete_result.log));
    std::vector<std::uint8_t> delete_bytes;
    read_bytes(delete_output, delete_bytes);
    check(delete_bytes == source_bytes,
          "insert then delete gives the SOURCE file back byte for byte" + bytes_report(delete_bytes, source_bytes));
    mmdm::OperatorResult invoke_delete;
    const mmdm::CallStatus invoke_delete_status =
        mmdm::call_operator("motion_delete_key", delete_params, invoke_delete, mmdm::Way::Invoke, &ctx, &problem);
    check(invoke_delete_status == mmdm::CallStatus::Ran && invoke_delete.ok,
          "invoke motion_delete_key ran and judged ok:\n" + join(invoke_delete.log));
    const std::vector<std::uint8_t> after_delete = session_bytes(scene.models[1], camera1);
    check(after_delete == source_bytes,
          "the delete entry is identical on both sides too" + bytes_report(after_delete, source_bytes));

    operator_declarations(model_path, motion_path, params, out_dir);

    std::printf("%d/%d 检查通过\n", checks - failures, checks);
    return failures == 0 ? 0 : 1;
}
