# rover_camera tests

`test_camera_feed_blackbox.py` tests the `camera_feed` node from the outside: it starts the node and checks what it publishes, including that the camera image is live, not black and not frozen.

## What gets tested

### With the camera attached
1. `/dev/video0` is the C922 and not the laptop's built-in webcam
2. The current user has permission to open the camera
3. A live frame arrives within 20 s of starting the node
4. Once the feed is live, no placeholder frames get published
5. The image isn't black or a flat colour (checks brightness and detail)
6. The feed isn't frozen, i.e. consecutive frames are different
7. Frame rate matches `fps`, or the camera's own rate if the camera can't go that fast
8. Message format is `bgr8`, 640x480, with the right step and data size and frame `camera_link`
9. Timestamps go up and match the time each frame was published
10. Ctrl+C shuts the node down cleanly and the camera can be opened again afterwards
11. `width:=320 height:=240 fps:=10` are applied
12. Asking for a resolution the camera doesn't support (500x500) still gives a usable live feed. The test prints what size it actually got.
13. With default settings the live feed shows up on `/camera/image_raw`

### Optional, needs `CAMERA_HOTPLUG=1`
14. Unplugging switches to the placeholder within 5 s, and plugging back in brings the live feed back within 15 s without restarting the node

### Without a camera
15. The node starts fine with no camera
16. Only the placeholder image gets published
17. The placeholder is published at roughly 2 Hz
18. Placeholder messages have the correct format
19. The `frame_id` parameter is applied
20. QoS is reliable by default
21. The node doesn't subscribe to any topics
22. Ctrl+C shuts it down cleanly with no camera
23. `reliable:=false` switches QoS to best effort
24. A video file can be used as the source

## Before running (WSL)
1. Attach the camera from PowerShell (find its id with `usbipd list`). The first time only, run `usbipd bind --busid <id>` as admin first.
   ```powershell
   usbipd attach --wsl Ubuntu-22.04 --busid <id>
   ```
   Plugging the camera in isn't enough. Attach it again every time you replug it or restart WSL, and check with `ls /dev/video*`.
2. Be in the `video` group (once): `sudo usermod -aG video $USER`, then `wsl --shutdown`.
3. Point the camera at something lit.
4. Close anything else using the camera (a running `camera_feed`, `rqt_image_view`). Only one program can read it at a time.

## Run
From the root of your workspace (the folder that contains `src/`):
```bash
colcon build --packages-select rover_camera
source install/setup.bash
python3 -m pytest -v -s src/rover_camera/test/test_camera_feed_blackbox.py
```
- **Without a camera,** the camera tests skip and the rest still run.
- **Unplug/replug test:** add `CAMERA_HOTPLUG=1` in front of the command, then follow the prompts.
- **Different camera:** set `CAMERA_DEVICE` (default `/dev/video0`) and `CAMERA_NAME` (default `C922`).
