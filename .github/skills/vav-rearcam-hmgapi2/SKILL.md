---
name: vav-rearcam-hmgapi2
description: Verify HMG-API 2.0 Protected.java rearcamera exemption, tcc803x RearCamera ODEX signatures, earlycamera handover stability, and 2-stage USB sync banner (sync-probe.sh) for CN7NPE VAV.
---

# Skill: VAV RearCamera & HMG-API 2.0 Integration (`vav-rearcam-hmgapi2`)

## 언제 사용하나
- HMG-API 2.0 업그레이드/동기화 시 VAV가 동작하지 않을 때, `tcc803x` `RearCamera` 리플렉션 점검 시, 또는 `sync-probe.sh` USB 동기화 수정 시.

## 필수 확인 항목
1. **HMG-API 2.0 `Protected.java` 예외 검증**:
   - 업스트림 HMG-API 2.0 기본값은 `com.hkmc.system.app.rearcamera`를 차단(`PROCESSES`/`CLASSES`/`NAMES`)합니다.
   - 반드시 CN7NPE 예외 패치(`8d85853a`: `com.hkmc.system.app.rearcamera`만 허용, `ECall`/`telematics.service`/`TMUService`/`PgsService`/`com.hkmc.pgs.*` 보호 유지)가 적용된 코어로 배포합니다.
2. **CN7NPE `tcc803x` 순정 `framework.odex` 시그니처**:
   - `setPreviewTexture(SurfaceTexture)` & `previewEnabled()` → `private final native`.
   - `RearCamera$Size.{width,height}` → `private final`.
   - `setPreviewTexture(RearCamera, SurfaceTexture)` 오버로드는 존재하지 않음.
   - `preview_size=default` → `1280x720` 명시 해석 필수.
3. **USB 2단계 배너 & `sync-probe.sh` 규칙**:
   - `2s` 폴링으로 `recordings/*.mp4` 복사 + `sync`를 최우선 처리.
   - `copy_tree` 성공 및 `sync` 완료 후에만 `.synced`와 `.usb_sync_done` 기록.
   - `hmgapi.engine.ScriptCheck` 통과 필수.
