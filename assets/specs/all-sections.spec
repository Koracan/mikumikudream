# every section this language writes, in one fixture: bones with an ik chain and with an append, morphs
# with one offset of each kind, display frames, rigid bodies, joints, a soft body with its anchors and its
# pinned vertices, and a motion with bone keys (all four curves), morph keys, ik keys and a light key.
# three rules this file follows, and that the reader can check against the bytes:
#   1. declaration order is the write order inside a section (the joints below are written in this order),
#      and the sections themselves keep the fixed order of a PMX file; a line may be declared later than
#      another section it does not touch, so the rigid bodies come first because an impulse morph points at one.
#   2. a child row belongs to the parent row above it (ik_link to the bone, morph_vertex to the morph,
#      frame_element to the display frame, soft_body_anchor and pinned_vertex to the soft body, ik_enable to
#      the ik_key). there is no second pass, so a reference only sees what is already declared above.
#   3. a field a record does not name keeps the POD's own default; a name is a quoted symbol, an index field
#      is a quoted symbol too (the word none is -1), an enum is one of the words of its table, and flags are
#      the words of the bit table in a tuple.
#   4. the vmd line declares this a model motion measuring the bone segment. a light key is part of a model
#      motion, so it needs no exemption; it sits behind the segment this file measures, which is why it blocks
#      nothing. a camera key here would be refused (a non-empty camera segment makes MMD stop reading the
#      segments behind it), and so would a measured segment the content does not carry.
fixture all-sections

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.all-sections" = "内容豊富"
symbol "bone.arm-ik" = "腕元"
symbol "bone.append-parent" = "付与親"
symbol "bone.append-child" = "移動付与子"
symbol "material.bare" = "材質"
symbol "morph.impulse" = "インパルス"
symbol "frame.body" = "体"
symbol "frame.expression" = "表情"
symbol "rigid-body.ball" = "球"
symbol "rigid-body.capsule" = "カプセル"
symbol "rigid-body.plate" = "薄板"
symbol "joint.hinge" = "ヒンジ"
symbol "joint.spring" = "スプリング"
symbol "soft-body.cloth" = "軟体"

pmx version=2.1 model_name="model.all-sections" model_name_en="all-sections"

material name="material.bare" name_en="bare" diffuse=(0.8,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

bone name="bone.arm" name_en="arm" position=(1,8,0) parent_index="bone.center" tail_offset=(-0.9,-1.5,0)
bone name="bone.elbow" name_en="elbow" position=(0.1,6.5,0) parent_index="bone.arm" tail_offset=(0,-1.3,0)
bone name="bone.wrist" name_en="wrist" position=(0.1,5.2,0) parent_index="bone.elbow" tail_offset=(0,-0.8,0)

bone name="bone.arm-ik" name_en="arm ik" position=(1,8,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, ik) ik_target_bone_index="bone.wrist" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.wrist" angle_limit=false
ik_link bone_index="bone.elbow" angle_limit=true limit_min=(-2.2,-2.2,-2.2) limit_max=(0.1,0.1,0.1)

bone name="bone.leg" name_en="leg" position=(1,7,0) parent_index="bone.center" tail_offset=(0,-3.5,0)
bone name="bone.knee" name_en="knee" position=(1,3.5,0) parent_index="bone.leg" tail_offset=(0,-2.8,0)
bone name="bone.ankle" name_en="ankle" position=(1,0.7,0) parent_index="bone.knee" tail_offset=(0,-0.7,0)

bone name="bone.leg-ik" name_en="leg ik" position=(1,7,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, ik) ik_target_bone_index="bone.ankle" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.ankle" angle_limit=true limit_min=(-0.5,-0.5,-0.5) limit_max=(0.5,0.5,0.5)
ik_link bone_index="bone.knee" angle_limit=true limit_min=(-2.2,0,0) limit_max=(0,0,0)

bone name="bone.append-parent" name_en="append parent" position=(0,8,0) parent_index="bone.center" tail_offset=(0,1,0)
bone name="bone.append-child" name_en="append child" position=(0,8,0) parent_index="bone.center" tail_offset=(0,1,0) flags=(rotatable, movable, append_move) append_parent_index="bone.append-parent" append_weight=1

quad bone="bone.center" center=(0,8,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=forward

rigid_body name="rigid-body.ball" name_en="ball" bone_index="bone.center" group=0 mask=65535 shape=sphere size=(0.5,0.5,0.5) position=(0,8,0) rotation=(0,0,0) mass=1 move_damping=0.5 rotation_damping=0.5 restitution=0.1 friction=0.5 mode=dynamic
rigid_body name="rigid-body.capsule" name_en="capsule" bone_index="bone.ankle" group=1 mask=65534 shape=capsule size=(0.2,0.5,0.2) position=(1,0.5,0) rotation=(0,0,0) mass=2 move_damping=0.2 rotation_damping=0.3 restitution=0.2 friction=0.6 mode=dynamic_with_bone_position
rigid_body name="rigid-body.plate" name_en="plate" bone_index="bone.center" group=2 mask=65533 shape=box size=(2,0.05,2) position=(0,0,0) rotation=(0,0,0) mass=0 move_damping=0.9 rotation_damping=0.9 restitution=0 friction=0.9 mode=static

morph name="morph.blink" name_en="blink" category=eye type=vertex
morph_vertex vertex_index=0 offset=(0,0.5,0)

morph name="morph.blink2" name_en="blink2" category=eye type=group
morph_group morph_index="morph.blink" weight=0.5

morph name="morph.brow" name_en="brow" category=eyebrow type=bone
morph_bone bone_index="bone.center" translation=(0,0.2,0) rotation=(0,0,0,1)

morph name="morph.a" name_en="a" category=mouth type=uv
morph_uv vertex_index=1 offset=(0,0,0.1,0)

morph name="morph.flip" name_en="flip" category=other type=flip
morph_flip morph_index="morph.blink" value=1

morph name="morph.impulse" name_en="impulse" category=system type=impulse
morph_impulse rigidbody_index="rigid-body.ball" local=true velocity=(0,5,0) torque=(0,0,0)

frame name="frame.body" name_en="body" special_flag=0
frame_element bone="bone.center"
frame_element bone="bone.leg"

frame name="frame.expression" name_en="expression" special_flag=1
frame_element morph="morph.blink"
frame_element morph="morph.brow"

joint name="joint.hinge" name_en="hinge" type=hinge rigidbody_a="rigid-body.ball" rigidbody_b="rigid-body.capsule" position=(0,0,0) rotation=(0,0,0) translation_limit_min=(-0.1,-0.1,-0.1) translation_limit_max=(0.1,0.1,0.1) rotation_limit_min=(-0.5,-0.5,-0.5) rotation_limit_max=(0.5,0.5,0.5) spring_translation=(0,0,0) spring_rotation=(0,0,0)
joint name="joint.spring" name_en="spring" type=generic6dof_spring rigidbody_a="rigid-body.capsule" rigidbody_b="rigid-body.plate" position=(1,0.5,0) rotation=(0,0,0) translation_limit_min=(-0.2,-0.2,-0.2) translation_limit_max=(0.2,0.2,0.2) rotation_limit_min=(-0.3,-0.3,-0.3) rotation_limit_max=(0.3,0.3,0.3) spring_translation=(10,10,10) spring_rotation=(5,5,5)

soft_body name="soft-body.cloth" name_en="cloth" shape=tri_mesh material_index="material.bare" group=3 mask=65532 flags=(blnk, cluster, link) blink_distance=0 cluster_count=0 total_mass=5 collision_margin=0.1 aero_model=0 vcf=1 dp=0 dg=0 lf=0 pr=0 vc=0 df=0.5 mt=0.5 chr=0.5 khr=0.5 shr=0.5 ahr=0.5 srhr_cl=0.5 skhr_cl=0.8 sshr_cl=0.8 sr_splt_cl=0.5 sk_splt_cl=0.5 ss_splt_cl=0.5 v_it=5 p_it=5 d_it=1 c_it=0 lst=0.5 ast=0.5 vst=0.5
soft_body_anchor rigidbody_index="rigid-body.ball" vertex_index=0 near_mode=true
soft_body_anchor rigidbody_index="rigid-body.capsule" vertex_index=3 near_mode=false
pinned_vertex vertex_index=1
pinned_vertex vertex_index=2

vmd version=2 model_name="model.all-sections" kind=model_motion measures=bone

bone_key bone_name="bone.center" frame=0 position=(0,8,0) rotation=(0,0,0,1) curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) curve_rotation=(20,20,107,107)
bone_key bone_name="bone.leg-ik" frame=10 position=(0.5,7,0) rotation=(0,0,0,1) curve_x=(8,12,96,100) curve_y=(30,5,118,90) curve_z=(40,60,60,40) curve_rotation=(64,8,95,96)

morph_key morph_name="morph.blink" frame=0 weight=0.5
morph_key morph_name="morph.blink" frame=10 weight=1

light_key frame=0 color=(0.6,0.6,0.6) position=(-0.5,-1,-0.5)

ik_key frame=0 visible=true
ik_enable bone="bone.arm-ik" enabled=true
ik_enable bone="bone.leg-ik" enabled=true

ik_key frame=10 visible=false
ik_enable bone="bone.arm-ik" enabled=false
ik_enable bone="bone.leg-ik" enabled=true
