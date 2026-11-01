// 机读行：一行一件事实，每行带名字与格数；判据只读这些行，不读 src/ 下的文本。
// 不带参数：这一次的读数（三条自检、会话状态那一格的声明表、会话动作的声明表）。
// --answers：只打那几份文档本身（判据按产品自己的 JSON 读它们，不读别的）。
#include "session/session_decls.h"
#include "session/session_state.h"

#include <cstdio>
#include <string>
#include <utility>
#include <vector>

namespace {

std::string cell(const char* key, const std::string& value) { return std::string(key) + "=" + value; }

//  没有这一条时 const char* 会走 bool 那条重载（指针转 bool 是标准转换，比 std::string 更近）
std::string cell(const char* key, const char* value) { return cell(key, std::string(value)); }

std::string cell(const char* key, std::size_t value) { return cell(key, std::to_string(value)); }

std::string cell(const char* key, int value) { return cell(key, std::to_string(value)); }

std::string cell(const char* key, bool value) { return cell(key, std::string(value ? "1" : "0")); }

//  格数打在行尾、数的是它前面的格：读者拿它判这一行是不是它认得的那一行，而不是照位置硬读
void add_row(std::vector<std::string>& lines, const char* tag, const std::vector<std::string>& cells) {
    std::string line = tag;
    for (const std::string& one : cells) line += " " + one;
    line += " " + cell("cells", cells.size());
    lines.push_back(line);
}

const char* when_name(mmdm::session::SessionCellWhen when) {
    switch (when) {
    case mmdm::session::SessionCellWhen::Always: return "Always";
    case mmdm::session::SessionCellWhen::WithTheSession: return "WithTheSession";
    case mmdm::session::SessionCellWhen::WhenEvidenceIsNamed: return "WhenEvidenceIsNamed";
    case mmdm::session::SessionCellWhen::WhenAppearanceIsNamed: return "WhenAppearanceIsNamed";
    case mmdm::session::SessionCellWhen::WhenDigestIsNamed: return "WhenDigestIsNamed";
    case mmdm::session::SessionCellWhen::WhenTheDigestIsAboutAFrame: return "WhenTheDigestIsAboutAFrame";
    case mmdm::session::SessionCellWhen::WhenTheIkGraphIsNamed: return "WhenTheIkGraphIsNamed";
    case mmdm::session::SessionCellWhen::WhenTheControllerValueIsNamed: return "WhenTheControllerValueIsNamed";
    case mmdm::session::SessionCellWhen::WhenTheCurrentModelIsNamed: return "WhenTheCurrentModelIsNamed";
    case mmdm::session::SessionCellWhen::WhenModelUsageIsNamed: return "WhenModelUsageIsNamed";
    }
    return "unknown";
}

const char* kind_name(mmdm::session::SessionDeclKind kind) {
    switch (kind) {
    case mmdm::session::SessionDeclKind::Action: return "Action";
    case mmdm::session::SessionDeclKind::NamedReading: return "NamedReading";
    case mmdm::session::SessionDeclKind::Count: return "Count";
    }
    return "unknown";
}

//  声明自己那一格：Visible 进清单，Internal 只留给按名调用。判据拿它与注册表报的那一格对账。
const char* visibility_name(mmdm::OperatorVisibility visibility) {
    return visibility == mmdm::OperatorVisibility::Internal ? "internal" : "visible";
}

typedef mmdm::OperatorResult (*RunPointer)(mmdm::ReadingContext&, const mmdm::Params&, const std::string&);
typedef std::string (*RefusalPointer)(const mmdm::ReadingContext&, const mmdm::Params&,
                                     const std::string&);

//  实现是函数指针：两行用上同一份实现就拿到同一个号，判据据此判「一行一个实现」
int implementation_id(std::vector<std::pair<RunPointer, RefusalPointer> >& seen,
                      const mmdm::session::SessionDecl& row) {
    if (row.impl.run == nullptr && row.impl.refusal == nullptr) return 0;
    for (std::size_t i = 0; i < seen.size(); ++i) {
        if (seen[i].first == row.impl.run && seen[i].second == row.impl.refusal) {
            return static_cast<int>(i) + 1;
        }
    }
    seen.push_back(std::make_pair(row.impl.run, row.impl.refusal));
    return static_cast<int>(seen.size());
}

mmdm::session::SessionStateCells filled_cells() {
    mmdm::session::SessionStateCells cells;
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
    //  03：当前模型这一格有"没有"那一档，探针的这一份有（身份与名字一起报）。
    cells.current_model.present = true;
    cells.current_model.index = 3;
    cells.model_identity = "#4";
    cells.bones = 206;
    cells.changes = 42;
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

void print_answers() {
    mmdm::session::SessionState empty;
    empty.surface = "probe";
    std::printf("SHAPE-NO-SESSION %s\n", mmdm::session::session_state_text(empty).c_str());

    mmdm::session::SessionStateCells cells = filled_cells();
    mmdm::session::SessionState full;
    full.surface = "probe";
    full.has_session = true;
    full.cells = &cells;
    std::printf("SHAPE-FULL %s\n", mmdm::session::session_state_text(full).c_str());

    mmdm::session::SessionEvidence evidence;
    evidence.product_bytes = 1234;
    evidence.product_sha256 = "0f0f0f0f";
    mmdm::session::SessionAppearance appearance;
    appearance.identity = "frame=7 start=0 preview=real-time session=3 edit=1 count=206";
    appearance.batch_sha256 = "1e1e1e1e";
    appearance.frame = 7;
    appearance.vertices = 4096;
    appearance.indices = 8192;
    mmdm::session::SessionDigest digest;
    digest.scope = "edit_data";
    digest.value = "2d2d2d2d";
    digest.frame = -1;
    mmdm::session::SessionState named;
    named.surface = "probe";
    named.has_session = true;
    named.cells = &cells;
    named.evidence = &evidence;
    std::printf("SHAPE-EVIDENCE-ONLY %s\n", mmdm::session::session_state_text(named).c_str());
    named.evidence = nullptr;
    named.appearance = &appearance;
    std::printf("SHAPE-APPEARANCE-ONLY %s\n", mmdm::session::session_state_text(named).c_str());
    named.appearance = nullptr;
    named.digest = &digest;
    std::printf("SHAPE-DIGEST-ONLY %s\n", mmdm::session::session_state_text(named).c_str());
    named.evidence = &evidence;
    named.appearance = &appearance;
    std::printf("SHAPE-NAMED-NOT-ABOUT-A-FRAME %s\n", mmdm::session::session_state_text(named).c_str());
    digest.frame = 7;
    std::printf("SHAPE-NAMED %s\n", mmdm::session::session_state_text(named).c_str());
}

void check_row(std::vector<std::string>& lines, std::vector<std::string>& problems, const char* name,
               bool ok, const std::string& why) {
    add_row(lines, "SESSIONCHECK", {cell("name", name), cell("ok", ok)});
    if (!ok) problems.push_back(std::string(name) + ": " + why);
}

}

int main(int argc, char** argv) {
    if (argc > 1 && std::string(argv[1]) == "--answers") {
        print_answers();
        return 0;
    }

    std::vector<std::string> lines;
    std::vector<std::string> problems;

    const std::vector<mmdm::session::SessionCellDecl>& table = mmdm::session::session_state_cells();
    std::string names;
    for (const mmdm::session::SessionCellDecl& decl : table) {
        if (!names.empty()) names += " ";
        names += decl.name;
    }
    check_row(lines, problems, "cells-declared", !table.empty(),
              "the typed table declares no cell at all (" + names + ")");
    bool unique = true;
    for (std::size_t i = 0; i < table.size() && unique; ++i) {
        for (std::size_t j = i + 1; j < table.size(); ++j) {
            if (std::string(table[i].name) == table[j].name) unique = false;
        }
    }
    check_row(lines, problems, "cells-unique", unique, "a cell name is declared twice (" + names + ")");
    mmdm::session::SessionState empty;
    empty.surface = "probe";
    const std::string empty_text = mmdm::session::session_state_text(empty);
    check_row(lines, problems, "no-session-answer",
              empty_text == "{\"surface\":\"probe\",\"has_session\":false}",
              "the no-session answer is not exactly those two cells (" + empty_text + ")");

    for (const mmdm::session::SessionCellDecl& decl : table) {
        add_row(lines, "SESSIONCELL", {cell("name", decl.name), cell("when", when_name(decl.when))});
    }

    const std::vector<mmdm::session::SessionDecl>& rows = mmdm::session::session_decls();
    std::vector<std::pair<RunPointer, RefusalPointer> > seen;
    for (const mmdm::session::SessionDecl& row : rows) {
        const std::string face = row.face_note.empty() ? row.name : std::string("-");
        add_row(lines, "SESSIONDECL",
                {cell("name", row.name), cell("kind", kind_name(row.kind)),
                 cell("live_session", row.needs_a_live_session), cell("creates", row.creates_the_session),
                 cell("face", face), cell("visibility", visibility_name(row.visibility)),
                 cell("params", row.params.size()), cell("impl", implementation_id(seen, row))});
    }

    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", lines.size() + problems.size());
    for (const std::string& line : lines) std::printf("%s\n", line.c_str());
    for (const std::string& problem : problems) std::printf("PROBLEM %s\n", problem.c_str());
    return problems.empty() ? 0 : 1;
}
