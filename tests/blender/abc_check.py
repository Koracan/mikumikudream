import bpy
import json
import math
import sys

WINDING_MIN_RATIO = 0.95


def parse_argv():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out = {'tol': 1e-5}
    i = 0
    while i < len(argv):
        key = argv[i].lstrip('-')
        out[key.replace('-', '_')] = argv[i + 1]
        i += 2
    if 'abc' not in out or 'expected' not in out or 'report' not in out:
        raise SystemExit('usage: --abc <file.abc> --expected <expected.json> --report <report.json> '
                         '[--tol 1e-5] [--manifest <manifest.json>] [--fps <n>]')
    out['tol'] = float(out['tol'])
    if 'fps' in out and out['fps'] is not None:
        out['fps'] = float(out['fps'])
    return out


def newell_normal(pts):
    n = [0.0, 0.0, 0.0]
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n


def signed_volume(pts, polys):
    vol = 0.0
    for poly in polys:
        v0 = pts[poly[0]]
        for i in range(1, len(poly) - 1):
            v1, v2 = pts[poly[i]], pts[poly[i + 1]]
            vol += (v0[0] * (v1[1] * v2[2] - v1[2] * v2[1])
                    - v0[1] * (v1[0] * v2[2] - v1[2] * v2[0])
                    + v0[2] * (v1[0] * v2[1] - v1[1] * v2[0])) / 6.0
    return vol


def main():
    args = parse_argv()
    exp = json.load(open(args['expected'], 'r'))
    report = {'abc': args['abc'], 'expected': args['expected'], 'tol': args['tol']}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    fps = float(exp['fps'])
    fps_source = 'expected_json.fps'
    if args.get('manifest'):
        manifest = json.load(open(args['manifest'], 'r'))
        fps = float(manifest['timeline']['fps'])
        fps_source = 'manifest.timeline.fps'
        report['manifest_abc_sha256'] = manifest['outputs'][0]['sha256'] if manifest.get('outputs') else None
    if args.get('fps') is not None:
        fps = float(args['fps'])
        fps_source = 'forced (negative control)'
    bpy.context.scene.render.fps = int(round(fps))
    report['fps_source'] = fps_source
    report['fps_used'] = fps
    props = sorted(bpy.ops.wm.alembic_import.get_rna_type().properties.keys())
    report['operator_props'] = props
    kwargs = {'filepath': args['abc']}
    for k, v in (('set_frame_range', True), ('validate_meshes', False), ('global_scale', 1.0)):
        if k in props:
            kwargs[k] = v
    report['operator_kwargs'] = dict((k, str(v)) for k, v in kwargs.items())
    report['operator_result'] = [str(x) for x in bpy.ops.wm.alembic_import(**kwargs)]

    sc = bpy.context.scene
    report['scene_fps'] = float(sc.render.fps)
    report['frame_range'] = [int(sc.frame_start), int(sc.frame_end)]

    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    report['n_mesh_objects'] = len(meshes)
    report['object_names'] = [o.name for o in meshes]
    checks = []

    def check(name, ok, detail):
        checks.append({'name': name, 'ok': bool(ok), 'detail': detail})

    if not meshes:
        report['checks'] = checks
        json.dump(report, open(args['report'], 'w'), indent=1)
        raise RuntimeError('no MESH object was imported from %s (objects=%s)'
                           % (args['abc'], [o.name for o in bpy.data.objects]))

    mo = meshes[0]
    report['mesh_object'] = mo.name
    report['object_matrix_translation'] = [round(float(c), 9) for c in mo.matrix_world.translation]
    report['modifiers'] = [[m.name, m.type] for m in mo.modifiers]
    data = mo.data
    n_expect_verts = int(exp['vertex_count'])
    n_expect_frames = int(exp['frame_count'])
    faces = [list(p.vertices) for p in data.polygons]
    report['n_verts_data'] = len(data.vertices)
    report['n_polys_data'] = len(data.polygons)
    report['poly_vertex_counts'] = sorted(set(len(f) for f in faces))
    report['expected_poly_vertex_counts'] = sorted(set(int(c) for c in exp['face_vertex_counts']))

    check('mesh object imported', True, mo.name)
    check('vertex count == expected', len(data.vertices) == n_expect_verts,
          'blender %d vs expected %d' % (len(data.vertices), n_expect_verts))
    if n_expect_frames == 1:
        report['static_single_sample'] = True
        check('single-sample ABC imported as a static mesh (frame range not driven by the file)', True,
              'scene range %s kept (file has 1 sample); comparing at frame %d'
              % (report['frame_range'], int(sc.frame_start)))
    else:
        check('frame count == expected',
              report['frame_range'][1] - report['frame_range'][0] + 1 == n_expect_frames,
              'blender range %s vs expected %d samples' % (report['frame_range'], n_expect_frames))
    check('fps == expected', abs(report['scene_fps'] - float(exp['fps'])) < 1e-6,
          'blender %s vs expected %s' % (report['scene_fps'], exp['fps']))
    check('polygon count == expected', len(data.polygons) == len(exp['face_vertex_counts']),
          'blender %d vs expected %d' % (len(data.polygons), len(exp['face_vertex_counts'])))

    per_frame = []
    worst = 0.0
    worst_frame = -1
    frames_to_visit = ([int(sc.frame_start)] if n_expect_frames == 1
                       else list(range(int(sc.frame_start), int(sc.frame_end) + 1)))
    sample_of = dict((f, 0 if n_expect_frames == 1 else f - int(sc.frame_start)) for f in frames_to_visit)
    for f in frames_to_visit:
        sc.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        ob = mo.evaluated_get(deps)
        me = ob.to_mesh()
        mw = ob.matrix_world
        world = [tuple(float(c) for c in (mw @ v.co)) for v in me.vertices]
        want = [tuple(float(c) for c in v) for v in exp['frames'][sample_of[f]]['blender_vertices']]
        diff = None
        if len(world) == len(want):
            diff = max(max(abs(world[k][a] - want[k][a]) for a in range(3)) for k in range(len(world)))
        best = None
        for si in range(n_expect_frames):
            e = [tuple(float(c) for c in v) for v in exp['frames'][si]['blender_vertices']]
            if len(e) != len(world):
                continue
            d = max(max(abs(world[k][a] - e[k][a]) for a in range(3)) for k in range(len(world)))
            if best is None or d < best[1]:
                best = (si, d)
        per_frame.append({'frame': f, 'expected_sample': sample_of[f], 'n_verts_eval': len(world), 'max_abs_diff': diff,
                          'best_match_sample': best[0] if best else None,
                          'best_match_max_abs_diff': best[1] if best else None})
        if diff is not None and diff > worst:
            worst, worst_frame = diff, f
        ob.to_mesh_clear()
    report['per_frame'] = per_frame
    report['max_abs_diff'] = worst
    report['max_abs_diff_frame'] = worst_frame
    check('per-frame per-vertex max error <= tol', worst <= args['tol'],
          'max |dx| = %.3e at frame %d (tol %.1e)' % (worst, worst_frame, args['tol']))
    check('every frame matched the same-index sample',
          all(p['best_match_sample'] == p['expected_sample'] for p in per_frame),
          'sample alignment: %s' % [p['best_match_sample'] for p in per_frame])

    sc.frame_set(int(sc.frame_start))
    deps = bpy.context.evaluated_depsgraph_get()
    ob = mo.evaluated_get(deps)
    me = ob.to_mesh()
    mw = ob.matrix_world
    pts = [tuple(float(c) for c in (mw @ v.co)) for v in me.vertices]
    faces_eval = [list(p.vertices) for p in me.polygons]
    normals_eval = [tuple(float(c) for c in p.normal) for p in me.polygons]
    ob.to_mesh_clear()

    abc_faces = exp['abc_face_indices']
    written_faces = []
    off = 0
    for f in faces_eval:
        written_faces.append(abc_faces[off:off + len(f)])
        off += len(f)
    loop_reversed = all(list(reversed(b)) == o for b, o in zip(faces_eval, written_faces))
    report['winding'] = {
        'n_faces': len(faces_eval),
        'blender_loop_equals_reversed_abc_face_indices': loop_reversed,
        'sample_pair': {'blender_polygon_0': faces_eval[0], 'abc_face_0': written_faces[0]},
    }
    check('blender loop order == reverse(abc faceIndices) (Alembic CW-from-outside)',
          loop_reversed, 'blender %s vs abc %s' % (faces_eval[0], written_faces[0]))

    expect_normals = exp.get('blender_normals')
    winding_check = exp.get('winding_check')
    if winding_check == 'none' or (winding_check is None and not expect_normals
                                   and exp.get('schema') == 'mmdm-abc-export-expected/1'):
        reason = exp.get('winding_check_note') or \
            'expected JSON marks winding_check as none: the asset normals describe the rest pose only'
        report['winding']['skipped'] = True
        report['winding']['skip_reason'] = reason
        check('winding check skipped for animated/physical frames (documented, not forgotten)',
              True, reason)
    elif expect_normals:
        m3 = [[float(mw[r][c]) for c in range(3)] for r in range(3)]

        def xform3(v):
            return [sum(m3[r][c] * v[c] for c in range(3)) for r in range(3)]

        dots = []
        degenerate = 0
        for poly in faces_eval:
            pp = [pts[i] for i in poly]
            if len(pp) == 3:
                e1 = [pp[1][a] - pp[0][a] for a in range(3)]
                e2 = [pp[2][a] - pp[0][a] for a in range(3)]
                g = [e1[1] * e2[2] - e1[2] * e2[1],
                     e1[2] * e2[0] - e1[0] * e2[2],
                     e1[0] * e2[1] - e1[1] * e2[0]]
            else:
                g = newell_normal(pp)
            vn = [0.0, 0.0, 0.0]
            for i in poly:
                n = xform3([float(c) for c in expect_normals[i]])
                for a in range(3):
                    vn[a] += n[a]
            gl = math.sqrt(sum(c * c for c in g))
            vl = math.sqrt(sum(c * c for c in vn))
            if gl < 1e-12 or vl < 1e-6:
                degenerate += 1
                continue
            dots.append(sum(g[a] * vn[a] for a in range(3)) / (gl * vl))
        counted = len(dots)
        consistent = sum(1 for d in dots if d > 0)
        ratio = (consistent / float(counted)) if counted else 0.0
        report['winding'].update({
            'asset_normals_source': 'PMX per-vertex normals from --expected-file (blender_normals)',
            'consistent_faces': consistent,
            'counted_faces': counted,
            'degenerate_faces': degenerate,
            'consistent_ratio': ratio,
            'min_dot': min(dots) if dots else None,
            'max_dot': max(dots) if dots else None,
            'min_ratio_required': WINDING_MIN_RATIO,
        })
        check('winding follows the PMX asset normals (external reader, per face)',
              counted > 0 and ratio >= WINDING_MIN_RATIO,
              'consistent %d/%d = %.4f (degenerate %d, need >= %.2f)'
              % (consistent, counted, ratio, degenerate, WINDING_MIN_RATIO))
    else:
        centroid = [sum(p[a] for p in pts) / len(pts) for a in range(3)]
        outward = 0
        normal_outward = 0
        dots = []
        for poly, pn in zip(faces_eval, normals_eval):
            poly_pts = [pts[i] for i in poly]
            n = newell_normal(poly_pts)
            fc = [sum(p[a] for p in poly_pts) / len(poly_pts) for a in range(3)]
            d = sum(n[a] * (fc[a] - centroid[a]) for a in range(3))
            dots.append(d)
            if d > 0:
                outward += 1
            if sum(pn[a] * (fc[a] - centroid[a]) for a in range(3)) > 0:
                normal_outward += 1
        vol = signed_volume(pts, faces_eval)
        report['winding'].update({
            'outward_faces': outward,
            'outward_fraction': outward / float(len(faces_eval)),
            'min_face_dot': min(dots),
            'max_face_dot': max(dots),
            'signed_volume_rhs': vol,
            'blender_polygon_normal_outward_fraction': normal_outward / float(len(faces_eval)),
        })
        check('closed body is wound outward in Blender (det = -1 mirror handled once)',
              outward == len(faces) and vol > 0,
              'outward %d/%d, signed volume %.6f' % (outward, len(faces), vol))
    check('all face counts match the expected topology',
          sorted(len(f) for f in faces) == sorted(int(c) for c in exp['face_vertex_counts']),
          'blender %s' % sorted(set(len(f) for f in faces)))

    report['checks'] = checks
    json.dump(report, open(args['report'], 'w'), indent=1)

    print('[INFO] abc        : %s' % args['abc'])
    print('[INFO] mesh object: %s (%d verts / %d faces / %d samples @%g fps)'
          % (mo.name, len(data.vertices), len(data.polygons), n_expect_frames, report['scene_fps']))
    print('[INFO] frame range: %s' % report['frame_range'])
    print('[INFO] max |dx|   : %.3e (frame %d, tol %.1e)' % (worst, worst_frame, args['tol']))
    if report['winding'].get('skipped'):
        print('[INFO] winding    : SKIPPED (animated/physical export) -- %s'
              % report['winding']['skip_reason'])
    elif expect_normals:
        print('[INFO] winding    : asset-normal consistent %d/%d = %.4f (degenerate %d, need >= %.2f)'
              % (report['winding']['consistent_faces'], report['winding']['counted_faces'],
                 report['winding']['consistent_ratio'], report['winding']['degenerate_faces'],
                 WINDING_MIN_RATIO))
    else:
        print('[INFO] winding    : outward %d/%d faces, signed volume %.6f'
              % (report['winding']['outward_faces'], len(faces), report['winding']['signed_volume_rhs']))
    failed = [c for c in checks if not c['ok']]
    for c in checks:
        print('[%s] %s: %s' % ('OK' if c['ok'] else 'FAIL', c['name'], c['detail']))
    print('[INFO] report     : %s' % args['report'])
    if failed:
        raise RuntimeError('%d check(s) failed' % len(failed))
    print('[OK] blender abc check: all checks passed')


main()
