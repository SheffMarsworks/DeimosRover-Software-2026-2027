# rover_aruco

Spots ArUco markers in the camera feed and prints their IDs. 
Built for the ARC'27 Autonomous Mission, where markers show the airlock and the lava tube entrances.

It reads images from `/camera/image_raw`, so `rover_camera` has to be running too in a seperate terminal. It uses the `DICT_ARUCO_ORIGINAL` marker set, same as the ARC example code.

## Running it

Do this in each terminal first, from the workspace root:

```bash
source install/setup.bash
```

Terminal 1, start the camera:

```bash
ros2 run rover_camera camera_feed
```

Terminal 2, start the detector:

```bash
ros2 run rover_aruco aruco_detector
```

Hold a marker up to the camera and you'll see:

```
Found marker ID a at pixel (x, y)
Lost marker ID a
```

A window also opens showing the feed, with each marker outlined in green and labelled with its ID. The red dot marks the marker's top-left corner.

If you get `Package not found`, you either didn't source or need to build first with `colcon build --symlink-install`.

## Testing with your phone

To test and debug, run this to generate some markers,
and open them on your phone:

```bash
ros2 run rover_aruco generate_marker 0 7 23 --out ~/aruco_markers
```

Turn the brightness up and keep the white border round the marker visible, otherwise it won't be detected.

## Options

Add these after `--ros-args`, e.g. `ros2 run rover_aruco aruco_detector --ros-args -p save_dir:=~/aruco_snapshots`

- `save_dir`: saves a picture every time a new marker shows up (off by default)
- `show_window`: set to `false` to hide the window (it's off anyway when there's no screen, like over SSH)
- `lost_after`: seconds a marker has to be gone before it says "Lost" (default 1.0)
- `image_topic`: camera topic to read from (default `camera/image_raw`)
- `dictionary`: marker set to look for (default `DICT_ARUCO_ORIGINAL`)

Don't `pip install opencv-python`. The system OpenCV is fine, and the pip one can break ROS.
