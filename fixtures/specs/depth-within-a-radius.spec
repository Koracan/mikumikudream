# two quads that face the same way, one driven straight through the other: a crossing counts only within a radius of
# the vertex, and these frames are the two halves of that - one inside the radius and one just outside it.
# the small quad rests one unit in front of the big one, so at bind pose nothing crosses and the baseline of that pair
# is zero; every frame below therefore reads its own raw depth and nothing has to be taken off it.
# the bones rest at the origin, so a bone key's position is the displacement of its quad however that field is read.
fixture depth-within-a-radius

pmx version=2.1 model_name="model.depth-within-a-radius" model_name_en="depth-within-a-radius"

bone name="bone.held" name_en="held" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.press" name_en="press" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.held" name_en="held" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.press" name_en="press" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

quad bone="bone.held" center=(0,0,0) right=(1,0,0) up=(0,1,0) half=(2,2) normal=(0,0,1) winding=forward
quad bone="bone.press" center=(0,0,1) right=(1,0,0) up=(0,1,0) half=(0.5,0.5) normal=(0,0,1) winding=forward

vmd version=2 model_name="model.depth-within-a-radius" kind=model_motion measures=bone

bone_key bone_name="bone.held" frame=0 position=(0,0,0) rotation=(0,0,0,1)
bone_key bone_name="bone.press" frame=0 position=(0,0,0) rotation=(0,0,0,1)
bone_key bone_name="bone.press" frame=10 position=(0,0,-5) rotation=(0,0,0,1)
bone_key bone_name="bone.press" frame=20 position=(0,0,0) rotation=(0,0,0,1)
