# 실제 실행한 검증 기록

검증일: 2026-12-09, Asia/Seoul. 아래 결과를 GitHub 원격 실행 결과와 혼동하지 않습니다.

## TDD
| 대상 | RED | GREEN |
|---|---|---|
| 제외 목록·당일 반복 방지 | 3 failed, 1 passed; 829b060 | 4 passed; e3694fe |
| 다양성 점수·시간 순서 | 5 failed, 7 passed; 65831c3 | 12 passed; 7e06c81 |
| LLM 계약·재시도·fallback | 13 failed, 1 passed (LLM tests); f5cb8ad | 전체 26 passed; 02536d0 |
| 기록·제외 저장·사용자 분리·API | 18 failed (web tests); feec43b | 전체 44 passed; d2cc95c |
| 리뷰의 앱 오류 재현 | 8 failed, 44 passed; ba7caeb | 52 passed; abfb2d1 |
| 배포 rename 실패 복구 | 1 failed, 3 passed (deploy tests); f7a5710 | 전체 56 passed; 74b993b |

프로젝트 `.venv`에 requirements-dev.txt를 설치하고 전체 테스트 실행: **56 passed**.
서브프로세스가 필요한 Git Bash 테스트는 Windows 샌드박스 밖 로컬 권한으로 실행했습니다.
네트워크 테스트는 자동 fixture에서 소켓 연결을 금지합니다.

## 실제 브라우저
- 추천 메뉴 카드와 아침·점심·저녁 선택 확인.
- 점심 설렁탕 ‘먹었어요’ 기록 후 저녁 추천의 채소 포함 +14점 반영 확인.
- 비빔밥 배달 불가 제외 → 후보 감소·제외 목록 표시 → 해제 확인.
- 직접 메뉴 검색에서 ‘샐러드’ 검색·저녁 기록 저장 확인.
- 식사 기록 화면에 날짜·끼니별 기록 표시 확인.
- 리뷰 수정 후 기존 점심 기록을 아침으로 이동: 아침에만 남고 점심은 비어 있음을 실제 UI에서 확인.

## Docker
- `docker build --build-arg APP_VERSION=review-check -t hw6-meals:review .` 성공.
- 읽기 전용 파일시스템·비 root 사용자·전용 볼륨으로 컨테이너 실행, health healthy 확인.
- 식사 1개·제외 메뉴 1개 저장 후 컨테이너 삭제·재생성, 동일 쿠키로 데이터 유지 확인.
- `/health`: status=ok, version=review-check. 후보에서 먹은/제외 메뉴가 빠지는지 HTTP로 확인.
- `docker compose config --quiet`, `bash -n scripts/deploy.sh` 통과.

## ChatKHU 실제 호출
- HW1의 `/v1/gateway` + `/responses`, `gpt-5.6-luna`로 짧은 응답 OK 확인.
- 실제 메뉴 추천도 mode=llm, calls=1, failures=0, discarded=0, fallbacks=0 확인.
- 비빔밥·닭죽·카레라이스 3개와 한국어 이유가 검증을 통과했습니다.
- 사용자 파일의 gpt-6.0-luna는 404여서 키를 보존하고 모델만 강의 값으로 수정했습니다.
- 연결 코드: 4b415b7 (RED) → b691222 (GREEN).
- 명시적 빈 셸 키가 .env보다 우선하도록 리뷰 수정: 610d2a3 → 9c821a8.

## GitHub 진행
- 기능 브랜치의 최초 실제 CI 테스트 성공: https://github.com/magicjoy/HW6/actions/runs/48229514809
- 초안 PR: https://github.com/magicjoy/HW6/pull/1
- PC Docker 배포를 선택하여 Windows 전용 runner 등록을 사용자 명시적 승인 후 완료했습니다.
- 이후 Windows 배포·Responses 수정의 전체 테스트는 71개까지 통과했고 빈 키 회귀 테스트도 추가했습니다.
- 실제 main 자동 배포 및 실패 게이트 시연 결과는 실행 후 추가합니다.

## 배포 게이트 및 API 키 우선순위 수정
- 정상 main 배포: https://github.com/magicjoy/HW6/actions/runs/48233308584
- 의도적 테스트 실패: https://github.com/magicjoy/HW6/actions/runs/48234442397
  - Ubuntu 테스트 failure, Windows 테스트 cancelled, build/deploy skipped 확인.
  - 시연용 실패 테스트는 a2417e7에서 제거했습니다.
- 키 값을 출력하지 않고 비교한 결과, 셸 키와 프로젝트 `.env` 키가 달랐습니다.
  - 기존 로컬 Python은 셸 우선이어서 이전 키가 선택됐고, 실행 중 Docker는 `.env` 키와 일치했습니다.
  - `.env`의 LLM 설정을 우선하고 빈 파일 키는 호출을 중지하도록 변경했습니다.
  - Compose도 LLM 설정을 셸 보간 대신 `.env`의 `env_file`로 전달합니다.
- RED 28a6f4e: 관련 테스트 4 failed, 48 passed 확인 후 수정.
- 수정 후 전체 오프라인 테스트: 77 passed. 실제 Compose 설정 해석과 Authorization 헤더 검증 포함.
- 새 `.env` 키를 전송 직전에 대조하는 수동 검증에서 아침·점심·저녁·반복 추천·기록 반영·제외 반영
  6개 흐름이 모두 mode=llm, reason=ok, failures=0으로 응답했습니다. 이전 키로는 검증 요청을 보내지 않았습니다.
- 실제 API 검증은 CI와 분리했으며, 키나 실제 응답 원문은 커밋하지 않았습니다.

## 사용자 메뉴 기능 (로컬 작업)
- 브랜치 `codex/custom-menu-catalog`; 사용자 요청에 따라 GitHub push/PR/merge/배포는 수행하지 않습니다.
- 0e2e1d3 (RED): 22 failed, 1 passed → 55fbf17 (GREEN): 전체 100 passed.
- 6f1fc23 (리뷰 RED): 5 failed, 23 passed → 수정 후 전체 105 passed.
- 별도 8001 미리보기에서 실제 ChatKHU로 새우 볶음밥 추가 UI를 확인했습니다.
- 독립 브라우저 쿠키를 사용하는 HTTP 검증에서 떡국·떡볶이·냉면·새우 볶음밥·라면을 추가하고,
  5번째 성공 직후 추가 AI 정리 1회가 status=done인 것을 확인했습니다.
- 철제 자동차 타이어는 AI가 거절했고, 공백을 바꾸어 재입력한 요청은 캐시로 차단됐습니다.
  기본 메뉴 중복과 캐시 거절 모두 호출 수 증가 0회, 위 검증의 총 AI 요청 7회입니다.
- JSON 내보내기에 추가 메뉴 이름 5개만 포함되고 거절 캐시가 없는 것을 확인했습니다.
- 브라우저 UI에서 위 JSON 파일을 다른 쿠키의 브라우저 상태로 가져와 추가 5개·중복 0개·거절 0개를 확인했습니다.
  전체 목록은 37개, 새로고침 후에도 추가 메뉴 5개 유지, 이름 검색 및 기존 이름 중복 안내도 확인했습니다.
  실제 다운로드 파일은 my-menus.json, 검증 화면은 output/custom-menus/catalog.jpg에 저장했습니다.

## Windows 이미지 보관 정책 (로컬 작업)
- 브랜치 `codex/deploy-image-retention`; GitHub push/merge/배포는 사용자가 진행합니다.
- RED 9892707: 배포 테스트 4 failed, 13 passed. 이미지 정리 미실행과 정리 오류 처리를 재현했습니다.
- 구현 후 Windows 배포 모의 테스트 21 passed, 전체 오프라인 테스트 117 passed.
- 실제 배포 셸인 Windows PowerShell 5.1에서도 동일한 배포 테스트 21 passed.
- 현재/직전 ID 보관, 구버전 태그 정리 순서, 다른 프로젝트·컨테이너·비 SHA 태그 보호,
  실패 배포 시 미삭제, 동일 커밋 재실행, 보관 정보 없음/손상, 정리 실패 시 배포 성공을 검증했습니다.
- 실제 Docker와 GitHub 배포에는 변경을 적용하지 않았습니다. 모든 삭제 검증은 가짜 Docker로 수행했습니다.

## LLM 다양성 점수
- 사용자 요청으로 기본 50점 가감 점수를 AI 모드의 표시 점수로 사용하던 구조를 변경했습니다.
  기존 규칙은 안전한 후보 압축과 AI 실패 시 대체 점수에 유지합니다.
- RED 4dce8ae: 관련 테스트 13 failed, 51 passed. AI 점수가 API의 규칙 점수로 덮이는 현상,
  잘못된/누락된 점수 수락, 속성·이력 전달 및 출처 구분 부재를 고정했습니다.
- 구현 후 관련 64 passed, 전체 오프라인 129 passed. 점수 bool/실수/문자열/범위 이탈/누락,
  점수 내림차순, 앞선 식사와 최근 기록 전달, 다른 브라우저·나중 끼니 제외를 검증했습니다.
- 새 `.env` 키와 요청 키의 일치를 확인하는 수동 검증에서 ChatKHU 실제 점심 응답은
  비빔밥 90·보쌈 87·카레라이스 84점, 점심 비빔밥 기록 후 저녁 응답은
  보쌈 88·짬뽕 82·토마토 파스타 68점이었습니다. 두 요청 모두 mode=llm,
  calls=1, failures=0, discarded=0, fallbacks=0이었습니다.
- 사용자 명시적 요청에 따라 이번 변경은 main에서 TDD 커밋 후 GitHub push를 진행합니다.
