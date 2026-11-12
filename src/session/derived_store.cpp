#include "session/derived_store.h"

#include "eval/internal_ik.h"
#include "io/json_writer.h"
#include "session/derived_bytes.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {

const char *derived_kind_name(DerivedKind kind) {
    switch (kind) {
    case DerivedKind::assembly:
        return "assembly";
    case DerivedKind::row_model_and_digests:
        return "row_model_and_digests";
    case DerivedKind::frames_and_records:
        return "frames_and_records";
    case DerivedKind::parsed_graphs:
        return "parsed_graphs";
    case DerivedKind::world_and_snapshot:
        return "world_and_snapshot";
    }
    return "unknown";
}

const IkConstraintGraph *DerivedStore::the_graph_parsed_for(const Identity &identity) const {
    for (const ParsedGraphSlot &slot : parsed_graphs) {
        if (slot.holds && slot.identity == identity)
            return &slot.graph;
    }
    return nullptr;
}

void DerivedStore::note_the_graph_parsed_for(const Identity &identity, IkConstraintGraph graph) const {
    for (ParsedGraphSlot &slot : parsed_graphs) {
        if (!slot.holds || slot.identity == identity) {
            slot.identity = identity;
            slot.graph = std::move(graph);
            slot.holds = true;
            return;
        }
    }
    ParsedGraphSlot fresh;
    fresh.identity = identity;
    fresh.graph = std::move(graph);
    fresh.holds = true;
    parsed_graphs.push_back(std::move(fresh));
}

const std::string *DerivedStore::CameraDigest::the_one_for(float wanted_aspect,
                                                           const CameraViewProjection &wanted) const {
    if (!holds || aspect != wanted_aspect)
        return nullptr;
    return std::memcmp(&matrices, &wanted, sizeof(wanted)) == 0 ? &value : nullptr;
}

const std::string &DerivedStore::CameraDigest::note(float wanted_aspect, const CameraViewProjection &wanted,
                                                    std::string digest) {
    holds = true;
    aspect = wanted_aspect;
    matrices = wanted;
    value = std::move(digest);
    return value;
}

const EditProductEvidence *DerivedStore::the_product_evidence_for(std::size_t model, const Identity &edit_version,
                                                                  long long value_sequence) const {
    if (model >= product_evidence.size())
        return nullptr;
    const ProductEvidenceSlot &held = product_evidence[model];
    return held.holds && held.edit_version == edit_version && held.value_sequence == value_sequence ? &held.evidence
                                                                                                    : nullptr;
}

void DerivedStore::note_the_product_evidence(std::size_t model, const Identity &edit_version, long long value_sequence,
                                             EditProductEvidence evidence) const {
    if (product_evidence.size() <= model)
        product_evidence.resize(model + 1);
    product_evidence[model].edit_version = edit_version;
    product_evidence[model].value_sequence = value_sequence;
    product_evidence[model].evidence = std::move(evidence);
    product_evidence[model].holds = true;
}

bool DerivedStore::the_state_still_answers(const AppStateStamp &now) const {
    return state.holds && state.stamp.the_same_version(now);
}

void DerivedStore::hold_the_state(const AppStateStamp &now, AppState snapshot) const {
    state.stamp = now;
    state.changes += 1;
    state.value = std::move(snapshot);
    state.holds = true;
}

long long DerivedLedger::held_total() const {
    long long total = 0;
    for (const long long one : held)
        total += one;
    return total;
}

namespace {

std::size_t strings_bytes(const std::vector<std::string> &texts) {
    std::size_t total = texts.size() * sizeof(std::string);
    for (const std::string &text : texts)
        total += text.size();
    return total;
}

std::size_t bytes_of(const AppState &state) {
    std::size_t total = state.model_path.size() + state.motion_path.size() + state.model_name.size() +
                        state.model_identity.size() + state.model_reference.size() + state.edit_identity.size() +
                        state.history_cell_identity.size() + state.selected_bone_name.size() +
                        state.selected_morph.size() + state.selected_controller.size() + state.project_path.size() +
                        state.profile.size() + state.profile_origin.size() + state.pose_sha256.size() +
                        state.preview.size() + state.render_device.size();
    total += strings_bytes(state.model_order);
    total += strings_bytes(state.selected_bones);
    total += strings_bytes(state.selected_morphs);
    total += strings_bytes(state.gesture_bones);
    total += strings_bytes(state.gesture_morphs);
    total += state.selected_bone_indices.size() * sizeof(int);
    total += state.selected_morph_indices.size() * sizeof(int);
    return total;
}

std::size_t bytes_of(const AppStateStamp &stamp) {
    //   Four identities (the save point, the edit data, the view, the history's cell) and the four strings.
    return stamp.render_device.size() + stamp.project_path.size() + stamp.project_format.size() +
           stamp.model_reference.size() + 4 * sizeof(Identity);
}

std::size_t bytes_of(const EditProductEvidence &evidence) { return evidence.sha256.size() + evidence.problem.size(); }

std::size_t bytes_of(const IkConstraintGraph &graph) {
    std::size_t total = graph.model_name.size();
    total += graph.constraints.size() * sizeof(IkConstraint);
    for (const IkConstraint &constraint : graph.constraints) {
        total += constraint.name.size() + constraint.end_name.size() + constraint.goal_bone_name.size() +
                 constraint.goal_controller.size() + constraint.pole_controller.size();
        total += constraint.links.size() * sizeof(IkConstraintLink);
        for (const IkConstraintLink &link : constraint.links)
            total += link.bone_name.size();
    }
    return total;
}

std::size_t bytes_of(const PhysicsBoneSet &set) {
    std::size_t total = 0;
    for (const std::vector<std::vector<std::string>> *rows : {&set.bones, &set.morphs, &set.controllers}) {
        total += rows->size() * sizeof(std::vector<std::string>);
        for (const std::vector<std::string> &one : *rows)
            total += strings_bytes(one);
    }
    return total;
}

std::size_t bytes_of(const DerivedStore::StateSnapshot &snapshot) {
    return snapshot.holds ? bytes_of(snapshot.value) + bytes_of(snapshot.stamp) : 0;
}

std::size_t bytes_of(const DerivedStore::ProductEvidenceSlot &slot) { return slot.holds ? bytes_of(slot.evidence) : 0; }

std::size_t bytes_of(const DerivedStore::ParsedGraphSlot &slot) { return slot.holds ? bytes_of(slot.graph) : 0; }

//   A derivation that could not run leaves no graph: it still costs the text it was asked for and nothing else.
std::size_t bytes_of(const DerivedGraph &slot) {
    return slot.asset.size() + slot.text.size() + (slot.graph == nullptr ? 0 : bytes_of(*slot.graph));
}

}

long long DerivedStore::held_of(DerivedKind kind) const {
    switch (kind) {
    case DerivedKind::assembly:
        return static_cast<long long>(assembly.resident_bytes());
    case DerivedKind::row_model_and_digests: {
        long long total = 0;
        if (row_model.holds) {
            if (row_model.cursor != row_model_measured_at) {
                row_model_measured_at = row_model.cursor;
                row_model_bytes = static_cast<long long>(strings_bytes(row_model.rows.roots));
                row_model_bytes += static_cast<long long>(row_model.rows.rows.size() * sizeof(Row));
                for (const Row &row : row_model.rows.rows) {
                    row_model_bytes +=
                        static_cast<long long>(row.identity.tag.size() + row.name.size() + row.kind_text.size() +
                                               row.parent.size() + row.key_frames.size() * sizeof(FrameIndex));
                }
            }
            total += row_model_bytes;
        } else {
            row_model_measured_at = -1;
            row_model_bytes = 0;
        }
        for (const ProductEvidenceSlot &slot : product_evidence)
            total += static_cast<long long>(bytes_of(slot));
        total += camera_digest.holds ? static_cast<long long>(camera_digest.value.size()) : 0;
        return total;
    }
    case DerivedKind::frames_and_records: {
        long long total = static_cast<long long>(frames.resident_bytes());
        for (const auto &one : records)
            total += static_cast<long long>(derived_bytes_of(one.second));
        return total;
    }
    case DerivedKind::parsed_graphs: {
        long long total = 0;
        for (const ParsedGraphSlot &slot : parsed_graphs)
            total += static_cast<long long>(bytes_of(slot));
        for (const DerivedGraph &slot : derived_graphs)
            total += static_cast<long long>(bytes_of(slot));
        return total;
    }
    case DerivedKind::world_and_snapshot: {
        long long total = static_cast<long long>(bytes_of(state));
        for (const std::pair<Identity, PhysicsBoneSet> &held : physical_bone_sets)
            total += static_cast<long long>(bytes_of(held.second));
        return total;
    }
    }
    return 0;
}

long long DerivedStore::drop_one_frame_or_record() const {
    if (!records.empty()) {
        const auto one = records.begin();
        const long long freed = static_cast<long long>(derived_bytes_of(one->second));
        records.erase(one);
        return freed;
    }
    const FrameCacheEntry *oldest = frames.oldest();
    if (oldest == nullptr)
        return 0;
    const long long freed = static_cast<long long>(derived_bytes_of(*oldest));
    frames.evict_oldest();
    return freed;
}

namespace {

long long drop_one_derived_graph(std::vector<DerivedGraph> &slots) {
    if (slots.empty())
        return 0;
    const long long freed = static_cast<long long>(bytes_of(slots.front()));
    slots.erase(slots.begin());
    return freed;
}

long long drop_one_parsed_graph(std::vector<DerivedStore::ParsedGraphSlot> &slots) {
    for (DerivedStore::ParsedGraphSlot &slot : slots) {
        if (!slot.holds)
            continue;
        const long long freed = static_cast<long long>(bytes_of(slot));
        slot.holds = false;
        slot.identity = Identity{};
        slot.graph = IkConstraintGraph{};
        return freed;
    }
    return 0;
}

}

long long DerivedStore::evict_one(DerivedKind kind) const {
    switch (kind) {
    case DerivedKind::assembly: {
        const long long before = held_of(kind);
        assembly = ViewportAssembly{};
        return before - held_of(kind);
    }
    case DerivedKind::row_model_and_digests: {
        const long long before = held_of(kind);
        row_model = RowModelSlot{};
        product_evidence.clear();
        camera_digest = CameraDigest{};
        row_model_measured_at = -1;
        row_model_bytes = 0;
        return before - held_of(kind);
    }
    case DerivedKind::frames_and_records:
        return drop_one_frame_or_record();
    case DerivedKind::parsed_graphs:
        return drop_one_parsed_graph(parsed_graphs) + drop_one_derived_graph(derived_graphs);
    case DerivedKind::world_and_snapshot:
        return 0;
    }
    return 0;
}

void DerivedStore::settle() const {
    for (int at = 0; at < kDerivedKindCount; at++)
        ledger.held[at] = held_of(static_cast<DerivedKind>(at));
    for (int at = 0; at < static_cast<int>(DerivedKind::world_and_snapshot); at++) {
        if (ledger.held_total() <= budget_bytes)
            break;
        //   这一类丢到空为止（帧缓存与记名是一格一条地丢），然后换下一类。
        while (ledger.held_total() > budget_bytes) {
            const long long freed = evict_one(static_cast<DerivedKind>(at));
            if (freed <= 0) {
                ledger.held[at] = 0;
                break;
            }
            ledger.held[at] = ledger.held[at] > freed ? ledger.held[at] - freed : 0;
            ledger.evicted[at] += 1;
        }
    }
}

void DerivedStore::note_a_frame_query(bool answered) const {
    frames_asked += 1;
    if (answered)
        frames_answered += 1;
}

std::string DerivedStore::ledger_json() const {
    std::string held;
    std::string evicted;
    for (int at = 0; at < kDerivedKindCount; at++) {
        const std::string name = derived_kind_name(static_cast<DerivedKind>(at));
        held += (at == 0 ? "" : ",") + json::quote(name) + ":" + json::integer(ledger.held[at]);
        evicted += (at == 0 ? "" : ",") + json::quote(name) + ":" + json::integer(ledger.evicted[at]);
    }
    long long parsed_graphs_held = 0;
    for (const ParsedGraphSlot &slot : parsed_graphs)
        parsed_graphs_held += slot.holds ? 1 : 0;
    const double hit_rate =
        frames_asked > 0 ? static_cast<double>(frames_answered) / static_cast<double>(frames_asked) : 0.0;
    return "{\"version\":" + json::integer(kDerivedLedgerVersion) + ",\"budget_bytes\":" + json::integer(budget_bytes) +
           ",\"held_bytes\":" + json::integer(ledger.held_total()) + ",\"held\":{" + held + "},\"evicted\":{" +
           evicted + "},\"frames_held\":" + json::integer(static_cast<long long>(frames.size())) +
           ",\"records_held\":" + json::integer(static_cast<long long>(records.size())) +
           ",\"parsed_graphs_held\":" + json::integer(parsed_graphs_held) +
           ",\"states_computed\":" + json::integer(state.changes) + ",\"frames_asked\":" + json::integer(frames_asked) +
           ",\"frames_answered\":" + json::integer(frames_answered) + ",\"frame_hit_rate\":" + json::number(hit_rate) +
           "}";
}

std::string DerivedStore::ledger_text() const {
    std::string held;
    std::string evicted;
    for (int at = 0; at < kDerivedKindCount; at++) {
        held += (at == 0 ? "" : " ") + std::string(derived_kind_name(static_cast<DerivedKind>(at))) + "=" +
                std::to_string(ledger.held[at]);
        evicted += (at == 0 ? "" : "/") + std::to_string(ledger.evicted[at]);
    }
    return "held " + std::to_string(ledger.held_total()) + " of " + std::to_string(budget_bytes) + " bytes (" + held +
           "); evicted " + evicted + "; states computed " + std::to_string(state.changes) + "; frames asked " +
           std::to_string(frames_asked) + " answered " + std::to_string(frames_answered);
}

}
}
