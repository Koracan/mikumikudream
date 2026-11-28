# two quads of one material crossing each other at right angles: both patches are the same part, so the pair
# this sample exists to judge never forms and the depth over it is 0 at every frame.
# both patches are diamonds (one in the plane z = 0, one in the plane y = 0, centred on the origin), so exactly
# one corner of each is on the far side of the other's plane and that corner's foot lands inside the other patch:
# the depth over this pair would be one and the same number for every corner, measured either way.
# neither bone is rotated and both rest at the origin: a bone key's position is then the displacement of its
# quad however that field is read.
fixture fold-within-one-part

pmx version=2.0 model_name="model.fold-within-one-part" model_name_en="fold-within-one-part"

bone name="bone.fold" name_en="fold" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.cross" name_en="cross" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.fold" name_en="fold" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=12

quad bone="bone.fold" center=(0,0,0) right=(1,1,0) up=(-1,1,0) half=(1,1) normal=(0,0,1) winding=forward
quad bone="bone.cross" center=(0,0,0) right=(1,0,1) up=(-1,0,1) half=(1,1) normal=(0,-1,0) winding=forward

vmd version=2 model_name="model.fold-within-one-part" kind=model_motion measures=bone

bone_key bone_name="bone.fold" frame=0
bone_key bone_name="bone.cross" frame=0
