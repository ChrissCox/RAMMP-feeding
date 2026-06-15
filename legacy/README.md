# legacy/ — retired ROS1-only utilities (not installed)

These files were removed from the `feeding_deployment` package during the Jetson /
no-ROS modernization (step 3). They are preserved here, **outside `src/`**, so they
are not installed or imported, but the code is not lost. None were imported on any
live path.

| file | why retired |
|---|---|
| `misc/grab_head_perception_from_rosbag.py` | offline `.bag` → `.bag` filter; hard-depends on the ROS1 `rosbag` lib + `tf2_msgs`, which don't exist post-ROS. Only useful on a full ROS workstation. |
| `misc/grab_tool_tip_target_from_rosbag.py` | offline `.bag` → `.npy` extractor; depends on `rosbag` + `tf.transformations`. One-time calibration tool with a hardcoded personal bag path. |
| `perception/attachment_perception/` | standalone ROS node ("simulate an aruco being detected"); **zero references** anywhere in the repo or launch files. Wired entirely to live ROS camera/TF. Includes its stray debug artifacts (rgb/depth/mask PNGs). |
| `misc/drink_manipulation_test.py` | standalone ArUco-pick demo node; every code path needs a live ROS camera + tf2 stack. Its arm half already used the multiprocess RPC; only the perception/TF half was ROS-bound. |

If any capability here is wanted on the Jetson, the pure-CV / algorithmic cores are
ROS-free and can be lifted into the no-ROS camera/RPC pipeline rather than salvaging
these node wrappers.
