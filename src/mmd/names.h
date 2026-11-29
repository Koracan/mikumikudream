#pragma once

// 这个头是 src/ 下唯一允许写 CJK 字面量的地方：会原样进 PMX/VMD 字节的日文名——MMD 标准骨架与形变
// 那套词，以及样机自造、用来扮演一个真模型的名字。门禁是 scripts/lint/source_hygiene.py 与 pre-commit 钩子，
// 它对 src/ 只开这一个文件。

namespace mmdm {
namespace mmd {
namespace names {

// 样机的模型名（PMX 的 model_name、VMD 的 model_name）。
inline constexpr const char *kSampleModelSingleBodyDrop = "単体落下";
inline constexpr const char *kSampleModelSingleJointPendulum = "単関節振り子";
inline constexpr const char *kSampleModelChain = "鎖";
inline constexpr const char *kSampleModelPinnedChain = "ピン留め鎖";
inline constexpr const char *kSampleModelHangingChain = "垂れ鎖";
inline constexpr const char *kSampleModelAppendChain = "付与チェーン";
inline constexpr const char *kSampleModelStructureGroup = "構造グループ";
inline constexpr const char *kSampleModelPendulum90 = "振子90";
inline constexpr const char *kSampleModelCollisionPairA = "衝突対A";
inline constexpr const char *kSampleModelCollisionPairB = "衝突対B";
inline constexpr const char *kSampleModelContentRich = "内容豊富";
inline constexpr const char *kSampleModelDegenerateGrip = "退化夾取";
inline constexpr const char *kSampleModelAppendKey = "付与鍵";
inline constexpr const char *kSampleModelSdefElbow = "SDEF肘";
inline constexpr const char *kSampleModelSoftBody21 = "軟体21";
inline constexpr const char *kSampleModelCamera = "カメラ";
inline constexpr const char *kSampleModelTdaMiku = "Tda式ミク";
inline constexpr const char *kSampleModelSelftest = "自检モデル";
inline constexpr const char *kSampleModelLeftLegIk = "左脚ＩＫ";
inline constexpr const char *kSampleModelBadBoneRef = "不正剛体参照";
inline constexpr const char *kSampleModelArmsWithoutIk = "腕ＩＫ無し";
inline constexpr const char *kSampleModelLegThroughSkirt = "スカート貫通";
inline constexpr const char *kSampleModelFoldWithinOnePart = "部位内折り";
inline constexpr const char *kSampleModelSharedCorner = "材質間共有頂点";
inline constexpr const char *kSampleModelSleeveCarried = "手首が運ぶ袖";
inline constexpr const char *kSampleModelRestIkPull = "静止ＩＫ引き";
inline constexpr const char *kSampleModelDepthWithinARadius = "半径内の深さ";

// MMD 标准骨架自带的那一套：骨、IK 骨与形变。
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
inline constexpr const char *kMmdBoneLeftToe = "左つま先";
inline constexpr const char *kMmdBoneLeftLegIk = "左足ＩＫ";
inline constexpr const char *kMmdBoneRightLegIk = "右足ＩＫ";
inline constexpr const char *kMmdMorphBlink = "まばたき";
inline constexpr const char *kMmdMorphBlink2 = "まばたき２";
inline constexpr const char *kMmdMorphBrowUp = "眉上";
inline constexpr const char *kMmdMorphA = "あ";
inline constexpr const char *kMmdMorphSmile = "にっこり";
inline constexpr const char *kMmdMorphFlip = "フリップ";

// 样机自造的骨名：扮演真模型里那些没有标准名的骨。
inline constexpr const char *kSampleBoneGround = "地面";
inline constexpr const char *kSampleBoneFaller = "落下物";
inline constexpr const char *kSampleBonePivot = "支点";
inline constexpr const char *kSampleBoneRod = "棒";
inline constexpr const char *kSampleBoneTip = "先端";
inline constexpr const char *kSampleBoneParent = "親";
inline constexpr const char *kSampleBoneAnchor = "アンカー";
inline constexpr const char *kSampleBoneCloth = "布";
inline constexpr const char *kSampleBoneSkirt = "スカート";
inline constexpr const char *kSampleBoneSleeve = "袖";
inline constexpr const char *kSampleBoneBlock = "ブロック";
inline constexpr const char *kSampleBoneMotionHolder = "動作元";
inline constexpr const char *kSampleBoneLoose = "未登録";
inline constexpr const char *kSampleBoneFold = "折り";
inline constexpr const char *kSampleBoneCross = "交差";
inline constexpr const char *kSampleBoneHolder = "受け骨";
inline constexpr const char *kSampleBoneSharer = "共有骨";
inline constexpr const char *kSampleBoneHeld = "受ける面の骨";
inline constexpr const char *kSampleBonePress = "押す面の骨";
inline constexpr const char *kSampleBoneRestRoot = "据わり根";
inline constexpr const char *kSampleBoneRestUpper = "据わり上";
inline constexpr const char *kSampleBoneRestLower = "据わり下";
inline constexpr const char *kSampleBoneRestHand = "据わり先";
inline constexpr const char *kSampleBoneRestHandIk = "据わり先ＩＫ";
inline constexpr const char *kSampleBoneControl = "対照";
inline constexpr const char *kSampleBoneArmRoot = "腕元";
inline constexpr const char *kSampleBoneElbow = "肘";
inline constexpr const char *kSampleBoneRotationAppendChild = "回転付与子";
inline constexpr const char *kSampleBoneTranslationAppend = "移動付与";
inline constexpr const char *kSampleBoneTranslationAppendParent = "付与親";
inline constexpr const char *kSampleBoneTranslationAppendChild = "移動付与子";
inline constexpr const char *kSampleBoneTranslationAppendChild1 = "移動付与子1";
inline constexpr const char *kSampleBoneTranslationAppendChild2 = "移動付与子2";
inline constexpr const char *kSampleBonePhysicsAfter = "物理後変形";
inline constexpr const char *kSampleBonePhysicsParentYes = "物理親あり";
inline constexpr const char *kSampleBonePhysicsParentNo = "物理親なし";
inline constexpr const char *kSampleBoneDownstreamYes = "下游あり";
inline constexpr const char *kSampleBoneDownstreamNo = "下游なし";
inline constexpr const char *kSampleBoneRigidBodyYes = "剛体あり";
inline constexpr const char *kSampleBoneRigidBodyNo = "剛体なし";
inline constexpr const char *kSampleBoneBrokenRigidBodyHost = "壊れた剛体の宿主";
inline constexpr const char *kSampleBoneMixedScript = "abcd日本語ですテスト";
//   A bone names itself the way this tool names a generated chain's goal controller: one name cannot stand for both, so a
//   sample carries it to be refused.
inline constexpr const char *kSampleBoneNamedLikeAController = "left_arm_ik";

// 序号拼接出来的名字（"リンク" + i）：前缀是这里的那一份，序号留在调用点。
inline constexpr const char *kSampleLinkPrefix = "リンク";
inline constexpr const char *kSamplePinPrefix = "ピン";
inline constexpr const char *kSampleBallPrefix = "ボール";
inline constexpr const char *kSampleJointPrefix = "ジョイント";

// 材质、形变、表示枠、刚体与关节。
inline constexpr const char *kSampleMaterialZero = "材質0";
inline constexpr const char *kSampleMaterialOne = "材質1";
inline constexpr const char *kSampleMaterialBare = "材質";
inline constexpr const char *kSampleMaterialSkirt = "スカート地";
inline constexpr const char *kSampleMaterialLeg = "脚";
inline constexpr const char *kSampleMaterialFold = "折り面";
inline constexpr const char *kSampleMaterialHolder = "受け材質";
inline constexpr const char *kSampleMaterialSharer = "共有材質";
inline constexpr const char *kSampleMaterialHeld = "受ける面";
inline constexpr const char *kSampleMaterialPress = "押す面";
inline constexpr const char *kSampleMaterialCloth = "布地";
inline constexpr const char *kSampleMaterialSleeve = "袖地";
inline constexpr const char *kSampleMaterialRestHeld = "据わり面";
inline constexpr const char *kSampleMaterialRestPatch = "小片";
inline constexpr const char *kSampleMorphTestPushUp = "テスト押上";
inline constexpr const char *kSampleMorphImpulse = "インパルス";
inline constexpr const char *kSampleFrameBody = "体";
inline constexpr const char *kSampleFrameExpression = "表情";
inline constexpr const char *kSampleFrameLegs = "足";
inline constexpr const char *kSampleFramePhysics = "物理";
inline constexpr const char *kSampleJointHinge = "ヒンジ";
inline constexpr const char *kSampleJointSpring = "スプリング";
inline constexpr const char *kSampleJointSixDofSpring = "6DOFスプリング";
inline constexpr const char *kSampleJointSlider = "スライダー";
inline constexpr const char *kSampleJointConeTwist = "コーンツイスト";
inline constexpr const char *kSampleJointP2P = "P2Pジョイント";
inline constexpr const char *kSampleRigidBodyThinPlate = "薄板";
inline constexpr const char *kSampleRigidBodyPiercingSphere = "貫通球";
inline constexpr const char *kSampleRigidBodyAngularDamping = "角減衰";
inline constexpr const char *kSampleRigidBodyLinearDamping = "線減衰";
inline constexpr const char *kSampleRigidBodyLegalHigh = "合法高";
inline constexpr const char *kSampleRigidBodyZeroFriction = "摩擦零";
inline constexpr const char *kSampleRigidBodyHugeMass = "巨質量";
inline constexpr const char *kSampleRigidBodyBall = "球";
inline constexpr const char *kSampleRigidBodyCapsule = "カプセル";
inline constexpr const char *kSampleRigidBodyHangingBall = "吊り球";
inline constexpr const char *kSampleRigidBodyBroken = "壊れた剛体";
inline constexpr const char *kSampleSoftBody = "軟体";

}
}
}
