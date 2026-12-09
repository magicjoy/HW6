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
