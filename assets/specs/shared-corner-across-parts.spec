# one vertex index referenced by the triangles of two materials: material.sharer's one triangle stands on three
# of material.holder's corners, so those three vertices belong to the first material that references them, and
# the depth the deepest of them carries is reported under that owner and under no other.
# material.holder's patch is a diamond whose two triangles share its long diagonal, and material.sharer's patch
# is a square whose diagonal passes through the same origin: every corner that ends up behind the other patch
# has its foot on that shared diagonal, so the depth is one number either way it is measured.
# the square is lifted one unit along its own +y at frame 10 and put back at frame 20: the diamond stays where it
# is, so the corner the two materials share is three units inside the square there against the two it already
# sits at in the rest pose, and the reading is one vertex one unit deep instead of nothing at all.
# the diamond never moves and the square is translated, never rotated: a bone key's position is the displacement
# of its quad however that field is read.

fixture shared-corner-across-parts

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.shared-corner-across-parts" = "材質間共有頂点"
symbol "bone.holder" = "受け骨"
symbol "bone.sharer" = "共有骨"
symbol "material.holder" = "受け材質"
symbol "material.sharer" = "共有材質"

pmx version=2.0 model_name="model.shared-corner-across-parts" model_name_en="shared-corner-across-parts"

bone name="bone.holder" name_en="holder" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.sharer" name_en="sharer" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.holder" name_en="holder" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.sharer" name_en="sharer" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=9

quad bone="bone.holder" center=(0,0,0) right=(-1,1,0) up=(-1,-1,0) half=(1,1) normal=(0,0,1) winding=forward
quad bone="bone.sharer" center=(0,0,0) right=(1,0,0) up=(0,0,1) half=(1,1) normal=(0,1,0) winding=reverse
tri indices=(0,2,3)

vmd version=2 model_name="model.shared-corner-across-parts" kind=model_motion measures=bone

bone_key bone_name="bone.holder" frame=0
bone_key bone_name="bone.sharer" frame=0
bone_key bone_name="bone.sharer" frame=10 position=(0,1,0)
bone_key bone_name="bone.sharer" frame=20
