#pragma once

#include "fixtures/fixture_specs.h"

namespace mmdm {
namespace fixtures {

Fixture make_single_body_drop();
Fixture make_single_joint_pendulum();
Fixture make_chain_hang();
Fixture make_single_leg_ik();
Fixture make_append_chain();
Fixture make_collision_pair();
Fixture make_pmx21_soft_body();
Fixture make_append_translate();
Fixture make_pendulum_tilt();
Fixture make_pendulum_free();
Fixture make_camera_motion();
Fixture make_ik_toggle(bool enabled, bool with_camera, const std::string &id);
Fixture make_deform_after_physics();
Fixture make_sdef_skin();
Fixture make_append_keys();
Fixture make_single_leg_ik_near_reach();
Fixture make_miku_leg_ik_near_reach();
Fixture make_single_leg_ik_near_reach_theta10();
Fixture make_miku_leg_ik_near_reach_theta3p75();
Fixture make_miku_leg_ik_near_reach_theta6p40();
Fixture make_content_rich();
Fixture make_degenerate_clamp();
Fixture make_two_key_attribution();
Fixture make_shrinkable_tail();
Fixture make_chain_pinned();
Fixture make_chain_hang_under_bend(const std::string &id, io::PmxPhysicsMode link_mode);
Fixture make_append_physics_host();
Fixture make_two_material_faces();
Fixture make_two_material_shared_vertex();
Fixture make_material_facts();
Fixture make_two_facing_quads();
Fixture make_blend_back_to_front();
Fixture make_blend_front_to_back();
Fixture make_toon_ramps();
Fixture make_sphere_maps();
Fixture make_shading_facts();
Fixture make_structure_groups();

}
}
