#!/usr/bin/env python3
"""
Flask backend for 3D Topology Optimization Web App.
Wraps the SIMP solver with a REST API.
"""

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import numpy as np
import threading
import uuid
import time
import traceback
import sys
import os

# Add parent directory to path so we can import the optimizer files
# When deployed, fem3d_numpy.py, simp_numpy.py should be in the same dir as app.py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fem3d_numpy import HexFEMSolver3D
from simp_numpy import SIMPOptimizer

app = Flask(__name__, static_folder='static')
CORS(app)

# In-memory job store
jobs = {}
jobs_lock = threading.Lock()


def run_optimization(job_id, params):
    """Run optimization in a background thread."""
    try:
        with jobs_lock:
            jobs[job_id]['status'] = 'running'
            jobs[job_id]['progress'] = 0
            jobs[job_id]['log'] = []

        def log(msg):
            with jobs_lock:
                jobs[job_id]['log'].append(msg)

        log("Initializing FEM solver...")

        # --- Build mesh ---
        mesh = params['mesh']
        fem = HexFEMSolver3D(
            E_mod=float(mesh.get('E_mod', 200e9)),
            nu=float(mesh.get('nu', 0.3))
        )
        fem.set_mesh(
            Lx=float(mesh['Lx']),
            Ly=float(mesh['Ly']),
            Lz=float(mesh['Lz']),
            nx=int(mesh['nx']),
            ny=int(mesh['ny']),
            nz=int(mesh['nz']),
        )
        log(f"Mesh created: {fem.nodes_np.shape[0]} nodes, {fem.n_elems} elements")

        # --- Boundary conditions ---
        for bc in params.get('boundary_conditions', []):
            fem.fix_face(axis=int(bc['axis']), coord=float(bc['coord']))
            log(f"Fixed face: axis={bc['axis']}, coord={bc['coord']}")

        # --- Loads ---
        for load in params.get('loads', []):
            ltype = load.get('type', 'distributed')
            if ltype == 'distributed':
                fem.add_distributed_load(
                    axis=int(load['axis']),
                    coord=float(load['coord']),
                    direction=int(load['direction']),
                    total=float(load['magnitude'])
                )
                log(f"Distributed load: axis={load['axis']}, coord={load['coord']}, dir={load['direction']}, total={load['magnitude']:.2e}")
            elif ltype == 'point':
                fem.add_point_load(
                    location=tuple(float(v) for v in load['location']),
                    direction=int(load['direction']),
                    magnitude=float(load['magnitude'])
                )
                log(f"Point load at {load['location']}, dir={load['direction']}, mag={load['magnitude']:.2e}")

        # --- Optimizer ---
        opt_params = params.get('optimizer', {})
        n_iter = int(opt_params.get('n_iterations', 50))
        vol_frac = float(opt_params.get('volume_fraction', 0.3))
        penalty = float(opt_params.get('penalty', 3.0))
        filter_radius = float(opt_params.get('filter_radius', 0.02))

        log(f"Setting up optimizer: vf={vol_frac}, penalty={penalty}, filter_r={filter_radius}")

        optimizer = SIMPOptimizer(
            fem_solver=fem,
            initial_density=vol_frac,
            volume_fraction=vol_frac,
            penalty=penalty,
            filter_radius=filter_radius,
        )

        log(f"Starting {n_iter} iterations...")

        # Run with progress tracking
        history = {'compliance': [], 'volume': [], 'density_change': [], 'iteration': []}

        for iteration in range(n_iter):
            results = fem.solve(optimizer.density)
            compliance = results['compliance']
            sensitivities = results['sensitivities']

            density_new = optimizer.update_density(sensitivities)
            density_change = np.max(np.abs(density_new - optimizer.density))
            optimizer.density = density_new

            volume = np.sum(optimizer.density) / optimizer.n_elem
            history['compliance'].append(float(compliance))
            history['volume'].append(float(volume))
            history['density_change'].append(float(density_change))
            history['iteration'].append(iteration)

            with jobs_lock:
                jobs[job_id]['progress'] = int((iteration + 1) / n_iter * 100)
                jobs[job_id]['current_iteration'] = iteration + 1
                jobs[job_id]['current_compliance'] = float(compliance)
                jobs[job_id]['current_volume'] = float(volume)
                # Stream partial history so frontend can animate
                jobs[job_id]['history'] = {
                    'compliance': history['compliance'][:],
                    'volume': history['volume'][:],
                    'density_change': history['density_change'][:],
                    'iteration': history['iteration'][:]
                }

            if iteration % 10 == 0 or iteration == n_iter - 1:
                log(f"Iter {iteration+1:3d}/{n_iter} | C: {compliance:.4e} | V: {volume:.4f} | Δρ: {density_change:.4e}")

            # Early stopping
            if density_change < 1e-4 and iteration > 10:
                log(f"Converged at iteration {iteration+1}")
                break

        # --- Package results ---
        density = optimizer.density
        nodes = fem.nodes_np
        elems = fem.elems_t

        # Build voxel data for Three.js visualization
        # Each element: center + density
        elem_centers = np.mean(nodes[elems], axis=1)  # (n_elems, 3)

        # Compute element sizes
        elem_size_x = float(mesh['Lx']) / int(mesh['nx'])
        elem_size_y = float(mesh['Ly']) / int(mesh['ny'])
        elem_size_z = float(mesh['Lz']) / int(mesh['nz'])

        result_data = {
            'density': density.tolist(),
            'elem_centers': elem_centers.tolist(),
            'elem_size': [elem_size_x, elem_size_y, elem_size_z],
            'mesh': {
                'Lx': float(mesh['Lx']), 'Ly': float(mesh['Ly']), 'Lz': float(mesh['Lz']),
                'nx': int(mesh['nx']), 'ny': int(mesh['ny']), 'nz': int(mesh['nz']),
                'n_nodes': int(fem.nodes_np.shape[0]),
                'n_elems': int(fem.n_elems)
            },
            'final_compliance': float(history['compliance'][-1]),
            'initial_compliance': float(history['compliance'][0]),
            'final_volume': float(history['volume'][-1]),
            'history': history,
            'stats': {
                'min_density': float(np.min(density)),
                'max_density': float(np.max(density)),
                'mean_density': float(np.mean(density)),
                'elements_above_05': int(np.sum(density > 0.5)),
                'elements_above_03': int(np.sum(density > 0.3)),
            }
        }

        with jobs_lock:
            jobs[job_id]['status'] = 'complete'
            jobs[job_id]['progress'] = 100
            jobs[job_id]['result'] = result_data

        log("✓ Optimization complete!")

    except Exception as e:
        tb = traceback.format_exc()
        with jobs_lock:
            jobs[job_id]['status'] = 'error'
            jobs[job_id]['error'] = str(e)
            jobs[job_id]['traceback'] = tb
        print(f"Job {job_id} failed: {e}\n{tb}")


@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/api/optimize', methods=['POST'])
def start_optimization():
    """Start a new optimization job."""
    params = request.get_json()
    if not params:
        return jsonify({'error': 'No parameters provided'}), 400

    job_id = str(uuid.uuid4())[:8]

    with jobs_lock:
        jobs[job_id] = {
            'status': 'queued',
            'progress': 0,
            'log': [],
            'history': {'compliance': [], 'volume': [], 'density_change': [], 'iteration': []},
            'created_at': time.time(),
        }

    thread = threading.Thread(target=run_optimization, args=(job_id, params), daemon=True)
    thread.start()

    return jsonify({'job_id': job_id})


@app.route('/api/job/<job_id>', methods=['GET'])
def get_job_status(job_id):
    """Poll job status and streaming results."""
    with jobs_lock:
        job = jobs.get(job_id)

    if not job:
        return jsonify({'error': 'Job not found'}), 404

    # Return status + streaming data (without full result to keep response small)
    response = {
        'status': job['status'],
        'progress': job.get('progress', 0),
        'log': job.get('log', []),
        'history': job.get('history', {}),
        'current_iteration': job.get('current_iteration', 0),
        'current_compliance': job.get('current_compliance'),
        'current_volume': job.get('current_volume'),
    }

    if job['status'] == 'complete':
        response['result'] = job.get('result')
    elif job['status'] == 'error':
        response['error'] = job.get('error')

    return jsonify(response)


@app.route('/api/presets', methods=['GET'])
def get_presets():
    """Return preset configurations for common use cases."""
    presets = [
        {
            'name': 'Cantilever Beam',
            'description': 'Classic fixed-free beam with tip load',
            'icon': '🏗️',
            'params': {
                'mesh': {'Lx': 1.0, 'Ly': 0.2, 'Lz': 0.1, 'nx': 20, 'ny': 6, 'nz': 4, 'E_mod': 200e9, 'nu': 0.3},
                'boundary_conditions': [{'axis': 0, 'coord': 0.0}],
                'loads': [{'type': 'distributed', 'axis': 0, 'coord': 1.0, 'direction': 1, 'magnitude': -10000}],
                'optimizer': {'volume_fraction': 0.3, 'penalty': 3.0, 'filter_radius': 0.05, 'n_iterations': 60}
            }
        },
        {
            'name': 'Simply Supported Beam',
            'description': 'Both ends fixed, center load',
            'icon': '⚖️',
            'params': {
                'mesh': {'Lx': 1.0, 'Ly': 0.3, 'Lz': 0.1, 'nx': 20, 'ny': 6, 'nz': 3, 'E_mod': 200e9, 'nu': 0.3},
                'boundary_conditions': [
                    {'axis': 0, 'coord': 0.0},
                    {'axis': 0, 'coord': 1.0}
                ],
                'loads': [{'type': 'distributed', 'axis': 1, 'coord': 0.15, 'direction': 2, 'magnitude': -10000}],
                'optimizer': {'volume_fraction': 0.25, 'penalty': 3.0, 'filter_radius': 0.05, 'n_iterations': 60}
            }
        },
        {
            'name': 'Column (Compression)',
            'description': 'Vertical column under compressive load',
            'icon': '🏛️',
            'params': {
                'mesh': {'Lx': 0.1, 'Ly': 0.1, 'Lz': 0.5, 'nx': 3, 'ny': 3, 'nz': 12, 'E_mod': 200e9, 'nu': 0.3},
                'boundary_conditions': [{'axis': 2, 'coord': 0.0}],
                'loads': [{'type': 'distributed', 'axis': 2, 'coord': 0.5, 'direction': 2, 'magnitude': -50000}],
                'optimizer': {'volume_fraction': 0.4, 'penalty': 3.0, 'filter_radius': 0.03, 'n_iterations': 50}
            }
        },
        {
            'name': 'Cube (All sides)',
            'description': 'Compact block, bottom fixed, top loaded',
            'icon': '🧊',
            'params': {
                'mesh': {'Lx': 0.2, 'Ly': 0.2, 'Lz': 0.2, 'nx': 5, 'ny': 5, 'nz': 5, 'E_mod': 200e9, 'nu': 0.3},
                'boundary_conditions': [{'axis': 2, 'coord': 0.0}],
                'loads': [{'type': 'distributed', 'axis': 2, 'coord': 0.2, 'direction': 1, 'magnitude': -10000}],
                'optimizer': {'volume_fraction': 0.35, 'penalty': 3.0, 'filter_radius': 0.04, 'n_iterations': 50}
            }
        }
    ]
    return jsonify(presets)


if __name__ == '__main__':
    print("🚀 Starting Topology Optimization Server...")
    print("   Open http://localhost:5001 in your browser")
    app.run(debug=False, port=5001, threaded=True)
