# CN7NPE Virtual Around View (`cn7npe-vav`) — AI Agent Working Agreement

이 저장소에서 작업하는 모든 AI 에이전트와 개발자는 코드 수정·보정·패키징 전에 아래 순서대로 문서를 읽고 안전 규칙을 준수합니다.

## 1. 작업 시작 전 필수 확인 순서
1. [docs/RULES.md](docs/RULES.md) — Fail-Closed 게이트, 6MT 안전 가드, `RearCamera` 스텁 누출 금지, OEM 스프라이트 미동봉 규칙
2. [CN7NPE_PORTING.md](CN7NPE_PORTING.md) — CN7NPE 실측 ODEX 정적 분석, Option B 광학, 261221 보정 근거
3. [docs/ISSUES_AND_IMPROVEMENTS.md](docs/ISSUES_AND_IMPROVEMENTS.md) — `Protected.java` 차단부터 6MT `fused=1`, PGS 잔상, 19" 타이어 제원, USB 2단계 배너까지 전 이력
4. 과거 맥락 검색: `python tools\query_history.py --search "<키워드>"` ([docs/history/dev_history.db](docs/history/dev_history.db))
5. 작업 유형에 맞는 스킬 로드:
   - 빌드·호스트 테스트·서명: [.github/skills/vav-build-host-verify/SKILL.md](.github/skills/vav-build-host-verify/SKILL.md)
   - 광학 보정·6MT CAN·바닥뷰: [.github/skills/vav-optics-and-6mt-can/SKILL.md](.github/skills/vav-optics-and-6mt-can/SKILL.md)
   - HMG-API 2.0 `Protected.java`·핸드오버·USB 동기화: [.github/skills/vav-rearcam-hmgapi2/SKILL.md](.github/skills/vav-rearcam-hmgapi2/SKILL.md)

## 2. 절대 어기면 안 되는 7대 안전·품질 규칙
1. **`UNKNOWN` / 미식별 `tcc803x`는 항상 Fail-Closed**: `onebin` 프로퍼티 검증 실패 또는 모순된 보드 정보일 때 훅·HSCAN을 무조건 차단하며, 임의로 `CN7NPE`나 `IKPE2`로 폴백하지 않음.
2. **6MT 방향 불확실 안전 가드 (`stepSign=0`)**: 수동 차량에서 주행 중 미식별/중립 기어(`des == 0`) 시 `directionUncertain=true`, `stepSign=0`으로 모자이크 합성을 즉시 일시 정지(추정 부호 적분 금지).
3. **`NIRO_EV` / `IKPE2` 기존 프로파일 무훼손**: CN7NPE 전용 광학·메시·제원·바닥뷰 확장은 `CN7NPE` 분기에 격리하여 타 차종 프로파일을 깨뜨리지 않음.
4. **`RearCamera` 컴파일 전용 스텁 누출 금지**: 빌드된 `hooks.jar`/`classes.dex`에 `android.hardware.RearCamera` 스텁 클래스가 절대 포함되지 않도록 빌드 검증 필수.
5. **OEM 스프라이트 미동봉 원칙**: 순정 `cam_pdw_car_cn7npe` / `cam_pdw_car` WebP 리소스는 런타임에 차량 `HKMC_RearCamera` APK 리소스에서 로드하며, 저장소/배포 ZIP에 OEM 에셋을 동봉하지 않음.
6. **HMG-API 2.0 `Protected.java` 후방카메라 예외 범위 최소화**: `com.hkmc.system.app.rearcamera`만 예외 허용하고 `ECall`, `telematics.service`, `TMUService`, `PgsService`, `com.hkmc.pgs.*` 보호는 절대 해제 금지.
7. **서명키·실차 영상/CAN 로그 커밋 금지**: `.local/author.key`, `*.jks`, `.mp4`, `hscan.bin`, 원문 로그/캡처 절대 커밋 금지. BEV는 평면 지면 가정(IPM)이므로 장애물 감지기로 표기하지 말 것.

## 3. 버전 및 이력 동기화
- 동작/광학/제원 변경 시 `vav-probe/mod.json`과 `VavDashboard` 버전(`versionName`/`versionCode`)을 동기화하고 `HostTests` 전체 통과를 확인합니다.
- 신규 이슈·보정 수치·실차 결과는 [docs/ISSUES_AND_IMPROVEMENTS.md](docs/ISSUES_AND_IMPROVEMENTS.md)와 [tools/build_history_db.py](tools/build_history_db.py)에 기록 후 `python tools\build_history_db.py`로 DB를 갱신합니다.
