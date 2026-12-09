#pragma once

// 这个头是 src/ 下唯一允许写 CJK 字面量的地方：会原样进 PMX/VMD 字节的日文名——MMD 标准骨架与形变
// 那套词，以及自检模型自造、用来扮演一个真模型的名字。门禁是 scripts/lint/source_hygiene.py 与 pre-commit 钩子，
// 它对 src/ 只开这一个文件。样机自己的名字不在这里：那些名字归写它的那份规格。

namespace mmdm {
namespace mmd {
namespace names {

// MMD 标准骨架自带的那一套：骨、IK 骨与形变。规格文本用它们不必声明。
inline constexpr const char *kMmdBoneAllParent = "全ての親";
inline constexpr const char *kMmdBoneCenter = "センター";
inline constexpr const char *kMmdBoneUpperBody = "上半身";
inline constexpr const char *kMmdBoneNeck = "首";
inline constexpr const char *kMmdBoneHead = "頭";
inline constexpr const char *kMmdBoneLeftShoulder = "左肩";
inline constexpr const char *kMmdBoneRightShoulder = "右肩";
inline constexpr const char *kMmdBoneLeftArm = "左腕";
inline constexpr const char *kMmdBoneRightArm = "右腕";
inline constexpr const char *kMmdBoneLeftArmTwist = "左腕捩";
inline constexpr const char *kMmdBoneRightArmTwist = "右腕捩";
inline constexpr const char *kMmdBoneLeftElbow = "左ひじ";
inline constexpr const char *kMmdBoneRightElbow = "右ひじ";
inline constexpr const char *kMmdBoneLeftWrist = "左手首";
inline constexpr const char *kMmdBoneRightWrist = "右手首";
inline constexpr const char *kMmdBoneLeftLeg = "左足";
inline constexpr const char *kMmdBoneRightLeg = "右足";
inline constexpr const char *kMmdBoneLeftKnee = "左ひざ";
inline constexpr const char *kMmdBoneRightKnee = "右ひざ";
inline constexpr const char *kMmdBoneLeftAnkle = "左足首";
inline constexpr const char *kMmdBoneRightAnkle = "右足首";
inline constexpr const char *kMmdBoneLeftLegIk = "左足ＩＫ";
inline constexpr const char *kMmdBoneRightLegIk = "右足ＩＫ";
inline constexpr const char *kMmdMorphBlink = "まばたき";
inline constexpr const char *kMmdMorphBlink2 = "まばたき２";
inline constexpr const char *kMmdMorphBrowUp = "眉上";
inline constexpr const char *kMmdMorphA = "あ";
inline constexpr const char *kMmdMorphSmile = "にっこり";
inline constexpr const char *kMmdMorphFlip = "フリップ";

// 自检模型自己的名字：模型名，以及扮演真模型里那些没有标准名的骨、材质、刚体与关节。
inline constexpr const char *kSampleModelSelftest = "自检モデル";
inline constexpr const char *kSampleBoneGround = "地面";
inline constexpr const char *kSampleMaterialZero = "材質0";
inline constexpr const char *kSampleMaterialOne = "材質1";
inline constexpr const char *kSampleRigidBodyBall = "球";
inline constexpr const char *kSampleRigidBodyCapsule = "カプセル";
inline constexpr const char *kSampleJointSixDofSpring = "6DOFスプリング";

}
}
}
