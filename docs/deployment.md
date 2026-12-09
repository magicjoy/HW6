# GitHub-hosted runner 배포 준비

## 현재 상태
앱과 Docker 이미지는 로컬 검증됨. 원격 호스팅은 미선정이며 SSH 배포 구성은 준비 상태입니다.
아래 설정은 Linux Docker 호스트를 선택할 때 사용합니다. 다른 플랫폼을 선택하면 배포 단계를
그 플랫폼에 맞춰 수정하고 테스트 게이트·데이터 유지·상태 검증을 그대로 유지해야 합니다.

## 서버 준비
Docker Engine, bash, flock이 있는 Linux 서버와 SSH 접속이 필요합니다.
배포 전용 사용자가 docker 명령을 실행할 수 있어야 합니다. 배포 디렉터리는 `$HOME/hw6`이며
서비스는 서버의 8000 포트에서 실행됩니다. 공개 운영 시 HTTPS 프록시와 접근 정책을 설정하세요.
GitHub-hosted runner가 SSH 포트에 접근할 수 있어야 합니다.

GitHub 저장소 Settings → Secrets and variables → Actions:

| 종류 | 이름 | 값 |
|---|---|---|
| Secret | DEPLOY_HOST | 서버 호스트/IP |
| Secret | DEPLOY_USER | SSH 사용자 |
| Secret | DEPLOY_SSH_KEY | 배포용 개인 키 |
| Secret | DEPLOY_KNOWN_HOSTS | 서버 콘솔 등 독립 경로로 확인한 SSH 호스트 키 |
| Secret | FACTCHAT_API_KEY | 나중에 설정 가능. 실제 AI 검증에는 필요 |
| Variable | DEPLOY_PORT | SSH 포트, 기본 22 |
| Variable | LLM_BASE_URL | 실제 ChatKHU API 기본 주소 |
| Variable | LLM_MODEL | 실제 모델 ID |
| Variable | COOKIE_SECURE | HTTPS이면 1, HTTP 데모이면 0 |

production Environment에 승인 규칙을 추가하면 자동 배포 전 사람이 승인해야 합니다.
과제에서 자동 배포를 시연할 때는 의도한 설정인지 확인하세요.

## 동작과 비밀정보
CI 테스트에는 API 키를 주입하지 않습니다. 빌드는 GitHub 제공 GITHUB_TOKEN으로 GHCR에
로그인합니다. 배포 job은 일시적인 패키지 읽기 토큰으로 서버의 GHCR 인증을 갱신합니다.
API 키는 deploy 단계에서만 서버의 권한 600인 `.env`에 전달하고 이미지에 넣지 않습니다.
브라우저 서명 키는 데이터 볼륨 안에서 자동 생성하므로 재배포 때 보존됩니다.

## 재배포와 복구
- 커밋별 새 이미지를 먼저 pull합니다. pull 실패 시 기존 서비스는 계속 실행합니다.
- 기존 컨테이너를 중지·백업하고 같은 `hw6-meal-data` 볼륨으로 새 컨테이너를 시작합니다.
- `/health`의 status와 version이 기대한 커밋과 일치해야 성공입니다.
- stop/rename/run/health 단계 실패 시 단계에 맞게 이전 컨테이너를 복구합니다.
- 초기 배포 실패에는 이전 이미지가 없으므로 실패를 명확히 보고합니다.
- 현재 스키마는 추가 생성 방식입니다. 미래의 파괴적인 DB migration은 별도 백업·복구 설계가 필요합니다.

## 제출용 배포 게이트 시연
1. 정상 서비스를 먼저 배포하고 상태·버전·식사 기록을 확인합니다.
2. 시연용 커밋으로 핵심 테스트 assertion 하나를 의도적으로 깨뜨립니다.
3. main의 실패 실행에서 test 실패, build/deploy skipped를 캡처합니다.
4. 서버가 이전 버전으로 계속 실행됨을 확인합니다.
5. 시연 커밋을 revert하고 다시 푸시해 test/build/deploy 성공을 캡처합니다.
6. 새 버전과 기존 기록 유지를 확인합니다. 최종 브랜치에는 깨진 테스트를 남기지 않습니다.

미완료 시연을 완료로 작성하거나 로컬 실패 화면을 GitHub 배포 차단 증거로 제출하지 마세요.
