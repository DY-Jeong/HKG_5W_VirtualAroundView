---
name: vav-optics-and-6mt-can
description: Calibrate CN7NPE optics (Option B 6-constraint fit), manage 6MT HSCAN odometry (0x6E/0x53/0x5E, ABS 1/t tail cut, stepSign=0 guard), tune 19-inch 245/35R19 floor view geometry, and generate cal_override.json.
---

# Skill: CN7NPE Optics, 6MT CAN & Floor View (`vav-optics-and-6mt-can`)

## 언제 사용하나
- CN7NPE 광학 파라미터 조정, 6MT CAN 오도메트리/퓨징 문제 분석, PGS 잔상·절단틈 셰이더 튜닝, 바닥뷰 차체/타이어 치수 수정 시.

## 기준 상수 (v0.5.20 Option B)
- **공식 19" 아반떼 N 제원**: `4,710 × 1,825 × 1,420 mm`, 축거 `2,720 mm`, 윤거 `1,584 / 1,579 mm`, 타이어 `245/35R19` (`245 × 654.1 mm`, 둥근 모서리 R).
- **광학**: `FX/FY = 378.2449 / 312.1740`, `K1/K2 = 0.0486 / 0.1185`, `CX/CY = 635.5 / 391.82`, `CAM_X/Z = -1.0300 / 0.9137 m`, `PITCH/ROLL/YAW = 23.7049 / 0.15 / 1.00°` (유효 `25.7049° / -1.00°`), `SR = 13.2`, `bumper 635/28 px`, `minVPx = 320.0`.
- **확장 메시 (CN7NPE 전용)**: Fuse 후방 `0.20–3.60 m` / 좌우 `±3.80 m`; Wedge 후방 `0.18–2.80 m` / 좌우 `±2.80 m`.

## 안전·품질 체크리스트
1. `NIRO_EV`와 `IKPE2` 프로파일 값에 영향이 없는지 `HostTests`로 확인.
2. 6MT 중립/미식별 기어(`des == 0`) 주행 시 `directionUncertain=true`, `stepSign=0` 가드가 유지되는지 확인.
3. PGS 차단(`FS_FUSE` `max < 0.36`, 8-tap gapless)과 내부 절단틈 대칭 보간(`FS_VAV_BG` `a < 0.22`)이 외곽 번짐 없이 동작하는지 확인.
4. 무빌드 실차 시험 시 `tools/cal_studio.py`로 `VAV_PROBE/cal_override.json` 생성 후 독립 영상 교차 검증.
