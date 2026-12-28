#!/usr/bin/env python3
"""Build docs/history/dev_history.db (SQLite3 + FTS5) and docs/history/HISTORY_SUMMARY.md
for cn7npe-vav from structured development history records.
"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "docs" / "history" / "dev_history.db"
MD_PATH = ROOT / "docs" / "history" / "HISTORY_SUMMARY.md"

SESSIONS = [
    (
        "f67f1336-5c2b-453b-a7ca-ceb773b8b97d",
        "2026-12-18 ~ 2026-12-22",
        "HKG_5W_VirtualAroundView → CN7NPE 6MT 포팅 · 광학 보정 · 바닥뷰 · v0.5.20 완성",
        "순정 HKMC_RearCamera.odex/framework.odex 정적 분석 후 Fail-Closed 포팅 → 프로비저널 라이브 GL/MP4/CAN 수집 활성화 → Protected.java rearcamera 예외 패치 → 261219 fallback 해결 → 261221 6MT fused=1 해결 & 6-제약 Option B 광학 보정 & 광각 메시 확장 & PGS 검은 잔상 제거 → 64x64 아이콘 투명 차체 바닥뷰(90% 투명, 245/35R19 둥근 4바퀴, 공식 차폭 1,825mm / 윤거 1,584·1,579mm) → v0.5.20 패키징.",
        "vav-probe 0.5.20 (versionCode 520), HostTests 9,000+ PASS, Option B 광학 & 공식 19인치 제원 확정",
    ),
    (
        "53ccb7e5-b90a-44fa-aef7-47d37ced071c",
        "2026-12-24 ~ 2026-12-27",
        "단독 HMG-API 2.0 코어 Protected.java rearcamera 예외 적용 & 9모드 E2E 검증",
        "HMG-API 2.0 업스트림 코어가 com.hkmc.system.app.rearcamera를 PROCESSES/CLASSES/NAMES에서 차단함을 확인하고, 검증된 rearcam 스틱과 동일하게 rearcamera만 예외 허용(ECall/telematics/TMUService/PgsService 보호 유지, commit 8d85853a). 11/11 단위 테스트 + DEX 검증 + 실차 덤프 9모드 E2E(vav-probe 0.5.20 enabled=True, 0 conflicts, 100% 원복) 통과.",
        "HMG-API 2.0 코어(d6565239)와 vav-probe 0.5.20 완전 통합 및 실차 덤프 E2E PASS",
    ),
]

MILESTONES = [
    ("M01", "2026-12-18", "cn7npe-vav", "0.5.19-failclosed", "HKMC_RearCamera.odex/framework.odex 정적 대조 완료, Rule 6 Fail-Closed 및 UNKNOWN 차단 확립"),
    ("M02", "2026-12-19", "hmgapi-core", "rc.10-rearcam", "Protected.java com.hkmc.system.app.rearcamera 예외 적용 및 tcc803x 1280x720 라이브 GL 활성화"),
    ("M03", "2026-12-21", "cn7npe-vav", "0.5.19-optB", "6MT fused=1 해결, 6-제약 Option B 광학(FX 378.24/FY 312.17/camX -1.03m/SR 13.2), 광각 메시 확장, PGS 잔상 차단/보간"),
    ("M04", "2026-12-22", "cn7npe-vav", "0.5.20", "64x64 아이콘 원탭 바닥뷰(차체 90% 투명 + 245/35R19 4바퀴 조향 + 공식 차폭 1,825mm·윤거 1,584/1,579mm) & v0.5.20 패키징"),
    ("M05", "2026-12-25", "hmgapi-2.0", "2.0.0-alpha.1", "HMG-API 2.0 Protected.java rearcamera 예외(8d85853a) + 9모드 실차 덤프 E2E PASS"),
]

ISSUES = [
    ("VAV-01", "HMG-API/Protected.java", "resolved", "confirmed", "설치 후 R단 입력 시 순정 후방영상에 아무 변화 없음", "HMG-API rc.10 및 2.0 코어의 Protected.java(PROCESSES/CLASSES/NAMES)가 com.hkmc.system.app.rearcamera를 원천 차단", "com.hkmc.system.app.rearcamera만 명시 예외 허용(8d85853a), ECall/telematics/TMUService/PgsService/com.hkmc.pgs.* 보호 유지", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-02", "RearCameraHooks/Profile", "resolved", "confirmed", "앱 로드 후 항상 fallback으로 순정 화면만 표시", "초기 Rule 6 차단 상태 + tcc803x default 해상도 720x480 깨짐 및 earlycamera 핸드오버 타이밍", "CN7NPE 프로비저널 라이브 GL/녹화 활성화(UNKNOWN Fail-Closed 유지), tcc803x 1280x720 명시 해석, earlycamera 핸드오버 게이트(29.8fps drops=0)", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-03", "build.ps1", "resolved", "confirmed", "hooks.jar/classes.dex에 RearCamera 스텁 혼입 시 런타임 충돌 위험", "컴파일용 android.hardware.RearCamera 스텁이 DEX 패키징에 섞일 가능성", "컴파일 전용 스텁 분리 + 매 빌드마다 RearCamera stub 미포함 자동 검증 강제", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-04", "Odometry/6MT-CAN", "resolved", "confirmed", "54초 실차 주차 내내 차량 뒤 아주 작은 영역만 갱신(fused=1)", "6MT 차량 기어 신호 차이로 후진 중에도 stepSign=0에 갇혀 초기 키프레임 1장 이후 퓨징 스킵", "CN7NPE 6MT CAN(0x6E/0x53/0x5E) + 후방카메라 활성 결합으로 정상 적분 복구, 중립(des==0) 안전 가드 유지", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-05", "Odometry/VavGlRenderer", "resolved", "confirmed", "정지 직전·R<->D 롤링 변속 시 주차선 밀림 및 이중선(고스팅)", "60-tooth ABS 타임아웃 1/t 잔여 속도 꼬리 및 기어 반전 직후 과도 프레임 FBO 덧칠", "ABS 1/t 꼬리 컷(dt/d(1/v)<0.085m) + 0.20km/h 데드존 + 반전 직후 2프레임 FBO 정지 및 depth-only 클리어", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-06", "VehicleProfile/Optics", "pending_vehicle", "confirmed", "주차 후 가로·세로 주차선이 곡선으로 휘어지고 대각선 기울기 발생", "타 차종 초기 광학값과 CN7NPE 실제 후방카메라 왜곡·장착각 불일치", "261221 실차 주차선 6-제약 풀윈도우 피팅으로 Option B 확정(FX 378.24/FY 312.17/K1 0.0486/K2 0.1185/CAM_X -1.03/Z 0.9137/PITCH 23.70/SR 13.2)", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-07", "VavMesh", "pending_vehicle", "confirmed", "BEV 모자이크가 차량 바로 뒤 좁은 영역만 표시", "Fuse/Wedge 메시 샘플링 한계가 CN7NPE 광각 시야보다 좁음", "CN7NPE 전용 Fuse(0.20-3.60m, ±3.80m)·Wedge(0.18-2.80m, ±2.80m) 확장(NIRO_EV/IKPE2 무변경)", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-08", "VavGlRenderer/Shaders", "pending_vehicle", "confirmed", "주차 시작 시 순정 PGS 가이드라인 모양 검은 잔상/절단틈", "PGS 선과 반투명 어두운 드롭섀도가 FBO에 각인되거나 마스킹된 빈 틈이 그대로 노출", "FS_FUSE PGS/드롭섀도(max<0.36, 8-tap gapless) 차단 강화 + FS_VAV_BG 대칭 양쪽 정상 바닥 내부 틈 선택 보간(외곽 번짐 0)", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-09", "VavGlRenderer/Profile", "pending_vehicle", "confirmed", "바닥뷰 차폭·윤거·타이어가 아반떼 N 19인치 공식 제원과 미세 차이", "초기 근사 치수 사용", "공식 19인치 제원(4710x1825x1420, 축거 2720, 윤거 1584/1579, 245/35R19 둥근 4바퀴) + cam_pdw_car_cn7npe 우선 로드 + 64x64 아이콘 바닥뷰 버튼", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-10", "VavGlEngine/Recorder", "resolved", "confirmed", "녹화 중 간헐적 프레임 끊김(intP95 72.7ms, max 254ms) 및 10초 주기 GC 스톨", "동기 glReadPixels 스톨 + 야간 FS_WEDGE 4-tap 분기 + CSV/HUD 문자열 4.3MB 할당 + FramePacer 연쇄 스킵", "2단계 비동기 FBO 리드백, 야간 FS_WEDGE 분기 제거, HUD 2장 더블버퍼, 제로-할당 포매터, FramePacer 벽시계 복구", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-11", "VavVideoRecorder", "resolved", "confirmed", "KitKat SoftAVCEncoder -27 오류로 유효 녹화 클립 폐기", "900kbps SW 비트레이트 과다로 버퍼 오버플로 발생 시 클립 삭제", "SW 비트레이트 550kbps 하향 + muxer.stop() 정상 종료 클립 보존", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-12", "sync-probe.sh/Banner", "resolved", "confirmed", "종료 배너만 보고 USB 분리 시 최신 .mp4 누락", "내부 저장 직후 배너 표시 후 USB 복사·sync가 7~10초 뒤 완료", "sync-probe.sh 2초 폴링 + MP4 최우선 복사·sync + 성공 후 .synced/.usb_sync_done 기록 + 2단계 배너(복사중->분리가능)", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
    ("VAV-13", "Validation", "open", "confirmed", "v0.5.20 실차 장기/다양한 주차장 독립 검증 및 PROV 태그 정식 승격 여부", "Option B 1차 실차 피팅 완료 상태, 주·야간·협폭·경사 독립 데이터 추가 필요", "v0.5.20 실차 녹화 및 cal_override.json 교차 검증 후 canVerified/opticsVerified 정식 승격 결정", "f67f1336-5c2b-453b-a7ca-ceb773b8b97d"),
]

DECISIONS = [
    ("D01", "2026-12-18", "UNKNOWN Fail-Closed 불변 원칙", "미식별 tcc803x 보드는 무조건 UNKNOWN으로 훅/HSCAN 차단, CN7NPE/IKPE2 자동 승격 금지", "타 차종 오동작 및 후방카메라 안전사고 원천 방지"),
    ("D02", "2026-12-19", "Protected.java Option B (최소 예외)", "com.hkmc.system.app.rearcamera만 예외 허용, ECall/telematics/TMUService/PgsService 보호 유지", "안전/비상통화 영역을 건드리지 않고 VAV 후방카메라 훅만 허용"),
    ("D03", "2026-12-21", "Option B 광학 & CN7NPE 전용 메시 확장", "FX 378.2449/FY 312.1740/camX -1.030m/SR 13.2 및 Fuse 3.6m/±3.8m 적용(NIRO_EV/IKPE2 무변경)", "풀윈도우 주차선 직선·평행도 및 광각 시야 커버리지 최적화"),
    ("D04", "2026-12-21", "OEM 스프라이트 미동봉 원칙", "cam_pdw_car_cn7npe -> cam_pdw_car를 차량 APK 리소스에서 런타임 로드(저장소/ZIP 미동봉)", "저작권 준수 및 차량 순정 외관 일치"),
    ("D05", "2026-12-22", "공식 19인치 아반떼 N 제원 & 64x64 아이콘 바닥뷰", "전장 4710/차폭 1825/축거 2720/윤거 1584·1579mm, 245/35R19 둥근 4바퀴, 차체 90% 투명 아이콘 버튼", "실제 차폭·바퀴 위치 시각 정확도 및 직관적 UI"),
]

BUILDS_TESTS = [
    ("BT01", "vav-probe", "0.5.19", "2026-12-18", "scripts/build.ps1 + zipalign + apksigner(API 19 v1)", "PASS (HostTests 9,016 checks, 0 RearCamera stub, DEX 035)"),
    ("BT02", "vav-probe", "0.5.19-optB", "2026-12-21", "scripts/build.ps1 + 261221 offline replay (3 parking sessions)", "PASS (HostTests 9,026+ checks, Option B straight parking lines, 0 PGS imprint)"),
    ("BT03", "vav-probe", "0.5.20", "2026-12-22", "scripts/build.ps1 + package-usb.ps1 + zipalign/apksigner", "PASS (versionCode 520, 245/35R19 & 1825mm floor view, DEX 035, v1 sign)"),
    ("BT04", "hmgapi-2.0-protected", "8d85853a", "2026-12-24", "Protected.java 11 unit checks + DEX disassembly + 9-mod CN7NPE stock dump E2E", "PASS (rearcamera allowed, ECall/TMU/PGS blocked, vav-probe 0.5.20 enabled=True, 100% restore)"),
]


def build():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(str(DB_PATH))
    conn.executescript("""
    PRAGMA journal_mode=DELETE;
    CREATE TABLE sessions (
        id TEXT PRIMARY KEY,
        date_range TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT NOT NULL,
        key_outcomes TEXT NOT NULL
    );
    CREATE TABLE milestones (
        id TEXT PRIMARY KEY,
        date TEXT NOT NULL,
        component TEXT NOT NULL,
        version TEXT NOT NULL,
        description TEXT NOT NULL
    );
    CREATE TABLE issues (
        id TEXT PRIMARY KEY,
        component TEXT NOT NULL,
        status TEXT NOT NULL,
        certainty TEXT NOT NULL,
        symptom TEXT NOT NULL,
        root_cause TEXT NOT NULL,
        improvement TEXT NOT NULL,
        session_id TEXT NOT NULL
    );
    CREATE TABLE decisions (
        id TEXT PRIMARY KEY,
        date TEXT NOT NULL,
        topic TEXT NOT NULL,
        decision TEXT NOT NULL,
        rationale TEXT NOT NULL
    );
    CREATE TABLE builds_tests (
        id TEXT PRIMARY KEY,
        component TEXT NOT NULL,
        version TEXT NOT NULL,
        date TEXT NOT NULL,
        command TEXT NOT NULL,
        verification_result TEXT NOT NULL
    );
    CREATE VIRTUAL TABLE history_fts USING fts5(
        kind, ref_id, title, body, tags
    );
    """)

    conn.executemany("INSERT INTO sessions VALUES (?,?,?,?,?)", SESSIONS)
    conn.executemany("INSERT INTO milestones VALUES (?,?,?,?,?)", MILESTONES)
    conn.executemany("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?)", ISSUES)
    conn.executemany("INSERT INTO decisions VALUES (?,?,?,?,?)", DECISIONS)
    conn.executemany("INSERT INTO builds_tests VALUES (?,?,?,?,?,?)", BUILDS_TESTS)

    fts_rows = []
    for r in SESSIONS:
        fts_rows.append(("session", r[0], r[2], f"{r[1]} | {r[3]} | {r[4]}", "session conversation history"))
    for r in MILESTONES:
        fts_rows.append(("milestone", r[0], f"{r[2]} {r[3]}", f"{r[1]} | {r[4]}", r[2]))
    for r in ISSUES:
        fts_rows.append(("issue", r[0], r[4], f"원인: {r[5]} | 개선: {r[6]}", f"{r[1]} {r[2]} {r[3]}"))
    for r in DECISIONS:
        fts_rows.append(("decision", r[0], r[2], f"{r[3]} | 근거: {r[4]}", "architecture decision"))
    for r in BUILDS_TESTS:
        fts_rows.append(("build_test", r[0], f"{r[1]} {r[2]}", f"{r[4]} -> {r[5]}", r[1]))

    conn.executemany("INSERT INTO history_fts VALUES (?,?,?,?,?)", fts_rows)
    conn.commit()
    conn.close()

    lines = [
        "# CN7NPE Virtual Around View — 개발·대화 이력 요약 (`HISTORY_SUMMARY.md`)",
        "",
        "> 이 문서는 [dev_history.db](./dev_history.db) (SQLite3 + FTS5)에서 자동 생성됩니다. 상세 검색은 `python tools\\query_history.py --search \"<키워드>\"`를 사용하세요.",
        "",
        "## 1. 연관 개발 세션 요약",
        "| 기간 | 세션 ID | 제목 | 핵심 성과 |",
        "|---|---|---|---|",
    ]
    for sid, dr, title, summ, out in SESSIONS:
        lines.append(f"| {dr} | `{sid[:8]}` | **{title}** | {out} |")

    lines += [
        "",
        "## 2. 주요 마일스톤",
        "| 날짜 | 컴포넌트 | 버전 | 내용 |",
        "|---|---|---|---|",
    ]
    for mid, dt, comp, ver, desc in MILESTONES:
        lines.append(f"| {dt} | `{comp}` | `{ver}` | {desc} |")

    lines += [
        "",
        "## 3. 아키텍처·안전 핵심 결정",
        "| ID | 날짜 | 주제 | 결정 | 근거 |",
        "|---|---|---|---|---|",
    ]
    for did, dt, topic, dec, rat in DECISIONS:
        lines.append(f"| {did} | {dt} | {topic} | {dec} | {rat} |")

    lines += [
        "",
        "## 4. 검증된 빌드·테스트 게이트",
        "| 날짜 | 컴포넌트 | 버전 | 검증 결과 |",
        "|---|---|---|---|",
    ]
    for bid, comp, ver, dt, cmd, res in BUILDS_TESTS:
        lines.append(f"| {dt} | `{comp}` | `{ver}` | {res} |")

    with open(MD_PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"Built {DB_PATH} ({DB_PATH.stat().st_size} B) and {MD_PATH} ({len(fts_rows)} FTS rows)")


if __name__ == "__main__":
    build()
