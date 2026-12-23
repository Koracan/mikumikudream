#define MMDM_FRAMING(X) \
    X(Optional, Triple, look_at, "x,y,z: the point the camera looks at (the MMD camera's own units); left out keeps what is already there") \
    X(Optional, Quad, rotation, "x,y,z,w quaternion in VMD order: the camera's own rotation; left out keeps what is already there") \
    X(Optional, double, distance, "the MMD camera's distance; NEGATIVE means the eye stands in front of the look-at point; left out keeps what is already there") \
    X(Optional, double, fov, "the field of view in degrees; left out keeps what is already there") \
    X(Optional, bool, perspective, "true for the perspective camera, false for the orthographic one; left out keeps what is already there")

#define MMDM_CAMERA_KEY(X) \
    X(Required, long long, frame, "the frame to write the camera key at, as a whole number; a frame with no key reads the camera track's own framing there and takes the neighbour key's curves, and the field of view lands as whole degrees") \
    MMDM_FRAMING(X) \
    X(Optional, CameraCurves, interpolation, camera_interpolation_help())

MMDM_CALL(camera_set_key, CameraKeyOutcome, MMDM_CAMERA_KEY)
MMDM_CALL(set_view, NoReport, MMDM_FRAMING)

#undef MMDM_CAMERA_KEY
#undef MMDM_FRAMING
