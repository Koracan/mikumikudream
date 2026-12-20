#define MMDM_ANALYSIS_SETTLED_FRAME(X) \
    X(Required, long long, frame, "export preview frame from start_frame through max_key_frame, inclusive. Reads the edited " \
        "motion, not an uncommitted gesture. The cursor does not move")

#define MMDM_ANALYSIS_BONE_WORLD(X) \
    MMDM_ANALYSIS_SETTLED_FRAME(X) \
    X(Required, Texts, bones, "the bones this call reads, by the names the model carries, in the order the answer keeps: at most" \
        " 32. A name the model does not carry is refused and named, not answered as zero; a controller this" \
        " model's chains name has a value, not a world matrix") \
    X(Optional, std::string_view, model, kModelNamedHelp)
MMDM_CALL(bone_world_matrices, NoReport, MMDM_ANALYSIS_BONE_WORLD)
#undef MMDM_ANALYSIS_BONE_WORLD

#define MMDM_ANALYSIS_CROSSINGS(X) \
    MMDM_ANALYSIS_SETTLED_FRAME(X) \
    X(Optional, PoseGroups, candidates, "bone names mapped to key-space rotations [x, y, z, w], e.g. [{\"foot\": [0, 0, 0, 1]}, {}]. " \
        "Use [{}] to measure the frame itself. Unchanged rotations also count as no turn. Omit or pass [] for no " \
        "candidate measurements. At most 32 candidates and 96 rotations in total") \
    X(Optional, double, reach_cm, "exclusive upper depth limit in centimetres (default 2). Deeper crossings are not counted. " \
        "Larger values cost more; use groups to narrow the search") \
    X(Optional, TextGroups, groups, "compare only bones in different groups, e.g. [[\"arm\"], [\"torso\", \"chest\"]]. Omit or pass [] " \
        "for the whole model. Otherwise specify 2 to 8 groups and at most 128 names in total. Each group needs " \
        "vertices and triangles. Unknown bones and bones shared across groups are refused") \
    X(Required, double, min_depth_cm, "exclusive lower depth limit in centimetres. Must be nonnegative and less than reach_cm. " \
        "Use 0 to count all positive depths below reach_cm") \
    X(Optional, long long, k, "maximum bone pairs per list, from 0 (default, totals only) to 16. Largest absolute change in " \
        "depth first, then deepest crossing, then most points. Group pairs are never truncated")
MMDM_CALL(crossings, NoReport, MMDM_ANALYSIS_CROSSINGS)
#undef MMDM_ANALYSIS_CROSSINGS
#undef MMDM_ANALYSIS_SETTLED_FRAME

#define MMDM_ANALYSIS_IK_CHAINS(X) \
    X(Optional, std::string_view, model, "which model this call is about, by the identity the readings report (#3); left out (or None)" \
        " means the model this session is on. A position is not an identity, and a name no model of this" \
        " scene carries is refused by name")
MMDM_CALL(ik_chains, NoReport, MMDM_ANALYSIS_IK_CHAINS)
#undef MMDM_ANALYSIS_IK_CHAINS

#define MMDM_ANALYSIS_IK_DRIVING(X) \
    X(Required, std::string_view, name, "the bone whose local rotation this call is about") \
    X(Required, long long, frame, "the frame this call is about") \
    X(Optional, std::string_view, model, kModelNamedHelp)
MMDM_CALL(_ik_driving, NoReport, MMDM_ANALYSIS_IK_DRIVING)
#undef MMDM_ANALYSIS_IK_DRIVING

#define MMDM_ANALYSIS_IK_SNAPSHOT(X) \
    X(Required, std::string_view, chain, "which chain this call is about: the name ik_chains lists, or that chain's constraint when two" \
        " chains share one name") \
    X(Optional, long long, frame, "the frame whose pose becomes the goal; left out means the frame the session stands on, which is" \
        " the pose the picture shows") \
    X(Optional, std::string_view, model, kModelNamedHelp)
MMDM_CALL(ik_snapshot, NoReport, MMDM_ANALYSIS_IK_SNAPSHOT)
#undef MMDM_ANALYSIS_IK_SNAPSHOT

#define MMDM_ANALYSIS_IK_SOLVE(X) \
    X(Required, std::string_view, chain, "which chain this call is about: the name a reading lists, or that chain's constraint when two" \
        " chains share one name") \
    X(Required, long long, frame, "the frame to solve on: the answer depends on every cell this frame reads, and an edit makes it" \
        " answer another pose") \
    X(Optional, Triple, goal_world, "the world point the chain should reach, x,y,z in MMD units; a call names this or translation and" \
        " not both") \
    X(Optional, Triple, translation, "the value the chain's goal cell would carry, x,y,z in MMD units, written the way motion_set_key" \
        " takes it; a call names this or goal_world and not both") \
    X(Optional, std::string_view, model, kModelNamedHelp)
MMDM_CALL(ik_solve, NoReport, MMDM_ANALYSIS_IK_SOLVE)
#undef MMDM_ANALYSIS_IK_SOLVE

#define MMDM_ANALYSIS_POSE_CELLS(X) \
    X(Required, double, px, "the translation x the cells stand on, in the space a key carries it") \
    X(Required, double, py, "the translation y the cells stand on, in the space a key carries it") \
    X(Required, double, pz, "the translation z the cells stand on, in the space a key carries it") \
    X(Required, double, rx, "the rotation x the four rotation cells stand on, as a quaternion component") \
    X(Required, double, ry, "the rotation y the four rotation cells stand on, as a quaternion component") \
    X(Required, double, rz, "the rotation z the four rotation cells stand on, as a quaternion component") \
    X(Required, double, rw, "the rotation w the four rotation cells stand on, as a quaternion component") \
    X(Required, bool, confirming, "true = this hold closes the four rotation cells as one rotation, which makes them unit; false =" \
        " the number is still being typed and is held as it stands")
MMDM_CALL(_hold_pose, PoseHeld, MMDM_ANALYSIS_POSE_CELLS)
#undef MMDM_ANALYSIS_POSE_CELLS

#define MMDM_ANALYSIS_CURVE_PLOT(X) \
    X(Required, Quad, curve, analysis_curve_help()) \
    X(Required, PlotPair, extent, "the width and height the plot is drawn in, in its own pixels: the square it uses is the smaller of" \
        " the two, at most 240") \
    X(Optional, PlotPair, point, "x, y: where the pointer is, in the plot's own pixels; left out means nobody is pointing at it" \
        " and no handle is being dragged") \
    X(Optional, long long, handle, "which handle the pointer holds while it is dragged, 1 or 2; left out means no drag is in flight")
MMDM_CALL(curve_plot, NoReport, MMDM_ANALYSIS_CURVE_PLOT)
#undef MMDM_ANALYSIS_CURVE_PLOT
