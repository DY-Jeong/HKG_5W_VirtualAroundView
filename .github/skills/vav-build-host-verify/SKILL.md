---
name: vav-build-host-verify
description: Build vav-probe and VavDashboard.apk via scripts/build.ps1, run 9,000+ HostTests, verify zero RearCamera stub leakage in DEX 035, and validate zipalign and API 19 v1 signing.
---

# Skill: VAV Build & Host Verification (`vav-build-host-verify`)

## 언제 사용하나
- `vav-probe/` 소스·셰이더·제원·설정 변경 후 빌드·단위 테스트·서명·USB 패키징 검증 시.

## 필수 검증 절차
1. **전체 빌드 및 9,000+ 호스트 테스트**:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
   ```
   필수 확인 문구:
   - `HostTests: ALL PASSED (9000+ checks)`
   - `Verified: RearCamera stub is NOT defined in hooks.jar/classes.dex`
   - `Verified: VavDashboard.apk contains DashboardActivity + HmgApi`
   - `Verified: ZIP matches verified stage; both payloads contain DEX 035`
2. **APK 정렬 및 API 19 v1 서명 검증**:
   ```powershell
   & "<bt28>\zipalign.exe" -c 4 out\VavDashboard.apk
   java -jar "<bt28>\lib\apksigner.jar" verify --verbose --min-sdk-version 19 --max-sdk-version 19 out\VavDashboard.apk
   ```
3. **Android 4.4 `mksh` 검사**:
   - `vav-probe/bin/sync-probe.sh` 수정 시 `hmgapi.engine.ScriptCheck` 통과 필수 (`printf`/`sed`/`awk`/`tail` 금지).
4. **버전 및 키 보안 확인**:
   - `vav-probe/mod.json` 버전과 `VavDashboard` 버전 동기화.
   - `.local/author.key`, `out/`, `.sdk/`가 `git status`에 노출되지 않음을 확인.
