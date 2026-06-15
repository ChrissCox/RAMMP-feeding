# ROS1 survey + RAMMP reference diff

Step 1 of the Jetson modernization plan. Read-only audit of `rospy` usage in this
fork (`feeding_deployment`) and a structural diff against the upstream RAMMP
reference (`github.com/empriselab/RAMMP`, root `rammp`). No code changed.

Reference clone used: `/tmp/RAMMP-ref` (shallow). Method: AST walk that classifies
each `rospy` import as GUARDED (every import inside a `try/except`), UNGUARDED
(none guarded), PARTIAL, or reference-only (names `rospy` but never imports it).

## Headline numbers

| | this fork (`feeding_deployment`) | RAMMP (`rammp`) |
|---|---|---|
| `.py` files under `src/<root>/` | 130 | 83 |
| files importing `rospy` | 40 (+1 reference-only) | 28 |
| — GUARDED (try/except) | 25 | 16 |
| — UNGUARDED | 15 | 12 |
| `rclpy` usage | 0 | 0 |
| package root | `feeding_deployment` | `rammp` |

The brief's "~41 rospy files / 16 guarded" mixed the two repos. Corrected:
- **This fork: 40 real rospy importers** — 25 guarded, 15 unguarded.
  `control/robot_controller/kinova.py` matched the grep but has rospy **fully
  commented out** (lines 15, 107–109, 340) — it is already de-ROSed, not a TODO.
- **RAMMP: 28 importers** — 16 guarded, 12 unguarded. The brief's unguarded list
  (`perception_interface.py`, `head_perception/ros_wrapper.py`,
  `drink_perception.py`) was illustrative, not complete — full list below. Note
  RAMMP's `interfaces/perception_interface.py` is UNGUARDED, but **this fork's is
  already GUARDED** — we are ahead of RAMMP there.

## The established guard idiom

Already used by all 25 guarded files. This is the template to apply to the 15
unguarded ones:

```python
try:
    import rospy
    from std_msgs.msg import Bool
except ModuleNotFoundError:
    ROSPY_IMPORTED = False
```

Runtime `rospy.*` calls then need to be gated behind `ROSPY_IMPORTED` (or the
module simply isn't imported on the Jetson path). The transport that already
replaces ROS for arm comms is the `multiprocess` `BaseManager` RPC in
`control/robot_controller/arm_interface.py` (`ArmManager`, `RPC_AUTHKEY`,
`ARM_RPC_PORT`) — `arm_client.py` consumes it. So de-ROSing is mostly: guard the
import, gate the pub/sub bookkeeping, keep the RPC transport.

## The 15 UNGUARDED files in this fork (the de-ROS work list)

"RAMMP precedent" = does the same file exist upstream and how is it guarded there.

| file | role (inferred) | RAMMP precedent |
|---|---|---|
| `safety/watchdog.py` | safety heartbeat | exists, UNGUARDED |
| `safety/bulldog.py` | safety monitor | exists, UNGUARDED |
| `safety/estops_publisher.py` | e-stop pub | exists, UNGUARDED |
| `safety/transfer_button_listener.py` | button → topic | exists at `misc/transfer_button_listener.py`, UNGUARDED |
| `control/robot_controller/joint_states_publisher.py` | joint state pub | exists, UNGUARDED |
| `perception/drink_perception/drink_perception.py` | drink pose | exists, UNGUARDED |
| `perception/head_perception/ros_wrapper.py` | head/DECA ROS bridge | exists, UNGUARDED |
| `perception/attachment_perception/attachment_perception.py` | utensil-attach detect | **fork only** |
| `perception/handle_perception/handle_perception.py` | cup-handle detect | **fork only** |
| `perception/gestures_perception/.../record_gesture_data.py` | data tool | **fork only** |
| `perception/gestures_perception/.../visualize_gesture_data.py` | data tool | **fork only** |
| `misc/speak.py` | TTS | exists, UNGUARDED |
| `misc/check_ft_readings.py` | F/T debug | **fork only** |
| `misc/drink_manipulation_test.py` | manual test | **fork only** |
| `misc/grab_head_perception_from_rosbag.py` | rosbag extract | **fork only** |

Notes:
- The `safety/` cluster (watchdog, bulldog, estops, transfer_button) and
  `joint_states_publisher` are inherently ROS-transport components. On the Jetson
  these need an actual transport decision (keep as no-ops? port to the multiprocess
  RPC? drop?), not just an import guard. **These are the real design questions.**
- The `misc/` and gesture data tools are offline/dev utilities — lowest priority;
  guard-and-defer is fine.
- `grab_head_perception_from_rosbag.py` / `grab_tool_tip_target_from_rosbag.py`
  read rosbags — only meaningful with recorded ROS data; likely retire.

## RAMMP's 12 unguarded (for cross-reference)

`joint_states_publisher`, `maintain_home_orientation`*, `upright_ee`*,
`interfaces/perception_interface` (guarded in our fork), `misc/mock_web_interface`*,
`misc/speak`, `misc/transfer_button_listener`, `drink_perception`,
`head_perception/ros_wrapper`, `safety/bulldog`, `safety/estops_publisher`,
`safety/watchdog`.  (* = file not present in this fork.)

## Structural diff: what each repo uniquely has

### Only in this fork (not in RAMMP) — the research surface to preserve
- **`actions/flair/`** — full FLAIR food-manipulation skill library incl. vendored
  `src/food_pos_ori_net/` and `src/spaghetti_segmentation/` model code.
- **`preference_learning/`** — entire subsystem (config, data_generation, methods,
  prompts). *(Note: upstream main reverted its preference-learning integration in
  commits 489d6f6 / 1653654; the code still lives here.)*
- **`transparency/`** — LLM transparency/query layer.
- **`control/wrist_controller/`** — `wrist_controller.py`, `horizontal_spoon.py`
  (RAMMP deleted these; its `test_actions.py` still references `WristInterface`).
- **Manipulation actions** — `open_door`, `close_door`, `pick_plate`,
  `place_plate`, `press_microwave_button`, `acquisition`, `emulate_transfer`.
- **More perception** — `gestures_perception/` synthesizers, `handle_perception/`
  (incl. `remote_molmo.py`), `attachment_perception/`.
- **`control/robot_controller/`** extras — `compliant_controller`, `motioneye_cam`,
  `checking`, plus the commented-out `kinova.py`.

### Only in RAMMP (not in this fork)
- **`perception/head_perception/DECA/`** — the **entire vendored DECA model source**
  (`decalib/`, `demos/`, training code). This fork does NOT vendor DECA. Relevant
  to step 6 (perception): the weights (`deca_model.tar`, FLAME `generic_model.pkl`)
  are missing, but RAMMP at least carries the *code*; this fork would need it copied
  in (or DECA installed) before head perception can run.
- Small files: `maintain_home_orientation.py`, `integration/upright_ee.py`,
  `misc/mock_web_interface.py`.

## Scene API — RAMMP's reduction is NOT a lossless drop-in here

The brief's "adopt RAMMP's one-arg `create_scene_description_from_config`" needs
revisiting. The two `SceneDescription` dataclasses have **substantially diverged**:

| | this fork | RAMMP |
|---|---|---|
| signature | `create_scene_description_from_config(config_file_path, transfer_type)` | `create_scene_description_from_config(config_file_path)` |
| `transfer_type` field | yes — written into `processed_config`, gates tool/behavior | **removed** |
| scene fields | microwave, fridge, sink, plate, wipe, utensil-mount, multi-tool | trimmed to drink-handle / drink-handover / wheelchair |
| file length | 354 lines | 246 lines |

- **This fork's 4 call sites are internally consistent** (all pass two args):
  `run.py:211`, `test_actions.py:169`, `transfer_calibration.py:128`,
  `test_navigate_action.py:37`.
- **RAMMP's own `test_actions.py:168` is stale against RAMMP's reduced API** — it
  still passes `transfer_type` to the one-arg function (would `TypeError`), and uses
  `WristInterface` at `:151` without importing it (module deleted upstream). So the
  "stale test" in the brief is *RAMMP's* test, not ours.

**Recommendation:** keep this fork's two-arg scene API. `transfer_type` is
load-bearing (selects utensil vs wipe vs drink). If we want RAMMP's cleaner
one-arg shape, fold `transfer_type` into the scene YAML rather than dropping it —
but that is a refactor, not a "fix the stale test" cleanup. Our `test_actions.py`
needs no scene-call fix; it is already consistent.

## Packaging diff (input to step 2)

Both share the same `setuptools` + git-dependency core. Differences:

| | this fork | RAMMP |
|---|---|---|
| core `dependencies` | `openai, matplotlib, numpy` | `multiprocess, pyyaml, rospkg, catkin_pkg, empy, paramiko` |
| extras | `robot` (lumps ROS1 build deps), `develop` | `full`, `controller` (`protobuf==3.19.0`), `dev`, `all` |
| ROS1 build deps | `rospkg, catkin_pkg, empy, defusedxml, twisted, pyOpenSSL, autobahn, tornado` under `robot` | same set, scattered across `core`+`full` |
| perception deps | none declared | `scikit-image, yacs, kornia, open3d, face-alignment` (DECA stack) |

For step 2, RAMMP's extras layout is a decent skeleton but neither is Jetson-ready:
- Neither declares `pyrealsense2` (camera) or the **Kortex** API (arm) — both are
  net-new for the Jetson target.
- `protobuf==3.19.0` pin in RAMMP's `controller` extra is a Kortex-compatibility
  hint worth carrying.
- ROS1 runtime/build deps (`rospkg, catkin_pkg, empy, twisted, autobahn, tornado,
  pyOpenSSL, defusedxml`) should move to an optional `ros`/legacy extra or be
  dropped, since the de-ROS direction is "no ROS at all" (RAMMP carries no rclpy).

## v1 Dockerfile observation (`~/rammp-build/Dockerfile`)

The existing v1 Dockerfile (`FROM nvcr.io/nvidia/l4t-jetpack:r36.4.0`) **installs
ROS 2 Humble** (`ros-humble-ros-base`). That contradicts the "remove the ROS
dependency / replace transport" direction and RAMMP's rclpy-free codebase. Step 5
(Dockerfile v2) should decide explicitly: drop the ROS2 layer unless something
still needs a DDS transport. The multiprocess RPC in `arm_interface.py` suggests we
do not.

## Recommended sequencing (refinement of the work plan)

1. **Packaging (step 2)** — adopt RAMMP-style extras; add `camera` (pyrealsense2)
   and `arm` (kortex, `protobuf==3.19.0`) extras; move ROS1 deps to a `legacy`
   extra. Keep root `feeding_deployment`.
2. **De-ROS imports (step 3)** — apply the existing guard idiom to the 15 unguarded
   files. Split into: (a) trivial guard-and-defer (misc/gesture tools), (b) the
   `safety/` + `joint_states_publisher` cluster that needs a real transport
   decision. **Do not** adopt RAMMP's one-arg scene API; keep two-arg.
3. **Tests** — our `test_actions.py` is already consistent; verify it imports
   without ROS once guards are in. Add a no-hardware smoke test that imports the
   package and builds a scene from `wheelchair.yaml`.
4. **Drivers (step 4)** — camera on `pyrealsense2`, arm on Kortex, both gated so
   tests never touch hardware.
5. **Dockerfile v2 (step 5)** — drop the ROS2 Humble layer unless justified.
6. **Perception (step 6)** — needs DECA code (vendor from RAMMP or pip) + weights
   before head perception runs.

## Open decisions for the user
- Scene API: keep two-arg (recommended) vs. fold `transfer_type` into YAML to match
  RAMMP's one-arg shape.
- `safety/` transport: no-op stubs, port to multiprocess RPC, or drop for v1?
- `preference_learning/`: upstream reverted it on main — keep, or quarantine?
- DECA: vendor the model source from RAMMP, or pip-install a DECA distribution?
