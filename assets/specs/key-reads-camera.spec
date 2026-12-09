# one camera track, for reading a camera key back: the keys carry non-linear curves on all six channels,
# the second key is orthographic (projection=1), and the keys at frame 40 are two records on one frame.
# every key names all twelve fields of its record; a group holds (x1, y1, x2, y2), each a whole number in 0..255.
fixture key-reads-camera

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.camera" = "カメラ"

pmx model_name="model.camera" model_name_en="key-reads-camera"

vmd version=2 model_name="model.camera" kind=camera_motion measures=camera

camera_key frame=0 distance=-25 position=(0,8,0) rotation=(0.1,0,0) fov=30 projection=0 curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107) curve_distance=(20,20,107,107) curve_fov=(20,20,107,107)
camera_key frame=20 distance=-40 position=(5.5,3,-12) rotation=(0.25,0.75,-0.05) fov=45 projection=1 curve_x=(8,12,96,100) curve_y=(30,5,118,90) curve_z=(40,60,60,40) curve_rotation=(64,8,95,96) curve_distance=(12,44,88,100) curve_fov=(100,2,8,120)
camera_key frame=40 distance=-18.5 position=(-4,1.5,6) rotation=(-0.15,-0.35,0.05) fov=22 projection=0 curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107) curve_distance=(20,20,107,107) curve_fov=(20,20,107,107)
camera_key frame=40 distance=-19 position=(-4,1.5,6) rotation=(-0.15,-0.35,0.05) fov=22 projection=0 curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107) curve_distance=(20,20,107,107) curve_fov=(20,20,107,107)
