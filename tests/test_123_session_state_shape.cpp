// 故意不用 assert：Release 构建把它优化掉，判据里那句检查会静默消失
#include "session/session_state.h"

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
    cells.render_device = "cpu";
    return cells;
}

void print_text(const char* label, const mmdm::SessionState& state) {
    std::printf("%s %s\n", label, mmdm::session_state_text(state).c_str());
}

}

int main() {
    const std::vector<mmdm::SessionCellDecl>& table = mmdm::session_state_cells();
    std::string names;
    for (const mmdm::SessionCellDecl& decl : table) {
        if (!names.empty()) names += " ";
        names += decl.name;
    }
    check(!table.empty(), "the typed source declares the cells of this document (" + names + ")");
    bool unique = true;
    for (std::size_t i = 0; i < table.size() && unique; ++i) {
        for (std::size_t j = i + 1; j < table.size(); ++j) {
            if (std::string(table[i].name) == table[j].name) unique = false;
        }
    }
    check(unique, "not one cell name is declared twice");

    mmdm::SessionState empty;
    empty.surface = "probe";
    const std::string empty_text = mmdm::session_state_text(empty);
    check(empty_text == "{\"surface\":\"probe\",\"has_session\":false}",
          "the no-session answer is still exactly those two cells (" + empty_text + ")");

    mmdm::SessionStateCells cells = filled_cells();
    mmdm::SessionState full;
    full.surface = "probe";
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
    digest.frame = -1;
    mmdm::SessionState named;
    named.surface = "probe";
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
    digest.frame = 7;
    print_text("SHAPE-NAMED", named);

    std::printf("%d/%d 检查通过\n", checks - failures, checks);
    return failures == 0 ? 0 : 1;
}
