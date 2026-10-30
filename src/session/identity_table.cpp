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
    "the render_frame answer line's device counts (devices / targets / pipelines / static_geometry_uploads) and the"
    " bone overlay layer's own four (beats / rebuilds / expanded vertices / capacity)",
    nullptr};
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
const char *const kBoneMatrixStreamAdvance[] = {"assemble_viewport_scene (the beat half of one instance: its bone"
                                                " matrices, its morph weights and the version it carries)",
                                                nullptr};
const char *const kBoneMatrixStreamReaders[] = {
    "the device's own resident comparison (it uploads that half again only when this instance's version differs)",
    "the appearance account's instance_streams / instance_stream_whys rows (per instance in scene order)",
    "ViewportScene::written_instances", "viewport_scene_digest (the beat half of the batch digest)", nullptr};
const char *const kFrameCacheModelKeyAdvance[] = {"TimelineSession::remember_the_frame_in_the_cache()", nullptr};
const char *const kFrameCacheModelKeyReaders[] = {
    "the_entry_answers_this_model() (which model's result the entry still holds this beat)",
    "the cache_hits_by_model / cache_invalidations_by_model cells of timeline_dump", nullptr};
const char *const kSkinSerialAdvance[] = {"SkeletonEvaluator::skin()",
                                          "SkeletonEvaluator::note_the_summary_skinned_the_model()", nullptr};
const char *const kSkinSerialReaders[] = {
    "the per-model skins cell of the model_usage rows", "the skins / skins_per_model columns of timeline_dump",
    "the assembly's per-model skin rows (one write per skin of that model)", nullptr};

const std::vector<IdentityDecl> &table() {
    static const std::vector<IdentityDecl> rows = {
        {IdentityRow::EditVersion, "edit_version",
         "which version of the edit data the resident state and the cached frames were made from (the merged"
         " number: it moves when any model's edit data moved)",
         kEditVersionAdvance, kEditVersionReaders,
         "it is compared with the version a resident state or a cache entry recorded; one that has moved makes"
         " both of them stale",
         false, "tests/test_15_timeline.py::ScrubInvarianceTest::test_same_frame_from_three_paths_is_bit_identical",
         true},
        {IdentityRow::ModelEditVersion, "model_edit_version",
         "which version of one model's own edit data (its motion, its morph weights, its constraint graph) the"
         " derived state of that model was made from",
         kModelEditVersionAdvance, kModelEditVersionReaders,
         "an edit that names another model does not move it; the order, the camera track and a model coming or"
         " going move only the merged number",
         true,
         "tests/test_305_the_edit_invalidates_one_model.py::TheEditedModelIsTheOnlyOneInvalidatedTest::"
         "test_the_edit_version_belongs_to_the_model_it_names",
         true},
        {IdentityRow::GestureVersion, "gesture_version",
         "which candidate pose (a drag) the resident state was evaluated with", kGestureVersionAdvance,
         kGestureVersionReaders,
         "a new candidate, a drop, or opening the session: the resident state records the version it was made"
         " with",
         false,
         "tests/test_192_a_drag_is_a_beat_per_displayed_frame.py::TheDragFollowsEveryDisplayedFrameTest::"
         "test_the_picture_follows_every_dragged_frame_and_the_return_writes_what_you_saw",
         true},
        {IdentityRow::PoseSerial, "pose_serial",
         "which pose this evaluator has published (the n-th distinct pose, bit for bit)", kPoseSerialAdvance,
         kPoseSerialReaders, "a published pose that differs in any bone or any morph weight", true,
         "tests/test_306_the_pose_number_belongs_to_its_model.py::ThePoseNumberBelongsToItsModelTest::"
         "test_every_model_answers_with_its_own_pose_number",
         true},
        {IdentityRow::AssetIdentity, "asset_identity", "which asset a piece of asset geometry belongs to",
         kAssetIdentityAdvance, kAssetIdentityReaders,
         "the same file read again is the same identity; another path, or another byte / vertex / index /"
         " material count, is another asset",
         false,
         "tests/test_302_the_asset_key_is_the_file.py::TheKeyIsTheFileOnDiskTest::"
         "test_a_file_written_again_is_another_key",
         true},
        {IdentityRow::BatchIdentity, "batch_identity",
         "which batch of bytes the window was handed (frame, start, preview, pose number, edit version,"
         " instance count and sizes)",
         kBatchIdentityAdvance, kBatchIdentityReaders,
         "any cell of it moving: another frame, another pose number, another edit version, another instance or"
         " size",
         false,
         "tests/test_310_the_batch_identity_carries_the_per_instance_poses.py::"
         "TheBatchIdentityCarriesThePerInstancePosesTest::test_only_the_moved_instance_number_moves",
         true},
        {IdentityRow::OffscreenDevice, "offscreen_device",
         "which offscreen device and which target size the pictures are rendered with", kOffscreenDeviceAdvance,
         kOffscreenDeviceReaders,
         "another device, or another size (the target and its pipeline are bound to that"
         " pair)",
         false,
         "tests/test_293_the_offscreen_pictures_keep_their_device.py::"
         "TheFivePicturesOfOneSizeBuildTheDeviceOnceTest::test_every_step_of_the_same_size_rebuilds_nothing",
         true},
        {IdentityRow::ModelIdentity, "model_identity",
         "which model instance a call means and which one the project file writes", kModelIdentityAdvance,
         kModelIdentityReaders,
         "nothing: the numbers only grow, a removed model's number retires and is never handed out again", false,
         "tests/test_268_the_project_carries_model_identity.py::TheIdentityOfAModelTest::"
         "test_every_model_carries_an_identity_that_is_not_its_position",
         true},
        {IdentityRow::IkGraphSlot, "ik_graph_slot", "which model a constraint graph belongs to", kIkGraphSlotAdvance,
         kIkGraphSlotReaders,
         "a model leaving the scene takes its slot with it; a graph fits a model by its bone names and bone"
         " count, not by its slot",
         false,
         "tests/test_260_the_constraint_graph_follows_the_current_model.py::TheConstraintGraphFollowsTheCurrentModel::"
         "test_the_reading_answers_with_the_current_models_own_graph",
         true},
        {IdentityRow::FrameCacheEntry, "frame_cache_entry",
         "whether the bytes of this frame can be answered from the cache as a whole", kFrameCacheEntryAdvance,
         kFrameCacheEntryReaders,
         "the half every model shares moving (the session, the start frame, the preview, or an edit that named no"
         " model at all), the world's results going stale, the preview changing; an edit that names one model takes"
         " only that model's half of it (see frame_cache_model_key)",
         false,
         "tests/test_297_the_frame_cache_keeps_the_frame.py::TheCachedFrameIsTheFrameTest::"
         "test_the_hit_is_really_a_hit_and_the_last_request_of_the_walk",
         true},
        {IdentityRow::SessionSequence, "session_sequence",
         "which generation of this session the frame identities belong to", kSessionSequenceAdvance,
         kSessionSequenceReaders, "open() and switch_profile(): both replace the session's evaluator", false,
         "tests/test_271_the_two_identities_have_two_names.py::TheTwoIdentitiesHaveTwoNamesTest::"
         "test_the_frame_identity_says_which_open",
         true},
        {IdentityRow::BoneMatrixStream, "bone_matrix_stream",
         "which bytes one instance's bone matrix stream and morph weights are (the half that changes every beat),"
         " so the device can keep the ones it holds",
         kBoneMatrixStreamAdvance, kBoneMatrixStreamReaders,
         "another pose or another morph weight of that instance; the version is one digest over every model, so"
         " today any model moving moves every instance's number",
         true,
         "tests/test_326_the_account_says_which_instance_hit.py::TheInstanceStreamStandingTest::"
         "test_the_cell_says_which_instance_hit_and_which_one_was_written",
         true},
        {IdentityRow::FrameCacheModelKey, "frame_cache_model_key",
         "which version of one model's own edit data the cache entry of a frame was made from (one model's half of"
         " the entry's identity)",
         kFrameCacheModelKeyAdvance, kFrameCacheModelKeyReaders,
         "that model's own edit version moving; another model's edit does not move it, while the merged edit"
         " version does",
         true,
         "tests/test_324_the_cache_answers_one_model_at_a_time.py::TheCacheAccountsOneModelAtATimeTest::"
         "test_every_model_answers_with_its_own_cell",
         true},
        {IdentityRow::SkinSerial, "skin_serial",
         "how many times one model has been skinned (the n-th skin of that model is the result a reader of that"
         " number would share)",
         kSkinSerialAdvance, kSkinSerialReaders,
         "it never goes stale: a skin that would be made from another pose or other morph weights is another"
         " number",
         true,
         "tests/test_325_the_summary_skin_is_counted.py::TheSummarySkinIsCountedTest::"
         "test_the_summary_skin_shows_up_in_the_per_model_rows",
         true},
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
        out += ", \"per_model\": " + std::string(row.per_model ? "true" : "false");
        out += ", \"reader_test\": " + json::quote(row.reader_test);
        out += ", \"has_a_reading\": " + std::string(row.has_a_reading ? "true" : "false");
        out += "}";
    }
    out += "\n  ]";
    return out;
}

}
