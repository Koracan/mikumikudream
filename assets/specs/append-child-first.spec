# an append child the bake writes before the bone it appends to: the parent sits on a higher deform layer, so
# the write order puts the child first even though the parent's own row comes first in the bone table. Both
# bones are dense (the child because it appends, the parent because it deforms after physics), so both get one
# key per frame and the child has to read the key its parent wrote for that same frame. The parent turns over
# the window and the child's own animation turns too, so a key taken from anywhere else lands somewhere else.
fixture append-child-first

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.structure-group" = "構造グループ"
symbol "bone.block" = "ブロック"
symbol "bone.append-parent" = "付与親"
symbol "bone.rotation-append-child" = "回転付与子"
symbol "material.bare" = "材質"

pmx version=2.0 model_name="model.structure-group" model_name_en="append child first"

bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.append-parent" name_en="append parent" position=(1,8,0) parent_index="bone.center" layer=1 tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable, deform_after_physics)
bone name="bone.rotation-append-child" name_en="append child" position=(0,8,0) parent_index="bone.center" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable, append_rotate) append_parent_index="bone.append-parent" append_weight=1
bone name="bone.block" name_en="block" position=(0,9,0) parent_index="bone.rotation-append-child" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

quad bone="bone.center" center=(0,8,0) right=(1,0,0) up=(0,1,0) half=(1,4) normal=(0,0,-1) winding=reverse

material name="material.bare" name_en="bare" diffuse=(0.8,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

vmd version=2 model_name="model.structure-group" kind=model_motion measures=bone

bone_key bone_name="bone.append-parent" frame=0 rotation=(0,0,0,1)
bone_key bone_name="bone.append-parent" frame=8 rotation=(0,0,0.258819,0.965926)
bone_key bone_name="bone.append-parent" frame=16 rotation=(0,0.382683,0,0.92388)
bone_key bone_name="bone.append-parent" frame=24 rotation=(0.258819,0,0,0.965926)
bone_key bone_name="bone.rotation-append-child" frame=0 rotation=(0,0,0,1)
bone_key bone_name="bone.rotation-append-child" frame=12 rotation=(0.130526,0,0,0.991445)
bone_key bone_name="bone.rotation-append-child" frame=26 rotation=(0,0.21644,0,0.976296)
