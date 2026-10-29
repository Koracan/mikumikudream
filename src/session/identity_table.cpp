#include "session/identity_table.h"

#include "io/json_writer.h"

namespace mmdm {
namespace {

//   The advancing points and the readers are spelled here as the symbols of this tree carry them; a row
//   that lists two of them is saying the identity is advanced from two places, not hiding one of them.
const char *const kEditVersionAdvance[] = {"TimelineSession::note_edit_data_may_have_changed()", nullptr};
const char *const kEditVersionReaders[] = {
    "TimelineSession::same_frame_conditions()", "TimelineSession::frame_identity()",
    "the edit-data digest (named_edit_data_digest)", "AppSession::dirty (the save point)", nullptr};
const char *const kModelEditVersionAdvance[] = {"TimelineSession::note_edit_data_may_have_changed()", nullptr};
const char *const kModelEditVersionReaders[] = {"the per-model edit_version cell of the model_usage rows", nullptr};
const char *const kGestureVersionAdvance[] = {"TimelineSession::put_the_gesture()", nullptr};
const char *const kGestureVersionReaders[] = {"TimelineSession::same_frame_conditions() (gesture_unchanged)",
                                              "TimelineSession::beat_the_gesture()", nullptr};
const char *const kPoseSerialAdvance[] = {"apply_physics_write_back_and_collect (one published pose per model"
                                          " per trip)",
                                          nullptr};
const char *const kPoseSerialReaders[] = {"the assembly's per-instance pose identity (InstancePoseIdentity: the"
                                          " model's own number and that model's pose serial; the assembly decides"
                                          " per instance whether to write that instance's vertex stream again)",
                                          "the per-model pose_serial cell of the model_usage rows",
                                          "TimelineFrameIdentity (the pose: cell of every frame identity)",
                                          "content_digest (the pose_sha256 of a named frame)", nullptr};
const char *const kAssetIdentityAdvance[] = {"asset_identity_of (path, source bytes, vertex / index / material"
                                             " counts)",
                                             nullptr};
const char *const kAssetIdentityReaders[] = {"AssetGeometryCache::geometry_for()",
                                             "ViewportInstanceData::asset_geometry_reused",
                                             "the viewport ledger's asset_geometry_id / reused cells", nullptr};
const char *const kBatchIdentityAdvance[] = {"identity_of (frame, preview, pose number, edit version, instance"
                                             " count and sizes, and one identity per instance: its model's number"
                                             " and its pose serial)",
                                             nullptr};
const char *const kBatchIdentityReaders[] = {"the window's upload ledger (first and last identity)",
                                             "ViewportScene::identity", nullptr};
const char *const kOffscreenDeviceAdvance[] = {"OffscreenFrame::the_device_and_the_target_for()", nullptr};
const char *const kOffscreenDeviceReaders[] = {
    "the offscreen render path (which device and which target the pictures are drawn with)",
    "the render_frame answer line's four counts (devices / targets / pipelines / static_geometry_uploads)", nullptr};
const char *const kModelIdentityAdvance[] = {"TimelineSession::raise_the_identity_cursor()", nullptr};
const char *const kModelIdentityReaders[] = {"TimelineSession::model_order()", "every operator that names a model (#3)",
                                             "the project file's identity field", "the undo records", nullptr};
const char *const kIkGraphSlotAdvance[] = {"TimelineSession::grow_the_graph_slots()",
                                           "TimelineSession::move_the_model_slot()", nullptr};
const char *const kIkGraphSlotReaders[] = {"TimelineSession::ik_graph_of()",
                                           "TimelineSession::ik_graph_for_write_back()",
                                           "TimelineSession::run_the_ik_half()", nullptr};
const char *const kFrameCacheEntryAdvance[] = {"TimelineSession::remember_the_frame_in_the_cache()", nullptr};
const char *const kFrameCacheEntryReaders[] = {"TimelineSession::frame_state()", "TimelineSession::go_to()",
                                               "TimelineSession::digest_frame()",
                                               "TimelineSession::the_frame_is_cached()", nullptr};
const char *const kSessionSequenceAdvance[] = {"TimelineSession::begin_a_new_session_generation()", nullptr};
const char *const kSessionSequenceReaders[] = {"TimelineSession::frame_identity() (the session: cell)",
                                               "the cached frame identities", nullptr};

const std::vector<IdentityDecl> &table() {
    static const std::vector<IdentityDecl> rows = {
        {IdentityRow::EditVersion, "edit_version",
         "which version of the edit data the resident state and the cached frames were made from (the merged"
         " number: it moves when any model's edit data moved)",
         kEditVersionAdvance, kEditVersionReaders,
         "it is compared with the version a resident state or a cache entry recorded; one that has moved makes"
         " both of them stale",
         true},
        {IdentityRow::ModelEditVersion, "model_edit_version",
         "which version of one model's own edit data (its motion, its morph weights, its constraint graph) the"
         " derived state of that model was made from",
         kModelEditVersionAdvance, kModelEditVersionReaders,
         "an edit that names another model does not move it; the order, the camera track and a model coming or"
         " going move only the merged number",
         true},
        {IdentityRow::GestureVersion, "gesture_version",
         "which candidate pose (a drag) the resident state was evaluated with", kGestureVersionAdvance,
         kGestureVersionReaders,
         "a new candidate, a drop, or opening the session: the resident state records the version it was made"
         " with",
         true},
        {IdentityRow::PoseSerial, "pose_serial",
         "which pose this evaluator has published (the n-th distinct pose, bit for bit)", kPoseSerialAdvance,
         kPoseSerialReaders, "a published pose that differs in any bone or any morph weight", true},
        {IdentityRow::AssetIdentity, "asset_identity", "which asset a piece of asset geometry belongs to",
         kAssetIdentityAdvance, kAssetIdentityReaders,
         "the same file read again is the same identity; another path, or another byte / vertex / index /"
         " material count, is another asset",
         true},
        {IdentityRow::BatchIdentity, "batch_identity",
         "which batch of bytes the window was handed (frame, start, preview, pose number, edit version,"
         " instance count and sizes)",
         kBatchIdentityAdvance, kBatchIdentityReaders,
         "any cell of it moving: another frame, another pose number, another edit version, another instance or"
         " size",
         true},
        {IdentityRow::OffscreenDevice, "offscreen_device",
         "which offscreen device and which target size the pictures are rendered with", kOffscreenDeviceAdvance,
         kOffscreenDeviceReaders,
         "another device, or another size (the target and its pipeline are bound to that"
         " pair)",
         true},
        {IdentityRow::ModelIdentity, "model_identity",
         "which model instance a call means and which one the project file writes", kModelIdentityAdvance,
         kModelIdentityReaders,
         "nothing: the numbers only grow, a removed model's number retires and is never handed out again", true},
        {IdentityRow::IkGraphSlot, "ik_graph_slot", "which model a constraint graph belongs to", kIkGraphSlotAdvance,
         kIkGraphSlotReaders,
         "a model leaving the scene takes its slot with it; a graph fits a model by its bone names and bone"
         " count, not by its slot",
         true},
        {IdentityRow::FrameCacheEntry, "frame_cache_entry",
         "whether the bytes of this frame can be answered from the cache", kFrameCacheEntryAdvance,
         kFrameCacheEntryReaders,
         "the identity it was made under moving (the edit version, the session, the start frame or the preview),"
         " the world's results going stale, the preview changing, or the edit data being edited at all",
         true},
        {IdentityRow::SessionSequence, "session_sequence",
         "which generation of this session the frame identities belong to", kSessionSequenceAdvance,
         kSessionSequenceReaders, "open() and switch_profile(): both replace the session's evaluator", true},
    };
    return rows;
}

std::size_t count_of(const char *const *names) {
    std::size_t count = 0;
    while (names != nullptr && names[count] != nullptr)
        count++;
    return count;
}

std::string list_json(const char *const *names) {
    std::string out = "[";
    for (std::size_t at = 0; at < count_of(names); at++) {
        if (at != 0)
            out += ",";
        out += json::quote(names[at]);
    }
    return out + "]";
}

}

const std::vector<IdentityDecl> &identity_table() { return table(); }

std::string identity_table_json() {
    std::string out = "[";
    const std::vector<IdentityDecl> &rows = table();
    for (std::size_t at = 0; at < rows.size(); at++) {
        const IdentityDecl &row = rows[at];
        if (at != 0)
            out += ",";
        out += "\n    {\"name\": " + json::quote(row.name);
        out += ", \"answers\": " + json::quote(row.answers);
        out += ", \"advanced_by\": " + list_json(row.advanced_by);
        out += ", \"advancing_points\": " + json::integer(static_cast<long long>(count_of(row.advanced_by)));
        out += ", \"read_by\": " + list_json(row.read_by);
        out += ", \"invalidated_by\": " + json::quote(row.invalidated_by);
        out += ", \"has_a_reading\": " + std::string(row.has_a_reading ? "true" : "false");
        out += "}";
    }
    out += "\n  ]";
    return out;
}

}
