# TopoForm — 3D Topology Optimization Web App

A slick web interface for the 3D SIMP topology optimizer built on top of `fem3d_numpy.py` and `simp_numpy.py`.

## Setup (2 minutes)

### 1. Clone the original repo + add the web app files

```bash
git clone https://github.com/Jiangce2017/3D_SIMP_Topology_Optimization_Numpy
cd 3D_SIMP_Topology_Optimization_Numpy

# Copy web app files into the repo
cp path/to/app.py .
cp -r path/to/static ./static
```

### 2. Install dependencies

```bash
pip install flask flask-cors numpy matplotlib
```

### 3. Run the server

```bash
python app.py
```

### 4. Open the app

Navigate to **http://localhost:5000** in your browser.

---

## Project Structure

```
3D_SIMP_Topology_Optimization_Numpy/
├── fem3d_numpy.py          ← Original FEM solver (unchanged)
├── simp_numpy.py           ← Original SIMP optimizer (unchanged)
├── run_optimization_numpy.py ← Original CLI runner (unchanged)
├── app.py                  ← Flask backend (NEW)
├── requirements.txt        ← Python dependencies (NEW)
└── static/
    └── index.html          ← Single-file frontend (NEW)
```

## Features

- **Preset configurations** — cantilever, supported beam, column, cube
- **Custom mesh** — define Lx, Ly, Lz and element counts
- **Boundary conditions** — fix any face by axis + coordinate
- **Loading conditions** — distributed face loads or point loads
- **SIMP parameters** — volume fraction, penalty, filter radius, iterations
- **Live progress** — streaming iteration log + real-time convergence charts
- **3D visualization** — color-coded density field with density threshold slider
- **Section view** — clip plane to see interior structure
- **Axis indicator** — always shows current orientation

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/` | Serve the web app |
| `POST` | `/api/optimize` | Start a new optimization job |
| `GET`  | `/api/job/<id>` | Poll job status + streaming results |
| `GET`  | `/api/presets` | Get preset configurations |

## Performance Tips

- Start with a coarse mesh (nx=10, ny=4, nz=3) for fast iteration (~10 sec)
- The cantilever preset (20×6×4 = 480 elements) runs in ~30–60 sec on a modern laptop
- Filter radius affects both smoothness and solve time — keep it ≥ 2× element size
