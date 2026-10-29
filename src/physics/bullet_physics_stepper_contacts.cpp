#include "physics/bullet_physics_stepper_contacts.h"

#include "core/env.h"
#include "physics/math.h"

#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace bullet_stepper_detail {

namespace {

typedef std::pair<std::size_t, std::size_t> BodyKey;

BodyKey body_key(std::size_t a, std::size_t b) { return a <= b ? BodyKey(a, b) : BodyKey(b, a); }

btCollisionObject *object_of(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                             std::size_t slot) {
    if (slot < bindings.size())
        return bindings[slot]->body;
    return const_cast<btCollisionObject *>(ground);
}

btBroadphaseProxy *proxy_of(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                            std::size_t slot) {
    btCollisionObject *object = object_of(bindings, ground, slot);
    return object != nullptr ? object->getBroadphaseHandle() : nullptr;
}

BodyKey key_of(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btBroadphasePair &pair) {
    const btCollisionObject *object0 =
        pair.m_pProxy0 != nullptr ? static_cast<const btCollisionObject *>(pair.m_pProxy0->m_clientObject) : nullptr;
    const btCollisionObject *object1 =
        pair.m_pProxy1 != nullptr ? static_cast<const btCollisionObject *>(pair.m_pProxy1->m_clientObject) : nullptr;
    return body_key(binding_index_of(bindings, object0), binding_index_of(bindings, object1));
}

BodyKey key_of(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btPersistentManifold &manifold) {
    return body_key(binding_index_of(bindings, static_cast<const btCollisionObject *>(manifold.getBody0())),
                    binding_index_of(bindings, static_cast<const btCollisionObject *>(manifold.getBody1())));
}

bool contains(const std::vector<BodyKey> &keys, const BodyKey &key) {
    for (const BodyKey &entry : keys) {
        if (entry == key)
            return true;
    }
    return false;
}

std::vector<BodyKey> wanted_pairs(const std::vector<PhysicsPairSnapshot> &pairs) {
    std::vector<BodyKey> keys;
    keys.reserve(pairs.size());
    for (const PhysicsPairSnapshot &entry : pairs)
        keys.push_back(body_key(entry.body_a, entry.body_b));
    return keys;
}

void capture_pairs(const std::vector<std::unique_ptr<BodyBinding>> &bindings, btOverlappingPairCache &cache,
                   PhysicsWorldSnapshot &out) {
    const btBroadphasePairArray &pairs = cache.getOverlappingPairArray();
    out.pairs.resize(static_cast<std::size_t>(pairs.size()));
    for (int index = 0; index < pairs.size(); ++index) {
        const btBroadphasePair &pair = pairs[index];
        PhysicsPairSnapshot &entry = out.pairs[static_cast<std::size_t>(index)];
        entry.body_a =
            binding_index_of(bindings, static_cast<const btCollisionObject *>(pair.m_pProxy0->m_clientObject));
        entry.body_b =
            binding_index_of(bindings, static_cast<const btCollisionObject *>(pair.m_pProxy1->m_clientObject));
        entry.has_algorithm = pair.m_algorithm != nullptr;
    }
}

int capture_node(const btDbvtNode *node, const std::vector<std::unique_ptr<BodyBinding>> &bindings,
                 PhysicsTreeSnapshot &out) {
    const int index = static_cast<int>(out.nodes.size());
    out.nodes.push_back(PhysicsTreeNodeSnapshot{});
    const Vec3 min = to_vec3(node->volume.Mins());
    const Vec3 max = to_vec3(node->volume.Maxs());
    if (node->isleaf()) {
        const btDbvtProxy *proxy = static_cast<const btDbvtProxy *>(node->data);
        PhysicsTreeNodeSnapshot &entry = out.nodes[static_cast<std::size_t>(index)];
        entry.min = min;
        entry.max = max;
        entry.leaf_body =
            static_cast<int>(binding_index_of(bindings, static_cast<const btCollisionObject *>(proxy->m_clientObject)));
        return index;
    }
    const int child0 = capture_node(node->childs[0], bindings, out);
    const int child1 = capture_node(node->childs[1], bindings, out);
    PhysicsTreeNodeSnapshot &entry = out.nodes[static_cast<std::size_t>(index)];
    entry.min = min;
    entry.max = max;
    entry.child0 = child0;
    entry.child1 = child1;
    return index;
}

void capture_tree(const btDbvt &tree, const std::vector<std::unique_ptr<BodyBinding>> &bindings,
                  PhysicsTreeSnapshot &out) {
    out.nodes.clear();
    if (tree.m_root == nullptr)
        return;
    capture_node(tree.m_root, bindings, out);
    out.lookahead = tree.m_lkhd;
    out.optimization_cursor = tree.m_opath;
}

void collect_internal(const btDbvtNode *node, std::vector<btDbvtNode *> &out) {
    if (node == nullptr || node->isleaf())
        return;
    out.push_back(const_cast<btDbvtNode *>(node));
    collect_internal(node->childs[0], out);
    collect_internal(node->childs[1], out);
}

int count_leaves(const btDbvtNode *node) {
    if (node == nullptr)
        return 0;
    if (node->isleaf())
        return 1;
    return count_leaves(node->childs[0]) + count_leaves(node->childs[1]);
}

int count_leaves_of(const PhysicsTreeSnapshot &snapshot) {
    int leaves = 0;
    for (const PhysicsTreeNodeSnapshot &entry : snapshot.nodes) {
        if (entry.leaf_body >= 0)
            ++leaves;
    }
    return leaves;
}

bool relink_tree(btDbvt &tree, const PhysicsTreeSnapshot &snapshot,
                 const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground) {
    if (snapshot.nodes.empty())
        return false;
    if (count_leaves(tree.m_root) != count_leaves_of(snapshot))
        return false;
    // Internal nodes are reused (a leaf keeps its identity through proxy->leaf); nobody in this tree holds a pointer
    // to an internal node, and the solver walks leaves only.
    std::vector<btDbvtNode *> spares;
    collect_internal(tree.m_root, spares);
    std::vector<btDbvtNode *> assigned(snapshot.nodes.size(), nullptr);
    std::vector<btDbvtProxy *> proxies(snapshot.nodes.size(), nullptr);
    for (std::size_t index = 0; index < snapshot.nodes.size(); ++index) {
        const PhysicsTreeNodeSnapshot &entry = snapshot.nodes[index];
        if (entry.leaf_body < 0)
            continue;
        btCollisionObject *object = object_of(bindings, ground, static_cast<std::size_t>(entry.leaf_body));
        btDbvtProxy *proxy = object != nullptr ? static_cast<btDbvtProxy *>(object->getBroadphaseHandle()) : nullptr;
        if (proxy == nullptr || proxy->leaf == nullptr)
            return false;
        assigned[index] = proxy->leaf;
        proxies[index] = proxy;
    }
    for (std::size_t index = 0; index < snapshot.nodes.size(); ++index) {
        if (snapshot.nodes[index].leaf_body >= 0)
            continue;
        if (spares.empty())
            return false;
        assigned[index] = spares.back();
        spares.pop_back();
    }
    for (std::size_t index = 0; index < snapshot.nodes.size(); ++index) {
        btDbvtNode *node = assigned[index];
        if (node == nullptr)
            return false;
        const PhysicsTreeNodeSnapshot &entry = snapshot.nodes[index];
        node->volume = btDbvtVolume::FromMM(to_bt(entry.min), to_bt(entry.max));
        node->parent = nullptr;
        if (entry.leaf_body >= 0) {
            node->childs[1] = nullptr;
            node->data = proxies[index];
        } else {
            if (entry.child0 < 0 || entry.child1 < 0 || static_cast<std::size_t>(entry.child0) >= assigned.size() ||
                static_cast<std::size_t>(entry.child1) >= assigned.size())
                return false;
            node->childs[0] = assigned[static_cast<std::size_t>(entry.child0)];
            node->childs[1] = assigned[static_cast<std::size_t>(entry.child1)];
        }
    }
    for (std::size_t index = 0; index < snapshot.nodes.size(); ++index) {
        const PhysicsTreeNodeSnapshot &entry = snapshot.nodes[index];
        if (entry.leaf_body >= 0)
            continue;
        btDbvtNode *node = assigned[index];
        node->childs[0]->parent = node;
        node->childs[1]->parent = node;
    }
    tree.m_root = assigned[0];
    tree.m_lkhd = snapshot.lookahead;
    tree.m_opath = snapshot.optimization_cursor;
    return true;
}

void capture_proxies(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                     btDbvtBroadphase &phase, PhysicsWorldSnapshot &out) {
    const std::size_t count = bindings.size() + (ground != nullptr ? 1 : 0);
    out.proxies.resize(count);
    for (std::size_t slot = 0; slot < count; ++slot) {
        PhysicsProxySnapshot &entry = out.proxies[slot];
        entry.body = slot;
        btCollisionObject *object = object_of(bindings, ground, slot);
        btDbvtProxy *proxy = object != nullptr ? static_cast<btDbvtProxy *>(object->getBroadphaseHandle()) : nullptr;
        if (proxy == nullptr)
            continue;
        entry.stage = proxy->stage;
        entry.aabb_min = to_vec3(proxy->m_aabbMin);
        entry.aabb_max = to_vec3(proxy->m_aabbMax);
        if (proxy->leaf != nullptr) {
            entry.leaf_min = to_vec3(proxy->leaf->volume.Mins());
            entry.leaf_max = to_vec3(proxy->leaf->volume.Maxs());
        } else {
            entry.leaf_min = entry.aabb_min;
            entry.leaf_max = entry.aabb_max;
        }
    }
    out.stage_lists.assign(static_cast<std::size_t>(btDbvtBroadphase::STAGECOUNT) + 1, {});
    for (int stage = 0; stage <= btDbvtBroadphase::STAGECOUNT; ++stage) {
        std::vector<std::size_t> &list = out.stage_lists[static_cast<std::size_t>(stage)];
        const btDbvtProxy *proxy = phase.m_stageRoots[stage];
        int guard = 0;
        while (proxy != nullptr && guard < 100000) {
            list.push_back(binding_index_of(bindings, static_cast<const btCollisionObject *>(proxy->m_clientObject)));
            proxy = proxy->links[1];
            ++guard;
        }
    }
}

void drop_pairs_outside(const std::vector<std::unique_ptr<BodyBinding>> &bindings, btOverlappingPairCache &cache,
                        btDispatcher &dispatcher, const std::vector<BodyKey> &wanted) {
    std::vector<std::pair<btBroadphaseProxy *, btBroadphaseProxy *>> extra;
    const btBroadphasePairArray &pairs = cache.getOverlappingPairArray();
    for (int index = 0; index < pairs.size(); ++index) {
        const btBroadphasePair &pair = pairs[index];
        if (!contains(wanted, key_of(bindings, pair)))
            extra.push_back(std::make_pair(pair.m_pProxy0, pair.m_pProxy1));
    }
    for (const auto &entry : extra)
        cache.removeOverlappingPair(entry.first, entry.second, &dispatcher);
}

bool live_manifold_for(btCollisionDispatcher &concrete, const std::vector<std::unique_ptr<BodyBinding>> &bindings,
                       const BodyKey &wanted) {
    for (int index = 0; index < concrete.getNumManifolds(); ++index) {
        const btPersistentManifold *manifold = concrete.getManifoldByIndexInternal(index);
        if (key_of(bindings, *manifold) == wanted)
            return true;
    }
    return false;
}

void put_pairs_back(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                    btOverlappingPairCache &cache, btDispatcher &dispatcher, const PhysicsWorldSnapshot &snapshot) {
    for (const PhysicsPairSnapshot &entry : snapshot.pairs) {
        btBroadphaseProxy *proxy0 = proxy_of(bindings, ground, entry.body_a);
        btBroadphaseProxy *proxy1 = proxy_of(bindings, ground, entry.body_b);
        if (proxy0 == nullptr || proxy1 == nullptr)
            continue;
        if (cache.findPair(proxy0, proxy1) == nullptr)
            cache.addOverlappingPair(proxy0, proxy1);
    }
    btCollisionDispatcher &concrete = static_cast<btCollisionDispatcher &>(dispatcher);
    // A pair that was dropped and comes back gets its algorithm the way the dispatcher would hand it over, and the
    // algorithm makes the manifold itself: a manifold handed in from outside is one the algorithm will not release
    // when the pair goes away, and one leak is one manifold too many in the solver's walk.
    for (const PhysicsManifoldSnapshot &entry : snapshot.manifolds) {
        const BodyKey key = body_key(entry.body_a, entry.body_b);
        if (live_manifold_for(concrete, bindings, key))
            continue;
        btBroadphaseProxy *proxy0 = proxy_of(bindings, ground, entry.body_a);
        btBroadphaseProxy *proxy1 = proxy_of(bindings, ground, entry.body_b);
        if (proxy0 == nullptr || proxy1 == nullptr)
            continue;
        btBroadphasePair *pair = cache.findPair(proxy0, proxy1);
        if (pair == nullptr)
            continue;
        if (pair->m_algorithm == nullptr)
            pair->m_algorithm = dispatcher.findAlgorithm(static_cast<btCollisionObject *>(proxy0->m_clientObject),
                                                         static_cast<btCollisionObject *>(proxy1->m_clientObject));
        if (pair->m_algorithm == nullptr)
            continue;
        btManifoldArray manifolds;
        pair->m_algorithm->getAllContactManifolds(manifolds);
        if (manifolds.size() != 0)
            continue;
        btCollisionObject *object0 = static_cast<btCollisionObject *>(proxy0->m_clientObject);
        btCollisionObject *object1 = static_cast<btCollisionObject *>(proxy1->m_clientObject);
        btManifoldResult result(object0, object1);
        btDispatcherInfo info;
        pair->m_algorithm->processCollision(object0, object1, info, &result);
    }
    for (const PhysicsPairSnapshot &entry : snapshot.pairs) {
        if (!entry.has_algorithm)
            continue;
        btBroadphaseProxy *proxy0 = proxy_of(bindings, ground, entry.body_a);
        btBroadphaseProxy *proxy1 = proxy_of(bindings, ground, entry.body_b);
        if (proxy0 == nullptr || proxy1 == nullptr)
            continue;
        btBroadphasePair *pair = cache.findPair(proxy0, proxy1);
        if (pair == nullptr || pair->m_algorithm != nullptr)
            continue;
        pair->m_algorithm = dispatcher.findAlgorithm(static_cast<btCollisionObject *>(proxy0->m_clientObject),
                                                     static_cast<btCollisionObject *>(proxy1->m_clientObject));
    }
}

// The pair cleanup walks the array from m_cid on, a few pairs per frame, so the array order decides which pairs are
// dropped when: putting the pairs back in the order of the snapshot is what makes the same cleanup see the same.
void order_pairs(const std::vector<std::unique_ptr<BodyBinding>> &bindings, btHashedOverlappingPairCache &cache,
                 const PhysicsWorldSnapshot &snapshot) {
    btBroadphasePairArray &pairs = cache.getOverlappingPairArray();
    if (pairs.size() == 0)
        return;
    std::vector<btBroadphasePair> ordered;
    ordered.reserve(static_cast<std::size_t>(pairs.size()));
    std::vector<char> used(static_cast<std::size_t>(pairs.size()), 0);
    for (const PhysicsPairSnapshot &entry : snapshot.pairs) {
        const BodyKey wanted = body_key(entry.body_a, entry.body_b);
        for (int index = 0; index < pairs.size(); ++index) {
            if (used[static_cast<std::size_t>(index)] != 0)
                continue;
            if (key_of(bindings, pairs[index]) != wanted)
                continue;
            used[static_cast<std::size_t>(index)] = 1;
            ordered.push_back(pairs[index]);
            break;
        }
    }
    for (int index = 0; index < pairs.size(); ++index) {
        if (used[static_cast<std::size_t>(index)] == 0)
            ordered.push_back(pairs[index]);
    }
    for (std::size_t index = 0; index < ordered.size(); ++index)
        pairs[static_cast<int>(index)] = ordered[index];
    cache.rebuildHashTable();
}

// The solver walks the manifolds in the order the dispatcher lists them. That array is the dispatcher's own and it
// hands out a writable pointer to it, so putting the order back needs nothing rebuilt.
void order_manifolds(btCollisionDispatcher &concrete, const std::vector<std::unique_ptr<BodyBinding>> &bindings,
                     const PhysicsWorldSnapshot &snapshot, std::vector<btPersistentManifold *> &matched) {
    const int count = concrete.getNumManifolds();
    std::vector<btPersistentManifold *> live(static_cast<std::size_t>(count < 0 ? 0 : count));
    for (int index = 0; index < count; ++index)
        live[static_cast<std::size_t>(index)] = concrete.getManifoldByIndexInternal(index);
    std::vector<char> used(live.size(), 0);
    std::vector<btPersistentManifold *> ordered;
    ordered.reserve(live.size());
    matched.assign(snapshot.manifolds.size(), nullptr);
    for (std::size_t slot = 0; slot < snapshot.manifolds.size(); ++slot) {
        const PhysicsManifoldSnapshot &entry = snapshot.manifolds[slot];
        const BodyKey wanted = body_key(entry.body_a, entry.body_b);
        for (std::size_t index = 0; index < live.size(); ++index) {
            if (used[index] != 0 || live[index] == nullptr)
                continue;
            if (key_of(bindings, *live[index]) != wanted)
                continue;
            used[index] = 1;
            matched[slot] = live[index];
            ordered.push_back(live[index]);
            break;
        }
    }
    for (std::size_t index = 0; index < live.size(); ++index) {
        if (used[index] == 0 && live[index] != nullptr)
            ordered.push_back(live[index]);
    }
    btPersistentManifold **slots = concrete.getInternalManifoldPointer();
    for (std::size_t index = 0; index < ordered.size(); ++index)
        slots[index] = ordered[index];
}

void put_proxies_back(const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                      btDbvtBroadphase &phase, const PhysicsWorldSnapshot &snapshot) {
    for (const PhysicsProxySnapshot &entry : snapshot.proxies) {
        btCollisionObject *object = object_of(bindings, ground, entry.body);
        btDbvtProxy *proxy = object != nullptr ? static_cast<btDbvtProxy *>(object->getBroadphaseHandle()) : nullptr;
        if (proxy == nullptr)
            continue;
        proxy->m_aabbMin = to_bt(entry.aabb_min);
        proxy->m_aabbMax = to_bt(entry.aabb_max);
        if (proxy->leaf != nullptr)
            proxy->leaf->volume = btDbvtVolume::FromMM(to_bt(entry.leaf_min), to_bt(entry.leaf_max));
    }
    if (snapshot.stage_lists.size() != static_cast<std::size_t>(btDbvtBroadphase::STAGECOUNT) + 1)
        return;
    for (int stage = 0; stage <= btDbvtBroadphase::STAGECOUNT; ++stage)
        phase.m_stageRoots[stage] = nullptr;
    for (int stage = btDbvtBroadphase::STAGECOUNT; stage >= 0; --stage) {
        const std::vector<std::size_t> &list = snapshot.stage_lists[static_cast<std::size_t>(stage)];
        for (std::size_t slot = list.size(); slot > 0; --slot) {
            btCollisionObject *object = object_of(bindings, ground, list[slot - 1]);
            btDbvtProxy *proxy =
                object != nullptr ? static_cast<btDbvtProxy *>(object->getBroadphaseHandle()) : nullptr;
            if (proxy == nullptr)
                continue;
            proxy->stage = stage;
            proxy->links[0] = nullptr;
            proxy->links[1] = phase.m_stageRoots[stage];
            if (phase.m_stageRoots[stage] != nullptr)
                phase.m_stageRoots[stage]->links[0] = proxy;
            phase.m_stageRoots[stage] = proxy;
        }
    }
}

}

bool contact_lifecycle_on() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_SNAPSHOT_LIFECYCLE");
        return text == nullptr || std::strcmp(text, "0") != 0;
    }();
    return set;
}

std::string contact_state_skip_list() {
    static const std::string listed = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_SNAPSHOT_SKIP");
        return std::string(text != nullptr ? text : "");
    }();
    return listed;
}

bool snapshot_category_skipped(const char *name) {
    const std::string haystack = "," + contact_state_skip_list() + ",";
    return haystack.find(std::string(",") + name + ",") != std::string::npos;
}

PhysicsContactPointSnapshot contact_point_snapshot(const btManifoldPoint &point) {
    PhysicsContactPointSnapshot out;
    out.local_point_a = to_vec3(point.m_localPointA);
    out.local_point_b = to_vec3(point.m_localPointB);
    out.position_world_on_a = to_vec3(point.m_positionWorldOnA);
    out.position_world_on_b = to_vec3(point.m_positionWorldOnB);
    out.normal_world_on_b = to_vec3(point.m_normalWorldOnB);
    out.lateral_friction_dir1 = to_vec3(point.m_lateralFrictionDir1);
    out.lateral_friction_dir2 = to_vec3(point.m_lateralFrictionDir2);
    out.distance = point.m_distance1;
    out.combined_friction = point.m_combinedFriction;
    out.combined_restitution = point.m_combinedRestitution;
    out.part_id0 = point.m_partId0;
    out.part_id1 = point.m_partId1;
    out.index0 = point.m_index0;
    out.index1 = point.m_index1;
    out.applied_impulse = point.m_appliedImpulse;
    out.lateral_friction_initialized = point.m_lateralFrictionInitialized;
    out.applied_impulse_lateral1 = point.m_appliedImpulseLateral1;
    out.applied_impulse_lateral2 = point.m_appliedImpulseLateral2;
    out.contact_motion1 = point.m_contactMotion1;
    out.contact_motion2 = point.m_contactMotion2;
    out.contact_cfm1 = point.m_contactCFM1;
    out.contact_cfm2 = point.m_contactCFM2;
    out.lifetime = point.m_lifeTime;
    return out;
}

btManifoldPoint to_manifold_point(const PhysicsContactPointSnapshot &value) {
    btManifoldPoint out;
    out.m_localPointA = to_bt(value.local_point_a);
    out.m_localPointB = to_bt(value.local_point_b);
    out.m_positionWorldOnA = to_bt(value.position_world_on_a);
    out.m_positionWorldOnB = to_bt(value.position_world_on_b);
    out.m_normalWorldOnB = to_bt(value.normal_world_on_b);
    out.m_lateralFrictionDir1 = to_bt(value.lateral_friction_dir1);
    out.m_lateralFrictionDir2 = to_bt(value.lateral_friction_dir2);
    out.m_distance1 = value.distance;
    out.m_combinedFriction = value.combined_friction;
    out.m_combinedRestitution = value.combined_restitution;
    out.m_partId0 = value.part_id0;
    out.m_partId1 = value.part_id1;
    out.m_index0 = value.index0;
    out.m_index1 = value.index1;
    out.m_appliedImpulse = value.applied_impulse;
    out.m_lateralFrictionInitialized = value.lateral_friction_initialized;
    out.m_appliedImpulseLateral1 = value.applied_impulse_lateral1;
    out.m_appliedImpulseLateral2 = value.applied_impulse_lateral2;
    out.m_contactMotion1 = value.contact_motion1;
    out.m_contactMotion2 = value.contact_motion2;
    out.m_contactCFM1 = value.contact_cfm1;
    out.m_contactCFM2 = value.contact_cfm2;
    out.m_lifeTime = value.lifetime;
    return out;
}

void capture_contact_state(btDispatcher &dispatcher, btBroadphaseInterface &broadphase,
                           const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                           PhysicsWorldSnapshot &out) {
    if (!contact_lifecycle_on())
        return;
    btOverlappingPairCache *cache = broadphase.getOverlappingPairCache();
    if (cache != nullptr && !snapshot_category_skipped("pairs"))
        capture_pairs(bindings, *cache, out);
    btDbvtBroadphase *phase = static_cast<btDbvtBroadphase *>(&broadphase);
    if (phase == nullptr)
        return;
    if (!snapshot_category_skipped("proxies"))
        capture_proxies(bindings, ground, *phase, out);
    if (!snapshot_category_skipped("trees")) {
        capture_tree(phase->m_sets[btDbvtBroadphase::DYNAMIC_SET], bindings, out.dynamic_tree);
        capture_tree(phase->m_sets[btDbvtBroadphase::FIXED_SET], bindings, out.fixed_tree);
    }
    (void)dispatcher;
}

bool restore_contact_state(btDispatcher &dispatcher, btBroadphaseInterface &broadphase,
                           const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                           const PhysicsWorldSnapshot &snapshot) {
    if (!contact_lifecycle_on())
        return false;
    btOverlappingPairCache *cache = broadphase.getOverlappingPairCache();
    if (cache != nullptr && !snapshot_category_skipped("pairs")) {
        drop_pairs_outside(bindings, *cache, dispatcher, wanted_pairs(snapshot.pairs));
        put_pairs_back(bindings, ground, *cache, dispatcher, snapshot);
        if (!snapshot_category_skipped("pair-order"))
            order_pairs(bindings, *static_cast<btHashedOverlappingPairCache *>(cache), snapshot);
    }
    btCollisionDispatcher &concrete = static_cast<btCollisionDispatcher &>(dispatcher);
    std::vector<btPersistentManifold *> matched;
    if (!snapshot_category_skipped("manifold-order"))
        order_manifolds(concrete, bindings, snapshot, matched);
    else
        matched.assign(snapshot.manifolds.size(), nullptr);
    for (std::size_t slot = 0; slot < snapshot.manifolds.size(); ++slot) {
        btPersistentManifold *manifold = matched[slot];
        if (manifold == nullptr)
            continue;
        const PhysicsManifoldSnapshot &entry = snapshot.manifolds[slot];
        manifold->clearManifold();
        for (const PhysicsContactPointSnapshot &point : entry.points)
            manifold->addManifoldPoint(to_manifold_point(point));
        manifold->m_index1a = entry.index1a;
    }
    btDbvtBroadphase *phase = static_cast<btDbvtBroadphase *>(&broadphase);
    if (phase == nullptr)
        return true;
    if (!snapshot_category_skipped("proxies"))
        put_proxies_back(bindings, ground, *phase, snapshot);
    if (!snapshot_category_skipped("trees")) {
        relink_tree(phase->m_sets[btDbvtBroadphase::DYNAMIC_SET], snapshot.dynamic_tree, bindings, ground);
        relink_tree(phase->m_sets[btDbvtBroadphase::FIXED_SET], snapshot.fixed_tree, bindings, ground);
    }
    return true;
}

}
}
