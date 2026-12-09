# a camera motion and nothing else: three camera keys, no bone key, no morph key. the vmd line says so
# (kind=camera_motion, measures=camera); a bone, morph or ik key here would be refused before any byte is written.
# every key names all twelve fields of its record -- position, rotation, distance, fov, and the six
# bezier groups. a group holds the four numbers of the io struct in its own order (x1, y1, x2, y2),
# each a whole number in 0..255; the writer is what packs them into the order the file carries
# (x1, x2, y1, y2). nothing here is defaulted, so these 24 bytes per key are visible in this file.
# declaration order is the write order: the keys below are the keys on disk, in this order.
fixture camera-track

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.camera" = "カメラ"

pmx model_name="model.camera" model_name_en="camera-track"

vmd version=2 model_name="model.camera" kind=camera_motion measures=camera

camera_key frame=0 distance=-25 position=(0,8,0) rotation=(0.1,0,0) fov=30 projection=0 curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107) curve_distance=(12,44,88,100) curve_fov=(20,20,107,107)

camera_key frame=20 distance=-40 position=(5.5,3,-12) rotation=(0.25,0.75,-0.05) fov=45 projection=0 curve_x=(8,12,96,100) curve_y=(30,5,118,90) curve_z=(20,20,107,107) curve_rotation=(64,8,95,96) curve_distance=(12,44,88,100) curve_fov=(100,2,8,120)

camera_key frame=40 distance=-18.5 position=(-4,1.5,6) rotation=(-0.15,-0.35,0.05) fov=22 projection=0 curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(40,60,60,40) curve_rotation=(20,20,107,107) curve_distance=(126,1,1,126) curve_fov=(20,20,107,107)
