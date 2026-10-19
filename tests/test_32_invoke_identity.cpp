// 故意不用 assert：Release 构建把它优化掉（判据改用 check() 累计失败数 + 退出码）。
#include "core/scene.h"
#include "eval/ik_constraint_graph.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/interface_layer_operators.h"   // 界面层交进来的那一份清单（这个器械链的是空的那一份）
#include "operators/registry.h"
#include "session/session_decls.h"   // 那一族动作的算子面（声明表本身，不是这里抄的一份名单）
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

// 会话里那份动作**重新编码**出来的字节（Anchored 摆位 = 编辑算子写盘用的同一套）。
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

// 同一锚组内必须是帧号升序（draft_from_motion 按帧号喂入 ⇒ stable_sort 保住）。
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

//   声明里这一条参数**在这条路上**吗（读的是声明自己那一格，不另抄一份名单）。kWaysNowhere 那一位不含
//   任何一条路的位，所以它自然答"哪条路都不在"。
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

//   一个值，只要过得了参数表那一关（这一条判的是**路的规则**，值本身不参与）。
std::string a_value_for(const std::string& param) {
    if (param == "frames") return "1-2";
    if (param == "goal") return "0.5,0.6,0.1";
    return "never/" + param;
}

//   「这条路不收这个参数」这一格的两半必须**在一起**：路的规则在跑之前按名拒它（拒绝 = rc=2 = 什么都没做），
//   而参数表里那一格不许再写着这条路。缺了后半 = 声明乐观（票 05 记下的那个缺口）；缺了前半 = 声明说只有
//   一条路、另一条路上没人拒它（那就是收下不动）。两半都读到这里：行为来自 call_operator，声明来自注册表。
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

// 只数 delta 条数（撤销策略不在这里）。
class CountingJournal : public mmdm::EditJournal {
public:
    void record(const mmdm::EditDelta& delta) override { records.push_back(delta); }
    std::vector<mmdm::EditDelta> records;
};


// 算子自己声明的那几件事（上下文的规则 / 可见性 / 写编辑数据）以及「执行路径是一次调用的参数」：
// 全部在这里判，判的是行为与集合，不是措辞。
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

    // 三件声明：集合是双向的（白名单 ⊆ 候选 + 候选 ⊆ 白名单）。
    std::vector<std::string> declared_context_rule;
    std::vector<std::string> declared_editors;
    std::vector<std::string> declared_internal;
    for (const std::string& name : mmdm::Registry::instance().names()) {
        const mmdm::Operator* op = mmdm::Registry::instance().find(name);
        //   上下文的规则那一格是**装完之后**的那一条（安装期把"要什么上下文"与算子自己那一条接起来的
        //   结果）：它非空就意味着这一条入口答得出"这个上下文够不够"。
        if (op->preflight.rules_of_the_context) declared_context_rule.push_back(name);
        if (op->declaration.writes_edit_data) declared_editors.push_back(name);
        if (op->declaration.visibility == mmdm::OperatorVisibility::Internal) declared_internal.push_back(name);
    }
    //   这两份**不是**同一份：声明了上下文规则的都是要交互上下文的入口，而"改编辑数据"是另一件事 ——
    //   摘要算子也要一个会话（它也有上下文规则），但它一个字节都不写。
    //
    //   会话上那一族动作**也是**要交互上下文的入口（它们要一个窗口的会话），而"哪些行有算子面"
    //   读的是算子层那一张声明表本身：这里再抄一份名单就是第二份会漂的名单，而那张表就是这一族
    //   唯一的声明。
    //   render_frame 的两半都住在 src/render（它不在会话那张表里），所以它在这里点名。
    std::vector<std::string> want_context_rule = {"content_digest", "ik_takeover", "motion_delete_key",
                                                  "motion_restore_record", "motion_set_key", "render_frame"};
    for (const mmdm::SessionDecl& row : mmdm::session_decls()) {
        if (row.face_note.empty()) want_context_rule.push_back(row.name);
    }
    //   这一张注册表里还有**第三个来源**：界面层自己那份算子清单（截图与窗口读数）。哪一份进来由
    //   链接决定（这个器械链的是没有界面层的那一份：空表），所以这一句在两个前端上判的都是同一件
    //   事 —— 注册表里答得出"这个上下文够不够"的入口 == 声明表里有面的那些行 + 界面层交进来的那些。
    //   少了谁、多了谁都在这条等号上红：清单里有一条而注册表里没有（那一层没被链进来 / 装丢了），
    //   与注册表里有一条而两处都没声明（谁悄悄注册了一条）。
    for (const mmdm::Operator& op : mmdm::interface_layer_operators()) want_context_rule.push_back(op.name);
    std::sort(want_context_rule.begin(), want_context_rule.end());
    const std::vector<std::string> want_editors = {"ik_takeover", "motion_delete_key",
                                                   "motion_restore_record", "motion_set_key"};
    //   内部入口那一份（注册表按名字序报，所以这里也是名字序）：四条自检用的验收器械
    //   （票 03 加了节拍日程那条小读数；票 04 / 05 / 06 把三条读数的入口面搬成了算子 —— 会话库
    //   带来的这一份注册表因此是这五条）。
    const std::vector<std::string> want_internal = {"beat_schedule", "gizmo_dump", "ik_takeover_probe",
                                                   "timeline_dump", "viewport_dump"};
    check(declared_context_rule == want_context_rule,
          "decl: exactly these entries answer whether the context is enough ("
              + join(declared_context_rule) + ")");
    check(declared_editors == want_editors,
          "decl: exactly the entries that write edit data declare it (" + join(declared_editors) + ")");
    check(declared_internal == want_internal,
          "decl: exactly the acceptance instruments are internal (" + join(declared_internal) + ")");

    // 退出码只有一份映射：0 / 1 / 2 / 3。跑过了那一格看的是**答案**里那两样（判得怎么样、
    // 以及这一跑是不是拒绝）：判定否与拒绝都让 ok 为 false，而它们是 1 与 2 两档。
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

    // 三种「缺上下文」各有自己的具名理由，三种都能被**同一个**前端 API 问到。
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

    // 答否 = 拒绝 = 什么都没做：退出码 2、没跑算子、一个字节都没动。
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

    // 「用哪条执行路径」是同一次调用的参数，默认 execute。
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
    invoke_view.journal = nullptr;   // 这一臂只比字节，撤销由上面那一臂判
    mmdm::OperatorResult invoke_out;
    const mmdm::CallStatus invoke_status =
        mmdm::call_operator("motion_set_key", edit_params, invoke_out, mmdm::Way::Invoke, &invoke_view);
    check(invoke_status == mmdm::CallStatus::Ran && invoke_out.ok,
          "decl: the same call with path=invoke ran: " + join(invoke_out.log));
    check(session_bytes(scene.models[0], camera) == execute_bytes,
          "decl: execute and invoke through the one call API still produce the same bytes");

    //   票 08 那 15 处：这条路不收它 / 哪条路都不收它，而声明那格不再写着这条路。逐条走一遍 —— 两句都在
    //   这里对账，所以"把某一处搬回 fail()"与"把某个参数的 ways 改回 both"各自红并点名到那一条参数。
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

    // 交互上下文能被复制成一份可变副本：改一个字段，原上下文不受影响。
    const mmdm::FrameIndex host_frame = full.frame;
    mmdm::InteractionContext moved = mmdm::context_copy_at_frame(full, host_frame + 7);
    check(moved.frame == host_frame + 7 && full.frame == host_frame,
          "decl: a copied context carries the changed field and the host's context is untouched");
    mmdm::InteractionContext empty_copy = mmdm::context_copy_at_frame(no_scene, 3);
    check(empty_copy.scene == nullptr &&
              !mmdm::poll_operator("motion_set_key", edit_params, mmdm::Way::Invoke, &empty_copy).empty(),
          "decl: a copy of a session-less context is still refused (no override back door around the context rules)");
}

}  // namespace

int main(int argc, char** argv) {
    //   产品注册表从这里来（与两个前端同一处）：清单装一次，那个名字下有什么由组合根说，而不是由
    //   "这个器械恰好整档链了哪几个库"说。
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
        // 只判新插入那两条的先后：源文件自己那条轨可以不按帧号升序，拿整条轨判会红在源数据上。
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
        // 复原：把第二次插入删回去（后面的检查要从「只插过第一条」的状态出发）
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
    delete_execute["motion"] = set_output;   // 从**编辑过的**文件出发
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
