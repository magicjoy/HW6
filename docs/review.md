# Subagent review and acted-on findings

세 서브에이전트가 정확성·보안·배포를 읽기 전용으로 리뷰했습니다.
리뷰 당시 오프라인 테스트는 44개였으며 아래 오류는 추가 재현 테스트 후 수정했습니다.

| 관점 | 검증된 실패 상황 | 반영한 수정 | 회귀 테스트 |
|---|---|---|---|
| 정확성 | 기존 아침 기록의 끼니를 점심으로 바꾸면 아침이 남거나 점심을 덮어씀 | ID 기반 PATCH, 원자적 수정, 대상 끼니 충돌은 409 | test_edit_moves_record_by_identity_without_leaving_old_copy, test_edit_conflict_does_not_overwrite_or_delete_either_record |
| 정확성 | `https://[invalid` 설정이 URL 파싱 예외를 발생 | 설정 검증 실패 시 fallback | test_invalid_url_configuration_falls_back |
| 보안·정확성 | 깊게 중첩된 LLM JSON이 RecursionError 발생 | 파싱 깊이 오류를 fallback으로 처리 | test_deeply_nested_json_falls_back_without_crash |
| 보안 | 비 ASCII CSRF 토큰이 TypeError 발생 | 바이트 비교로 거부하고 403 반환 | test_non_ascii_csrf_is_403_not_server_error |
| 보안 | 새 브라우저로 무제한 AI 요청 가능 | SQLite 전역 시간당 30회 한도, 동시 2개 제한, 한도 초과 fallback | test_global_llm_budget_survives_restart_and_new_browser |
| 배포 | 기존 컨테이너 stop 후 rename 실패하면 기존 서비스가 중지 상태로 남음 | 첫 변경 전 복구 trap 설치, 단계별 기존 컨테이너 복구 | test_rename_failure_restarts_old_container_without_deleting_it |

앱 수정: `ba7caeb`(실패 테스트) → `abfb2d1`(수정).
배포 수정: `f7a5710`(실패 테스트) → `74b993b`(수정).

배포 장애 회귀 테스트는 가짜 Docker CLI를 사용해 실제 셸 스크립트를 실행했습니다.
실제 원격 SSH 호스트에서의 자동 롤백은 아직 미검증입니다. 별도로 실제 로컬 Docker 이미지
빌드·실행과 컨테이너 교체 후 데이터 유지를 검증했습니다.

## Windows PC 배포 및 Responses 추가 리뷰
- PowerShell 5.1에서 Docker inspect 템플릿의 따옴표가 변형되는 문제는 JSON inspect와
  ConvertFrom-Json으로 수정했습니다. 상대 .env 경로도 Resolve-Path로 확정합니다.
  e6e299e (RED) → cf6fc62 (GREEN).
- 배포 워크플로는 Windows 기본 PowerShell을 사용해 별도 pwsh 설치가 필요하지 않습니다.
- ChatKHU Responses envelope의 실패·미완료·거부·빈 텍스트 처리를 재검토했습니다.
- 빈 셸 키가 .env 키를 무효화하지 못하는 문제를 재현·수정했습니다.
  610d2a3 (RED) → 9c821a8 (GREEN).

## 이미지 아티팩트 전달 리뷰
업로드·다운로드 이름과 tar 경로, 같은 workflow의 다운로드 권한, 기존 서비스 중지 전
revision 검증을 확인했습니다. 전체 작업 재실행 시 같은 이름의 아티팩트와 충돌할 수 있어
단일 build job의 업로드에 overwrite=true를 추가했습니다. 실제 충돌 재현은 하지 않았습니다.

## 사용자 메뉴 카탈로그 리뷰
- 정확성·보안 리뷰에서 중복 통합과 식사 저장·수정·제외 변경 사이의 경쟁 조건을 재현했습니다.
  메뉴 ID 검증 직후 통합이 원본 ID를 지우면 삭제된 ID가 기록에 남을 수 있었습니다.
  같은 브라우저의 모든 API 요청을 같은 owner lock으로 보호하고 teardown에서 해제해,
  조회 snapshot과 쓰기·통합이 일관된 상태를 보도록 수정했습니다.
- RED 6f1fc23: save/edit/exclude 동시 요청 3개, 조회 snapshot 1개, 미리보기 쿠키 1개가 실패했습니다.
  수정 후 사용자 메뉴 테스트 28개 및 전체 105개가 통과했습니다. 정확성·보안 리뷰어도 28개를 재실행했습니다.
- 배포 리뷰에서 기존 SQLite 데이터 유지와 새 테이블 생성, Docker 소스 포함, CI의 오프라인 실행을 확인했습니다.
  100개 × 60자 한글 메뉴 JSON 내보내기/가져오기 경계도 검증했습니다.
- 별도 포트만으로 쿠키가 분리되지 않는 점을 반영해 미리보기의 SESSION_COOKIE_NAME을 분리했습니다.
- 현재 단일 프로세스 Waitress 구성 기준으로 추가 차단 사항은 발견되지 않았습니다.

## Windows 배포 이미지 보관 리뷰
정확성·보안·배포 리뷰에서 현재/직전 ID 보존, 동일 커밋 재실행, 저장소·source 라벨·SHA 태그
검증과 다른 컨테이너 참조 보호를 확인했습니다. force/prune이나 볼륨·캐시 삭제는 없습니다.
초기 배포·직전 버전 불명·상태 파일 손상 시 삭제 보류, 정리 오류 시 정상 서비스 유지도 검증했습니다.
Windows 배포 테스트 21개가 통과했고 배포 리뷰어는 Windows PowerShell 5.1에서 8개 시나리오를
추가 실행했습니다. 수정이 필요한 추가 지적은 없었습니다. 실제 Docker 이미지 삭제는 실행하지 않았습니다.

## LLM 다양성 점수 리뷰
정확성·보안·배포 리뷰에서 점수의 엄격한 정수/범위 검증, API의 점수 보존, 내림차순 표시,
브라우저별 이력과 시간 순서, 실패 시 규칙 점수 복구 및 UI 출처 구분을 확인했습니다.
관련 64개 테스트를 리뷰어가 재실행했으며 추가 기능 결함은 발견하지 못했습니다.
배포 리뷰의 문서 표현 지적(LLM에 기존 계산 점수를 보내는 것으로 읽히던 문구)은 실제
메뉴 속성·이력 기반 점수 계약으로 수정하고 상세 계획을 추가했습니다.
