// 票 02 的器械：会话状态那一份（信封 3 格 + 会话自己 23 格 + 点名才给的三族读数）的**形状**。
//
// 它只做一件事：把几份填好的结构喂给那个**唯一**的序列化点（operators/session_state.h 的
// session_state_text），把交出来的文本原样打出来 —— 判据按声明表逐格对账（有哪几格、按什么顺序、
// 哪几格什么时候缺席），并与前端那一侧的手拼作废相互印证。
//
// 为什么这个二进制本身就是一条证据：它**只链算子层**（mmdm_operators，不链 Qt），所以"这份形状住
// 在算子层那一侧、算子层读得到"是**链接期**说了算的：谁把它搬进 src/gui，这条目标就编不出来。
// 故意不用 assert：Release 构建把它优化掉（与 tests/test_32_invoke_identity.cpp 同一条理由）。
#include "operators/session_state.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

int checks = 0;
int failures = 0;

void check(bool ok, const std::string& what) {
    checks++;
    std::printf("[%s] decl: %s\n", ok ? " ok " : "FAIL", what.c_str());
    if (!ok) failures++;
}

//   每一格都填一个**认得出是哪一格**的值（判据按名字对账；这些值只在红了要人读的时候有用）。
mmdm::SessionStateCells filled_cells() {
    mmdm::SessionStateCells cells;
    cells.has_model = true;
    cells.has_motion = true;
    cells.model_path = "assets/probe.pmx";
    cells.motion_path = "assets/probe.vmd";
    cells.model_name = "probe model";
    cells.frame = 7;
    cells.world_frame = 5;
    cells.start_frame = 0;
    cells.end_frame = 120;
    cells.undo_depth = 3;
    cells.undo_cursor = 2;
    cells.selected_bone = 11;
    cells.selected_bone_name = "probe bone";
    cells.bones = 206;
    cells.account_lines = 42;
    cells.from_project = true;
    cells.project_path = "assets/probe.mmdm.json";
    cells.profile = "builtin-mmd";
    cells.substeps = 2;
    cells.step_seconds = 0.0125;
    cells.physics = true;
    cells.preview = "real-time";
    cells.dirty = true;
    return cells;
}

void print_text(const char* label, const mmdm::SessionState& state) {
    std::printf("%s %s\n", label, mmdm::session_state_text(state).c_str());
}

}  // namespace

int main() {
    const std::vector<mmdm::SessionCellDecl>& table = mmdm::session_state_cells();
    std::string names;
    for (const mmdm::SessionCellDecl& decl : table) {
        if (!names.empty()) names += " ";
        names += decl.name;
    }
    check(!table.empty(), "the typed source declares the cells of this document (" + names + ")");
    //   名字不重（重了就是"同一格交两次"）。
    bool unique = true;
    for (std::size_t i = 0; i < table.size() && unique; ++i) {
        for (std::size_t j = i + 1; j < table.size(); ++j) {
            if (std::string(table[i].name) == table[j].name) unique = false;
        }
    }
    check(unique, "not one cell name is declared twice");

    //   没有会话对象那条答案**逐字节**钉在这里：票面点名要它（以及键序）不变 —— 它就是信封那三格
    //   （session/session_state_json.cpp 的 session_state_json() 那条路交出来的东西：每一条会话动作的答案
    //   与控制端口那一格问的都是它，它把现读的会话填进这里的类型、再由上面那个序列化点交出文本）。
    mmdm::SessionState empty;
    empty.surface = "probe";
    empty.has_window = true;
    const std::string empty_text = mmdm::session_state_text(empty);
    check(empty_text == "{\"surface\":\"probe\",\"has_window\":true,\"has_session\":false}",
          "the no-session answer is still exactly those three cells (" + empty_text + ")");

    //   七份答案（判据按声明表逐格对账；顺序也在文本里，所以它同时钉住键序）。
    //   **每一族各单独来一份**：只点名一族的那份答案里别的族一格都不许有 —— 那几族各有各的指针，
    //   笼统地判"有人点了名"就会去读一份不存在的读数（这一票开发时正是这么炸过一次）。
    mmdm::SessionStateCells cells = filled_cells();
    mmdm::SessionState full;
    full.surface = "probe";
    full.has_window = true;
    full.has_session = true;
    full.cells = &cells;
    print_text("SHAPE-FULL", full);
    print_text("SHAPE-NO-SESSION", empty);

    mmdm::SessionEvidence evidence;
    evidence.product_bytes = 1234;
    evidence.product_sha256 = "0f0f0f0f";
    mmdm::SessionAppearance appearance;
    appearance.identity = "frame=7 start=0 preview=real-time session=3 edit=1 count=206";
    appearance.batch_sha256 = "1e1e1e1e";
    appearance.frame = 7;
    appearance.vertices = 4096;
    appearance.indices = 8192;
    mmdm::SessionDigest digest;
    digest.scope = "edit_data";
    digest.value = "2d2d2d2d";
    digest.frame = -1;   // 这一份与"某一帧"无关
    mmdm::SessionState named;
    named.surface = "probe";
    named.has_window = true;
    named.has_session = true;
    named.cells = &cells;
    named.evidence = &evidence;
    print_text("SHAPE-EVIDENCE-ONLY", named);
    named.evidence = nullptr;
    named.appearance = &appearance;
    print_text("SHAPE-APPEARANCE-ONLY", named);
    named.appearance = nullptr;
    named.digest = &digest;
    print_text("SHAPE-DIGEST-ONLY", named);
    named.evidence = &evidence;
    named.appearance = &appearance;
    print_text("SHAPE-NAMED-NOT-ABOUT-A-FRAME", named);
    digest.frame = 7;   // 这一份是"某一帧"的
    print_text("SHAPE-NAMED", named);

    std::printf("%d/%d 检查通过\n", checks - failures, checks);
    return failures == 0 ? 0 : 1;
}
