#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reserved for the real-time-preview family, ticket 02 (the preview mode is a cell of session state, switching it is a session command, and the default follows whether there is a real window that can draw).

This module number (112) is claimed up front so the parallel lanes of this family cannot
collide on it: the previous family renamed modules twice because two lanes picked the same
number. The file is owned by the lane that implements ticket 02 -- that lane fills it in
and does not rename it. What it will judge is spelled out in
.scratch/real-time-preview/issues/02-the-mode-is-a-session-cell.md and .scratch/real-time-preview/spec.md.
"""
