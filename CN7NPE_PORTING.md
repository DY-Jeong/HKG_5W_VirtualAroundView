# CN7NPE Porting Record (Provisional Live GL Capture & Recording Build)

This port enables `vav_live_gl` live GPU split-screen rendering, H.264 MP4 recording (`record_video=true`, `512x192@10fps`), CAN CSV + raw `hscan.bin` logging (`debug_logging=true`), USB auto-sync (`VAV_PROBE/recordings/` and `VAV_PROBE/session-*/`), and `VAV_PROBE/cal_override.json` tuning on identified `CN7NPE` (`tcc803x`) vehicles so real-vehicle footage and raw CAN packets can be collected for post-capture 6MT CAN mapping and optical calibration.

- **`UNKNOWN` / unidentified `tcc803x` remains strictly fail-closed** (hooks and HSCAN blocked).
- **`CN7NPE` stays visibly provisional** (`canVerified=false`, `opticsVerified=false`, HUD/log tag `CN7NPE [PROV CAL/CAN]`) until calibrated on-vehicle.
- **6MT safety guard**: on provisional CN7NPE, unrecognized/neutral gear (`des == 0`) while moving sets `directionUncertain=true` and `stepSign=0` so mosaic fusion pauses instead of integrating with a guessed sign.
- **USB sync hardening**: `sync-probe.sh` now writes `.synced` only after `copy_tree` succeeds.

## CN7NPE ground-plane coverage (261221)

The fuse mesh samples 0.20–3.60 m behind the camera (rear limit
`xv = -4.63 m`) and up to 3.80 m to either side. The live wedge samples
0.18–2.80 m behind the camera and up to 2.80 m to either side. These are
mesh limits, not guaranteed camera coverage: the existing `minVPx = 320.0`,
bumper mask and edge fades still apply. Near, central observations take
priority over far/side samples during reverse fusion. Other profiles are unchanged.

Option B (261221 full-window line fit, −1.5 to +3.5 m): FX/FY
378.2449/312.1740, K1/K2 0.0486/0.1185, CX/CY 635.5/391.82;
camera X/Z −1.0300/0.9137 m; base pitch/roll/yaw 23.7049/0.1500/1.0000°
(effective pitch/yaw 25.7049/−1.0000°); steering ratio 13.2. The bumper
edge/arch remain 635/28 px. The renderer tries `cam_pdw_car_cn7npe` in the
vehicle's rear-camera resources, then `cam_pdw_car`, then the procedural car.
The offline replay reads the stock WebP from the capture APK in memory; no
OEM sprite is shipped. Both render onto the 4.710 × 2.040 m car footprint.

Monocular inverse perspective mapping assumes a flat ground plane. Walls,
parked vehicles and other raised objects may stretch onto the apparent floor;
the BEV is neither an obstacle detector nor evidence of free space.

## Evidence

Read-only capture: `nemesis_test/50_captures/261117/hmg-collect-20261117-154515/system-full/system/`.
`build.prop:6,8,43` gives API 19, Android 4.4.2 and `ro.board.platform=tcc803x`.
`build.prop:45` identifies a generic HYUNDAISE base, **not** a vehicle.
`onebin/cn7npe_kr/mobis.prop:1–6` identifies name/device
`wp_daudioplus_cn7npe_kr`, vehicleinfo `CN7NCS.S5BM`, vcrm.model `cn7npe`
and swversion.display `CN7NPE`. These are capture facts, not a live property read.

| Input | SHA-256 |
|---|---|
| `app/HKMC_RearCamera.odex` | `c8a089a3312ad6f77e20d9c92116566e3d723d3704e3b49164f7b63e9fa6d6ef` |
| `framework/framework.odex` | `04908d03a16102a8b77a245bff018559475105a428dcc8590232b67f724c40fd` |
| `framework/core.odex` | `bf141a21bc40907d28c5a08c8fbc683658657572accd849bfea3d2e4642514d0` |

## Static comparison

Used `java -jar host_tools/baksmali-2.5.2.jar disassemble -a 19 --allow-odex-opcodes -o <temp> <odex>`
(class-filtered for framework/core); compared declarations, not call-site string hits.
`automotive-service.odex` references RearCamera but does not define it. The
temporary smali tree was removed. Local `aapt dump badging` confirmed the entry's
exact APK package `com.hkmc.system.app.rearcamera` (versionCode 1).

| Declaring class | Hook registration: exact DEX member | Static finding |
|---|---|---|
| `com.hkmc.system.app.rearcamera.services.CameraService` | `onCreate()V` | Declared public in app ODEX |
| `android.hardware.RearCamera` | `open()Landroid/hardware/RearCamera;`, `open(I)Landroid/hardware/RearCamera;` | Both public static in framework |
| same | `getParameters()Landroid/hardware/RearCamera$Parameters;`, `setParameters(Landroid/hardware/RearCamera$Parameters;)V` | Both public |
| same | `setPreviewDisplay(Landroid/view/SurfaceHolder;)V` | Public final; not the private Surface overload |
| same | `setPreviewTexture(Landroid/graphics/SurfaceTexture;)V` | **Private** final native; descriptor matches, public compile-only stub access does not |
| same | `setPreviewCallback(Landroid/hardware/RearCamera$PreviewCallback;)V`, `setPreviewCallbackWithBuffer(Landroid/hardware/RearCamera$PreviewCallback;)V` | Both public final |
| same | `addCallbackBuffer([B)V`, `checkVideoSignal()I` | Both public final |
| same | `previewEnabled()Z` | **Private** final native; descriptor matches, stub access does not |
| same | `startPreview()V`, `stopPreview()V`, `release()V` | Public final; stock `startPreview` is a Java wrapper, not native as in stub |
| same | `stopEarlyCamera()I`, `disableCMControl()I` | Both public static |

| Additional call, reflection or data dependency | Exact member(s) | Finding |
|---|---|---|
| `android.hardware.RearCamera` | `setPreviewTexture(Landroid/hardware/RearCamera;Landroid/graphics/SurfaceTexture;)V` | **Absent**; alternate reflective lookup is not supported on this capture |
| same | `getGearStatus()I`, `getCameraType()I` | Both public static; does not establish meaning of return values |
| `android.hardware.RearCamera$Parameters` | `<init>(Landroid/hardware/RearCamera;)V` | Declared private |
| same | `setPreviewSize(II)V`, `setPreviewOverlay(II)V`, `getPreviewSize()Landroid/hardware/RearCamera$Size;`, `getPreviewOverlay()Landroid/hardware/RearCamera$Size;`, `getPreviewFormat()I`, `flatten()Ljava/lang/String;` | All declared public |
| `android.hardware.RearCamera$Size` | `width:I`, `height:I` | Private final, not public as in stub; inspector requests declared fields |
| `android.hardware.RearCamera$PreviewCallback` | `onPreviewFrame([BLandroid/hardware/RearCamera;)V` | Public abstract |
| `android.hardware.Camera` | `open(I)Landroid/hardware/Camera;`, `getParameters()Landroid/hardware/Camera$Parameters;`, `release()V` | Public; standard-camera diagnostic path, not hook registrations |
| `sun.misc.Unsafe` (`core.odex`) | `theUnsafe:Lsun/misc/Unsafe;`, `allocateInstance(Ljava/lang/Class;)Ljava/lang/Object;` | Private static final field; public native method. No invocation attempted |

The entry registers no separate app fields or methods. None of these findings
verify native behavior, access at runtime, reverse handover, timing, BT or AA.

## Rule 6

* `VehicleProfile` assigns no CN7NPE mux IDs or optics. Wheelbase is nominal,
  not calibrated. Calibration copies do not grant verification. Projection
  refuses unknown optics. Only legacy DE22EV/IKPE2 profiles retain trusted flags.
* Entry, settings/enable callbacks and the installer check before starting any
  camera work. On CN7NPE the module logger and BootLogger receive
  `CN7NPE [UNVERIFIED CAL/CAN - HOOKS BLOCKED]`. No service hook, camera hook,
  flag write, handover, overlay, or HSCAN thread is started by the installer.
  BT/AA and capture-mode changes cannot override the gate.
* Runtime identity checks onebin properties before relying on the base build.
  An unidentified `tcc803x` is blocked as UNKNOWN, **not** classified as CN7NPE
  or authorized as IKPE2. Legacy `forDevice` board fallback remains available
  for non-runtime callers. A contradictory board blocks a CN marker.
* HSCAN dispatch/start, CAN parsing (before auto-detection), and odometry input
  each reject unverified profiles. Inspector and session HUD report
  `CN7NPE [UNVERIFIED CAL/CAN]` rather than a normal measurement. No HUD is
  installed over stock video to display this warning. Recording defaults off.

## Rebuild and verification

From `nemesis_test/10_src/cn7npe_vav`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
$bt = '..\eq_probe\.build-tools\bt28\android-9'
& "$bt\zipalign.exe" -c 4 out\VavDashboard.apk
java -jar "$bt\lib\apksigner.jar" verify --verbose --min-sdk-version 19 --max-sdk-version 19 out\VavDashboard.apk
```

Default build: exit 0. JDK 8u302, API 19 android.jar, D8 1.6.84 from r8.jar.
The pinned rc.7 SDK was absent; its upstream URL returned `Not Found`.
The default prefers local rc.7 and otherwise uses this workspace's versioned
`HMG-API/out/sdk` rc.10. `-SdkVersion 1.1.0-rc.7` explicitly requires rc.7
and does not substitute rc.10. No assertion of an rc.7 build.

```text
HostTests: ALL PASSED (9016 checks)
Verified: RearCamera stub is NOT defined in hooks.jar/classes.dex
Verified: VavDashboard.apk contains DashboardActivity + HmgApi
Verified: ZIP matches verified stage; both payloads contain DEX 035
```

`out/hooks.jar`, `out/app/classes.dex`, `out/VavDashboard.apk` and
`out/packages/vav-probe-0.5.19.zip` are the outputs. The module signature
verified; all 11 ZIP entries matched the signed stage byte-for-byte. The APK
passed 4-byte alignment and API 19 v1 signature verification. The resource
tool emitted four resource-index warnings, not errors. Optional legacy
external replay/capture fixtures were not mounted; no claim of live replay.

## Before considering any change to the gates

1. With stock software and authorized stationary testing, record exact firmware,
   effective identity properties, package versions/hashes, and baseline reverse
   display and return timing (cold boot, resume, BT call, AA, interrupted reverse).
2. Collect passive, time-aligned CAN observations with independent gear, wheel,
   speed and steering references. Verify IDs, lengths, scaling, sign, units,
   wheel order, invalid/stale samples and rejection of other models offline.
3. Measure vehicle dimensions, camera position/orientation, image dimensions,
   crop, distortion, ground projection and bumper mask against surveyed targets.
   Record uncertainty; validate on independent data, not just calibration data.
4. Require independent safety review and non-vehicle bench validation of stock
   handover, loss of signal and failure recovery before any separate live-hook
   proposal. A signature match or settings change is not approval. Keep the
   factory path and all gates intact while evidence is missing.
