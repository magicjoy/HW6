# 제출 체크리스트

과제 가이드: 2026-12-09 23:59:59까지 e-campus, `학번_이름_HW6.zip`.

## 저장소
- [x] README, AGENTS.md, 구현 전 계획
- [x] 오프라인 테스트, test → feat/fix 커밋 이력
- [x] LLM 응답 검증과 fallback
- [x] Docker, 테스트 게이트와 자동 배포 설정
- [x] 서브에이전트 리뷰와 테스트 우선 수정 기록
- [ ] 실제 LLM 호출 확인
- [ ] GitHub 업로드, PR checks 통과, merge commit으로 병합
- [ ] 원격 자동 배포, 상태·버전 확인, 데이터 유지

## ZIP에 넣을 자료
- [ ] links.txt: GitHub 저장소, 병합된 PR, 실패/성공 Actions 실행 링크
- [ ] screenshots/01_blocked_run.png: test 실패, build/deploy skipped
- [ ] screenshots/02_successful_run.png: test/build/deploy 성공
- [ ] screenshots/03_running_service.png: 실행 중인 메뉴 추천·기록 화면
- [ ] report.pdf: 2페이지, 규칙–테스트 표 / LLM fallback / 리뷰 지적과 수정

보고서 1페이지에는 서비스 문제·해결·규칙과 테스트, 2페이지에는 LLM 계약·fallback과
리뷰 수정 및 배포 증거를 배치합니다. docs/evidence.md의 실제 결과만 인용하세요.
키·쿠키·실제 DB·.env·로그·가상환경은 제출 ZIP에 포함하지 않습니다.
