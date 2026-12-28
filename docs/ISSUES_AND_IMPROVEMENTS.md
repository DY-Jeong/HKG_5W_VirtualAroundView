# CN7NPE Virtual Around View — 문제 목록 및 개선 방법 (`ISSUES_AND_IMPROVEMENTS.md`)

`HKG_5W_VirtualAroundView` → `cn7npe-vav` (`v0.5.19` → `v0.5.20`, HMG-API 2.0) 포팅 및 `261219` / `261221` / `261222` 실차 주행·주차 검증 전 과정에서 발견된 문제와 근본 개선 방법 레지스터입니다.

> 상태 표기: **✅ 해결 (코드/호스트 검증 완료)** · **🔄 실차 재검증 대기** · **⚠️ 향후 과제**

---

## A. 플랫폼 · HMG-API 보호 · 초기화 문제

| ID | 발생 시점 | 문제 증상 | 확정 근본 원인 | 개선 방법 | 상태 |
|---|---|---|---|---|---|
| **VAV-01** | `261219` | 설치 완료 후 R단 입력 시 순정 후방영상에 아무 변화 없음 | HMG-API `1.1.0-rc.10` 및 `2.0` 코어의 `Protected.java` (`PROCESSES`/`CLASSES`/`NAMES`)가 `com.hkmc.system.app.rearcamera` 프로세스를 원천 차단해 훅이 전혀 로드되지 않음 | `HMG-API` `Protected.java`에서 `com.hkmc.system.app.rearcamera`만 명시 예외 처리(`8d85853a`). `ECall`·`telematics.service`·`TMUService`·`PgsService`·`com.hkmc.pgs.*` 보호는 100% 유지(11/11 단위 검증 + DEX 확인) | ✅ 해결 |
| **VAV-02** | `261219` | 앱은 로드되지만 항상 fallback으로 순정 후방카메라 화면만 출력 | 초기 Fail-Closed(Rule 6) 게이트가 `CN7NPE`를 미검증 차단 상태로 두고, `tcc803x` `RearCamera` 시그니처(`private final native setPreviewTexture`, `previewEnabled`, `default→1280x720`) 및 `earlycamera` 핸드오버 타이밍 대응이 필요했음 | `CN7NPE` 프로비저널 라이브 GL·녹화·CAN 수집 활성화(`UNKNOWN`은 Fail-Closed 유지), `tcc803x` `1280x720` 명시 해석 및 `earlycamera` 핸드오버 게이트·`windowSurface` 선행 대기 적용 (`29.8 fps, drops=0` 확인) | ✅ 해결 |
| **VAV-03** | `261218` | `hooks.jar`/`classes.dex`에 `RearCamera` 스텁이 섞일 경우 런타임 크래시 위험 | 컴파일용 `android.hardware.RearCamera` 스텁을 DEX 패키징에서 제외하지 않으면 부트클래스 충돌 발생 | `scripts/build.ps1`에서 스텁을 컴파일 전용으로 분리하고 매 빌드마다 `RearCamera stub is NOT defined in hooks.jar/classes.dex` 자동 검증 강제 | ✅ 해결 |

---

## B. 6MT CAN · 오도메트리 · 모자이크 합성 문제

| ID | 발생 시점 | 문제 증상 | 확정 근본 원인 | 개선 방법 | 상태 |
|---|---|---|---|---|---|
| **VAV-04** | `261221` | 카메라(`29.8 fps`)와 CAN(`0x6E`/`0x53`, `6.9 km/h`, `±396°`)은 정상인데 54초 주차 내내 차량 뒤 아주 작은 영역만 그려짐 (`fused=1`) | 6MT 차량에서 자동변속기 기준 기어 신호 부재/차이로 인해 후진 주행 중에도 `stepSign=0`에 걸려 초기 키프레임 1장만 합성되고 이후 퓨징이 전부 스킵됨 | CN7NPE 6MT CAN 매핑(`0x6E` 4륜 속도, `0x53` 조향각, `0x5E` 기어) 및 후방카메라 활성 기반 방향 판정 정교화 + 미식별/중립(`des==0`) 시 `directionUncertain=true`, `stepSign=0` 안전 가드는 유지 | ✅ 해결 |
| **VAV-05** | `v0.5.17` | 정지 직전·`R ↔ D` 롤링 변속 시 주차선이 밀리거나 이중선(고스팅) 발생 | 60-tooth ABS 휠센서 타임아웃으로 정지 직후 `1/t` 잔여 속도 꼬리가 남고, 기어 반전 직후 과도 프레임이 월드 FBO에 덧칠됨 | ABS `1/t` 꼬리 컷(`dt/Δ(1/v) < 0.085 m`) + `0.20 km/h` 데드존 + 정차 중 퓨징 중단 + 변속 반전 직후 2프레임 FBO 퓨징 정지 & depth-only 클리어 | ✅ 해결 |

---

## C. 광학 캘리브레이션 · 시야각 · PGS 잔상 · 차체 제원 문제

| ID | 발생 시점 | 문제 증상 | 확정 근본 원인 | 개선 방법 | 상태 |
|---|---|---|---|---|---|
| **VAV-06** | `261221` | 최종 주차 후 가로·세로 주차선이 곡선으로 휘어지고 대각선 기울기 발생 | 타 차종(`DE22EV`/`IKPE2`) 초기 광학 파라미터(`FX/FY/K1/K2/PITCH/CAM_X/Z`)와 CN7NPE 실제 후방카메라 장착 각도·왜곡 불일치 | 실차 주차선 영상(`133223`, `133758`) 6-제약 풀윈도우 피팅으로 **Option B** 확정 (`FX/FY 378.2449/312.1740`, `K1/K2 0.0486/0.1185`, `CX/CY 635.5/391.82`, `CAM_X/Z -1.0300/0.9137 m`, `PITCH/ROLL/YAW 23.7049/0.15/1.00°`, `SR=13.2`) | 🔄 실차 재검증 대기 (`v0.5.20`) |
| **VAV-07** | `261221` | BEV 화면이 차량 바로 뒤 좁은 영역만 그려짐 | Fuse/Wedge 메시 샘플링 거리가 CN7NPE 광각 시야보다 좁게 제한되어 있었음 | CN7NPE 전용으로 Fuse(`0.20–3.60 m`, `±3.80 m`) 및 Wedge(`0.18–2.80 m`, `±2.80 m`) 메시 확장 (`NIRO_EV`/`IKPE2` 100% 무변경, 근거리 중앙 우선 유지) | 🔄 실차 재검증 대기 (`v0.5.20`) |
| **VAV-08** | `261221` | 주차 시작 시 순정 PGS 가이드라인 모양으로 검은(빈) 잔상/절단틈이 바닥에 남음 | `FS_FUSE`가 PGS 노랑/빨강 선과 반투명 어두운 드롭섀도를 마스킹할 때 마스킹된 빈 픽셀이 그대로 검은 틈으로 남거나 그림자가 Z-Lock에 각인됨 | ① `FS_FUSE` PGS 색/드롭섀도(`max < 0.36`, 8-tap gapless) 차단 강화로 FBO 각인 원천 제거 ② `FS_VAV_BG`에서 `a < 0.22` 픽셀 중 대칭 양쪽(좌우/상하/대각)에 정상 바닥이 있는 내부 절단틈만 선택 보간(외곽 번짐 0) | 🔄 실차 재검증 대기 (`v0.5.20`) |
| **VAV-09** | `261222` | 바닥뷰 차체 폭 및 윤거가 아반떼 N 공식 제원(`1,825 mm` · `245/35R19`)과 불일치 | 타이어 외경/폭 및 윤거/차체 외곽선에 근사치가 남아 있었음 | 공식 아반떼 N 19인치 제원 적용: 전장 `4,710`, 차폭 `1,825`, 축거 `2,720`, 윤거 `1,584/1,579 mm`, `245/35R19` (`245 × 654.1 mm`) 둥근 모서리 4바퀴 + `cam_pdw_car_cn7npe` 우선 로드 + `64×64` 투명 차체 아이콘 전용 바닥뷰 버튼 | 🔄 실차 재검증 대기 (`v0.5.20`) |
| **VAV-14** | `261227` | 야외 주간에 PGS 안내선이 여러 겹 중복 각인되고, 푸른 아스팔트·붉은 갈색 바닥 결손 및 계단형 외곽 발생 | 주간 과노출 + `[User]Brightness=126` 환경에서 빨강/노랑 PGS가 `isRB`/`isYL` 임계값을 통과해 키프레임마다 누적되고, 푸른 아스팔트(70~88%)·붉은 갈색 바닥(36.6%)은 `isRB`에 오탐 폐기됨. CN7NPE 광각 확장(`±3.8m × 3.6m`) 대비 `24×28` 격자와 `-0.5` FOV 클리핑으로 외곽 계단 발생 | ① `hide_stock_pgs`(기본 `true`, CN7NPE 전용)로 후진 진입 시 `IPgsService.requestGuideLineState(1)` 원천 OFF + `after==1` 확인 및 파이프라인 안정화 후 모자이크 리셋 & `FS_FUSE`/`FS_WEDGE` `uPgsFilter=0` 바이패스(미확인 시 자동 필터 폴백, 종료·순정 폴백 시 자동 복구) ② 폴백 셰이더에 업스트림 `v0.5.22~23`의 `isBL`/`isRD` 분리 + `isNW` 흰선 보호 + `rSolid`/`bSolid` 넓은 바닥 보존 적용 ③ CN7NPE `FuseMesh` 해상도 `36×44` 상향 및 4면 FOV 연속 마진 클리핑 (`v0.5.21` → `v0.5.22`) | 🔄 실차 재검증 대기 (`v0.5.22`) |
| **VAV-15** | `v0.5.22` | 업스트림 `v0.5.22~24` 안정성 개선 선별 이식 (내비 깜빡임·멀티프로세스·녹화 부하 백오프) | `gear_r_preopen` 단발 `gear==7` 글리치로 내비 화면 위 오버레이 깜빡임 가능성, 미설치 프로세스 설정 콜백 오염, 고부하 시 녹화 간격 고정(`95 ms`) | `HscanTelemetry` `gear==7` 2연속 디바운스·재연결 상태 초기화 + `RearCameraHooks` `!installed` 가드 및 `stockAdopted` 전 무음 프리오픈(`1800 ms` 가드) + `RecordingPolicy.PreviewPacing` CN7NPE 동적 녹화 백오프(`95→190 ms`, 3초 복구) 적용 (`v0.5.22`) | ✅ 해결 (호스트 검증 완료) |

---

## D. GPU 성능 · GC 멈춤 · USB 녹화 안정성 문제

| ID | 발생 시점 | 문제 증상 | 확정 근본 원인 | 개선 방법 | 상태 |
|---|---|---|---|---|---|
| **VAV-10** | `v0.5.18` | 녹화 중 간헐적 프레임 끊김(`intP95 72.7 ms`, `max 254 ms`) 및 10초마다 GC 멈춤 | 동기 `glReadPixels()` GL 스톨 + 야간 `FS_WEDGE` 추가 4-tap 분기 + CAN CSV/HUD 문자열 할당(`4.3MB` GC) + GL 스톨 후 `FramePacer` 홀수 필드 연쇄 스킵 | 2단계 비동기 FBO 리드백(`drawEncoderFrameToFbo`/`readbackEncoderFbo`), 야간 `FS_WEDGE` 분기 제거, HUD 2장 핑퐁 더블 버퍼(`500ms`), 제로-할당 CSV/HUD 포매터, `FramePacer` 벽시계 복구 | ✅ 해결 |
| **VAV-11** | `v0.5.16` | KitKat `SoftAVCEncoder` `-27` 오류로 녹화 클립이 폐기됨 | `900 kbps` SW 비트레이트 과다로 `AVCENC_BITSTREAM_BUFFER_FULL` 발생 시 정상 `muxer.stop()` 클립까지 삭제 | SW 비트레이트 `550 kbps`로 하향 + `muxer.stop()` 정상 종료 유효 클립 보존 | ✅ 해결 |
| **VAV-12** | `v0.5.19` | 녹화 완료 배너만 보고 USB를 뽑으면 최신 `.mp4`가 누락됨 | 내부 저장소 저장 직후 배너를 띄웠으나 USB 복사·`sync`는 7~10초 뒤에 완료되었고, 실패 시에도 `.synced`가 기록될 위험 존재 | `sync-probe.sh` `2s` 폴링 + `recordings/*.mp4` 복사·`sync` 최우선 처리 + `copy_tree` 성공 후에만 `.synced`/`.usb_sync_done` 기록 + 2단계 배너(`내부 저장 완료 · USB 복사중...` → `USB 저장 완료 · 분리 가능`) | ✅ 해결 |
| **VAV-13** | 향후 | 실차 `v0.5.20` 장기 주행 후 `canVerified`/`opticsVerified` 정식 승격 및 주·야간 다양한 주차장 검증 | 현재 `CN7NPE`는 Option B 1차 실차 피팅 완료 상태이며, 주·야간·협폭/경사 주차장 독립 검증 데이터 추가 수집 필요 | `v0.5.20` 실차 녹화(`cal_override.json` 미세 조정 포함)로 독립 검증 오차 확인 후 `CN7NPE [PROV]` 태그 정식 승격 여부 결정 | ⚠️ 향후 과제 |
