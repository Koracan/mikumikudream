#pragma once

#include "operators/session_decls.h"

namespace mmdm {
namespace session {

extern const SessionDeclImpl kStateRow;
extern const SessionDeclImpl kLogRow;
extern const SessionDeclImpl kEvidenceRow;
extern const SessionDeclImpl kAppearanceRow;
extern const SessionDeclImpl kModelUsageRow;
extern const SessionDeclImpl kDigestRow;
extern const SessionDeclImpl kNewProjectRow;
extern const SessionDeclImpl kAddModelRow;
extern const SessionDeclImpl kMoveModelRow;
extern const SessionDeclImpl kOpenMotionRow;
extern const SessionDeclImpl kOpenCameraRow;
extern const SessionDeclImpl kOpenProjectRow;
extern const SessionDeclImpl kSaveProjectRow;
extern const SessionDeclImpl kExportBakedVmdRow;
extern const SessionDeclImpl kExportCameraRow;
extern const SessionDeclImpl kDumpBonesRow;
extern const SessionDeclImpl kSetFrameRow;
extern const SessionDeclImpl kSelectBoneRow;
extern const SessionDeclImpl kPickRow;
extern const SessionDeclImpl kSelectModelRow;
extern const SessionDeclImpl kDeleteModelRow;
extern const SessionDeclImpl kEditPoseRow;
extern const SessionDeclImpl kEditMorphRow;
extern const SessionDeclImpl kEditCameraRow;
extern const SessionDeclImpl kKeyposeRow;
extern const SessionDeclImpl kCameraSetKeyRow;
extern const SessionDeclImpl kSetControllerValueRow;
extern const SessionDeclImpl kSetKeyCurveRow;
extern const SessionDeclImpl kPushCheckpointRow;
extern const SessionDeclImpl kUndoRow;
extern const SessionDeclImpl kRedoRow;
extern const SessionDeclImpl kSetPreviewRow;
extern const SessionDeclImpl kSetRenderDeviceRow;
extern const SessionDeclImpl kResetPhysicsRow;
extern const SessionDeclImpl kSwitchPhysicsRow;
extern const SessionDeclImpl kMoveViewRow;
extern const SessionDeclImpl kAttachViewRow;
extern const SessionDeclImpl kSwitchPanelRow;
extern const SessionDeclImpl kRenderDisplayRow;
extern const SessionDeclImpl kSelectRowRow;
extern const SessionDeclImpl kIkGraphRow;
extern const SessionDeclImpl kControllerValueRow;
extern const SessionDeclImpl kBuildIkGraphRow;
extern const SessionDeclImpl kBuildControllersRow;
extern const SessionDeclImpl kCollapseControllersRow;
extern const SessionDeclImpl kSelectKeyRow;
extern const SessionDeclImpl kDeleteKeyRow;
extern const SessionDeclImpl kStepFrameRow;
extern const SessionDeclImpl kPlayPauseRow;
extern const SessionDeclImpl kCancelExportRow;
extern const SessionDeclImpl kDiscardCandidatePoseRow;

}
}
