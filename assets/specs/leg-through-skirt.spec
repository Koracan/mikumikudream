# one skirt quad over one leg quad, plus the bones a part grouping and a tier are read from.
# the two quads carry the same normal (0,0,-1) and the same winding, so a difference between the two
# patches in a picture can only come from the material's own colour.
# the leg bone rests at the origin with no parent and no rotation: a bone key's position is then the
# displacement of its quad however that field is read, and moving the bone to its quad's centre would
# quietly change what every key below means.
fixture leg-through-skirt

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.leg-through-skirt" = "スカート貫通"
symbol "bone.skirt" = "スカート"
symbol "bone.sleeve" = "袖"
symbol "bone.cloth" = "布"
symbol "bone.anchor" = "アンカー"
symbol "bone.loose" = "未登録"
symbol "material.skirt" = "スカート地"
symbol "material.leg" = "脚"
symbol "frame.body" = "体"
symbol "frame.legs" = "足"
symbol "frame.physics" = "物理"
symbol "rigid-body.ball" = "球"
symbol "rigid-body.capsule" = "カプセル"
symbol "rigid-body.plate" = "薄板"
symbol "joint.hinge" = "ヒンジ"

pmx version=2.1 model_name="model.leg-through-skirt" model_name_en="leg-through-skirt"

bone name="bone.skirt" name_en="skirt" position=(0,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.leg" name_en="leg" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.cloth" name_en="cloth" position=(3,8,0) parent_index=none tail_offset=(0,1,0)
bone name="bone.sleeve" name_en="sleeve" position=(4,8,0) parent_index=none tail_offset=(0,1,0)
bone name="bone.anchor" name_en="anchor" position=(5,8,0) parent_index=none tail_offset=(0,1,0)
bone name="bone.loose" name_en="loose" position=(6,8,0) parent_index=none tail_offset=(0,1,0)

material name="material.skirt" name_en="skirt" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.leg" name_en="leg" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

quad bone="bone.skirt" center=(0,8,0) right=(1,0,0) up=(0,1,0) half=(2,2) normal=(0,0,-1) winding=forward
quad bone="bone.leg" center=(0,8,0.25) right=(1,0,0) up=(0,1,0) half=(1,0.5) normal=(0,0,-1) winding=forward

rigid_body name="rigid-body.ball" name_en="ball" bone_index="bone.cloth" group=0 mask=65535 shape=sphere size=(0.5,0.5,0.5) position=(3,8,0) rotation=(0,0,0) mass=1 move_damping=0.5 rotation_damping=0.5 restitution=0.1 friction=0.5 mode=dynamic
rigid_body name="rigid-body.capsule" name_en="capsule" bone_index="bone.sleeve" group=1 mask=65534 shape=capsule size=(0.2,0.5,0.2) position=(4,8,0) rotation=(0,0,0) mass=2 move_damping=0.2 rotation_damping=0.3 restitution=0.2 friction=0.6 mode=dynamic_with_bone_position
rigid_body name="rigid-body.plate" name_en="plate" bone_index="bone.anchor" group=2 mask=65533 shape=box size=(0.5,0.05,0.5) position=(5,8,0) rotation=(0,0,0) mass=0 move_damping=0.9 rotation_damping=0.9 restitution=0 friction=0.9 mode=static

frame name="frame.body" name_en="body" special_flag=2
frame_element bone="bone.skirt"
frame_element bone="bone.cloth"

frame name="frame.legs" name_en="legs" special_flag=2
frame_element bone="bone.leg"

frame name="frame.physics" name_en="physics" special_flag=2
frame_element bone="bone.sleeve"
frame_element bone="bone.anchor"

joint name="joint.hinge" name_en="hinge" type=hinge rigidbody_a="rigid-body.ball" rigidbody_b="rigid-body.plate" position=(4,8,0) rotation=(0,0,0) translation_limit_min=(-0.1,-0.1,-0.1) translation_limit_max=(0.1,0.1,0.1) rotation_limit_min=(-0.5,-0.5,-0.5) rotation_limit_max=(0.5,0.5,0.5) spring_translation=(0,0,0) spring_rotation=(0,0,0)

vmd version=2 model_name="model.leg-through-skirt" kind=model_motion measures=bone

bone_key bone_name="bone.leg" frame=0 position=(0,0,0) rotation=(0,0,0,1)
bone_key bone_name="bone.leg" frame=12 position=(0,0,0.75) rotation=(0,0,0,1)
bone_key bone_name="bone.leg" frame=24 position=(0,0,0) rotation=(0,0,0,1)
