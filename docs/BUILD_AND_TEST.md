# CN7NPE Virtual Around View — 빌드 · 테스트 · 보정 가이드 (`BUILD_AND_TEST.md`)

## 1. 호스트 개발 환경 요구사항

| 도구 | 검증된 버전 | 용도 |
|---|---|---|
| **JDK 8** | Eclipse Temurin `8.0.302.8` (`-source 8 -target 8`) | `hooks.jar`, `VavDashboard.apk`, `HostTests` 컴파일 |
| **Android SDK (API 19)** | `android-19/android.jar`, `build-tools/28.0.3` (`aapt`, `zipalign`, `apksigner`), `r8.jar` (D8 `1.6.84`) | APK 리소스, DEX `035`, 4B 정렬, v1 JAR 서명 |
| **HMG-API SDK** | 로컬 `HMG-API/out/sdk` (2.0 또는 rc.10) | `hmgapi-hook` / `hmgapi-client` 컴파일 및 모드 서명 |
| **Python 3.12+** | `python -X utf8` | 오프라인 리플레이, `tools/cal_studio.py`, 이력 DB CLI |

### 로컬 서명키 배치 (커밋 금지)
- HMG-API 작성자 키(`uuid: 951c322a-b4ab-8c58-b99c-a03f4fcfc76e`): `.local/author.key` (`.gitignore` 제외)

---

## 2. 표준 빌드 · 9,000+ 호스트 테스트 · 서명 검증

작업 디렉토리: 저장소 루트 (`cn7npe-vav/`)

```powershell
# 1) 전체 빌드 + HostTests (9,000+ checks) + DEX 035 + RearCamera 스텁 누출 검사 + 모드 ZIP 생성
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1

# 2) VavDashboard.apk 4바이트 정렬 & API 19 v1 서명 검증
$bt = "<path-to-build-tools-28.0.3>"
& "$bt\zipalign.exe" -c 4 out\VavDashboard.apk
java -jar "$bt\lib\apksigner.jar" verify --verbose --min-sdk-version 19 --max-sdk-version 19 out\VavDashboard.apk

# 3) USB 설치 패키지 묶음 생성 (필요 시)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\package-usb.ps1
```

### 필수 통과 출력 게이트
```text
HostTests: ALL PASSED (9000+ checks)
Verified: RearCamera stub is NOT defined in hooks.jar/classes.dex
Verified: VavDashboard.apk contains DashboardActivity + HmgApi
Verified: ZIP matches verified stage; both payloads contain DEX 035
```

---

## 3. 오프라인 광학 캘리브레이션 & 실차 리플레이 (`tools/`)

```powershell
# WebGL2 60fps 캘리브레이션 스튜디오 실행 (실차 .mp4 + telemetry.csv 분석/보정)
python -X utf8 tools\cal_studio.py
```

- **무빌드 현장 보정**: `cal_studio.py`에서 내보낸 `cal_override.json`을 USB `VAV_PROBE/cal_override.json`에 복사 → 차량 연결 시 `sync-probe.sh`가 `/data/hmgapi/...`로 자동 동기화해 재빌드 없이 즉시 반영.
- **오프라인 리플레이 차량 스프라이트**: 로컬 순정 캡처의 `HKMC_RearCamera.apk` 경로를 메모리 로드로 참조(저장소에 OEM 이미지 복사 금지).

---

## 4. HMG-API 2.0 통합 · `mksh` · 실차 검증 게이트

1. **셸 스크립트 검사**:
   ```bash
   java -cp "$HOST_CLS" hmgapi.engine.ScriptCheck vav-probe/bin/sync-probe.sh
   ```
2. **HMG-API 2.0 코어 `Protected.java` 확인**:
   - 반드시 `com.hkmc.system.app.rearcamera` 예외가 포함된 코어(`feat/sync-upstream-2.0` `8d85853a` 이상)와 함께 설치.
   - 순정 덤프 대상 `Engine plan/apply/publish-state/restore`에서 `vav-probe 0.5.20` `enabled=True`, `0 conflicts`, 100% 원복 PASS 확인.
3. **실차 검증 체크리스트 (정차/저속 안전 구역)**:
   - R단 진입 시 좌측 라이브 카메라(`1280×720`, `~29.8 fps`, `drops=0`) + 우측 BEV 분할 표시 확인.
   - 후진 이동 시 `fused` 카운터 증가, 가로·세로 주차선 직선·평행 정렬, PGS 검은 테두리 잔상 없음 확인.
   - 우상단 64×64 아이콘 버튼 탭 → 바닥뷰(차체 90% 투명 + `1,825 mm` 외곽선 + `245/35R19` 4바퀴 조향 연동) 확인.
   - 녹화 종료 시 2단계 배너(`내부 저장 완료 · USB 복사중...` → `USB 저장 완료 · 분리 가능`) 후 USB 분리 시 `.mp4` 완전 저장 확인.
