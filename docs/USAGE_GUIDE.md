# Adversarial Testing Platform - Usage Guide

A production-grade platform for evaluating the adversarial robustness of image classification models using **IBM ART** (Adversarial Robustness Toolbox) and **Foolbox**.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Architecture Overview](#architecture-overview)
3. [Using the Web UI](#using-the-web-ui)
4. [Using the REST API](#using-the-rest-api)
5. [Supported Models & Formats](#supported-models--formats)
6. [Attack Catalog](#attack-catalog)
7. [Understanding Results](#understanding-results)
8. [Security Model](#security-model)
9. [Troubleshooting](#troubleshooting)

---

## Quick Start

### Prerequisites

- Docker Desktop installed and running
- Ports 3000, 8000, 5432, 6379, 9000, 9001 available

### Launch the Platform

```bash
cd adv-test-platform
docker compose up -d --build
```

Wait for all services to start (first build takes ~5-10 minutes), then access:

| Service         | URL                          | Purpose                    |
|-----------------|------------------------------|----------------------------|
| **Frontend**    | http://localhost:3000         | Web UI (React SPA)         |
| **API Docs**    | http://localhost:8000/docs    | Interactive Swagger UI     |
| **API Health**  | http://localhost:8000/health  | Health check endpoint      |
| **MinIO Console** | http://localhost:9001      | Object storage browser     |

### Verify Everything is Running

```bash
# Check all containers
docker compose ps

# Test API
curl http://localhost:8000/health
# Response: {"status":"ok","app":"Adversarial Testing Platform"}

# List available attacks
curl http://localhost:8000/v1/catalog/attacks | python -m json.tool
```

### Stop the Platform

```bash
docker compose down          # Stop containers (keep data)
docker compose down -v       # Stop and delete all data
```

---

## Architecture Overview

```
Browser --> React Frontend (port 3000)
              |
              |--> nginx reverse proxy --> FastAPI Backend (port 8000)
                                              |
                                              |--> PostgreSQL (metadata, run state)
                                              |--> Redis (job queue + SSE pub/sub)
                                              |--> MinIO S3 (model/image/result storage)
                                              |--> RQ Worker (executes attacks)
                                                      |
                                                      |--> ART Engine
                                                      |--> Foolbox Engine
```

**Key concepts:**
- **Model**: An uploaded ML model artifact (ONNX, PyTorch, TensorFlow, or remote endpoint)
- **Sample**: An input image to test against
- **Run**: An adversarial evaluation job containing one or more attacks
- **Result**: Per-attack output with metrics, adversarial images, and heatmaps

---

## Using the Web UI

### Step 1: Upload a Model

1. Navigate to http://localhost:3000 (you'll land on the **Model Library** page)
2. Click **"+ Upload Model"**
3. Fill in the form:
   - **Model Name**: e.g., "SqueezeNet 1.0"
   - **Framework**: Select `onnx` (safest for untrusted models)
   - **Format**: Select `onnx`
   - **Input Shape**: `3, 224, 224` (channels, height, width)
   - **Num Classes**: `1000` (for ImageNet models)
   - **Bounds**: `0.0` to `1.0` (pixel value range after normalization)
   - **Preprocessing**: Check the box if your model expects ImageNet normalization
   - **Trust Level**: `Untrusted` (default; rejects pickle-based formats)
4. Drag and drop your `.onnx` file into the upload zone
5. Click **"Upload Model"**
6. After upload, click **"Validate"** to run a forward-pass sanity check

### Step 2: Create a New Adversarial Run

1. Click **"New Run"** in the sidebar
2. **Step 1 - Select Model**: Choose your uploaded model and select the engine:
   - **ART (IBM)**: Broad attack coverage, supports all threat categories
   - **Foolbox**: Fast epsilon sweeps, clean robust-accuracy curves
3. **Step 2 - Upload Image**: Drag and drop a test image (PNG/JPEG, 224x224 recommended)
   - Optionally set the true label (class index)
4. **Step 3 - Configure Attacks**:
   - Choose a **preset**:
     - **Baseline**: FGSM + PGD L-inf (quick sanity check)
     - **Black-Box Only**: Square + Boundary (no gradients needed)
     - **Strong Evaluation**: PGD + C&W + AutoAttack + HopSkipJump
     - **Custom**: Pick your own attacks
   - For each selected attack, tune parameters via sliders
   - Configure **Epsilon Grid** (single value, linear sweep, or custom list)
5. **Step 4 - Review & Launch**: Review settings and click **"Launch Run"**

### Step 3: Monitor Progress

- You'll be redirected to the **Run Detail** page
- Watch the **progress bar** and **attack timeline** update in real-time via SSE
- The **Live Events** panel shows a streaming log of attack iterations
- Click **"Cancel Run"** if needed

### Step 4: Explore Results

- Once complete, each attack shows a summary row with:
  - **Fooled / Robust** indicator
  - L2 and L-inf perturbation norms
  - **"Explore"** link for detailed analysis
- The **Result Explorer** provides:
  - **Metrics & Curves** tab: Success rate, prediction comparison, perturbation norms, robust accuracy curve
  - **Image Comparison** tab: Side-by-side original vs adversarial vs perturbation heatmap with zoom and overlay controls
  - **Export JSON** button to download all metrics

---

## Using the REST API

All endpoints are documented interactively at http://localhost:8000/docs

### Workflow Overview

```
1. Upload Model    -->  POST /v1/models
2. Validate Model  -->  POST /v1/models/{id}/validate
3. Upload Image    -->  POST /v1/samples
4. Create Run      -->  POST /v1/runs
5. Monitor         -->  GET  /v1/runs/{id}/events  (SSE stream)
6. Get Results     -->  GET  /v1/runs/{id}/results
7. Get Artifacts   -->  GET  /v1/results/{id}/artifacts
```

### Example: Complete API Workflow

#### 1. Upload an ONNX Model

```bash
curl -X POST http://localhost:8000/v1/models \
  -F "file=@squeezenet.onnx" \
  -F 'metadata={
    "name": "SqueezeNet 1.0",
    "description": "ImageNet classifier",
    "framework": "onnx",
    "format": "onnx",
    "input_shape": [3, 224, 224],
    "num_classes": 1000,
    "bounds": [0.0, 1.0],
    "trust_level": "untrusted"
  }'
```

Response:
```json
{
  "id": "8c39c492-...",
  "name": "SqueezeNet 1.0",
  "validated": false,
  ...
}
```

#### 2. Validate the Model

```bash
curl -X POST http://localhost:8000/v1/models/8c39c492-.../validate
```

Response:
```json
{
  "model_id": "8c39c492-...",
  "success": true,
  "output_shape": [1, 1000, 1, 1],
  "message": "ONNX forward pass OK. Output shape: [1, 1000, 1, 1]"
}
```

#### 3. Upload a Test Image

```bash
curl -X POST http://localhost:8000/v1/samples \
  -F "file=@test_image.png;type=image/png" \
  -F "true_label=1" \
  -F "true_label_name=goldfish"
```

#### 4. Launch an Adversarial Run

```bash
curl -X POST http://localhost:8000/v1/runs \
  -H "Content-Type: application/json" \
  -d '{
    "model_id": "MODEL_ID_HERE",
    "sample_id": "SAMPLE_ID_HERE",
    "engine": "art",
    "attacks": [
      {
        "attack_id": "hopskipjump",
        "params": {
          "max_iter": 20,
          "targeted": false
        }
      },
      {
        "attack_id": "boundary",
        "params": {
          "max_iter": 500,
          "targeted": false
        }
      },
      {
        "attack_id": "fgsm",
        "params": {"eps": 0.05},
        "epsilon_grid": {
          "mode": "linspace",
          "min": 0.01,
          "max": 0.1,
          "steps": 5
        }
      }
    ]
  }'
```

#### 5. Monitor Progress (SSE Stream)

```bash
curl -N http://localhost:8000/v1/runs/RUN_ID/events
```

Events stream as:
```
event: run.started
data: {"run_id": "...", "total_attacks": 3}

event: attack.progress
data: {"attack_id": "hopskipjump", "attack_index": 0, "message": "iter 5/20"}

event: run.completed
data: {"run_id": "...", "status": "completed"}
```

#### 6. Get Results

```bash
curl http://localhost:8000/v1/runs/RUN_ID/results
```

Response includes per-attack:
- `success`: whether the attack changed the predicted class
- `clean_label` / `adv_label`: original vs adversarial prediction
- `clean_confidence` / `adv_confidence`: prediction probabilities
- `norm_l0`, `norm_l1`, `norm_l2`, `norm_linf`: perturbation magnitudes
- `robust_accuracy_curve`: epsilon vs robust accuracy (for epsilon sweeps)

#### 7. Get Artifact URLs (Images)

```bash
curl http://localhost:8000/v1/results/RESULT_ID/artifacts
```

Returns presigned URLs for:
- `original_url`: the clean input image
- `adversarial_url`: the adversarial example
- `heatmap_url`: perturbation magnitude heatmap

### Other API Endpoints

```bash
# List all models
curl http://localhost:8000/v1/models

# List recent runs
curl http://localhost:8000/v1/runs

# Cancel a running job
curl -X POST http://localhost:8000/v1/runs/RUN_ID/cancel

# Delete a model
curl -X DELETE http://localhost:8000/v1/models/MODEL_ID

# List supported frameworks
curl http://localhost:8000/v1/catalog/frameworks

# List all attacks with parameter schemas
curl http://localhost:8000/v1/catalog/attacks
```

---

## Supported Models & Formats

| Format | Framework | Gradients | Supported Attacks | Trust Level |
|--------|-----------|-----------|-------------------|-------------|
| `.onnx` | ONNX Runtime | No | Decision-based, score-based (HopSkipJump, Boundary, ZOO) | Untrusted (default) |
| `.pt` (TorchScript) | PyTorch | Yes | All attacks including FGSM, PGD, C&W, DeepFool | Trusted only |
| `.h5` / `.keras` | TensorFlow/Keras | Yes | All attacks | Trusted only |
| HTTP endpoint | Black-box | No | Decision-based, score-based | Untrusted |

**Important:** ONNX models are loaded via `onnxruntime` as black-box classifiers. They only support attacks that don't require gradients (decision-based and score-based). To use gradient-based attacks (FGSM, PGD, C&W, DeepFool), you need PyTorch or TensorFlow models in **trusted mode**.

### Model Input Requirements

- **Input shape**: Specify as `[C, H, W]` (e.g., `[3, 224, 224]` for ImageNet)
- **Bounds**: Pixel value range (typically `[0.0, 1.0]`)
- **Preprocessing**: If your model expects ImageNet normalization, enable preprocessing with `mean=[0.485, 0.456, 0.406]`, `std=[0.229, 0.224, 0.225]`

### Where to Get ONNX Models

```bash
# SqueezeNet 1.0 (~5MB, ImageNet 1000 classes)
curl -LO https://github.com/onnx/models/raw/main/validated/vision/classification/squeezenet/model/squeezenet1.0-7.onnx

# MobileNet v2 (~14MB)
curl -LO https://github.com/onnx/models/raw/main/validated/vision/classification/mobilenet/model/mobilenetv2-7.onnx
```

---

## Attack Catalog

The platform ships with **13 registered attacks** across 4 threat categories:

### Gradient-Based (White-Box) - Require PyTorch/TensorFlow

| Attack | ID | Description | Key Parameters |
|--------|----|-------------|----------------|
| **FGSM** | `fgsm` | Fast Gradient Sign Method. Single-step L-inf attack. | `eps`, `targeted` |
| **PGD (L-inf)** | `pgd_linf` | Projected Gradient Descent. Iterative bounded attack. | `eps`, `eps_step`, `max_iter` |
| **PGD (L2)** | `pgd_l2` | PGD with L2 norm constraint. | `eps`, `eps_step`, `max_iter` |
| **DeepFool** | `deepfool` | Finds minimal L2 perturbation to cross decision boundary. | `max_iter` |
| **C&W (L2)** | `cw_l2` | Carlini & Wagner optimization attack. Slow but strong. | `confidence`, `learning_rate`, `max_iter` |
| **C&W (L-inf)** | `cw_linf` | C&W variant with L-inf constraint. | `confidence`, `max_iter` |
| **AutoAttack** | `auto_attack` | Parameter-free ensemble (APGD + FAB + Square). | `eps` |
| **JSMA** | `jsma` | Jacobian Saliency Map. Sparse L0-like attack. | `theta`, `gamma` |
| **Universal Perturbation** | `universal_perturbation` | Single perturbation that fools many inputs. | `delta`, `max_iter`, `eps` |

### Decision-Based (Black-Box) - Work with ONNX

| Attack | ID | Description | Key Parameters |
|--------|----|-------------|----------------|
| **HopSkipJump** | `hopskipjump` | Decision-boundary attack. Only needs hard labels. | `max_iter`, `max_eval` |
| **Boundary** | `boundary` | Random-walk on decision boundary. | `max_iter`, `delta`, `epsilon` |

### Score-Based (Black-Box) - Need probability outputs

| Attack | ID | Description | Key Parameters |
|--------|----|-------------|----------------|
| **Square Attack** | `square` | Random square-shaped perturbations. | `eps`, `max_iter`, `p_init` |
| **ZOO** | `zoo` | Zeroth-order optimization. Estimates gradients. | `confidence`, `max_iter`, `learning_rate` |

### Attack Compatibility Matrix

| Attack | ONNX | PyTorch | TensorFlow | Black-Box HTTP |
|--------|------|---------|------------|----------------|
| FGSM | - | Yes | Yes | - |
| PGD | - | Yes | Yes | - |
| DeepFool | - | Yes | Yes | - |
| C&W | - | Yes | Yes | - |
| HopSkipJump | Yes | Yes | Yes | Yes |
| Boundary | Yes | Yes | Yes | Yes |
| Square | - | Yes | Yes | - |
| ZOO | - | Yes | Yes | - |

### Epsilon Grid Modes

When configuring attacks, you can sweep over multiple epsilon values:

```json
// Single value
{"mode": "single", "value": 0.03}

// Linear grid (generates evenly spaced values)
{"mode": "linspace", "min": 0.01, "max": 0.1, "steps": 10}

// Custom list
{"mode": "custom", "values": [0.01, 0.03, 0.05, 0.1, 0.2]}
```

Epsilon sweeps produce a **robust accuracy curve** showing how accuracy degrades as perturbation budget increases.

---

## Understanding Results

### Key Metrics

| Metric | Description |
|--------|-------------|
| **Success** | `true` if the attack changed the model's top-1 prediction |
| **Clean Label** | Model's prediction on the original image |
| **Adversarial Label** | Model's prediction on the adversarial image |
| **Clean Confidence** | Probability assigned to the clean prediction |
| **Adversarial Confidence** | Probability assigned to the adversarial prediction |
| **L0 Norm** | Number of changed pixels |
| **L1 Norm** | Sum of absolute pixel changes |
| **L2 Norm** | Euclidean distance (root-sum-of-squares) |
| **L-inf Norm** | Maximum pixel change (should be <= epsilon for bounded attacks) |

### Robust Accuracy Curve

For epsilon sweep runs, you get a curve showing:
- **X-axis**: Perturbation budget (epsilon)
- **Y-axis**: Fraction of samples correctly classified under attack

A model that drops to 0% accuracy at small epsilon is **fragile**. A model that maintains >50% accuracy at large epsilon is **robust**.

### Interpreting the Heatmap

The perturbation heatmap shows where the attack modified the image:
- **Bright regions**: Large perturbations (attack focused here)
- **Dark regions**: Minimal changes
- The colormap can be changed in the UI (viridis, hot, RdYlGn)

---

## Security Model

### Untrusted Mode (Default)

- Only **ONNX** and **black-box HTTP endpoint** formats are accepted
- **Pickle-based formats are rejected** (.pt, .pth, .pkl) at both upload and worker level
- Models are loaded via `onnxruntime` as black-box classifiers (no code execution)
- Only decision-based and score-based attacks are available

### Trusted Mode

Enable by setting `TRUSTED_MODEL_MODE=true` in docker-compose.yml:
- Allows PyTorch (.pt TorchScript) and TensorFlow (.h5) model uploads
- Unlocks gradient-based attacks (FGSM, PGD, C&W, DeepFool, etc.)
- **Warning**: Loading PyTorch/TF models executes arbitrary code. Only enable for trusted artifacts.

### Worker Sandboxing

- Workers run in isolated Docker containers
- No outbound network access (unless explicitly configured)
- Resource limits enforced (CPU, memory, timeout)
- Per-job temporary workspace with auto-cleanup

---

## Troubleshooting

### "Model not found" when creating a run
- Verify the model ID exists: `curl http://localhost:8000/v1/models`
- Models are stored in PostgreSQL; if you ran `docker compose down -v`, data was deleted

### Attacks fail with "requires LossGradientsMixin"
- This means the attack needs gradient access but your model is ONNX (black-box)
- Use decision-based attacks (HopSkipJump, Boundary) for ONNX models
- Or upload a PyTorch/TF model in trusted mode for gradient-based attacks

### Run stays "queued" forever
- Check the worker is running: `docker compose ps`
- Check worker logs: `docker logs adv-test-platform-worker-1`
- Verify Redis is healthy: `docker compose ps redis`

### Frontend shows blank page
- Hard refresh: Ctrl+Shift+R
- Check browser console for errors
- Verify API is accessible: `curl http://localhost:8000/health`

### Worker crashes with OOM
- Reduce `max_iter` and `batch_size` in attack parameters
- Increase Docker memory allocation in Docker Desktop settings

### View all logs
```bash
docker compose logs -f           # All services
docker compose logs -f api       # API only
docker compose logs -f worker    # Worker only
```

---

## Development

### Run Backend Locally (without Docker)

```bash
cd backend
pip install -r requirements.txt

# Start PostgreSQL + Redis + MinIO (still via Docker)
docker compose up -d db redis minio createbuckets

# Start API
uvicorn app.main:app --reload --port 8000

# Start worker (separate terminal)
rq worker --url redis://localhost:6379/0
```

### Run Frontend Locally

```bash
cd frontend
npm install
npm run dev  # Starts at http://localhost:3000 with API proxy
```

### Run Tests

```bash
cd backend
pip install aiosqlite  # For test SQLite backend
pytest tests/ -v
```
