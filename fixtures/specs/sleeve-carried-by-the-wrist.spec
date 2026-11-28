# one tall cloth quad, one sleeve quad over it, and the sleeve's own bone hanging under a wrist bone that the
# motion turns: the two quads are both horizontal and share the normal (0,0,-1), so the sleeve's four corners
# are all inside the cloth's patch - at bind and where the body comes to rest - and the depth of that pair is
# the height of the sleeve above the cloth's plane and nothing else.
# the sleeve's bone hosts a dynamic body of its own (mode 1), which drops it onto the ground plane: where it
# comes to rest is a fact of the asset and of the world, not of the motion, so the motion carries no key that
# could move it and only turns the wrist above it.
# the anchor's ball is joined to the cloth's plate and its host bone is never turned: it is the bone a call
# leaves standing where the world put it.
fixture sleeve-carried-by-the-wrist

pmx version=2.1 model_name="model.sleeve-carried-by-the-wrist" model_name_en="sleeve-carried-by-the-wrist"

bone name="bone.wrist" name_en="wrist" position=(0,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.sleeve" name_en="sleeve" position=(0,8,0.5) parent_index="bone.wrist" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.cloth" name_en="cloth" position=(0,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.anchor" name_en="anchor" position=(5,8,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.cloth" name_en="cloth" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.sleeve" name_en="sleeve" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

quad bone="bone.cloth" center=(0,4,0) right=(1,0,0) up=(0,1,0) half=(3,7) normal=(0,0,-1) winding=forward
quad bone="bone.sleeve" center=(0,8,0.5) right=(1,0,0) up=(0,1,0) half=(1,0.25) normal=(0,0,-1) winding=forward

rigid_body name="rigid-body.ball" name_en="sleeve" bone_index="bone.sleeve" group=0 mask=65531 shape=sphere size=(0.2,0.2,0.2) position=(0,8,0.5) rotation=(0,0,0) mass=1 move_damping=0 rotation_damping=0 restitution=0 friction=0 mode=dynamic
rigid_body name="rigid-body.plate" name_en="cloth" bone_index="bone.cloth" group=2 mask=65526 shape=box size=(0.5,0.05,0.5) position=(0,8,0) rotation=(0,0,0) mass=0 move_damping=0.9 rotation_damping=0.9 restitution=0 friction=0.9 mode=static
rigid_body name="rigid-body.hanging" name_en="hanging" bone_index="bone.anchor" group=3 mask=65531 shape=sphere size=(0.3,0.3,0.3) position=(5,8,0) rotation=(0,0,0) mass=1 move_damping=0 rotation_damping=0 restitution=0 friction=0 mode=dynamic

frame name="frame.body" name_en="body" special_flag=2
frame_element bone="bone.wrist"
frame_element bone="bone.cloth"

frame name="frame.physics" name_en="physics" special_flag=2
frame_element bone="bone.sleeve"
frame_element bone="bone.anchor"

joint name="joint.hinge" name_en="hinge" type=hinge rigidbody_a="rigid-body.hanging" rigidbody_b="rigid-body.plate" position=(5,8,0) rotation=(0,0,0) translation_limit_min=(-0.1,-0.1,-0.1) translation_limit_max=(0.1,0.1,0.1) rotation_limit_min=(-0.5,-0.5,-0.5) rotation_limit_max=(0.5,0.5,0.5) spring_translation=(0,0,0) spring_rotation=(0,0,0)

vmd version=2 model_name="model.sleeve-carried-by-the-wrist" kind=model_motion measures=bone

bone_key bone_name="bone.wrist" frame=0 position=(0,0,0) rotation=(0,0,0,1)
bone_key bone_name="bone.wrist" frame=30 position=(0,0,0) rotation=(0,0,0,1)
