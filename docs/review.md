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
