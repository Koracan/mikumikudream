# the arm model above with two extra IK bones, so that the plan has something to name instead of resolving:
# bone.block reaches the knee the leg's own IK already reaches (its link subtree meets that chain's), and bone.arm-ik
# stands under the wrist, so its goal is inside the subtree the generated left arm chain moves. The arm chain itself
# stays recognizable: neither chain covers the arm, the elbow or the wrist.
fixture overlapping-ik

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.arms-without-ik" = "腕ＩＫ無し"
symbol "bone.block" = "ブロック"
symbol "bone.arm-ik" = "腕元"
symbol "material.bare" = "材質"
symbol "frame.body" = "体"
symbol "frame.expression" = "表情"

pmx version=2.0 model_name="model.arms-without-ik" model_name_en="overlapping ik"

material name="material.bare" name_en="bare" diffuse=(0.8,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.upper-body" name_en="upper body" position=(0,8,0) parent_index="bone.center" tail_offset=(0,2,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.neck" name_en="neck" position=(0,10.5,0) parent_index="bone.upper-body" tail_offset=(0,0.5,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.head" name_en="head" position=(0,11,0) parent_index="bone.neck" tail_offset=(0,1.5,0) flags=(rotatable, movable, visible, controllable)

bone name="bone.shoulder" name_en="shoulder" position=(0.5,10.2,0) parent_index="bone.upper-body" tail_offset=(1,0,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.arm" name_en="arm" position=(1.5,10,0) parent_index="bone.shoulder" tail_offset=(0,-1.5,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.arm-twist" name_en="arm twist" position=(1.5,10,0) parent_index="bone.arm" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, append_rotate) append_parent_index="bone.arm" append_weight=1
bone name="bone.elbow" name_en="elbow" position=(1.5,8.5,0) parent_index="bone.arm-twist" tail_offset=(0,-1.3,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.wrist" name_en="wrist" position=(1.5,7.2,0) parent_index="bone.elbow" tail_offset=(0,-0.8,0) flags=(rotatable, movable, visible, controllable)

bone name="bone.shoulder-right" name_en="shoulder right" position=(-0.5,10.2,0) parent_index="bone.upper-body" tail_offset=(-1,0,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.arm-right" name_en="arm right" position=(-1.5,10,0) parent_index="bone.shoulder-right" tail_offset=(0,-1.5,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.arm-twist-right" name_en="arm twist right" position=(-1.5,10,0) parent_index="bone.arm-right" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, append_rotate) append_parent_index="bone.arm-right" append_weight=1
bone name="bone.elbow-right" name_en="elbow right" position=(-1.5,8.5,0) parent_index="bone.arm-twist-right" tail_offset=(0,-1.3,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.wrist-right" name_en="wrist right" position=(-1.5,7.2,0) parent_index="bone.elbow-right" tail_offset=(0,-0.8,0) flags=(rotatable, movable, visible, controllable)

bone name="bone.leg" name_en="leg" position=(0.8,6.5,0) parent_index="bone.center" tail_offset=(0,-3.5,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.knee" name_en="knee" position=(0.8,3.6,0) parent_index="bone.leg" tail_offset=(0,-2.3,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.ankle" name_en="ankle" position=(0.8,1,0) parent_index="bone.knee" tail_offset=(0,-0.7,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.leg-right" name_en="leg right" position=(-0.8,6.5,0) parent_index="bone.center" tail_offset=(0,-3.5,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.knee-right" name_en="knee right" position=(-0.8,3.6,0) parent_index="bone.leg-right" tail_offset=(0,-2.3,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.ankle-right" name_en="ankle right" position=(-0.8,1,0) parent_index="bone.knee-right" tail_offset=(0,-0.7,0) flags=(rotatable, movable, visible, controllable)

bone name="bone.leg-ik" name_en="leg ik" position=(0.8,1,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.ankle" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.ankle" angle_limit=true limit_min=(-0.5,-0.5,-0.5) limit_max=(0.5,0.5,0.5)
ik_link bone_index="bone.knee" angle_limit=true limit_min=(-2.2,0,0) limit_max=(0,0,0)
bone name="bone.leg-ik-right" name_en="leg ik right" position=(-0.8,1,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.ankle-right" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.ankle-right" angle_limit=true limit_min=(-0.5,-0.5,-0.5) limit_max=(0.5,0.5,0.5)
ik_link bone_index="bone.knee-right" angle_limit=true limit_min=(-2.2,0,0) limit_max=(0,0,0)

bone name="bone.block" name_en="block" position=(0.8,3.6,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.ankle" ik_loop=20 ik_angle_limit=1
ik_link bone_index="bone.knee" angle_limit=true limit_min=(-2.2,0,0) limit_max=(0,0,0)
bone name="bone.arm-ik" name_en="arm root" position=(1.5,7.2,0) parent_index="bone.wrist" tail_offset=(0,-0.5,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.head" ik_loop=20 ik_angle_limit=1
ik_link bone_index="bone.head" angle_limit=true limit_min=(-0.6,-0.6,-0.6) limit_max=(0.6,0.6,0.6)

quad bone="bone.center" center=(0,8,0) right=(1,0,0) up=(0,1,0) half=(1,4) normal=(0,0,-1) winding=forward

morph name="morph.blink" name_en="blink" category=eye type=vertex
morph_vertex vertex_index=0 offset=(0,0.5,0)
morph name="morph.brow" name_en="brow" category=eyebrow type=bone
morph_bone bone_index="bone.head" translation=(0,0.2,0) rotation=(0,0,0,1)

frame name="frame.body" name_en="body" special_flag=0
frame_element bone="bone.center"
frame_element bone="bone.upper-body"
frame_element bone="bone.leg-ik"
frame name="frame.expression" name_en="expression" special_flag=1
frame_element morph="morph.blink"
frame_element morph="morph.brow"

vmd version=2 model_name="model.arms-without-ik" kind=model_motion measures=bone

bone_key bone_name="bone.center" frame=0 position=(0,8,0) rotation=(0,0,0,1)
ik_key frame=0 visible=true
ik_enable bone="bone.leg-ik" enabled=true
