// 票 32 的 C++ 单测：**两条入口产出的动作逐位相同**（ADR-0007 的一条可判定判据）。
//
// 为什么要 C++ 单测：CLI 只走 execute，Python 的 invoke_operator 是 NotImplementedError
// （src/cli/embedded_python.cpp:313-324），GUI 的会话又是别人的 —— 没有这个载体，
// 「同一组编辑，两条入口产出的动作逐位相同」就只是一句话（票 32 的 §4/§9-D3）。
//
// 它验的是（每条都会红）：
//   ① execute 真的跑过了（run_operator -> Ok 且 out.ok）；
//   ② invoke 真的跑过了（run_operator_invoke -> Ok 且 out.ok）；
//   ③ ★ execute 写出的**字节** == invoke 改完之后那份会话动作重新编码的**字节** ★（逐位）；
//   ④ invoke 改的是 **ctx.active_model** 指向的那一份（本测试故意让它是 #1，而 #0 必须一个字节没动）；
//      把 invoke 改成「自己读 params 里的 --motion」或「改 models[0]」⇒ ③/④ 必红；
//   ⑤ journal：真的改了**恰好调一次**，no-op 一次都不调（票 17 的钩子在这里有牙）；
//   ⑥ invoke 拒绝 --model/--motion/--output（宿主负责读文件与保存，静默忽略是禁止的）；
//   ⑦ 未知骨点名拒绝（不许静默跳过）；
//   ⑧ insert 之后 delete：产物逐字节回到源文件；两条入口在删键上也逐位相同。
//
// 构建：src/operators/CMakeLists.txt 的 motion_edit_invoke_identity_test 目标（源文件放 tests/，
// 目标声明放模块 —— 与 tests/test_12_motion_sampler_key_order.cpp 同一个形状）。
// 驱动：tests/test_32_invoke_identity.py（缺二进制 = 失败，不 skip）。退出码 0 = 全过。
// **故意不用 assert**：Release 构建会把它优化掉。
#include "core/scene.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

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

// 骨段里每条记录的帧号（票 32 的记录摆放规则要在**两条新键**上也可判）：
// 顺序必须是「按帧号升序」（同一个锚组里，draft_from_motion 按帧号喂入 ⇒ stable_sort 保住这个顺序）。
std::vector<unsigned> bone_frames_of(const std::string& bone, const std::vector<std::uint8_t>& blob) {
    std::vector<unsigned> frames;
    // VMD 的名字段是 CP932：先按同一把尺子编码再比（io/text_encoding.h 是唯一实现）。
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

// 票 17 的钩子的**计数版**（本票只用它证明「恰好一次」；撤销策略不是本票的事）。
//
// ★ 票 17 授权改动 ★：载荷从一条键的记录（BoneKeyEditRecord）换成了**异构 delta**里的一条
//（EditDelta / BoneKeyDelta，见 operators/interaction_context.h）—— **判据一个字都没放宽**：
// 仍然是「一次改动恰好一条 delta、no-op 零条」。换的只是读法（inserted/changed 拆成
// had_key/has_key 两格，多了 track_created 这一位）。
class CountingJournal : public mmdm::EditJournal {
public:
    void record(const mmdm::EditDelta& delta) override { records.push_back(delta); }
    std::vector<mmdm::EditDelta> records;
};

}  // namespace

int main(int argc, char** argv) {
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

    // ---- ① execute 入口（读文件 -> 栈上的会话 -> 核心 -> 写盘）----
    mmdm::Params execute_params = params;
    execute_params["model"] = model_path;
    execute_params["motion"] = motion_path;
    execute_params["output"] = set_output;
    mmdm::OperatorResult execute_result;
    std::string problem;
    const mmdm::RunStatus execute_status = mmdm::run_operator("motion_set_key", execute_params, execute_result, &problem);
    check(execute_status == mmdm::RunStatus::Ok && execute_result.ok,
          "execute motion_set_key ran and judged ok (status=" + std::to_string(static_cast<int>(execute_status)) +
              ", problem='" + problem + "'):\n" + join(execute_result.log));
    std::vector<std::uint8_t> execute_bytes;
    check(read_bytes(set_output, execute_bytes), "execute wrote the product: " + set_output);
    check(execute_bytes.size() == source_bytes.size() + 111,
          "the product is exactly ONE 111 byte record longer than the source (" + std::to_string(execute_bytes.size()) +
              " vs " + std::to_string(source_bytes.size()) + ")");

    // ---- ② 两个实例的会话，active_model = 1（★ 故意不是 #0 ★）----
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
    const mmdm::InvokeStatus invoke_status =
        mmdm::run_operator_invoke("motion_set_key", params, ctx, invoke_result, &problem);
    check(invoke_status == mmdm::InvokeStatus::Ok && invoke_result.ok,
          "invoke motion_set_key ran and judged ok (status=" + std::to_string(static_cast<int>(invoke_status)) +
              ", problem='" + problem + "'):\n" + join(invoke_result.log));

    // ---- ③ 逐位相同 ----
    const std::vector<std::uint8_t> invoked = session_bytes(scene.models[1], camera1);
    check(invoked == execute_bytes,
          "★ execute's bytes == invoke's session bytes (byte for byte)" + bytes_report(invoked, execute_bytes));
    // ---- ④ 另一个实例一个字节都没动 ----
    const std::vector<std::uint8_t> untouched = session_bytes(scene.models[0], camera0);
    check(untouched == source_bytes, "the OTHER model instance was not touched at all" + bytes_report(untouched, source_bytes));
    // ---- ⑤ journal：真的改了恰好一次 ----
    check(journal.records.size() == 1,
          "the journal got exactly ONE record (got " + std::to_string(journal.records.size()) + ")");
    // 票 17：一次插入 = had_key=false / has_key=true / track_created=true（骨 '右胸１' 这类轨在源里没有）
    // 或 false（轨已存在）——这里只钉"插入"那一半与 file_record=-1（源里没有这条记录）。
    check(!journal.records.empty() && journal.records[0].kind == mmdm::EditDeltaKind::BoneKey &&
              journal.records[0].bone.model == 1 && !journal.records[0].bone.had_key &&
              journal.records[0].bone.has_key && journal.records[0].bone.after.file_record == -1,
          std::string("the delta says model=1 had_key=false has_key=true after.file_record=-1") +
              (journal.records.empty() ? " (no record at all)" : ""));
    // ---- ⑤2 同一条编辑再来一次 = no-op：不推 journal、字节不变 ----
    mmdm::OperatorResult repeat_result;
    const mmdm::InvokeStatus repeat_status =
        mmdm::run_operator_invoke("motion_set_key", params, ctx, repeat_result, &problem);
    check(repeat_status == mmdm::InvokeStatus::Ok && repeat_result.ok,
          "repeating the same edit is a no-op that still judges ok (status=" +
              std::to_string(static_cast<int>(repeat_status)) + "):\n" + join(repeat_result.log));
    check(journal.records.size() == 1 && session_bytes(scene.models[1], camera1) == invoked,
          "the repeat did NOT call the journal and did not change a byte (records=" +
              std::to_string(journal.records.size()) + ")");

    // ---- ⑤3 同一条轨上**两次插入**：新键之间必须按帧号升序（锚规则的同一组内顺序）----
    {
        const unsigned second_frame = static_cast<unsigned>(std::stoul(params["frame"])) + 5;
        mmdm::Params second = params;
        second["frame"] = std::to_string(second_frame);
        mmdm::OperatorResult second_result;
        const mmdm::InvokeStatus second_status =
            mmdm::run_operator_invoke("motion_set_key", second, ctx, second_result, &problem);
        check(second_status == mmdm::InvokeStatus::Ok && second_result.ok,
              "a second insert on the SAME track ran and judged ok:\n" + join(second_result.log));
        const unsigned first_frame = static_cast<unsigned>(std::stoul(params["frame"]));
        const std::vector<unsigned> frames = bone_frames_of(params["bone"], session_bytes(scene.models[1], camera1));
        // ★ 只判**新插入的那两条**的先后 ★：源文件自己的那条轨本来就可能不是按帧号升序的
        // （那份第三方动作见证 有 （数量按政策移除）这样的轨，左腕 就在里面），拿整条轨去判会红在源数据上，判错了东西。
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
        const mmdm::InvokeStatus undo_status =
            mmdm::run_operator_invoke("motion_delete_key", undo, ctx, undo_result, &problem);
        check(undo_status == mmdm::InvokeStatus::Ok && undo_result.ok,
              "the undo of the second insert ran and judged ok (status=" +
                  std::to_string(static_cast<int>(undo_status)) + "):\n" + join(undo_result.log));
        check(session_bytes(scene.models[1], camera1) == invoked,
              "after the undo the session is back to the one-insert state" +
                  bytes_report(session_bytes(scene.models[1], camera1), invoked));
    }

    // ---- ⑥ invoke 拒绝 --model/--motion/--output（不静默忽略）----
    mmdm::Params with_output = params;
    with_output["output"] = never_output;
    mmdm::OperatorResult refused_result;
    const mmdm::InvokeStatus refused_status =
        mmdm::run_operator_invoke("motion_set_key", with_output, ctx, refused_result, &problem);
    check(refused_status == mmdm::InvokeStatus::Ok && !refused_result.ok &&
              join(refused_result.log).find("--output") != std::string::npos,
          "invoke refuses --output instead of silently ignoring it:\n" + join(refused_result.log));
    {
        std::vector<std::uint8_t> must_not_exist;
        check(!read_bytes(never_output, must_not_exist), "the refused invoke left NO file behind: " + never_output);
    }

    // ---- ⑦ 未知骨点名拒绝 ----
    mmdm::Params unknown_bone = params;
    unknown_bone["bone"] = "this-bone-does-not-exist-in-this-model";
    mmdm::OperatorResult unknown_result;
    mmdm::run_operator_invoke("motion_set_key", unknown_bone, ctx, unknown_result, &problem);
    const std::string unknown_text = join(unknown_result.log);
    check(!unknown_result.ok && unknown_text.find("this-bone-does-not-exist-in-this-model") != std::string::npos &&
              unknown_text.find("motion_set_key") != std::string::npos,
          "an unknown bone is a NAMED refusal (not a silent skip):\n" + unknown_text);

    // ---- ⑧ insert 之后 delete：逐字节回到源文件；两条入口在删键上也逐位相同 ----
    mmdm::Params delete_params;
    delete_params["bone"] = params["bone"];
    delete_params["frame"] = params["frame"];
    mmdm::Params delete_execute = delete_params;
    delete_execute["model"] = model_path;
    delete_execute["motion"] = set_output;   // 从**编辑过的**文件出发
    delete_execute["output"] = delete_output;
    mmdm::OperatorResult delete_result;
    const mmdm::RunStatus delete_status =
        mmdm::run_operator("motion_delete_key", delete_execute, delete_result, &problem);
    check(delete_status == mmdm::RunStatus::Ok && delete_result.ok,
          "execute motion_delete_key ran and judged ok:\n" + join(delete_result.log));
    std::vector<std::uint8_t> delete_bytes;
    read_bytes(delete_output, delete_bytes);
    check(delete_bytes == source_bytes,
          "insert then delete gives the SOURCE file back byte for byte" + bytes_report(delete_bytes, source_bytes));
    mmdm::OperatorResult invoke_delete;
    const mmdm::InvokeStatus invoke_delete_status =
        mmdm::run_operator_invoke("motion_delete_key", delete_params, ctx, invoke_delete, &problem);
    check(invoke_delete_status == mmdm::InvokeStatus::Ok && invoke_delete.ok,
          "invoke motion_delete_key ran and judged ok:\n" + join(invoke_delete.log));
    const std::vector<std::uint8_t> after_delete = session_bytes(scene.models[1], camera1);
    check(after_delete == source_bytes,
          "★ the delete entry is identical on both sides too" + bytes_report(after_delete, source_bytes));

    std::printf("%d/%d 检查通过\n", checks - failures, checks);
    return failures == 0 ? 0 : 1;
}
