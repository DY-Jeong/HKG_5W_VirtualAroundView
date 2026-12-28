# CN7NPE Virtual Around View (`vav-probe 0.5.20`) — 기술 아키텍처 가이드 (`TECHNICAL_GUIDE.md`)

## 1. 프로젝트 개요
2026 현대 아반떼 N (`CN7NPE.KOR.0000.V039.001.260902`, `tcc803x`, Android 4.4.2 API 19, `1920×720@60fps`, Mali-400 MP2 OpenGL ES 2.0, **6단 수동변속기 / 6MT**)에서 **단일 후방카메라 + `hscan_mux` 실시간 오도메트리**로 시간차 탑뷰 어라운드뷰(BEV 모자이킹) + 투명 차체 **바닥뷰(4바퀴 조향 연동)** + USB H.264 녹화를 구현하는 **HMG-API 2.0 모드**입니다.

---

## 2. CN7NPE 공식 차량 제원 · 광학 프로파일 (Option B · v0.5.20 확정)

### 2.1 공식 아반떼 N 19인치 제원 (`245/35R19`)
| 항목 | 적용 값 | 근거 / 비고 |
|---|---:|---|
| 전장 × 전폭 × 전고 | `4,710 × 1,825 × 1,420 mm` | CN7 PE(아반떼 N 페이스리프트) 공식 제원 |
| 축거 (Wheelbase) | `2,720 mm` | Ackermann 조향 기구학 기준 |
| 전륜 / 후륜 윤거 | `1,584 / 1,579 mm` | 19" 245/35R19 공식 윤거 (`VehicleProfile.java`) |
| 타이어 규격 (바닥뷰 4륜) | `245 × 654.1 mm` (둥근 모서리 R 적용) | `245/35R19` 실측 외경, 앞바퀴 조향각 연동 |
| 차량 풋프린트 / 바닥뷰 외곽선 | 스프라이트 `4.710 × 2.040 m` / 바닥뷰 실제 차폭 `1.825 m` | 미러 포함 스프라이트 vs 실제 차체 경계 분리 |
| 조향비 (`steer_ratio`) | `13.2` (Option B) / `auto(v2)` 지원 | 4륜 Ackermann `solveAckermannSteerDeg` |

### 2.2 Option B 광학 · 메시 파라미터 (261221 실차 6-제약 풀윈도우 피팅)
| 파라미터 | 값 | 비고 |
|---|---:|---|
| `FX / FY` | `378.2449 / 312.1740` | −1.5 ~ +3.5 m 풀윈도우 직선 피팅 |
| `K1 / K2` | `0.0486 / 0.1185` | 광각 방사 왜곡 보정 |
| `CX / CY` | `635.5 / 391.82` | `1280×720` 입력 기준 주점 |
| `CAM_X / CAM_Z` | `-1.0300 m / 0.9137 m` | 후축 중심 기준 카메라 위치 |
| `BASE PITCH / ROLL / YAW` | `23.7049° / 0.1500° / 1.0000°` | 유효 피치 `25.7049°` / 유효 요 `-1.0000°` |
| 범퍼 마스크 / `minVPx` | `bumperEdge=635 px`, `arch=28 px`, `minVPx=320.0` | 범퍼 번짐·원거리 왜곡 차단 |
| Fuse 메시 / Live Wedge 범위 | Fuse: 후방 `0.20–3.60 m` (`xv=-4.63 m`), 좌우 `±3.80 m`<br>Wedge: 후방 `0.18–2.80 m`, 좌우 `±2.80 m` | CN7NPE 광각 시야 극대화, 근거리 중앙 우선 |

---

## 3. CN7NPE `hscan_mux` CAN 프로토콜 & 6MT 오도메트리

| CAN ID (`hscan_mux`) | 신호 | 역할 및 6MT 특이사항 |
|---|---|---|
| **`0x6E`** (`WHL_SPD11`) | 4륜 휠속도 (FL/FR/RL/RR) | 거리 적분 및 ABS `1/t` 꼬리 컷(`dt/Δ(1/v) < 0.085 m`, `< 0.20 km/h` 데드존) |
| **`0x53`** (`SAS11`) | 조향각 (`±396°~446°`) | Ackermann 궤적·요율 및 바닥뷰 앞바퀴 조향각 |
| **`0x5E`** | 기어 상태 | 6MT에서 미식별/중립(`des == 0`) 주행 시 `directionUncertain=true`, `stepSign=0` 안전 정지 |

- **6MT 핵심 수정 이력 (`261221` `fused=1` 해결)**: 6MT에서는 자동변속기 전용 기어 프레임이 없거나 시점이 달라 후진 중에도 `stepSign=0`에 걸려 `fused=1`(초기 키프레임 1장만 합성)에 갇히는 문제가 발생 → CN7NPE `tcc803x` 실차 CAN + 후방카메라 활성 상태 결합으로 정상 적분 복구, 중립/불확실 구간 안전 가드는 유지.

---

## 4. OpenGL ES 2.0 렌더링 · 바닥뷰 · USB 녹화 파이프라인

1. **카메라 캡처 & 핸드오버 (`RearCameraHooks`, `VavLiveGlBridge`)**:
   - `com.hkmc.system.app.rearcamera.services.CameraService.onCreate()` 훅.
   - `earlycamera` 핸드오버 보호 게이트 + `500 ms` 폴링 + Mali-400 `windowSurface` 선행 대기(`drops=0`).
   - `Camera(0) → SurfaceTexture` 제로 카피 GPU 경로(`1280×720`, `29.8 fps`).
2. **Quality-Gated Z-Lock 모자이킹 (`VavGlRenderer`)**:
   - `FS_FUSE`: 순정 PGS 노랑/빨강 가이드라인 + 반투명 어두운 드롭섀도(`max < 0.36`, 8-tap gapless)를 마스킹해 월드 FBO 영구 각인 차단.
   - `FS_VAV_BG`: 모자이크 후 `a < 0.22` 빈 픽셀 중 양쪽 대칭 방향(좌우·상하·대각)에 정상 바닥이 존재하는 **가이드선 내부 잘림 틈**만 선택 보간(외곽 번짐 0).
   - **원탭 바닥뷰(Transparent Chassis)**: 우측 BEV 우상단 `64×64 px` 아이콘 전용 버튼으로 토글 → 차체 **90% 투명** + 실제 `1,825 mm` 차폭 외곽선 + `245/35R19` 둥근 모서리 4바퀴(앞바퀴 조향 연동) 표시.
   - **차량 스프라이트 로딩 순서**: `cam_pdw_car_cn7npe` → `cam_pdw_car` (차량 `HKMC_RearCamera` APK 리소스) → Procedural 폴백.
3. **2단계 비동기 H.264 MP4 녹화 & 고속 USB 동기화 (`VavVideoRecorder`, `sync-probe.sh`)**:
   - `512×192@10fps`, KitKat `SoftAVCEncoder` `550 kbps` (`-27` 버퍼 오버플로 방지), 유효 `muxer.stop()` 클립 보존.
   - FBO 렌더와 `glReadPixels()` 리드백 분리로 GL 파이프라인 스톨 제거.
   - `sync-probe.sh` (`2s` 폴링): `recordings/*.mp4` 복사 + `sync` 최우선 수행 후 `.usb_sync_done` 기록 → 2단계 배너(`내부 저장 완료 · USB 복사중...` → `USB 저장 완료 · 분리 가능`).
4. **무빌드 튜닝 (`VAV_PROBE/cal_override.json` + `tools/cal_studio.py`)**:
   - PC WebGL2 60fps 캘리브레이션 스튜디오(`tools/cal_studio.py`)로 실차 `.mp4` + `telemetry.csv` 리플레이·자동보정 후, USB `VAV_PROBE/cal_override.json`만 넣어 재빌드 없이 차량에 즉시 반영 가능.

---

## 5. HMG-API 2.0 코어 연동 (`Protected.java` 예외)
- HMG-API `1.1.0-rc.10` 및 `2.0` 업스트림 기본값은 `Protected.java`의 `PROCESSES`/`CLASSES`/`NAMES`에서 `com.hkmc.system.app.rearcamera`를 원천 차단함.
- CN7NPE 포크(`HMG-API` `feat/sync-upstream-2.0`, commit `8d85853a`)에서 **`com.hkmc.system.app.rearcamera` 프로세스만 명시 예외 처리**하고 `ECall`·`telematics.service`·`TMUService`·`PgsService`·`com.hkmc.pgs.*` 보호는 100% 유지(11/11 단위 검증 + DEX 역어셈블 검증 완료).
