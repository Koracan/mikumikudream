# two quads of one material crossing each other at right angles: both patches are the same part, so the pair
# this sample exists to judge never forms and the reading over it is 0 at every frame.
# both patches are diamonds centred on the origin, one in the plane z = 0 and one in the plane y = 0, and each
# one corner of a diamond has its foot inside the other diamond: every corner that ends up behind the other
# patch is behind it by the distance between the two planes, measured either way.
# the diamond in z = 0 is lifted one unit along its own outward normal at frame 10 and put back at frame 20, so
# the crossing that the rest pose already has is one unit deeper there; that is what makes the pair, if it were
# ever counted, carry a depth the rest pose alone does not.
# neither bone is rotated and both rest at the origin: a bone key's position is then the displacement of its
# quad however that field is read.

fixture fold-within-one-part

pmx version=2.0 model_name="model.fold-within-one-part" model_name_en="fold-within-one-part"

bone name="bone.fold" name_en="fold" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.cross" name_en="cross" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.fold" name_en="fold" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=12

quad bone="bone.fold" center=(0,0,0) right=(1,1,0) up=(-1,1,0) half=(1,1) normal=(0,0,1) winding=forward
quad bone="bone.cross" center=(0,0,0) right=(1,0,1) up=(-1,0,1) half=(0.5,0.5) normal=(0,-1,0) winding=forward

vmd version=2 model_name="model.fold-within-one-part" kind=model_motion measures=bone

bone_key bone_name="bone.fold" frame=0
bone_key bone_name="bone.cross" frame=0
bone_key bone_name="bone.fold" frame=10 position=(0,0,1)
bone_key bone_name="bone.fold" frame=20
