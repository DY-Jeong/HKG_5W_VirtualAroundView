# CN7NPE Virtual Around View — 개발·대화 이력 요약 (`HISTORY_SUMMARY.md`)

> 이 문서는 [dev_history.db](./dev_history.db) (SQLite3 + FTS5)에서 자동 생성됩니다. 상세 검색은 `python tools\query_history.py --search "<키워드>"`를 사용하세요.

## 1. 연관 개발 세션 요약
| 기간 | 세션 ID | 제목 | 핵심 성과 |
|---|---|---|---|
| 2026-12-18 ~ 2026-12-22 | `f67f1336` | **HKG_5W_VirtualAroundView → CN7NPE 6MT 포팅 · 광학 보정 · 바닥뷰 · v0.5.20 완성** | vav-probe 0.5.20 (versionCode 520), HostTests 9,000+ PASS, Option B 광학 & 공식 19인치 제원 확정 |
| 2026-12-24 ~ 2026-12-27 | `53ccb7e5` | **단독 HMG-API 2.0 코어 Protected.java rearcamera 예외 적용 & 9모드 E2E 검증** | HMG-API 2.0 코어(d6565239)와 vav-probe 0.5.20 완전 통합 및 실차 덤프 E2E PASS |

## 2. 주요 마일스톤
| 날짜 | 컴포넌트 | 버전 | 내용 |
|---|---|---|---|
| 2026-12-18 | `cn7npe-vav` | `0.5.19-failclosed` | HKMC_RearCamera.odex/framework.odex 정적 대조 완료, Rule 6 Fail-Closed 및 UNKNOWN 차단 확립 |
| 2026-12-19 | `hmgapi-core` | `rc.10-rearcam` | Protected.java com.hkmc.system.app.rearcamera 예외 적용 및 tcc803x 1280x720 라이브 GL 활성화 |
| 2026-12-21 | `cn7npe-vav` | `0.5.19-optB` | 6MT fused=1 해결, 6-제약 Option B 광학(FX 378.24/FY 312.17/camX -1.03m/SR 13.2), 광각 메시 확장, PGS 잔상 차단/보간 |
| 2026-12-22 | `cn7npe-vav` | `0.5.20` | 64x64 아이콘 원탭 바닥뷰(차체 90% 투명 + 245/35R19 4바퀴 조향 + 공식 차폭 1,825mm·윤거 1,584/1,579mm) & v0.5.20 패키징 |
| 2026-12-25 | `hmgapi-2.0` | `2.0.0-alpha.1` | HMG-API 2.0 Protected.java rearcamera 예외(8d85853a) + 9모드 실차 덤프 E2E PASS |

## 3. 아키텍처·안전 핵심 결정
| ID | 날짜 | 주제 | 결정 | 근거 |
|---|---|---|---|---|
| D01 | 2026-12-18 | UNKNOWN Fail-Closed 불변 원칙 | 미식별 tcc803x 보드는 무조건 UNKNOWN으로 훅/HSCAN 차단, CN7NPE/IKPE2 자동 승격 금지 | 타 차종 오동작 및 후방카메라 안전사고 원천 방지 |
| D02 | 2026-12-19 | Protected.java Option B (최소 예외) | com.hkmc.system.app.rearcamera만 예외 허용, ECall/telematics/TMUService/PgsService 보호 유지 | 안전/비상통화 영역을 건드리지 않고 VAV 후방카메라 훅만 허용 |
| D03 | 2026-12-21 | Option B 광학 & CN7NPE 전용 메시 확장 | FX 378.2449/FY 312.1740/camX -1.030m/SR 13.2 및 Fuse 3.6m/±3.8m 적용(NIRO_EV/IKPE2 무변경) | 풀윈도우 주차선 직선·평행도 및 광각 시야 커버리지 최적화 |
| D04 | 2026-12-21 | OEM 스프라이트 미동봉 원칙 | cam_pdw_car_cn7npe -> cam_pdw_car를 차량 APK 리소스에서 런타임 로드(저장소/ZIP 미동봉) | 저작권 준수 및 차량 순정 외관 일치 |
| D05 | 2026-12-22 | 공식 19인치 아반떼 N 제원 & 64x64 아이콘 바닥뷰 | 전장 4710/차폭 1825/축거 2720/윤거 1584·1579mm, 245/35R19 둥근 4바퀴, 차체 90% 투명 아이콘 버튼 | 실제 차폭·바퀴 위치 시각 정확도 및 직관적 UI |

## 4. 검증된 빌드·테스트 게이트
| 날짜 | 컴포넌트 | 버전 | 검증 결과 |
|---|---|---|---|
| 2026-12-18 | `vav-probe` | `0.5.19` | PASS (HostTests 9,016 checks, 0 RearCamera stub, DEX 035) |
| 2026-12-21 | `vav-probe` | `0.5.19-optB` | PASS (HostTests 9,026+ checks, Option B straight parking lines, 0 PGS imprint) |
| 2026-12-22 | `vav-probe` | `0.5.20` | PASS (versionCode 520, 245/35R19 & 1825mm floor view, DEX 035, v1 sign) |
| 2026-12-24 | `hmgapi-2.0-protected` | `8d85853a` | PASS (rearcamera allowed, ECall/TMU/PGS blocked, vav-probe 0.5.20 enabled=True, 100% restore) |
