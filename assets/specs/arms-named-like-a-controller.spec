# the arm model below with one extra bone that carries the name this tool gives a generated chain's goal
# controller: one name cannot be a bone and a controller at once, so that side is refused by name.
# the arm chain is the MMD standard arm -> arm twist -> elbow -> wrist: the twist bone sits in the middle of the
# chain and is driven by append from its parent (append_ratio 1), the shoulder sits above the arm and outside the
# chain, and the wrist is the chain end. left and right are the left / right pair of the names.
# the only two IK bones are the legs: the target is the ankle, and both links carry a joint limit (the ankle a
# small box, the knee one direction only).
# a real MMD stops on the model information dialog for a model without a morph and its expression display slot,
# so this sample carries two morphs and one expression frame that holds both of them.
fixture arms-named-like-a-controller

# the names this fixture owns; the MMD standard bones and morphs it uses are the language's own
symbol "model.arms-without-ik" = "腕ＩＫ無し"
symbol "bone.named-like-a-controller" = "left_arm_ik"
symbol "material.bare" = "材質"
symbol "frame.body" = "体"
symbol "frame.expression" = "表情"

pmx version=2.0 model_name="model.arms-without-ik" model_name_en="arms-without-ik"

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

bone name="bone.named-like-a-controller" name_en="left arm ik" position=(1.5,11,0) parent_index="bone.center" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.leg-ik" name_en="leg ik" position=(0.8,1,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.ankle" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.ankle" angle_limit=true limit_min=(-0.5,-0.5,-0.5) limit_max=(0.5,0.5,0.5)
ik_link bone_index="bone.knee" angle_limit=true limit_min=(-2.2,0,0) limit_max=(0,0,0)
bone name="bone.leg-ik-right" name_en="leg ik right" position=(-0.8,1,0) parent_index="bone.center" tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.ankle-right" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.ankle-right" angle_limit=true limit_min=(-0.5,-0.5,-0.5) limit_max=(0.5,0.5,0.5)
ik_link bone_index="bone.knee-right" angle_limit=true limit_min=(-2.2,0,0) limit_max=(0,0,0)

quad bone="bone.center" center=(0,8,0) right=(1,0,0) up=(0,1,0) half=(1,4) normal=(0,0,-1) winding=forward

morph name="morph.blink" name_en="blink" category=eye type=vertex
morph_vertex vertex_index=0 offset=(0,0.5,0)
morph name="morph.brow" name_en="brow" category=eyebrow type=bone
morph_bone bone_index="bone.head" translation=(0,0.2,0) rotation=(0,0,0,1)

frame name="frame.body" name_en="body" special_flag=0
frame_element bone="bone.center"
frame_element bone="bone.upper-body"
frame_element bone="bone.arm"
frame_element bone="bone.elbow"
frame_element bone="bone.wrist"
frame_element bone="bone.leg-ik"
frame name="frame.expression" name_en="expression" special_flag=1
frame_element morph="morph.blink"
frame_element morph="morph.brow"

vmd version=2 model_name="model.arms-without-ik" kind=model_motion measures=bone

bone_key bone_name="bone.center" frame=0 position=(0,8,0) rotation=(0,0,0,1)
bone_key bone_name="bone.arm" frame=0 position=(1.5,10,0) rotation=(0,0,-0.258819,0.965926)
bone_key bone_name="bone.arm" frame=30 position=(1.5,10,0) rotation=(0,0,-0.5,0.8660254)
bone_key bone_name="bone.elbow" frame=0 position=(1.5,8.5,0) rotation=(0,0,-0.173648,0.984808)
bone_key bone_name="bone.wrist" frame=0 position=(1.5,7.2,0) rotation=(0,0,0,1)
ik_key frame=0 visible=true
ik_enable bone="bone.leg-ik" enabled=true
ik_enable bone="bone.leg-ik-right" enabled=true
