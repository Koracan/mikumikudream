// saba_physics_stub.cpp：把 saba 的 MMDPhysics / MMDRigidBody / MMDJoint 换成**空实现**。
//
// 为什么需要它（不是偷懒）：
//   * oracle 比的是 **FK/IK 求值**。mmdm 侧不给 --profile 时用 NullPhysicsStepper（物理不推进，
//     物理驱动的骨停在动画姿态）；saba 侧要对齐这个语义，就不能真的跑 Bullet 刚体/关节求解。
//     真物理一跑，那份第三方模型见证 的头发/裙子骨就会离开动画姿态，两边的差就不是「求值实现之差」了（plan §17）。
//   * 因此本 TU 顶替 MMDPhysics.cpp 参与链接，而 MMDPhysics.cpp 本身由 CMake 的
//     saba_mmdphysics_bullet_compile_check 目标**对着仓库 vendored 的 Bullet 2.76 单独编一遍**
//     （plan §12 把这条当作对 vendoring 的独立交叉验证：0 error）。
//
// 空实现的边界（必须显式写在契约里）：Create() 返回 true（否则 PMXModel::Load 会失败），
// 所有 Update/Reset/Reflect/Add/Remove 都是 no-op，GetDynamicsWorld()/GetRigidBody()/GetConstraint() 返回 nullptr。
// 于是「物理不写回骨骼」——节点姿态只由 UpdateNodeAnimation 决定。
//
// ⚠ 这里必须包含 Bullet 头：MMDPhysics.h 的成员是 unique_ptr<bt...>（前置声明），
// 析构函数在本 TU 里实例化时需要完整类型。于是「本文件对着 vendored Bullet 2.76 编过」本身
// 也是一条对 vendoring 的检查（与 MMDPhysics.cpp 那条同源）。
#include <Saba/Model/MMD/MMDPhysics.h>

#include <btBulletCollisionCommon.h>
#include <btBulletDynamicsCommon.h>

#include <glm/gtc/matrix_transform.hpp>

namespace saba {

// 上游把 MMDMotionState 定义在 MMDPhysics.cpp 里（本 harness 不编那个 TU，见 CMakeLists 里的
// compile-check 目标）。MMDRigidBody 的成员是 unique_ptr<MMDMotionState>，unique_ptr 的析构
// 要求**完整类型**，所以这里给出与上游同形的定义（MMDPhysics.cpp:19-24）：抽象基类，空实现里
// 从不构造它。这不是"抄实现"——两条虚函数以外没有任何行为。
class MMDMotionState : public btMotionState {
public:
    virtual void Reset() = 0;
    virtual void ReflectGlobalTransform() = 0;
};

// ---------------------------------------------------------------- MMDRigidBody

MMDRigidBody::MMDRigidBody()
    : m_rigidBodyType(RigidBodyType::Kinematic)
    , m_group(0)
    , m_groupMask(0)
    , m_node(nullptr)
    , m_offsetMat(1)
{
}

MMDRigidBody::~MMDRigidBody() {
}

bool MMDRigidBody::Create(const PMDRigidBodyExt& pmdRigidBody, MMDModel* model, MMDNode* node) {
    (void)pmdRigidBody;
    (void)model;
    (void)node;
    return true;
}

bool MMDRigidBody::Create(const PMXRigidbody& pmxRigidBody, MMDModel* model, MMDNode* node) {
    (void)pmxRigidBody;
    (void)model;
    (void)node;
    return true;
}

void MMDRigidBody::Destroy() {
}

btRigidBody* MMDRigidBody::GetRigidBody() const {
    return nullptr;
}

uint16_t MMDRigidBody::GetGroup() const {
    return m_group;
}

uint16_t MMDRigidBody::GetGroupMask() const {
    return m_groupMask;
}

void MMDRigidBody::SetActivation(bool activation) {
    (void)activation;
}

void MMDRigidBody::ResetTransform() {
}

void MMDRigidBody::Reset(MMDPhysics* physics) {
    (void)physics;
}

void MMDRigidBody::ReflectGlobalTransform() {
}

void MMDRigidBody::CalcLocalTransform() {
}

glm::mat4 MMDRigidBody::GetTransform() {
    return glm::mat4(1);
}

// ---------------------------------------------------------------- MMDJoint

MMDJoint::MMDJoint() {
}

MMDJoint::~MMDJoint() {
}

bool MMDJoint::CreateJoint(const PMDJointExt& pmdJoint, MMDRigidBody* rigidBodyA, MMDRigidBody* rigidBodyB) {
    (void)pmdJoint;
    (void)rigidBodyA;
    (void)rigidBodyB;
    return true;
}

bool MMDJoint::CreateJoint(const PMXJoint& pmxJoint, MMDRigidBody* rigidBodyA, MMDRigidBody* rigidBodyB) {
    (void)pmxJoint;
    (void)rigidBodyA;
    (void)rigidBodyB;
    return true;
}

void MMDJoint::Destroy() {
}

btTypedConstraint* MMDJoint::GetConstraint() const {
    return nullptr;
}

// ---------------------------------------------------------------- MMDPhysics

MMDPhysics::MMDPhysics()
    : m_fps(120.0f)        // 与上游 MMDPhysics.cpp:57 同值（空实现里不会被读到，保持一致以免误导）
    , m_maxSubStepCount(10)  // 与上游 MMDPhysics.cpp:58 同值
{
}

MMDPhysics::~MMDPhysics() {
}

bool MMDPhysics::Create() {
    return true;
}

void MMDPhysics::Destroy() {
}

void MMDPhysics::SetFPS(float fps) {
    m_fps = fps;
}

float MMDPhysics::GetFPS() const {
    return static_cast<float>(m_fps);
}

void MMDPhysics::SetMaxSubStepCount(int numSteps) {
    m_maxSubStepCount = numSteps;
}

int MMDPhysics::GetMaxSubStepCount() const {
    return m_maxSubStepCount;
}

void MMDPhysics::Update(float time) {
    (void)time;
}

void MMDPhysics::AddRigidBody(MMDRigidBody* mmdRB) {
    (void)mmdRB;
}

void MMDPhysics::RemoveRigidBody(MMDRigidBody* mmdRB) {
    (void)mmdRB;
}

void MMDPhysics::AddJoint(MMDJoint* mmdJoint) {
    (void)mmdJoint;
}

void MMDPhysics::RemoveJoint(MMDJoint* mmdJoint) {
    (void)mmdJoint;
}

btDiscreteDynamicsWorld* MMDPhysics::GetDynamicsWorld() const {
    return nullptr;
}

}  // namespace saba
