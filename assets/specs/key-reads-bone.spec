# one bone and its keys, for reading a key back: the second key carries a rotation far from a unit
# quaternion and a non-linear rotation curve, so a reading has to hand back the file's own numbers rather than
# an orientation it worked out. the keys at frame 40 are two records on one frame, which is what a file that
# repeated a frame carries and what a reading has to show instead of picking one.
# declaration order is the write order; a field a record does not name keeps the POD's own default.
fixture key-reads-bone

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.structure-group" = "構造グループ"
symbol "material.bare" = "材質"

pmx model_name="model.structure-group" model_name_en="key-reads-bone"

bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0)

quad bone="bone.center" center=(0,1,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=reverse

material name="material.bare" name_en="bare" diffuse=(0.8,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

vmd version=2 model_name="model.structure-group" kind=model_motion measures=bone

bone_key bone_name="bone.center" frame=0 position=(0,8,0) rotation=(0,0,0,1) curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107)
bone_key bone_name="bone.center" frame=30 position=(1.5,9,-2) rotation=(30,10,200,90) curve_x=(8,12,96,100) curve_y=(30,5,118,90) curve_z=(40,60,60,40) curve_rotation=(30,10,200,90)
bone_key bone_name="bone.center" frame=40 position=(-1,8,0.5) rotation=(0,0,0,1) curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107)
bone_key bone_name="bone.center" frame=40 position=(1,8,-0.5) rotation=(0,0,0,1) curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107)
