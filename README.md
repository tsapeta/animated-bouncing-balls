# Bouncing balls benchmark

A bouncing-balls scene in three versions:

- **RN Animated**: React Native core `Animated` with the native driver.
- **Reanimated**: Reanimated 4.
- **Exact**: [Exact](https://github.com/expo/exact), Expo's experimental framework, in `exact-app/`.

All versions use the same balls, the same motion model, and the same spawn schedule. In the React Native app, only the ball component is different (`src/AnimatedBall.tsx` and `src/ReanimatedBall.tsx`).

Expo SDK 58, React Native 0.88.1, Reanimated 4.7.1, Worklets 0.13.0. Exact at commit `0aaf473` (pre-1.0, which changes daily).

## The scene

The values come from frame-by-frame measurements of a reference screen recording (406 x 859 px). They are in `src/scene.ts`.

| Parameter | Value |
| --- | --- |
| Spawn | 50 balls at the screen center, every 4 s, 5 bursts (250 balls) |
| Radius | 12 to 25 px |
| Speed | 110 to 260 px/s, random direction |
| Motion | Straight lines, bounce off the screen edges, no gravity, no ball-to-ball collisions |
| Colors | `#E24BB0`, `#DD346F`, `#1FECA4`, `#2193AE`, `#F4D478`, `#9552DA` |
| Background | `#F2F2F7` |

Sizes and speeds scale with the screen width. A fixed random seed gives the same balls in both versions on the same device.

## How the balls move

With no collisions, each axis of a ball moves in a triangle wave: linear motion, reflected at the walls. So each ball has two linear timings, one for x and one for y. Each timing goes from 0 to 1 once per bounce period and loops forever. An interpolation turns that progress into the position (`axisPath` in `src/scene.ts`). JavaScript only mounts new balls at each burst. No JavaScript runs per frame.

- **RN Animated**: `Animated.loop(Animated.timing(..., { useNativeDriver: true }))`. A loop of one native timing runs fully in native code (`_startNativeLoop`). The cost is up front: `Animated.timing` precomputes a 60 Hz frame table and sends it to native code. For 250 balls on a 402 x 874 pt screen, that is about 518,000 values, about 100,000 per burst.
- **Reanimated**: `withRepeat(withTiming(1, { easing: Easing.linear }), -1)` and `useAnimatedStyle` with `interpolate`, all on the UI thread. The animations use `ReduceMotion.Never`. With the default setting, Reanimated stops them when the system Reduce Motion setting is on, and core Animated does not.
- **Exact**: CSS animations. Each axis is a constant keyframe that moves 1 px, played over one bounce period with `infinite` iterations. Its `linear()` timing function has the same stops as `axisPath`, with outputs in px, so the curve is the bounce path (`exact-app/app.ts`). Each ball is two nested boxes, one per axis. On iOS, Exact hands CSS animations to Core Animation, which plays them in iOS's render server (`backboardd`), a separate process. The app process does almost no work while they play. On Android, the app samples the keyframes itself: at each vsync, a `Choreographer` frame callback on the main thread computes the positions and moves one `RenderNode` per animated box (`host/android/canvas` in Exact). So on Android, the animation work stays in the app process, as it does for RN Animated.

The Exact app uses the same `src/scene.ts` as the React Native app. Its `app.json` mounts `src/` as `shared` (`typescript.sources`), and `exact-app/app.ts` imports `./shared/scene.ts`.

## Run

Quick check (not for measurements):

```sh
npx expo start
```

Open the project in Expo Go, then tap a version.

Measurements need a release build on a real device:

```sh
npx expo run:ios --configuration Release --device
npx expo run:android --variant release --device
```

On iOS, signing needs your development team: set `ios.appleTeamId` in `app.json`, or select the team in Xcode (`ios/BouncingBalls.xcworkspace`, target BouncingBalls, Signing & Capabilities). The bundle identifier is `com.example.bouncingballs`.

Deep links open a version directly, for repeatable runs. Add `?meters=off` to hide the meters, `?hud=off` to hide the whole HUD, or `?delay=3000` to wait 3 s before the first burst:

- `bouncingballs://animated` or `bouncingballs://reanimated` in a build of this app
- `exp://<host>:8081/--/animated` or `exp://<host>:8081/--/reanimated` in Expo Go

On iOS, launch arguments do the same: `-benchMode animated|reanimated`, `-benchMeters off`, `-benchHud off`, and `-benchStartDelay 3000`. Use the start delay for measurements: without it, the first burst starts while iOS still shows the launch animation and the splash screen fades out. This records a run from launch with Instruments:

```sh
xcrun xctrace record --device <udid> --template 'Animation Hitches' --instrument 'Activity Monitor' \
  --time-limit 40s --launch -- com.example.bouncingballs -benchMode reanimated -benchHud off -benchStartDelay 3000
```

The Exact app needs a checkout of [Exact](https://github.com/expo/exact), Rust, and Bun; Exact's `docs/start-here.md` says how to set them up. From `exact-app/`, with `EXACT=<checkout>` the first time:

```sh
bun exact.mjs test web                    # the burst schedule
bun exact.mjs ios --run                   # a simulator
DEVELOPMENT_TEAM=<team-id> bun exact.mjs ios --device --phone <udid> --release --no-install --json
```

The last command prints the path of a signed Release `.app`; install it with `xcrun devicectl device install app`. Its bundle identifier is `com.example.exactbouncingballs`. The Exact app always waits 3 s before the first burst and has no HUD.

On Android, `ANDROID_SERIAL=<serial> bun exact.mjs android --release` builds the Release APK and installs it (package `com.example.exactbouncingballs`). On Android, deep links open the React Native versions:

```sh
adb shell am start -a android.intent.action.VIEW \
  -d "'bouncingballs://animated?meters=off&hud=off&delay=3000'" com.example.bouncingballs
```

Both apps hide the status bar and the navigation bar during the scene: the React Native app with `expo-status-bar` and `expo-navigation-bar`, and the Exact app with `system-bars-hidden`. The first time an app hides the system bars, Android can show a hint over it. Dismiss it before you measure.

## Results on an iPhone 16 Pro

Release build, iOS 27.0, recorded with Instruments (Animation Hitches and Activity Monitor) on 2026-11-28. Thermal state was Nominal. CPU is the percentage of one core. "250 balls" is the window from 20 s to 31 s.

Runs with the HUD off, a 3 s start delay (`-benchHud off -benchStartDelay 3000`), and no screen capture. The window is the first 31 s after the first burst:

| | RN Animated | Reanimated |
| --- | ---: | ---: |
| Frames shown per second | 60 | 120 |
| Missed frames at the app's own frame rate | 39 | 12 |
| Missed frames within 0.1 s of a burst | 1 | 8 |
| Missed frames after the last burst (17 s to 31 s) | 28 | 1 |
| Hitches | 803 | 0 |
| Frame latency at 250 balls (median) | 33.3 ms | 25.0 ms |
| Process CPU at 250 balls | 56% | 42% |
| Memory footprint at 250 balls | 53 MiB | 71 MiB |

Most of Reanimated's missed frames come when a burst mounts 50 new balls. At 120 Hz, one frame has 8.3 ms. Mounting 50 views and starting 100 animations takes longer than that on the main thread (6 to 10 ms, against at most 4.1 ms for a normal frame at 250 balls). The first burst frame stayed on screen for 33 ms. RN Animated has 16.7 ms per frame at 60 Hz, so the bursts fit.

The CPU percentages are not on the same scale. At 250 balls in these runs, iOS ran the RN Animated main thread on efficiency cores (100% of samples) and the Reanimated main thread on performance cores (100% of samples). Do not read the CPU row as "Reanimated does less work".

Runs with both versions at 120 Hz: RN Animated with `-benchAnimatedFrameRate 120` (see below), Reanimated stock. Same settings and window as the first table:

| | RN Animated + 120 Hz request | Reanimated |
| --- | ---: | ---: |
| Frames shown per second | 120 | 120 |
| Missed frames at 120 Hz | 12 | 12 |
| Missed frames within 0.1 s of a burst | 4 | 8 |
| Missed frames after the last burst (17 s to 31 s) | 5 | 1 |
| Hitches | 0 | 0 |
| Frame latency at 250 balls (median) | 25.0 ms | 25.0 ms |
| Process CPU at 250 balls | 39% | 42% |
| Main thread on performance cores at 250 balls | 100% | 100% |
| Memory footprint at 250 balls | 53 MiB | 71 MiB |

At 250 balls, both main threads ran on performance cores, so these CPU percentages are on the same scale. With fewer balls (2 s to 12 s), iOS used mostly efficiency cores for both: 94% of the RN Animated samples and 69% of the Reanimated samples.

RN Animated against Exact. Both run at 60 Hz: stock React Native asks for no frame rate for core Animated, and Exact's Core Animation animations also ran at 60 Hz. Same settings and window as the first table:

| | RN Animated | Exact |
| --- | ---: | ---: |
| Frames shown per second | 60 | 60 |
| Missed frames at 60 Hz | 39 | 6 |
| Missed frames within 0.1 s of a burst | 1 | 0 |
| Missed frames after the last burst (17 s to 31 s) | 28 | 2 |
| Hitches | 803 | 0 |
| Frame latency at 250 balls (median) | 33.3 ms | 17.1 ms |
| CPU at 250 balls: app | 55.2% | 0.0% |
| CPU at 250 balls: render server (`backboardd`) | 20.5% | 33.4% |
| CPU at 250 balls: app + render server | 75.6% | 33.4% |
| Memory footprint at 250 balls (app only) | 53 MiB | 18 MiB |

The app's own CPU says little about Exact: Core Animation plays its animations in the render server, a separate process. The render-server rows come from Instruments' system-wide `cpu-state` table, without kernel idle threads. For all four runs at 250 balls, in % of one core:

| Run | App | Render server | App + render server | Kernel |
| --- | ---: | ---: | ---: | ---: |
| RN Animated (60 Hz) | 55.2% | 20.5% | 75.6% | 14.4% |
| RN Animated + 120 Hz request | 38.8% | 31.6% | 70.4% | 17.7% |
| Reanimated (120 Hz) | 41.7% | 34.6% | 76.3% | 15.9% |
| Exact (60 Hz) | 0.0% | 33.4% | 33.4% | 12.0% |

Instruments' own processes (`DTServiceHub`, `sysmond`, `remotepairingdeviced`) used another 33% to 38% in every run. The render server's memory is not measured, so the memory rows count each app process only. Exact's frame latency is shorter because its frames do not wait for the app: the render server starts and finishes them.

The data of the three tables above is in `measurements/data`. The tables below come from earlier runs, and their data is not in this repo.

Runs with the HUD on and the meters off. The HUD re-renders its timer text once per second:

| | RN Animated | Reanimated |
| --- | ---: | ---: |
| Hitches, whole 32 s run | 1,003 | 2 |
| Main thread CPU at 250 balls | 62.3% | 42.2% |
| Main thread on performance cores at 250 balls | 17% | 100% |
| JS thread CPU at 250 balls | 0.3% | 0.3% |
| Memory footprint at 89 s | 96 MiB | 73 MiB |

- **RN Animated stays at 60 Hz because its display link asks for no frame rate.** The native driver creates its `CADisplayLink` in `startAnimationLoopIfNeeded` (`RCTNativeAnimatedNodesManager.mm`) and does not set `preferredFrameRateRange`. Reanimated asks for 120 Hz (`AnimationFrameQueue.mm`). React Native 0.88.1 has no feature flag for this. The local module `modules/native-animated-frame-rate` wraps that method and sets the range when the app gets the launch argument `-benchAnimatedFrameRate 120`. Same build, HUD off, 32 s runs:

  | RN Animated | Stock | `-benchAnimatedFrameRate 120` |
  | --- | ---: | ---: |
  | Frames shown per second | 60 | 120 |
  | Hitches | 875 | 4 |
  | Main thread CPU at 250 balls | 57.2% | 39.6% |
  | Main thread on performance cores at 250 balls | 1% | 99% |

  At 60 Hz, iOS kept the main thread on efficiency cores. From about 13 s (200 balls), each frame came 8.3 ms late, so Instruments counted almost every frame as a hitch, but the output stayed at 60 frames per second. At 120 Hz, iOS moved the main thread to performance cores, and the frames came on time. Another display link that asks for 120 Hz in the same app (the Reanimated meter) did not raise RN Animated above 60 Hz.
- **Reanimated stays at 120 Hz.** Worklets did not lower the frame rate at 250 balls.
- **CPU percentages are not on the same scale.** At 250 balls, iOS ran the Reanimated main thread on performance cores only, and the RN Animated main thread mostly on efficiency cores.
- **RN Animated memory grows when React commits.** With the HUD on, the footprint grew by about 0.57 MiB per second from 20 s to 89 s and did not drop. With the HUD off, it stayed flat at 53 MiB. So the growth comes with the HUD's React commit once per second, while 250 balls animate on the native driver. The cause is not known yet. Reanimated's footprint rose to 85 MiB, fell back to 73 MiB at 65 s (garbage collection), and stayed flat.
- **Screen capture changes RN Animated.** While the Mac captured the iPhone screen over USB, RN Animated showed 120 frames per second, 6 hitches, and about 38% CPU. The capture seems to keep the display at 120 Hz. Reanimated showed the same results with and without the capture.

## Results on a Samsung Galaxy A51 (Android)

Release builds (arm64), Android 13 (build `A515FXXU8HWI1`), recorded with Perfetto on 2026-11-28. The Exynos 9611 has 4 cores up to 2.31 GHz and 4 cores up to 1.74 GHz. The screen has one mode, 1080 x 2400 at 60 Hz, so both versions run at 60 Hz. Android's thermal status stayed at 0 (none) in every run. The phone was charging over USB.

Runs with the HUD off, a 3 s start delay, and no screen recording (`tools/record_android.sh`). The window is the same as on the iPhone: the first 31 s after the first burst. CPU is the percentage of one core, from the scheduler. It can go above 100%, because several threads of a process can run at the same time.

| | RN Animated | Exact |
| --- | ---: | ---: |
| Frames shown per second | 55.5 | 59.5 |
| Missed frames at 60 Hz | 143 | 13 |
| Missed frames within 0.1 s of a burst | 18 | 8 |
| Missed frames after the last burst (17 s to 31 s) | 75 | 0 |
| Janky frames (Android's frame timeline) | 140 | 6 |
| Frame latency at 250 balls (median) | 55.0 ms | 48.4 ms |
| CPU at 250 balls: app | 160.1% | 111.6% |
| CPU at 250 balls: compositor (SurfaceFlinger and the hardware composer) | 37.1% | 50.6% |
| CPU at 250 balls: app + compositor | 197.2% | 162.2% |
| CPU at 250 balls: kernel threads | 28.6% | 30.6% |
| Memory at 250 balls: RSS | 137 MiB | 108 MiB |
| Memory after the run: PSS (`dumpsys meminfo`) | 86 MiB | 55 MiB |

- **On Android, both apps do the animation work in their own process.** Exact does not hand its animations to a system process, as it does on iOS. At 250 balls, these threads were the busiest:
  - RN Animated: the main thread 72.5% (all on the 2.31 GHz cores), `RenderThread` 50.8%, `HeapTaskDaemon` (the garbage collector of the Android runtime) 20.8%, and the GPU driver's thread 9.3%.
  - Exact: `RenderThread` 56.1% (all on the 2.31 GHz cores), the main thread 34.9% (all on the 1.74 GHz cores), and the GPU driver's thread 12.7%.

  So, as on the iPhone, the percentages of single threads are not all on the same core type.
- **RN Animated does not freeze.** In the screen recording at 20 s (250 balls), RN Animated showed 57 frames in 1 s. Each frame changed about 10.2% of the screen pixels, the same as Exact, so all balls moved in every frame. Its missed frames are spread over the run: 75 of the 143 came after the last burst.
- **Janky frames** are Android's own count from SurfaceFlinger's frame timeline: app frames with a jank type other than None and Buffer Stuffing. They are not the same as missed frames, as hitches on iOS are not.
- **Memory.** RSS counts shared pages (code, fonts, the Android runtime) in full. PSS divides them between the processes that use them. The PSS values come from `dumpsys meminfo` right after each trace.
- **A first run of each app gave close numbers**: RN Animated 129 missed frames, 198.2% CPU (app + compositor), and 136 MiB RSS; Exact 10 missed frames, 161.8%, and 109 MiB. In that run, `dumpsys meminfo` ran in the last second of the RN Animated window, so the table uses the second runs. The data of the first runs is not in this repo.

The data of this table is in `measurements/data/android-*.metrics.json`.

## Comparison video

There are four videos. Each shows two phone screen recordings side by side, with live charts of CPU usage, memory footprint, missed frames, and frame latency, over the first 31 s after the first burst. The videos and the raw screen recordings are not in this repo, because of their size.

- `comparison.mp4` (`measurements/comparison.json`): both React Native versions at 120 Hz (the second table). RN Animated runs with the 120 Hz request. Both missed 12 frames at 120 Hz, and at 250 balls both main threads ran on performance cores.
- `comparison-stock.mp4` (`measurements/comparison-stock.json`): stock RN Animated at 60 Hz against Reanimated at 120 Hz (the first table). RN Animated missed 39 frames at 60 fps and Reanimated missed 12 at 120 fps. Its CPU percentages are not on the same scale (efficiency cores against performance cores).
- `comparison-exact.mp4` (`measurements/comparison-exact.json`): stock RN Animated against Exact, both at 60 Hz (the third table). RN Animated missed 39 frames and Exact missed 6. Its CPU chart counts the app plus the render server, because Exact's animations run in the render server.
- `comparison-android.mp4` (`measurements/comparison-android.json`): RN Animated against Exact on the Galaxy A51, both at 60 Hz (the Android table). RN Animated missed 141 frames and Exact missed 13 in the video's 31 s. Its CPU chart counts the app plus the compositor, and its memory chart shows RSS. The footage comes from `screenrecord` on the phone.

How the videos are made:

- **Missed frames** are counted at each app's own frame rate, from the time each frame stayed on screen (`displayed-surfaces-interval`). The frame rate is the median time on screen: 16.7 ms at 60 Hz and 8.3 ms at 120 Hz. Each due time that passes while the previous frame is still on screen counts as one missed frame.
- **Missed frames are not hitches.** A hitch is a frame that appears later than Instruments expected. In the stock run, from about 200 balls, almost every RN Animated frame came 8.3 ms late but kept a steady 60 fps rhythm. In the same 31 s, that is 803 hitches, but only 39 missed frames.
- **Frame latency** is the median time from the start of a frame's work to when it appears on screen (`hitches-frame-lifetimes`), over 0.5 s windows. In the stock run, RN Animated goes from 25 ms up to 33 ms at about 16 s. At 120 Hz, both versions stay at 25 ms.
- All runs use the HUD off and a 3 s start delay, so the first burst starts after the launch animation and the splash screen.
- On the iPhone, the footage comes from runs recorded over USB while the app ran, at 60 fps. These runs were launched with `devicectl`, without Instruments. On Android, the phone records its own screen (`screenrecord`).
- The charts and counters come from separate Instruments or Perfetto runs without screen capture, because the capture changes the frame pacing of stock RN Animated on the iPhone.
- Footage and metrics are aligned at the first burst. In both, the screen is still for about 2 s before it. In a recording, the first burst is the first frame with balls. In a trace, it is the first frame shown after the still frame.

## Reproduce the measurements

You need a Mac with Xcode, an iPhone connected by USB (Developer Mode on), ffmpeg, and Python 3. The video tools also need `numpy` and `Pillow`. All paths below are relative to `measurements/`. Large files go to `measurements/media` and `measurements/build`, which git ignores.

1. Install the Release build on the iPhone (see [Run](#run)).
2. Build the screen recorder: `tools/make_recorder_app.sh`. The first recording asks for Camera access for "iOS Screen Recorder". macOS needs this to capture an iPhone screen, as it does for QuickTime.
3. Record each run. Every run makes a screen recording and an Instruments trace in `media/`:

   ```sh
   tools/record.sh <udid> animated animated
   tools/record.sh <udid> animated animated-120hz -benchAnimatedFrameRate 120
   tools/record.sh <udid> reanimated reanimated
   BUNDLE_ID=com.example.exactbouncingballs tools/record.sh <udid> exact exact
   ```

   `xcrun devicectl list devices` shows the UDID. The Exact app ignores the launch arguments.
4. Export the metrics of each trace: `python3 tools/export_metrics.py media/<name>.trace data/<name>.metrics.json`.
5. Find the first burst: `python3 tools/first_burst.py trace data/<name>.metrics.json` and `python3 tools/first_burst.py video media/<name>.mov`.
6. Print the numbers of the tables: `python3 tools/summarize.py data/<name>.metrics.json <first burst in the trace>` and `python3 tools/cores.py media/<name>.trace <first burst in the trace>`.
7. Render a video: put the first-burst times in one of the `comparison*.json` files, then run, for example, `python3 tools/render_video.py comparison-exact.json media/comparison-exact.mp4`.

On Android, you need `adb` and the Perfetto Python package (`pip install perfetto`) instead of Xcode and the screen recorder:

1. Install the Release builds on the phone (see [Run](#run)).
2. Record each run. Every run makes a screen recording, a Perfetto trace, and a `dumpsys meminfo` snapshot in `media/`:

   ```sh
   tools/record_android.sh <serial> animated android-animated
   tools/record_android.sh <serial> exact android-exact
   ```

   `adb devices` shows the serial. The script keeps the screen on during the runs and restores the setting after.
3. Export the metrics of each trace: `python3 tools/export_android.py media/<name>.pftrace data/<name>.metrics.json <package>`, with `com.example.bouncingballs` or `com.example.exactbouncingballs`.
4. Continue with steps 5 to 7 above. The recordings are `media/<name>.mp4`.

The tools:

- `iosrec.swift` and `make_recorder_app.sh`: record the iPhone screen over USB, the same way QuickTime Player does.
- `record.sh`: makes the screen recording run and the Instruments run of one version.
- `record_android.sh` and `android-trace.pbtxt`: the same on Android, with `screenrecord` and Perfetto (SurfaceFlinger's frame timeline, the scheduler, and process memory).
- `export_android.py`: exports the same metrics from a Perfetto trace, so the other tools read both platforms.
- `export_metrics.py`: exports hitches, frames per second, CPU, memory, the time each frame stayed on screen, and frame lifetimes from a trace. CPU comes twice: for the app process only, and for the app, the render server, and the kernel from the system-wide `cpu-state` table.
- `first_burst.py`: finds the first burst in a trace or in a screen recording.
- `summarize.py`: computes missed frames, hitches, latency, CPU (app, render server, and kernel), and memory for the tables.
- `cores.py`: shows on which core types iOS ran the main thread.
- `render_video.py`: draws the charts and counters, and composites the recordings with ffmpeg.

## HUD

- **UI fps** and **missed**: from a Reanimated `useFrameCallback`. "Missed" counts vsyncs missed since the meter started. The vsync interval is the shortest frame interval seen.
- **JS fps**: `requestAnimationFrame` on the JavaScript thread.
- **Hide meters** before you measure CPU and memory. The meters add a UI-thread frame callback, a JavaScript frame loop, and a HUD update every second. In the RN Animated version, the meter is the only Reanimated code that runs.

## Settings that change the results

Both libraries run with their default flags. No tuning.

- **120 Hz on iOS**: SDK 58 sets `CADisableMinimumFrameDurationOnPhone` by default.
- **Worklets dynamic frame rate** (`IOS_DYNAMIC_FRAMERATE_ENABLED`, on by default). On a ProMotion screen, Worklets lowers its display link from 120 Hz to 60 Hz when the average UI-thread work per frame is 8 ms or more (`react-native-worklets/apple/worklets/apple/AnimationFrameQueue.mm`). Then the Reanimated version runs at 60 fps and reports few missed frames. The UI meter of the Reanimated version shows the rate that Worklets chose. On the iPhone 16 Pro at 250 balls, Worklets kept 120 Hz. To keep 120 Hz in all cases, add this to `package.json` and rebuild:

  ```json
  "worklets": { "staticFeatureFlags": { "IOS_DYNAMIC_FRAMERATE_ENABLED": false } }
  ```

- **Reanimated synchronous prop updates** (`IOS_SYNCHRONOUSLY_UPDATE_UI_PROPS` and `ANDROID_SYNCHRONOUSLY_UPDATE_UI_PROPS`, off by default). When they are on, Reanimated applies `transform` directly to the native views and skips the Fabric commit. For a second run, add this to `package.json` and rebuild:

  ```json
  "reanimated": {
    "staticFeatureFlags": {
      "IOS_SYNCHRONOUSLY_UPDATE_UI_PROPS": true,
      "ANDROID_SYNCHRONOUSLY_UPDATE_UI_PROPS": true
    }
  }
  ```

- **Core Animated on high refresh rate Android screens**. The native frame-based driver uses the nearest 60 Hz frame from the table, with no interpolation (`ReactAndroid/.../animated/FrameBasedAnimationDriver.kt`). On a 90 Hz or 120 Hz Android screen, the RN Animated balls move in 60 Hz steps. On iOS, `RCTFrameAnimation.mm` interpolates between frames.
- **Loop restarts**. In both libraries, a loop starts again on the frame where the previous loop ended. This makes a time slip of less than one frame per loop (one loop per axis takes 2.9 s or longer). It is not visible.
