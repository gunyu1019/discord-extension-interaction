# 문서에 넣을 사진

아래 표에 있는 이름으로 이 폴더에 파일을 넣고 문서를 다시 빌드하면, 문서의 점선 상자가 사진으로 바뀝니다. 문서의 글은 고치지 않아도 됩니다.

- **파일 이름:** `buttons-light.png`는 한국어와 영어 문서에 모두 나옵니다. 한국어 문서에만 다른 사진을 쓰려면 `buttons-light.ko.png`를 함께 넣습니다. 확장자는 `.png`, `.jpg`, `.gif`, `.webp`를 쓸 수 있습니다.
- **찍는 방법:** 필요한 부분만 잘라서 찍고, 디스코드의 밝은 화면과 어두운 화면 중 하나로 통일합니다.
- **가릴 것:** 토큰, 다른 사람의 이름과 프로필 사진, 운영 중인 서버의 이름이 보이지 않게 합니다.
- **빈 자리 숨기기:** 사진을 다 넣기 전에 문서를 공개한다면 `docs/source/conf.py`에서 `photo_spaces = False`로 바꿉니다. 사진이 없는 자리는 문서에 나오지 않습니다.

자리를 새로 만들려면 문서에 다음과 같이 적습니다.

```rst
.. photo:: 파일-이름

   What the photo shows
```

## 사진 목록

### 개발 환경 설정하기 (`tutorial_setup`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `setup-new-application` | 새 애플리케이션 생성 화면 | Developer Portal에서 **New Application**을 누른 직후 |
| `setup-installation` | **Installation** 페이지의 설정 예시 | 설치 링크와 **Guild Install**의 스코프, 권한이 함께 보이게 |
| `setup-add-to-server` | 설치 링크로 연결되는 화면 | 봇을 초대할 서버를 고르는 단계 |
| `setup-reset-token` | **Bot** 페이지의 **Reset Token** | **버튼을 누르기 전에** 찍습니다. 토큰이 보이면 안 됩니다 |

### 명령어 생성하기 (`tutorial_first_command`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `first-command-list` | 명령어 목록에 표시된 `/hello` | 입력창에 `/hello`를 적고 목록이 열린 상태 |
| `first-command-answer` | 봇의 응답 메시지 | 명령어를 사용한 뒤의 메시지 하나 |

### 명령어에 응답하기 (`tutorial_responses`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `responses-hidden` | `hidden=True`로 전송한 응답 | `/fortune`의 답. 메시지 아래에 나오는, 본인에게만 보인다는 안내까지 |
| `responses-no-response` | 3초 이내에 응답하지 않은 경우 표시되는 메시지 | `ctx.defer()`를 지운 `/lunch`를 사용 |
| `responses-thinking` | 응답을 지연한 상태 | `/lunch`를 사용하고 5초 안에 |

### 옵션 추가하기 (`tutorial_options`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `options-roll` | 허용되지 않는 값을 입력한 `sides` 옵션 | `/roll`의 `sides`에 1을 넣고 Enter를 누른 상태 |
| `options-choices` | `size` 옵션의 선택지 | `/coffee`에서 `size` 목록이 열린 상태 |

### 버튼 사용하기 (`tutorial_buttons`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `buttons-light` | `/light` 명령어로 전송된 메시지 | `/light`를 사용한 뒤의 메시지 |
| `buttons-styles` | 버튼의 다섯 가지 스타일(표의 순서와 동일) | 아래의 "버튼 스타일 사진용 코드"를 사용 |

### 선택 메뉴 사용하기 (`tutorial_select_menus`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `select-menus-praise` | `/praise`의 선택 메뉴 | 멤버 목록이 열린 상태. 다른 사람의 이름은 가립니다 |
| `select-menus-order` | `/order`의 선택 메뉴 | 음료 목록이 열린 상태 |

### 모달 사용하기 (`tutorial_modals`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `modals-feedback` | `/feedback`의 모달 | 모달을 연 직후, 입력하기 전 |

### 명령어 사용 제한하기 (`tutorial_permissions`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `permissions-role` | 역할 권한의 **메시지 관리** 항목 | 서버 설정 > 역할 > 봇의 역할 > 권한 |

### 오류 처리하기 (`tutorial_errors`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `errors-answer` | 사용자에게 표시되는 오류 안내 메시지 | 리스너를 추가한 뒤 `/divide`의 `b`에 0을 입력 |

### 명령어 (`guide_commands`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `commands-user-menu` | 사용자의 **앱** 메뉴에 표시된 **손 흔들기** | 사용자를 오른쪽 버튼으로 누르고 **앱** 메뉴를 연 상태 |
| `commands-subcommands` | `/note`의 하위 명령어 | 입력창에 `/note`를 적고 목록이 열린 상태 |

### 자동완성 (`guide_autocomplete`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `autocomplete-suggestions` | 입력한 텍스트에 따른 추천 목록 | `/tag`의 `name`에 "규칙"(영어는 `r`)을 입력한 상태 |

### 지역화 (`guide_localization`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `localization-list` | 한국어와 영어로 표시된 동일한 명령어 | 언어를 바꿔 가며 두 번 찍어 나란히 붙입니다 |

### 권한 (`guide_permissions`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `permissions-integrations` | **연동**의 명령어 권한 설정 화면 | 서버 설정 > 연동 > 봇의 **관리** > 명령어 선택 |
| `permissions-user-install` | **Installation** 페이지의 **User Install** | Developer Portal에서 **User Install**을 켠 상태 |

### 서버 명령어 (`guide_guild_commands`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `guild-commands-server-id` | 서버 메뉴의 **서버 ID 복사하기** | 개발자 모드를 켜고 서버를 오른쪽 버튼으로 누른 상태 |

### 응답 (`guide_responses`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `responses-embed` | `/server_info`로 전송된 임베드 | 명령어를 사용한 뒤의 메시지 |
| `responses-poll` | `/event_day`로 전송된 투표 | 투표하기 전의 메시지 |

### 컴포넌트 (`guide_components`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `components-row` | 한 줄에 배치된 두 개의 버튼 | `/support`를 사용한 뒤의 메시지 |
| `components-menus` | 항목이 미리 선택된 선택 메뉴 | 예제의 `roles`와 `rhythm`을 메시지 하나로 보냅니다 |

### Components V2 (`guide_components_v2`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `components-v2-layout` | `/movie_night`로 전송된 레이아웃 | 명령어를 사용한 뒤의 메시지 |
| `components-v2-images` | `/match`의 섬네일과 갤러리 | 프로필 사진을 써도 되는 계정으로 |
| `components-v2-collapsible` | 펼쳐진 항목과 접힌 항목 | `/questions`를 사용한 직후 |
| `components-v2-menu` | 문의 메시지의 오버플로 메뉴 | `/ticket`의 메뉴를 연 상태 |

### 모달 (`guide_modals`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `modals-inputs` | `/suggest_event`의 모달 | 입력란 다섯 개가 모두 보이게 |

### Activity (`guide_activity`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `activity-app-launcher` | 앱 런처에 표시된 진입점 명령어 | Activities를 켠 애플리케이션이 필요합니다 |

### HTTP로 수신하기 (`guide_http`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `http-endpoint-url` | **General Information** 페이지의 **Interactions Endpoint URL** | 주소를 입력하고 저장한 상태. 실제 주소는 가립니다 |

### 자주 묻는 질문 (`faq`)

| 파일 이름 | 보여 줄 것 | 찍는 방법 |
|---|---|---|
| `faq-message-content-intent` | **Bot** 페이지의 **Message Content Intent** | **Privileged Gateway Intents**에서 켠 상태 |
| `faq-interaction-failed` | 응답하지 않은 버튼 | `add_detect_component()` 줄을 지우고 `/light`의 버튼을 누름 |

## 버튼 스타일 사진용 코드

`buttons-styles`에 필요한 메시지를 보내는 명령어입니다. 튜토리얼의 `bot.py`에 잠시 넣고, 사진을 찍은 뒤 지웁니다.

```python
@interaction.command(description="버튼 스타일을 보여 줍니다")
async def styles(ctx: interaction.ApplicationContext):
    style = discord.ButtonStyle
    names = ("primary", "secondary", "success", "danger")
    buttons = [interaction.Button(getattr(style, x), x, custom_id=x) for x in names]
    buttons.append(interaction.Button(style.link, "link", url="https://discord.com"))
    await ctx.send("버튼 스타일", components=[interaction.ActionRow(buttons)])


client.add_interaction_command(styles)
```
