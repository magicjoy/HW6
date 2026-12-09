# 오늘 뭐 먹지

실제로 먹은 식사와 배달 불가 메뉴를 기억하는 아침·점심·저녁 추천기.

## 주요 기능
- 아침·점심·저녁별 메뉴 3개 추천, 다른 후보 보기
- 실제 먹은 메뉴 기록·수정·삭제 (추천만으로는 기록되지 않음)
- 배달할 곳이 없는 메뉴를 지속적으로 제외하고 해제
- 앞선 끼니의 주식·조리법·주재료, 채소 포함 여부와 최근 7일 기록 반영
- LLM 선택·설명, 후보 검증, 오류 시 규칙 기반 fallback
- 브라우저별 기록 분리, CSRF 보호, SQLite 영구 저장

등록된 32개 대표 메뉴로 시작합니다. 식당·배달앱을 조회하지 않으며, 영양성분·섭취량·
알레르기를 판단하지 않습니다. 기록은 브라우저 쿠키와 연결되므로 쿠키 삭제 시
기존 기록에 접근할 수 없습니다. 계정 복구나 기기 간 동기화는 제공하지 않습니다.

## Windows에서 실행
Python 3.13 기준. 프로젝트 루트 PowerShell에서:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe run.py
```

[http://127.0.0.1:8000](http://127.0.0.1:8000)으로 접속합니다. `Ctrl+C`로 종료합니다.
Waitress로 실행하며 기본 주소는 로컬 접속 전용입니다. Linux/macOS는 `.venv/bin/python`을 사용하세요.
로컬 데이터는 `data/`에 저장됩니다. 이 폴더를 보존해야 기록과 브라우저 식별 키가 유지됩니다.

## 테스트
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

자동 테스트는 소켓 연결을 차단합니다. API 키 없이 실행되며 실제 LLM을 호출하지 않습니다.
배포 장애 테스트는 가짜 Docker 명령으로 셸 스크립트를 실행합니다. Windows에서는 Git Bash가
필요하며, Bash가 없으면 이 4개 테스트는 건너뜁니다. CI Ubuntu에서는 모두 실행됩니다.

## Docker 실행
Docker Desktop의 Linux 엔진을 켜고:

```powershell
docker compose up -d --build
docker compose logs --tail 30
```

같은 로컬 주소로 접속합니다. Python으로 앱을 이미 실행 중이면 먼저 종료해 포트 충돌을 피하세요.
`docker compose down`으로 중지할 수 있습니다. `docker compose down -v`는 데이터 볼륨까지
삭제하므로 데이터 보존 시 사용하지 마세요. 재배포는 다시 `docker compose up -d --build`입니다.

## AI 설정 (나중에 연결 가능)
설정이 없으면 규칙 기반 추천이 동작합니다. 실제 AI 호출 여부는 화면의 배지와 서비스 상태에서 확인합니다.

| 환경변수 | 의미 |
|---|---|
| `FACTCHAT_API_KEY` | ChatKHU API 키. 코드·로그에 기록하지 마세요. |
| `LLM_BASE_URL` | 기본 `https://factchat-cloud.mindlogic.ai/v1/gateway`. 앱이 `/responses`를 붙여 호출 |
| `LLM_MODEL` | 기본 `gpt-5.6-luna`. 실제 호출·메뉴 추천 검증 완료 |
| `LLM_HOURLY_BUDGET` | 서버 전체 시간당 최대 호출 수. 기본 30, SQLite에 지속 저장 |
| `COOKIE_SECURE` | HTTPS 배포 시 `1`, 로컬 HTTP는 `0` |

`.env.example`을 프로젝트 루트의 `.env`로 복사하고 `FACTCHAT_API_KEY`만 채운 뒤 다시 시작하면 됩니다.
로컬 Python과 Docker Compose는 `.env`의 LLM 연결 설정을 사용하며, 파일의 값이 이전 셸 환경변수보다
우선합니다. `.env`의 `FACTCHAT_API_KEY`를 비우면 AI 호출을 중지합니다. 키는 따옴표 없이 입력하세요.
`.env`가 없는 컨테이너에서는 주입된 환경변수를 사용합니다. 키 변경 후 앱 또는 컨테이너를 재생성해야 합니다.
기타 런타임 변수는 셸 환경변수나 Compose로 설정합니다. 비밀정보가 있는 `.env`는 Git과
이미지에서 제외됩니다. 주소·모델은 HW1 자료를 기준으로 설정했습니다.

LLM은 점수 기반 상위 9개 후보 안에서 최대 3개를 선택합니다. 서버가 후보 ID·중복·이유 형식을
검증하며, 비 JSON 응답은 한 번만 재시도합니다. 호출 실패·잘못된 출력·호출 한도 초과 시
점수 기반 추천과 규칙 설명으로 대체합니다. 동시 LLM 요청은 프로세스당 최대 2개입니다.

## 추천 규칙
1. 제외 메뉴와 선택 날짜에 실제 먹은 동일 메뉴는 제거합니다.
2. 기본 50점. 아침 적합 메뉴는 아침에 +12, 그 외 -10입니다.
3. 같은 날 앞선 끼니마다 주식 반복 -12, 조리법 반복 -10, 주재료 반복 -8입니다.
4. 앞선 끼니에 채소가 없고 후보에 포함되면 +14입니다.
5. 이전 7일 같은 메뉴는 기록당 -5입니다. 미래 날짜·이후 끼니는 점수에 영향을 주지 않습니다.
6. 동점은 ID순이며 ‘다른 메뉴’는 상위 9개 후보 순서를 회전합니다.
7. 후보가 없으면 조건을 자동 완화하지 않습니다. 제외 목록을 확인하도록 안내합니다.

다양성 점수는 영양 점수나 백분율이 아닙니다. 메뉴 속성은 대표 조리법 기준입니다.

## GitHub-hosted CI/CD
저장소: [magicjoy/HW6](https://github.com/magicjoy/HW6)

기능 브랜치·PR에서 오프라인 테스트를 실행합니다. main에서는 테스트 통과 후
커밋 SHA 태그로 Docker 이미지를 빌드하고 Actions 아티팩트로 전달합니다. 테스트는 GitHub-hosted Ubuntu·Windows에서 실행하고,
main의 배포 작업만 Windows PC의 저장소 전용 self-hosted runner에서 실행합니다.
`test` 실패 시 `build`·`deploy`는 실행되지 않습니다. 배포 상태와 커밋은 `/health`로 확인합니다.
새 컨테이너의 상태·버전 검증에 실패하면 이전 컨테이너를 다시 시작합니다.

PC와 Docker Desktop, 배포 runner가 켜져 있어야 자동 배포됩니다. 앱은 PC의
`http://127.0.0.1:8000`에서 실행합니다. 설정 방법은 [docs/deployment.md](docs/deployment.md)를 참고하세요.

## 과제 증거와 진행 상태
- [구현 전 계획](docs/plan.md), [에이전트 규칙](AGENTS.md)
- [TDD·검증 기록](docs/evidence.md), [서브에이전트 리뷰와 수정](docs/review.md)
- [제출 체크리스트](docs/submission.md)

`test:` 다음 대응 `feat:`/`fix:` 커밋이 오도록 기록했습니다. PR은 **Create a merge commit**으로
병합해 이 순서를 보존하세요. 실제 LLM 호출과 메뉴 추천은 확인했습니다.
자동 배포 성공·차단 실행은 별도로 확인해야 하며 로컬 테스트 결과로 대체하지 않습니다.

이미지 전달에는 PC의 레지스트리 로그인이 필요하지 않습니다. 전달받은 이미지의 revision이
배포 커밋과 일치하는지 기존 컨테이너 중지 전에 검증합니다.
