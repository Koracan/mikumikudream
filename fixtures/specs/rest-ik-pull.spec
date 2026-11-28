# the engine's own rest pose is not the asset's bind pose: this sample's ik chain cannot reach its goal from
# the bind pose, so the solve turns it on a frame nothing is animated on, and the quad the chain's last bone
# carries stands half a unit further along z than the one the asset declares.
# the small patch is carried by the root bone, the large one by the chain's last bone, and the large one's own
# side is +z: every corner of the small patch rests three units behind it at the bind pose and three and a half
# behind it on the pose the engine presents. the baseline is read on the bind pose, so a judgement that reads
# the pose the engine presents has half a unit left over on four vertices, and one that reads the pose the
# baseline was read on has nothing. both materials are hard and the large patch's own corners fall outside the
# small one, so the whole reading is hard to hard and the pair one direction only.
fixture rest-ik-pull

pmx version=2.0 model_name="model.rest-ik-pull" model_name_en="rest ik pull"

material name="material.rest-held" name_en="held" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.rest-patch" name_en="patch" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

bone name="bone.rest-root" name_en="root" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.rest-upper" name_en="upper" position=(0,0,0) parent_index="bone.rest-root" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.rest-lower" name_en="lower" position=(1,0,1.5) parent_index="bone.rest-upper" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.rest-hand" name_en="hand" position=(0,0,3) parent_index="bone.rest-lower" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.rest-hand-ik" name_en="hand ik" position=(0,0,3.5) parent_index="bone.rest-root" tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable, ik) ik_target_bone_index="bone.rest-hand" ik_loop=40 ik_angle_limit=2
ik_link bone_index="bone.rest-hand"
ik_link bone_index="bone.rest-lower"

quad bone="bone.rest-hand" center=(0,0,3) right=(1,0,0) up=(0,1,0) half=(4,4) normal=(0,0,1) winding=forward
quad bone="bone.rest-root" center=(0,0,0) right=(1,0,0) up=(0,1,0) half=(0.5,0.5) normal=(0,0,-1) winding=forward

frame name="frame.body" name_en="body" special_flag=2
frame_element bone="bone.rest-root"
frame_element bone="bone.rest-hand-ik"

vmd version=2 model_name="model.rest-ik-pull" kind=model_motion measures=bone

bone_key bone_name="bone.rest-root" frame=0
ik_key frame=0 visible=true
ik_enable bone="bone.rest-hand-ik" enabled=true
