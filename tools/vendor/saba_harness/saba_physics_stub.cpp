#include <Saba/Model/MMD/MMDPhysics.h>

#include <btBulletCollisionCommon.h>
#include <btBulletDynamicsCommon.h>

#include <glm/gtc/matrix_transform.hpp>

namespace saba {

class MMDMotionState : public btMotionState {
public:
    virtual void Reset() = 0;
    virtual void ReflectGlobalTransform() = 0;
};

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

MMDPhysics::MMDPhysics()
    : m_fps(120.0f)
    , m_maxSubStepCount(10)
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

}
