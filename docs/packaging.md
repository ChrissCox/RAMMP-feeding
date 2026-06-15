# Packaging & install (Jetson, no-ROS)

Step 2 of the modernization. The package (`feeding_deployment`, src layout, Python
3.10) is installed into a **virtual environment on the Jetson host** — no Docker.
ROS1 is gone from packaging entirely; transport is the in-repo `multiprocess`
BaseManager RPC.

## Extras

| extra | gives you | notes |
|---|---|---|
| *(core)* | numpy, scipy, pyyaml, openai, matplotlib, multiprocess | enough to import the package + the LLM/transparency/preference paths |
| `sim` | headless pybullet simulator + pybullet-helpers + imageio | **no hardware, no GPU**; the smoke-test surface (build a scene from `wheelchair.yaml`) |
| `robot` | sim + planning stack (relational-structs, prpl-utils, tomsutils, gymnasium) + control (pin, ruckig) + device I/O (pyserial, pyaudio, paramiko, dynamixel-sdk, gTTS, playsound) + opencv | full on-robot runtime, minus the DL stacks |
| `camera` | pyrealsense2 | D435if; aarch64 wheel may need a librealsense source build + host udev rules |
| `arm` | protobuf==3.19.0 | Kortex SDK (`kortex_api`) is **not on PyPI** — install its wheel out-of-band |
| `perception` | DECA stack: scikit-image, yacs, kornia, open3d, face-alignment, pillow, tqdm, scikit-learn, opencv | DECA model source is vendored (step 6); needs torch from the env |
| `flair` | FLAIR food-acquisition DL: pytorch-lightning, segmentation-models-pytorch, scikit-learn, requests, opencv | needs torch/torchvision from the env; GroundingDINO/SAM/Depth-Anything load from local clones |
| `all` | robot + camera + arm + perception + flair | runtime everything (excludes `dev`) |
| `dev` | black, docformatter, isort, mypy, pylint, pytest, pytest-pylint | tooling / CI |

`preference_learning/` needs **no extra** — its only deps (numpy/matplotlib/openai)
are core. It is "optional" only in that nothing imports it by default.

## The PyTorch / OpenCV rule on Jetson

`torch`, `torchvision`, and CUDA OpenCV are **deliberately not pinned in any extra.**
On the Jetson Orin they ship as JetPack/NVIDIA wheels built for L4T r36.4 / CUDA 12.6
/ sm_87. Pinning them from PyPI would shadow the CUDA builds with CPU/x86 ones.

Create the venv so it inherits the system (JetPack) packages:

```bash
python3 -m venv --system-site-packages ~/fd-venv
source ~/fd-venv/bin/activate
pip install -U pip
pip install -e ".[all]"        # torch/torchvision/cv2 already satisfied by the system
```

On an x86 dev box, install a matching `torch`/`torchvision` first if you need the
`perception`/`flair` stacks.

## Dev / CI (x86, no hardware)

```bash
python3 -m venv ~/fd-dev && source ~/fd-dev/bin/activate
pip install -e ".[sim,dev]"
# lint/format/test entrypoints: run_ci_checks.sh, run_autoformat.sh
```

## Validation done

Editable install + `pip wheel` both succeed offline-of-hardware; the wheel carries
all 130 modules, 241 asset files (URDF/meshes/textures), and `simulation/configs/
wheelchair.yaml`. Actual dependency resolution of the `sim` extra (the git-URL deps)
is exercised by the step-3 no-hardware smoke test.
