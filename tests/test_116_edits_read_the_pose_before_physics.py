#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reserved for the real-time-preview family, ticket 06 (viewport edits read the pose from before physics writes back, so the bytes an edit writes are identical in both preview modes).

This module number (116) is claimed up front so the parallel lanes of this family cannot
collide on it: the previous family renamed modules twice because two lanes picked the same
number. The file is owned by the lane that implements ticket 06 -- that lane fills it in
and does not rename it. What it will judge is spelled out in
.scratch/real-time-preview/issues/06-edits-read-the-pose-before-physics.md and .scratch/real-time-preview/spec.md.
"""
