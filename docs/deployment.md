# Windows PC Docker 자동 배포

사용자가 이 PC의 Docker Desktop을 배포 대상으로 선택하고, 공개 저장소 magicjoy/HW6의
배포 전용 self-hosted runner 등록을 명시적으로 승인했습니다. Windows 서비스는 설치하지 않습니다.

## 구조
- 테스트: GitHub-hosted ubuntu-latest / windows-latest에서 오프라인 pytest.
- 빌드: 모든 테스트 통과 후 GitHub-hosted runner가 SHA 태그 이미지를 빌드하고 Actions 아티팩트에 업로드.
- 배포: main push에서만 이 PC의 hw6-deploy 라벨 runner가 아티팩트 다운로드·docker load 및 컨테이너 교체.
- 기능 브랜치와 PR에서는 PC 배포 job이 실행되지 않습니다. 외부 PR의 워크플로 변경은 승인 전에 검토해야 합니다.
- Windows 배포 셸에는 프로세스 한정 RemoteSigned를 적용합니다. 시스템·사용자 실행 정책은 변경하지 않습니다.

## 실행 조건
1. 이 PC와 Docker Desktop Linux 엔진을 켭니다.
2. 프로젝트 루트에서 `.\.runner\run.cmd`를 실행합니다. 이 프로세스를 종료하면 runner는 offline입니다.
3. 프로젝트 루트 .env에 실제 API 키를 넣습니다. 키는 GitHub에도 이미지에도 올리지 않습니다.
4. main에 PR을 merge commit으로 병합하면 test → build → deploy가 실행됩니다.

기본 runtime 파일은 C:\Users\user\Desktop\HW6\.env입니다. 다른 경로이면 저장소 Actions
Variable `RUNTIME_ENV_FILE`을 지정합니다. 데이터는 Docker 볼륨 `hw6-meal-data`에 저장합니다.
Python 직접 실행용 data 폴더와 Docker 볼륨은 별개입니다. 두 앱은 8000 포트를 동시에 사용할 수 없습니다.

## 서비스
앱 주소는 http://127.0.0.1:8000 입니다. 로컬 접속 전용이며 인터넷에 공개하지 않습니다.
`docker logs --tail 30 hw6-meals`, `docker stop hw6-meals`, `docker start hw6-meals`로 관리합니다.
컨테이너 삭제 후 재생성해도 볼륨을 지우지 않으면 기록과 식별 키는 유지됩니다.

## 상태 확인과 복구
배포 job은 /health의 status=ok와 새 커밋 version을 확인합니다. 실패 시 기존 컨테이너를
다시 시작합니다. stop·rename·run·health 각각의 실패에 대해 단계별 복구를 테스트했습니다.
초기 배포 실패는 이전 버전이 없으므로 실패를 보고합니다. 검증된 신버전의 백업 컨테이너 정리만
실패했을 때는 정상 신버전을 제거하지 않습니다.

## 제출용 시연
1. 정상 배포·버전·저장 데이터를 확인합니다.
2. main의 시연용 테스트 assertion을 의도적으로 실패시켜 test 실패 및 build/deploy skipped를 캡처합니다.
3. 기존 서비스가 이전 버전으로 계속 실행됨을 확인합니다.
4. 시연 커밋을 revert하고 다시 test/build/deploy 성공과 새 version을 확인합니다.
5. 식사·제외 데이터가 유지되는지 확인합니다. 깨진 테스트를 최종 상태로 남기지 않습니다.

scripts/deploy.sh는 Linux SSH 호스트용 대안으로 보존하며 현재 PC 배포에는 사용하지 않습니다.

이미지 전달에는 PC의 레지스트리 로그인이 필요하지 않습니다. 전달받은 이미지의 revision이
배포 커밋과 일치하는지 기존 컨테이너 중지 전에 검증합니다.

## Windows 배포 이미지 자동 정리
새 앱의 health/version 검증과 이전 백업 컨테이너 제거가 끝난 뒤에만 실행합니다.
현재 이미지와 직전 실제 배포 이미지는 이미지 ID로 보호합니다. 보관 ID는 runtime `.env` 옆
`data/retained-images.json`에 저장해 같은 커밋을 재배포해도 직전의 다른 버전을 보존합니다.
직전 버전을 확정할 수 없는 최초 배포·기존 배포의 첫 재실행에서는 삭제를 보류합니다.

삭제 대상은 배포에 사용한 동일 저장소의 40자리 커밋 SHA 태그이며, 이미지의 source 라벨이
`https://github.com/magicjoy/HW6`인 것만 포함합니다. 다른 프로젝트 태그, review/latest 등
비 SHA 태그, 실행 중이거나 중지된 컨테이너에서 사용하는 이미지는 정리하지 않습니다.
따라서 다른 컨테이너가 사용하는 구버전이나 수동 태그는 2개 제한보다 더 남을 수 있습니다.
삭제 시에는 해당 HW6 태그만 `docker image rm`으로 제거하며 `--force`나 전역 prune은 사용하지 않습니다.

배포 실패·롤백 중에는 이미지 정리를 실행하지 않습니다. 정리 자체가 실패하면 경고를 남기고
정상 신버전을 유지하며 배포 성공으로 처리합니다. 다음 성공 배포 때 다시 정리합니다.
데이터 볼륨, 빌드 캐시와 GitHub 아티팩트 보존 정책은 변경하지 않습니다.
이 정책은 현재 PC 배포용 `scripts/deploy-windows.ps1`에 적용되며 Linux 대안 스크립트는 그대로입니다.
