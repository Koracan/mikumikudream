#define MMDM_EDITING_KEY_NAME(X) \
    X(Required, std::string_view, name, \
      "the bone's name, or the name of a controller this model's chain plan names, matched the way MMD matches a" \
      " bone's name")

#define MMDM_EDITING_MORPH_NAME(X) \
    X(Required, std::string_view, morph, "the morph name, matched the way MMD matches it")

#define MMDM_EDITING_READ_FRAME(X) \
    X(Required, long long, frame, "the frame whose key is read, as a whole number")

#define MMDM_EDITING_READ_MODEL(X) \
    X(Optional, std::string_view, model, \
      "which model the key belongs to, by the identity the readings report (#3); left out (or None) means the model" \
      " this session is on")

#define MMDM_EDITING_MODEL_NAMED(X) X(Optional, std::string_view, model, kModelNamedHelp)

#define MMDM_EDITING_PHASE(X) \
    X(Required, std::string_view, phase, \
      "hold puts this draft curve into the view, drop takes it out again and leaves every other candidate where it" \
      " is", \
      param_values(kCurvePhaseNames))

#define MMDM_EDITING_PREROLL_PHASE(X) \
    X(Required, std::string_view, phase, \
      "hold puts this curve into the view, drop takes it out again and leaves every other candidate where it is", \
      param_values(kCurvePhaseNames))

#define MMDM_EDITING_DRAFT_FRAME(X) \
    X(Required, long long, frame, \
      "the frame of the key this draft belongs to: a curve is a field of the key that follows it, so this is the end of" \
      " the section the draft covers")

#define MMDM_EDITING_SWITCH_KEY(X) \
    X(Required, std::string_view, chain, \
      "which chain this call is about: the name ik_chains lists, or that chain's constraint when two chains share one" \
      " name") \
    X(Required, long long, frame, "the frame whose switch this call writes") \
    X(Optional, bool, driven, \
      "true = this frame is driven by that chain's IK, false = it is not; left out means this call takes this" \
      " frame's switch record out instead") \
    MMDM_EDITING_MODEL_NAMED(X)

#define MMDM_EDITING_MOTION_SET_KEY(X) \
    MMDM_EDITING_KEY_NAME(X) \
    X(Required, long long, frame, \
      "the frame to key: any non-negative frame below the absurd bound. A frame past the motion's last key extends" \
      " the motion there. A frame with no key reads the motion's own sampling there, curves included; a curve this" \
      " call gives that really differs from the key's own drops the VMD interpolation block the file gave it") \
    X(Optional, Triple, translation, "x,y,z in MMD units, written exactly as given; left out keeps the key's existing translation, or on a frame with no key the motion's own sampled value there") \
    X(Optional, Quad, rotation, "x,y,z,w quaternion in VMD order, written exactly as given; left out keeps the key's existing rotation, or on a frame with no key the motion's own sampled value there") \
    X(Optional, BoneCurves, interpolation, camera_interpolation_help()) \
    X(Optional, std::string_view, model, \
      "which model this call writes into, by the identity the readings report (#3)")

#define MMDM_EDITING_MOTION_DELETE_KEY(X) \
    MMDM_EDITING_KEY_NAME(X) \
    X(Required, long long, frame, "the frame whose key is deleted")

#define MMDM_EDITING_KEYPOSE(X) \
    X(Optional, std::string_view, bone, \
      "the bone name to write the key on, or None for every row the selection stands on (its bones, its morphs, or" \
      " the scene camera)") \
    X(Required, long long, frame, \
      "the frame to write the key at as a whole number; a negative frame means the frame the cursor stands on")

#define MMDM_EDITING_MORPH_DELETE_KEY(X) \
    MMDM_EDITING_MORPH_NAME(X) \
    X(Required, long long, frame, "the frame whose key is deleted")

#define MMDM_EDITING_MORPH_SET_KEY(X) \
    MMDM_EDITING_MORPH_NAME(X) \
    X(Required, long long, frame, "the frame to key") \
    X(Required, double, weight, "the weight, written exactly as given") \
    X(Optional, std::string_view, model, "which model this call writes into")

#define MMDM_EDITING_CAMERA_DELETE_KEY(X) \
    X(Required, long long, frame, "the frame whose camera key is deleted")

#define MMDM_SET_PROFILE(X) \
    X(Optional, std::string_view, profile, \
      "the profile this run names: a profile name, a .json path, or 'none' (plain FK/IK); an empty name is the default" \
      " profile")

#define MMDM_SWITCH_PHYSICS(X) \
    X(Required, bool, on, "true = the named physics profile, false = no physics (pure FK/IK)")

#define MMDM_SET_PREROLL(X) \
    X(Required, std::string_view, seed, \
      TextBuilder().literal("the start the pre-roll begins from, one of ").literal(preroll_seed_names_text()).take(), \
      editing_preroll_seeds()) \
    X(Required, long long, blend_steps, \
      "how many physics steps the blend segment runs, from the start to this frame's animated pose (a whole number" \
      " from 0; it is read as 0 when the start is start_frame_pose, because nothing is swept there)") \
    X(Required, long long, hold_steps, \
      "how many physics steps the hold segment runs after the blend (a whole number from 0)") \
    X(Required, Quad, curve, \
      "the curve the blend segment's progress walks, as the same four whole numbers a key's curve is: x1, y1, x2, y2," \
      " each in 0..127")

#define MMDM_EDITING_KEY_READ(X) \
    MMDM_EDITING_KEY_NAME(X) \
    MMDM_EDITING_READ_FRAME(X) \
    MMDM_EDITING_READ_MODEL(X)

#define MMDM_EDITING_MORPH_KEY_READ(X) \
    MMDM_EDITING_MORPH_NAME(X) \
    MMDM_EDITING_READ_FRAME(X) \
    MMDM_EDITING_READ_MODEL(X)

#define MMDM_EDITING_CAMERA_KEY_READ(X) MMDM_EDITING_READ_FRAME(X)

#define MMDM_EDITING_EXTERNAL_PARENT(X) \
    X(Required, std::string_view, node, \
      "the name of the node that hangs: a bone of that model, or a controller its chain plan names") \
    X(Required, long long, frame, "the frame this record starts at") \
    X(Optional, std::string_view, target_model, \
      "the identity of the model the node hangs on (#3, written the way the readings write a model); left out together" \
      " with target_bone means this frame's record says the node hangs on nothing; naming only one of the two is" \
      " refused by name") \
    X(Optional, std::string_view, target_bone, \
      "the name of the bone the node hangs on, in the target model's skeleton; left out together with target_model" \
      " means this frame's record says the node hangs on nothing") \
    X(Optional, bool, delete_, \
      "true = take this frame's record of that node out whole instead of writing one, so the record before it holds" \
      " again; it names no target, and a frame that carries no record is refused") \
    MMDM_EDITING_MODEL_NAMED(X)

#define MMDM_EDITING_EXTERNAL_PARENTS(X) \
    MMDM_EDITING_MODEL_NAMED(X) \
    X(Optional, long long, frame, \
      "the frame the bindings are read at; left out means the frame this session stands on")

#define MMDM_EDITING_EXTERNAL_PARENT_TARGETS(X) MMDM_EDITING_MODEL_NAMED(X)

#define MMDM_EDITING_EDIT_POSE(X) \
    X(Required, std::string_view, component, "which pose component of the selected bone to hold", \
      param_values(kPoseComponentNames)) \
    X(Required, double, value, "the number to hold as that component, as a decimal number")

#define MMDM_EDITING_EDIT_CAMERA(X) \
    X(Required, std::string_view, component, "which number of the scene camera's framing to hold", \
      param_values(kCameraComponentNames)) \
    X(Required, double, value, \
      "the number to hold, in the data layer's own language: radians for an angle (not degrees), the MMD camera's own" \
      " distance (NEGATIVE means the eye stands in front of the look-at point), whole degrees for the field of view," \
      " 1 / 0 for the perspective switch")

#define MMDM_EDITING_EDIT_MORPH(X) \
    X(Required, std::string_view, morph, "the morph whose weight is held, by the name this model wrote down") \
    X(Required, double, weight, \
      "the weight to hold; a number outside [0, 1] is held at the nearer end of that range, and the answer says which" \
      " number was typed") \
    MMDM_EDITING_MODEL_NAMED(X)

#define MMDM_EDITING_HOLD_BONE_CURVE(X) \
    MMDM_EDITING_PHASE(X) \
    MMDM_EDITING_DRAFT_FRAME(X) \
    X(Required, std::string_view, bone, \
      "the bone whose key this draft belongs to, matched the way MMD matches it") \
    X(Optional, std::string_view, model, \
      "which model this call is about, by the identity the readings report (#3); left out (or None) means the model" \
      " this session is on") \
    X(Optional, BoneCurves, interpolation, editing_draft_curve_help())

#define MMDM_EDITING_HOLD_CAMERA_CURVE(X) \
    MMDM_EDITING_PHASE(X) \
    MMDM_EDITING_DRAFT_FRAME(X) \
    X(Optional, CameraCurves, interpolation, editing_draft_curve_help())

#define MMDM_EDITING_HOLD_PREROLL_CURVE(X) \
    MMDM_EDITING_PREROLL_PHASE(X) \
    X(Optional, Quad, curve, editing_preroll_curve_help())

MMDM_CALL(motion_set_key, KeySetReport, MMDM_EDITING_MOTION_SET_KEY)
MMDM_CALL(motion_delete_key, DeletedKeyReport, MMDM_EDITING_MOTION_DELETE_KEY)
MMDM_CALL(keypose, PinnedRowsReport, MMDM_EDITING_KEYPOSE)
MMDM_CALL(motion_delete_morph_key, DeletedMorphKeyReport, MMDM_EDITING_MORPH_DELETE_KEY)
MMDM_CALL(_delete_key, DeletedKeysReport, MMDM_EMPTY)
MMDM_CALL(motion_set_morph_key, MorphKeyReport, MMDM_EDITING_MORPH_SET_KEY)
MMDM_CALL(fold_records, FoldRecordsReport, MMDM_EMPTY)
MMDM_CALL(camera_delete_key, DeletedCameraKeyReport, MMDM_EDITING_CAMERA_DELETE_KEY)
MMDM_CALL(set_profile, ProfileReport, MMDM_SET_PROFILE)
MMDM_CALL(_switch_physics, PhysicsReport, MMDM_SWITCH_PHYSICS)
MMDM_CALL(set_preroll, PrerollReport, MMDM_SET_PREROLL)
MMDM_CALL(reset_preroll, PrerollReport, MMDM_EMPTY)
MMDM_CALL(ik_set_key, IkKeyReport, MMDM_EDITING_SWITCH_KEY)
MMDM_CALL(motion_key, KeyReadReport, MMDM_EDITING_KEY_READ)
MMDM_CALL(motion_morph_key, MorphKeyReadReport, MMDM_EDITING_MORPH_KEY_READ)
MMDM_CALL(camera_key, CameraKeyReadReport, MMDM_EDITING_CAMERA_KEY_READ)
MMDM_CALL(_key_selection, KeySelectionReport, MMDM_EMPTY)
MMDM_CALL(external_parent, ExternalParentBindingReport, MMDM_EDITING_EXTERNAL_PARENT)
MMDM_CALL(external_parents, ExternalParentsReport, MMDM_EDITING_EXTERNAL_PARENTS)
MMDM_CALL(_external_parent_targets, ExternalParentTargetsReport, MMDM_EDITING_EXTERNAL_PARENT_TARGETS)
MMDM_CALL(_edit_pose, PoseComponentReport, MMDM_EDITING_EDIT_POSE)
MMDM_CALL(_edit_camera, HeldCameraReport, MMDM_EDITING_EDIT_CAMERA)
MMDM_CALL(_edit_morph, HeldMorphReport, MMDM_EDITING_EDIT_MORPH)
MMDM_CALL(_hold_bone_curve, CurveHeldReport, MMDM_EDITING_HOLD_BONE_CURVE)
MMDM_CALL(_hold_camera_curve, CurveHeldReport, MMDM_EDITING_HOLD_CAMERA_CURVE)
MMDM_CALL(_hold_preroll_curve, PrerollCurveHeldReport, MMDM_EDITING_HOLD_PREROLL_CURVE)

#undef MMDM_EDITING_HOLD_PREROLL_CURVE
#undef MMDM_EDITING_HOLD_CAMERA_CURVE
#undef MMDM_EDITING_HOLD_BONE_CURVE
#undef MMDM_EDITING_EDIT_MORPH
#undef MMDM_EDITING_EDIT_CAMERA
#undef MMDM_EDITING_EDIT_POSE
#undef MMDM_EDITING_EXTERNAL_PARENT_TARGETS
#undef MMDM_EDITING_EXTERNAL_PARENTS
#undef MMDM_EDITING_EXTERNAL_PARENT
#undef MMDM_EDITING_CAMERA_KEY_READ
#undef MMDM_EDITING_MORPH_KEY_READ
#undef MMDM_EDITING_KEY_READ
#undef MMDM_SET_PREROLL
#undef MMDM_SWITCH_PHYSICS
#undef MMDM_SET_PROFILE
#undef MMDM_EDITING_CAMERA_DELETE_KEY
#undef MMDM_EDITING_MORPH_SET_KEY
#undef MMDM_EDITING_MORPH_DELETE_KEY
#undef MMDM_EDITING_KEYPOSE
#undef MMDM_EDITING_MOTION_DELETE_KEY
#undef MMDM_EDITING_MOTION_SET_KEY
#undef MMDM_EDITING_SWITCH_KEY
#undef MMDM_EDITING_DRAFT_FRAME
#undef MMDM_EDITING_PHASE
#undef MMDM_EDITING_PREROLL_PHASE
#undef MMDM_EDITING_MODEL_NAMED
#undef MMDM_EDITING_READ_MODEL
#undef MMDM_EDITING_READ_FRAME
#undef MMDM_EDITING_MORPH_NAME
#undef MMDM_EDITING_KEY_NAME
