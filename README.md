# TopoForm

TopoForm is a web app for 3D structural topology optimization. Describe a part's geometry, supports, and loads, and TopoForm computes the optimal material layout — the shape that uses the least material while carrying the load — and shows it as an interactive 3D model as it converges.

It combines a finite-element solver, a SIMP (Solid Isotropic Material with Penalization) optimizer, and a Flask + Three.js frontend so the whole process runs and renders live in the browser, with no CAD software or external solver required.

## Features

- **Preset configurations** — cantilever beam, simply supported beam, column, and cube, ready to run with one click
- **Custom mesh** — set part dimensions (Lx, Ly, Lz) and element counts per axis
- **Boundary conditions** — fix any face of the part by axis and coordinate
- **Loading conditions** — apply distributed face loads or point loads, in any direction
- **SIMP parameters** — tune volume fraction, penalty exponent, filter radius, and iteration count
- **Live optimization progress** — streaming iteration log plus real-time compliance/volume convergence charts
- **3D density visualization** — color-coded voxel view of material density, built with Three.js and orbit controls
- **Density threshold slider** — hide low-density (unused) material to see the resulting shape clearly
- **Section view** — clip plane to inspect the interior of the optimized structure
- **Axis indicator** — always-visible orientation gizmo

## How it works

1. **Mesh** — a structured hex-element mesh is generated for the given part dimensions
2. **FEM solve** — `fem3d_numpy.py` assembles and solves the linear elastic system for the current density field
3. **SIMP update** — `simp_numpy.py` uses the resulting sensitivities to update each element's density, penalizing intermediate ("gray") densities and applying a density filter to avoid checkerboard artifacts
4. **Repeat** — steps 2–3 run for the requested number of iterations (or until the design converges), streaming progress to the frontend after every step
5. **Render** — the final density field is sent to the browser and rendered as a 3D voxel model

## Getting started

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the server

```bash
python app.py
```

### 3. Open the app

Navigate to **http://localhost:5001** in your browser.

## Project structure

- `app.py` — Flask backend: job queue, API, streaming progress
- `fem3d_numpy.py` — 3D hex-element FEM solver (pure NumPy)
- `simp_numpy.py` — SIMP density optimizer + density filter
- `requirements.txt` — Python dependencies
- `static/index.html` — Frontend: controls, 3D viewer, convergence charts
```


## API endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/` | Serve the web app |
| `POST` | `/api/optimize` | Start a new optimization job |
| `GET`  | `/api/job/<id>` | Poll job status and streaming results |
| `GET`  | `/api/presets` | Get preset configurations |

## Performance tips

- Start with a coarse mesh (e.g. nx=10, ny=4, nz=3) for fast iteration (~10 sec)
- The cantilever preset (20×6×4 = 480 elements) runs in ~30–60 sec on a modern laptop
- Filter radius affects both smoothness and solve time — keep it ≥ 2× element size
