# CN7NPE Virtual Around View — 안전 · 빌드 · 운영 규칙 (`RULES.md`)

## 1. 차량 식별 및 Fail-Closed 안전 규칙
- **타깃 식별 근거**:
  - `build.prop`: Android 4.4.2 (API 19), `ro.board.platform=tcc803x` (`HYUNDAISE` 베이스 문자열만으로 차종 판별 금지).
  - `onebin/cn7npe_kr/mobis.prop`: `wp_daudioplus_cn7npe_kr`, `CN7NCS.S5BM`, `vcrm.model=cn7npe`, `swversion.display=CN7NPE`.
- **Fail-Closed 불변 원칙**:
  - 미식별 `tcc803x` 보드는 `UNKNOWN`으로 차단 — `CN7NPE` 또는 `IKPE2`로 자동 승격 절대 금지.
  - 보드 정보와 차종 마커가 모순되면 훅/HSCAN 차단.
  - 단안 역투시 변환(Monocular IPM)은 평면 지면을 가정하므로 벽·주차 차량 등 돌출물은 바닥으로 늘어나 보일 수 있음 → **장애물 감지기나 여유 공간 보증 수단으로 오인하게 표기 금지**.

## 2. 6단 수동변속기(6MT) 오도메트리 안전 규칙
- **중립/미식별 기어 가드**: 주행 중 `des == 0`(중립 또는 미인식 기어)일 때 추정 부호로 적분하지 않고 `directionUncertain=true`, `stepSign=0`으로 FBO 퓨징 정지.
- **ABS `1/t` 잔여 꼬리 컷**: 60-tooth ABS 휠센서 타임아웃 잔여 속도(`dt/Δ(1/v) < 0.085 m`) 및 `< 0.20 km/h` 데드존을 차단해 정지 직전·변속 직후 이중선(고스팅) 방지.
- **`R ↔ D` 롤링 변속 보호**: 변속 불확실 구간/반전 직후 2프레임 FBO 퓨징 정지 + depth-only 클리어 유지.

## 3. OpenGL ES 2.0 (Mali-400 MP2) · Dalvik 성능 규칙
- **제로-할당 핫루프**: `onPreviewFrame`, CAN CSV 로깅, HUD 포매팅은 재사용 `StringBuilder`/바이트 버퍼 사용(10초 주기 4.3MB GC 스톨 방지).
- **2단계 비동기 녹화 리드백**: `glReadPixels()` 동기 파이프라인 스톨 회피를 위해 FBO 렌더(`drawEncoderFrameToFbo`)와 리드백(`readbackEncoderFbo`) 분리 유지.
- **야간 `FS_WEDGE` 부하 억제**: 매 프레임 실행되는 `FS_WEDGE`에 무거운 다중 분기 추가 금지, PGS 드롭섀도 차단(`FS_FUSE` Quality-Gated Z-Lock)과 내부 절단틈 대칭 보간(`FS_VAV_BG`) 분리 유지.
- **HUD 더블 버퍼링**: HUD 텍스처 업로드는 2장 핑퐁 더블 버퍼(`500 ms` 주기) 유지.

## 4. `RearCamera` 호환성 · 스텁 격리 · OEM 에셋 규칙
- `android.hardware.RearCamera` 컴파일 전용 스텁은 절대 `hooks.jar`/`classes.dex`에 포함 금지 (빌드 스크립트 자동 검증 필수).
- CN7NPE 순정 `framework.odex` 기준 `setPreviewTexture(SurfaceTexture)` 및 `previewEnabled()`는 `private final native`, `RearCamera$Size.{width,height}`는 `private final`, `setPreviewTexture(RearCamera, SurfaceTexture)` 오버로드는 **부재** — 리플렉션 코드 변경 시 이 DEX 시그니처 준수.
- `tcc803x`에서 `preview_size=default`("자동")는 반드시 `1280x720`으로 해석(HAL 기본 `720x480` 가로줄 깨짐 방지).
- 순정 차량 스프라이트(`cam_pdw_car_cn7npe` → `cam_pdw_car` → procedural)는 차량 APK 리소스에서 런타임 로드, **저장소에 OEM 이미지 동봉 금지**.

## 5. HMG-API 2.0 보호 예외 & Android 4.4 `mksh` 규칙
- HMG-API 2.0 코어(`Protected.java`)에서는 `com.hkmc.system.app.rearcamera`만 예외 허용하고, `ECall`/`telematics.service`/`TMUService`/`PgsService`/`com.hkmc.pgs.*` 보호는 엄격 유지.
- `vav-probe/bin/sync-probe.sh` 등 헤드유닛 셸 스크립트는 순정 Android 4.4 `mksh` + `toolbox`만 사용(`printf`, `sed`, `tr`, `awk`, `head`, `tail`, `find`, `wc`, `cut`, `sort`, `grep -o` 금지, `ScriptCheck` 통과 필수).
- USB 동기화 시 `.synced` 마커는 `copy_tree` 성공 및 `sync` 완료 후에만 기록하며, `recordings/*.mp4`를 로그/세션 폴더보다 최우선 동기화해 `.usb_sync_done` 2단계 배너 무결성을 보장.

## 6. 서명 · 프라이버시 · 빌드 규칙
- **JDK 8**: `-source 8 -target 8`, D8 DEX `035`, `zipalign -c 4`, API 19 **v1 JAR 서명** 필수.
- **절대 커밋 금지**: `.local/author.key`, `*.jks`, `*.p12`, `.sdk/`, `out/`, 실차 `.mp4`·`hscan.bin`·`telemetry.csv`·원문 `logcat`.
- 기존 `40_dist` 배포본 불변 원칙 준수, 변경 시 버전업(`mod.json` + `VavDashboard`).
