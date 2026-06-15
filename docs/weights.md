# Model weights (not vendored)

Perception/manipulation model weights are large and are **not** committed to this repo.
Every weight path is configurable via an environment variable and resolved through
`feeding_deployment.utils.checkpoints.resolve_checkpoint`, which raises a clear
`CheckpointNotFoundError` (naming the file, the env var, and how to fetch it) instead of
a cryptic deep-stack error at load time. Perception runs once these are in place.

| Model | File(s) | Default location | Env override | How to obtain |
|---|---|---|---|---|
| DECA | `deca_model.tar` (+ the DECA data bundle: `head_template.obj`, `landmark_embedding.npy`, uv masks, ...) | `perception/head_perception/DECA/data/` | `FD_DECA_MODEL` | `head_perception/DECA/fetch_data.sh` |
| FLAME | `generic_model.pkl` | `…/DECA/data/` | `FD_FLAME_MODEL` | FLAME project site (registration/license) |
| FLAIR food nets | `spaghetti_ori_net.pth` (food_pos_ori_net), `spaghetti_seg_resnet.pth` | `actions/flair/spaghetti_checkpoints/` | `FD_FLAIR_CHECKPOINTS` | EmPRISE/FLAIR release |
| GroundingDINO | `groundingdino_swint_ogc.pth` (+ its config) | `$FD_GROUNDED_SAM/` | `FD_GROUNDED_SAM` | Grounded-Segment-Anything repo |
| Segment-Anything | `sam_vit_h_4b8939.pth` | `$FD_GROUNDED_SAM/` | `FD_GROUNDED_SAM` | SAM release |
| Depth-Anything | pretrained (auto from HF) + repo clone | `$FD_DEPTH_ANYTHING/` | `FD_DEPTH_ANYTHING` | Depth-Anything repo |

## DECA setup

The DECA **source** is vendored (`perception/head_perception/DECA/`, code only). Put its
data bundle + weights in `DECA/data/`:

```bash
cd src/feeding_deployment/perception/head_perception/DECA
./fetch_data.sh                     # downloads the DECA data bundle
# place deca_model.tar and the FLAME generic_model.pkl into ./data/
```

Or point the env vars at weights stored elsewhere:

```bash
export FD_DECA_MODEL=/path/to/deca_model.tar
export FD_FLAME_MODEL=/path/to/generic_model.pkl
```

## "Mouth model" note

There is **no separate learned mouth-model checkpoint** in this fork. The head/mouth
*geometry* comes from DECA + FLAME (above). The simulator's mouth is the asset
`assets/head_models/mouth_open.urdf`. The "open mouth" readiness signal is a
**gesture** handled by `perception/gestures_perception` against the example
`gestures_examples/open_mouth.pkl` (a recorded example, not a network weight). If an
external EmPRISE mouth-detection model is meant to be used, wire it through
`resolve_checkpoint` with a new `FD_*` env var the same way.

## Where this is enforced

- DECA/FLAME — `perception/head_perception/deca_perception.py` (before constructing DECA)
- FLAIR / GroundingDINO / SAM — `actions/flair/inference_class.py`

Both only load weights on the GPU/torch path (Jetson with the `perception` / `flair`
extras); on a no-torch box the importing code is guarded and these are never reached.
