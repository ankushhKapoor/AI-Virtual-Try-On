# AI Virtual Try-On

A full-stack AI-powered virtual try-on application. Browse Amazon clothing products, pick one you like, upload your photo, and see yourself wearing it — generated in seconds by the CatVTON AI model running on your GPU.

---

## What It Does
---

## What It Does

1. **Browse Products** — Fetches live clothing from Amazon India via the Oxylabs scraping API
2. **Upload Your Photo** — Take or upload a photo of yourself
3. **AI Try-On** — The CatVTON diffusion model generates a realistic image of you wearing the selected clothing
4. **Find Your Size** — An Indian (IND) clothing size is suggested from the same photo
5. **See Results** — View, save, and compare your virtual looks

**Contents:** [Models](#models-used) · [How to use](#how-to-use-the-app) · [Prerequisites](#prerequisites) · [Setup](#first-time-setup) · [Run](#running-the-project) · [Without a GPU](#running-on-windows-without-an-nvidia-gpu) · [Size recommendation](#size-recommendation) · [Troubleshooting](#troubleshooting)

---

## Models Used

| Model | What it does | Download | Runs on |
|---|---|---|---|
| [CatVTON](https://github.com/Zheng-Chong/CatVTON) | Puts the clothing on your photo | ~5 GB, automatic on the first try-on | NVIDIA GPU |
| [Multi-HMR 2](https://github.com/naver/multi-hmr2) | Estimates a 3D body from your photo, for the size | 1.6 GB, `scripts/download_size_model.py` | CPU |
| [Anny](https://github.com/naver/anny) 0.6.0 | The 3D body model that gets measured | Installed by `uv sync` | CPU |
| [DINOv3](https://github.com/facebookresearch/dinov3) | Network code Multi-HMR 2 is built on | Automatic on the first size request | CPU |
| [FashionSigLIP](https://huggingface.co/Marqo/marqo-fashionSigLIP) | Outfit recommendations | Automatic on first use | — |

Each model has its own licence. **Multi-HMR 2 is for non-commercial use only.**

---

## How to Use the App

1. Open `http://localhost:5173` and choose a product (or go straight to **Try On**).
2. Add your photo:
   - **Upload photo**, or drag and drop a JPG, PNG or WEBP up to 10 MB, or
   - **Take photo**: allow camera access, check the live video below the upload
     box, then click **Capture photo**.
3. Your recommended India size appears under the photo, for example
   **IND 36 (M)**. There is no women's or men's option to pick.
4. For a closer size, type your **height** on the size card, and your **weight**
   too if you know it, then click **Update size**. Weight is used together with
   height. Both are optional.
5. Click **Continue** to generate the try-on (needs the Model API and a GPU).
   The size is shown again under the try-on image.

For a size, the photo must show your **whole body from head to feet**, arms
included. Stand straight, face the camera, wear fitted clothing and use good
light. With a laptop webcam, place the laptop further away and ask someone to
click **Capture photo**.

Browsers allow the camera only on `http://localhost` or HTTPS pages. Opening the
app from another device as `http://<LAN address>:5173` supports uploads, but not
**Take photo**.

---

## Architecture

```
Browser (localhost or LAN address :5173)
    |
    |-- /api/*   --> Vite proxy --> Backend API (configured by BACKEND_URL)
    |                              FastAPI + Oxylabs --> Amazon
    |
    |-- /model/* --> Vite proxy --> Model API (configured by MODEL_API_URL)
                                   FastAPI + CatVTON (GPU)
                                   Downloads clothing image
                                   Runs diffusion model
                                   Returns base64 PNG
```

Frontend requests stay on the page's origin, so localhost and LAN access use
the same API paths. Copy `.env.example` to `.env` to configure service targets,
ports, database settings, and credentials. No frontend source edits or LAN IP
entry are needed. `FRONTEND_ORIGINS` is only needed if a browser calls a service
directly instead of going through the Vite proxy.

### Three Services

| Service | Port | Runtime | Purpose |
|---------|------|---------|---------|
| **Frontend** | `FRONTEND_PORT` (5173) | Node / npm | React 19 + Vite 8 + TailwindCSS 4 |
| **Backend API** | `BACKEND_URL` (8000) | Root Python environment / uv | Database, product search, and recommendations |
| **Model API** | `MODEL_API_URL` (8001) | Root Python environment / uv | CatVTON virtual try-on AI (CUDA) |

Backend product and search responses are persisted in `.cache/` for 24 hours.
Restarting the backend during that period reuses those responses instead of
calling Oxylabs again. Set `BACKEND_CACHE_TTL_SECONDS` in `.env` to change it.

---

## Prerequisites

Before running for the first time, make sure you have:

| Tool | Purpose | Install |
|------|---------|---------|
| **WSL2 + Ubuntu** | Linux environment on Windows | [docs.microsoft.com/wsl](https://docs.microsoft.com/wsl) |
| **Python 3.12** | Backend + model runtime | `sudo apt install python3.12` |
| **uv** | Single Python environment and dependency manager | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| **Node.js 20.19+ or 22.12+** | Frontend (required by Vite 8) | [nodejs.org](https://nodejs.org) or [nvm](https://github.com/nvm-sh/nvm); check with `node -v` |
| **NVIDIA GPU + CUDA** | Required for CatVTON inference | GPU with 6 GB+ VRAM |
| **Oxylabs account** | Amazon product scraping | [oxylabs.io](https://oxylabs.io) (free trial available) |
| **Git** | Cloning | pre-installed |

---

## First-Time Setup

### 1. Clone the repository

```bash
git clone https://github.com/ankushhKapoor/AI-Virtual-Try-On.git
cd AI-Virtual-Try-On
git switch size
cp .env.example .env
```

Edit `.env` for your database and service credentials. MySQL is optional: if it
cannot be reached, the app uses a local SQLite file (`app.db`). `BACKEND_URL` and
`MODEL_API_URL` also set the service ports and Vite proxy targets; `FRONTEND_PORT`
sets the Vite port. These defaults work on a fresh local setup.

### 2. Clone CatVTON (AI model — required)

CatVTON is an external repo that must be cloned separately:

```bash
mkdir -p ai
git clone https://github.com/Zheng-Chong/CatVTON.git ai/CatVTON
```

> Model weights (~5 GB) download automatically from Hugging Face on first run.
> They are then kept in Hugging Face's normal local cache and reused by later
> model API restarts. The model still needs to be loaded back into GPU memory
> when its Python process is stopped and started again.

### 3. Set up Oxylabs credentials

```bash
# Open the root .env and fill in your credentials:
#   OXYLABS_USERNAME=your_username
#   OXYLABS_PASSWORD=your_password
```

No quotes needed around the values.

### 4. Create the single root Python environment

```bash
uv sync
```

This creates `./.venv` at the repository root. It installs every Python dependency for
the database, backend API, recommendation service, scripts, and model API.
Do not create or activate a virtual environment in a subdirectory.

> First run downloads PyTorch (~2 GB). This is automatic.

### Try-on evaluation metrics

Each new try-on reports two source-image diagnostics in the result screen:

- **Overall SSIM** compares the complete generated result with the input photo.
  It naturally drops when the clothing changes, so it is not a realism score.
- **Masked background SSIM** compares only pixels outside CatVTON's garment
  mask, showing whether the person/background was preserved.

For offline evaluation with paired data, the Model API also supports:

- **LPIPS** — add a `ground_truth_image` file to `POST /tryon`; lower is better.
- **FID** — submit a generated/reference image set to `POST /evaluation/fid`;
  lower is better. FID is intentionally not calculated for one try-on because
  it is a distribution-level metric.

Run `uv sync` after pulling these changes to install the LPIPS/FID packages.

### 5. Install frontend npm packages

```bash
npm --prefix frontend install
```

### 6. Download the size model

```bash
uv run python scripts/download_size_model.py
```

### 7. Create an admin account (optional, for the admin dashboard)

```bash
uv run python scripts/create_admin.py
```

---

## Size Recommendation

The app suggests an Indian (IND) clothing size from the photo you uploaded: on
the upload page, and again under each finished try-on. Height and weight are optional
and make the size closer.

### Setup (once)

```bash
uv sync                                          # installs the new packages
uv run python scripts/download_size_model.py     # 1.6 GB, can take over an hour
```

The download saves `models/size/multihmr2.pt` (not committed). Re-run it to
resume. Then start the project as usual. On the first size request the backend
also fetches the DINOv3 network code from GitHub, so it needs internet once, and
loading the model can take a few minutes. Set `SIZE_MODEL_PATH` to keep the
model elsewhere.

### Which model and why

[Multi-HMR 2](https://github.com/naver/multi-hmr2) (NAVER LABS Europe) finds the
person in the photo and predicts the shape of a 3D body in the
[Anny](https://github.com/naver/anny) body model. Chest, waist, hip, shoulder and
height are then measured on that 3D body. It is used as released: nothing was
trained in this project. The waist is taken at the narrowest part of the torso.

### Size guide (India)

Sizes are shown as Indian (IND) sizes. There is nothing to choose: the body
model estimates from the photo whether the women's or the men's chart fits, and
only that size is shown. A size covers body measurements
**up to** these values, in cm.

**Women** ([source chart](https://labeldc.com/pages/size-guide)):

| Size | XS | S | M | L | XL | XXL | 3XL |
|---|---|---|---|---|---|---|---|
| IND (tops, dresses) | 32 | 34 | 36 | 38 | 40 | 42 | 44 |
| Bust | 81 | 86 | 91 | 97 | 102 | 107 | 112 |
| IND (bottoms) | 26 | 28 | 30 | 32 | 34 | 36 | 38 |
| Waist | 66 | 71 | 76 | 81 | 86 | 91 | 97 |
| Hip | 89 | 94 | 99 | 104 | 109 | 114 | 119 |

**Men** ([source chart](https://mfwonline.co.in/blogs/news/size-chart)):

| Shirts | S 38 | M 40 | L 42 | XL 44 | XXL 46 | 3XL 48 |
|---|---|---|---|---|---|---|
| Chest | 96 | 101 | 106 | 111 | 116 | 122 |

| Trousers | 28 | 30 | 32 | 34 | 36 | 38 | 40 |
|---|---|---|---|---|---|---|---|
| Waist | 74 | 79 | 84 | 89 | 94 | 99 | 104 |

Indian brands do not share one standard, so check the brand's own chart.

In the women's chart, if body parts point to different sizes, the larger one is
suggested. When a product lists its sizes, the suggestion is matched against
them. To change the guide, edit `backend/sizing/chart.py`.

### Height and weight

| Given | What happens |
|---|---|
| Nothing | Measurements come from the body estimated from the photo, at the height the model guesses |
| Height | The same body is resized to that height |
| Height and weight | The body is treated as an adult's and its build is adjusted until it has that weight; the rest of the shape still comes from the photo |
| Weight only | Not used |

### API

```bash
curl -F "person_image=@photo.jpg" http://localhost:8000/size/recommend
```

Optional fields: `-F "height_cm=165"` (100 to 230) and, together with it,
`-F "weight_kg=52"` (25 to 200). A response without them:

```json
{
  "sizes": {"upper": {"letter": "M", "ind": 36}, "lower": {"letter": "M", "ind": 30},
            "overall": {"letter": "M", "ind": 36}},
  "measurements": {"shoulder_cm": 31.0, "chest_cm": 86.5, "waist_cm": 75.6,
                   "hip_cm": 95.4, "height_cm": 170.7}
}
```

| Status | Meaning |
|---|---|
| 200 | Size estimated |
| 413 | Image larger than 10 MB |
| 422 | Unreadable image, no person, body not fully visible, or height or weight out of range |
| 500 | Estimation failed; see the backend log |
| 503 | Size model missing or incomplete |

`shoulder_cm` is measured between the joints, so it is narrower than a tailor's
shoulder width.

### How it works

| Step | Code |
|---|---|
| Multi-HMR 2 estimates a 3D body from the photo | `backend/sizing/engine.py` |
| The photo is rejected if any part of the body is outside it | `backend/sizing/engine.py` |
| The body is measured with the Anny body model | `backend/sizing/measure.py` |
| With height and weight, the build is fitted to them | `backend/sizing/measure.py` |
| Chest, waist and hip become a size | `backend/sizing/chart.py` |
| `POST /size/recommend` (field `person_image`) | `backend/sizing/router.py` |
| The card on the upload and result pages | `frontend/src/components/tryon/SizeRecommendation.jsx` |

| Garment | Women's chart uses | Men's chart uses |
|---|---|---|
| Tops | Chest | Chest |
| Bottoms | Waist and hip | Waist |
| Dresses and full outfits | Chest, waist and hip | Chest |

The size model runs on the CPU, leaving the GPU to the try-on model.

Tests: `uv run python -m unittest discover -s tests -p test_sizing.py`. Set
`SIZE_TEST_PHOTO` to a full-body picture to include the model tests.

### Limits

- **Non-commercial use only:** this is the licence of
  [Multi-HMR 2](https://github.com/naver/multi-hmr2). The
  [Anny](https://github.com/naver/anny) body model is Apache 2.0.
- Accuracy has **not** been checked against tape measurements.
- One photo has no true scale. Without a height, the model's guess is used and
  every measurement scales with it, so type your height on the size card.
- Build is judged poorly from a photo, above all for slim or heavy people and
  through loose clothes. Adding your weight as well fits the body to it.
- Each chart comes from one Indian label; other brands size differently.
- The women's or men's chart is chosen by the model's estimate from the photo,
  which can be wrong. It has only been tried on a photo of a woman, and it is
  used even if the product is made for the other section.

---

## Running the Project

### Option A — All-in-one script (recommended)

From inside WSL, run from the project root:

```bash
bash start.sh
```

This single command:
- Checks for `uv`, `npm`, and the root `.env`
- Synchronizes the one root `.venv` with `uv sync --locked`
- Installs the root npm workspace dependencies if missing
- Starts all 3 services with **live output in the terminal** (prefixed by service name)
- Opens everything on `0.0.0.0` so Windows browsers can reach it
- Press `Ctrl+C` to cleanly stop all services

**From Windows PowerShell:**

```powershell
.\start.ps1
```

(Delegates to `start.sh` inside WSL automatically.)

### Option B — Start services manually

Open three separate WSL terminals:

**Terminal 1 — Backend API:**
```bash
cd AI-Virtual-Try-On
uv run uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

**Terminal 2 — Model API:**
```bash
cd AI-Virtual-Try-On
uv run uvicorn model_api.main:app --host 0.0.0.0 --port 8001
```

**Terminal 3 — Frontend:**
```bash
cd AI-Virtual-Try-On/frontend
npm run dev
```

---

## Running on Windows without an NVIDIA GPU

Uploading, the camera and size recommendation work on an ordinary Windows laptop,
without WSL. **Try-on generation does not**, and product browsing still needs
Oxylabs credentials.

Install [Git](https://git-scm.com), [Node.js](https://nodejs.org) 22 LTS and
[uv](https://docs.astral.sh/uv/getting-started/installation/), then in PowerShell:

```powershell
git clone https://github.com/ankushhKapoor/AI-Virtual-Try-On.git
cd AI-Virtual-Try-On
git switch size

# Python environment with the CPU build of PyTorch
uv venv .venv --python 3.12
uv export --frozen --no-hashes --no-emit-project --no-emit-package torch --no-emit-package torchvision -o .venv/requirements-local.txt
uv pip install torch==2.13.0 torchvision==0.28.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install -r .venv/requirements-local.txt

# Size model (1.6 GB) and frontend packages
.\.venv\Scripts\python.exe scripts\download_size_model.py
npm --prefix frontend install
```

Then run two terminals from the project folder:

```powershell
# Terminal 1: backend
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000

# Terminal 2: frontend
npm --prefix frontend run dev
```

Open `http://localhost:5173/upload`. Do not use `uv sync` or `uv run` here: they
install the CUDA build of PyTorch.

---

## Open the App

Once all 3 services are running, open your browser:

```
http://localhost:5173
```

---

## Project Structure

```
AI-Virtual-Try-On/
├── ai/
│   ├── CatVTON/              # External git clone (gitignored)
│   ├── catvton_service.py    # CatVTON wrapper class
│   └── test_catvton.py       # Standalone model test
│
├── model_api/
│   └── main.py               # FastAPI wrapper for CatVTON (port 8001)
│                             # POST /tryon  GET /health
│
├── backend/
│   ├── main.py               # FastAPI Amazon/Oxylabs API (port 8000)
│   ├── sizing/               # Size recommendation (Multi-HMR 2 + Anny)
│   └── recommendation/       # FashionCLIP recommendation service
│
├── frontend/
│   ├── src/
│   │   ├── pages/            # Home, Products, ProductDetails, UploadPhoto,
│   │   │                     # TryOn, Processing, TryOnResult, ...
│   │   ├── components/       # Navbar, ProductCard, ProcessingAnimation, ...
│   │   ├── context/
│   │   │   └── TryOnContext.jsx   # Global state (photo + selected product)
│   │   └── hooks/
│   │       └── useTryOn.js        # Try-on state management
│   ├── vite.config.js        # Vite config (host: 0.0.0.0, port: 5173)
│   └── package.json
│
├── .venv/                    # The one uv-managed Python environment (gitignored)
├── pyproject.toml            # All Python dependencies (database, backend, AI model)
├── start.sh                  # One-command startup script (bash/WSL)
├── start.ps1                 # One-command startup script (PowerShell)
└── .gitignore
```

---

## Will `bash start.sh` work on first run?

**Yes, with these caveats:**

| Step | Automatic? | Notes |
|------|-----------|-------|
| Root uv environment | ✅ Auto | `uv sync --locked` creates/updates `./.venv` |
| npm install | ✅ Auto | Runs in `frontend/` if its `node_modules` is missing |
| CatVTON clone | ❌ Manual | Run `git clone ... ai/CatVTON` once |
| Model weights download | ✅ Auto | Downloads on first `/tryon` request (~5 GB) |
| Oxylabs `.env` | ❌ Manual | Copy `.env.example` → `.env`, add credentials |

---

## Logs

All service logs are saved to `.logs/` and also shown live in the terminal:

```
.logs/backend.log     # Backend API logs
.logs/model_api.log   # CatVTON model API logs
.logs/frontend.log    # Vite dev server logs
```

---

## Troubleshooting

| Problem | What to do |
|---|---|
| `Size model not installed` | Run `scripts/download_size_model.py` |
| `The size model file is incomplete` | Delete `models/size/multihmr2.pt` and download it again |
| Size model download stops or is slow | Run the same command again; it resumes |
| `Not fully visible: ...` | Use a photo showing the named body parts |
| Size looks too big or too small | Type your height and weight on the size card |
| `No person found in the photo` | Use a clear, well-lit photo of one person |
| First size takes minutes | The model is loading; later photos take seconds |
| `Camera access was denied` | Allow the camera for the site in the browser, then retry |
| `Camera access is not supported` | Open the app on `localhost` or HTTPS, or upload a photo |
| Try-on returns `503` | The Model API needs CUDA and `ai/CatVTON` |
| No products appear | Add the Oxylabs credentials to `.env` and restart the backend |
| Port already in use | Change `BACKEND_URL`, `MODEL_API_URL` or `FRONTEND_PORT` in `.env` |

---

## GPU Requirements

CatVTON requires an NVIDIA GPU with CUDA support:

- **Minimum:** 6 GB VRAM (RTX 4050, RTX 3060, etc.)
- **Recommended:** 8+ GB VRAM for full resolution
- **CPU-only:** Not supported (inference too slow)

If no GPU is available, the model API returns a `503` and the rest of the app still works (products, browsing, upload, size recommendation — just no try-on generation).

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 19, Vite 8, TailwindCSS 4, react-router-dom 7 |
| Backend API | FastAPI, Uvicorn, python-dotenv, requests |
| Model API | FastAPI, Uvicorn, CatVTON, PyTorch (CUDA), diffusers |
| Try-on model | CatVTON (flow-matching diffusion, VITON-HD) |
| Size model | Multi-HMR 2 + Anny body model (CPU) |
| Product Data | Oxylabs Amazon Scraper API |
| Package mgmt | `uv` (all Python services), `npm` (root frontend workspace) |
