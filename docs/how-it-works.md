# Как работает «Приёмка»

Продукт — оболочка над **Ansible** и **Proxmox**: приводит Debian-VM к состоянию из сценария с явным подтверждением и снимком ВМ.

## Сущности

| Сущность | Смысл |
| --- | --- |
| **Площадка** | Точка входа в API Proxmox (`https://…:8006`) |
| **Узел** | Хост внутри площадки (`pve1`); выбирается на карточке VM |
| **Сервер (VM)** | SSH + опционально площадка / узел / VMID |
| **Сценарий** | Ссылка на playbook в `scenarios/` |
| **Прогон** | Результат check / snapshot / apply / rollback (статусы success/failed/blocked); поля command, exit_code, log |

## Алгоритм приёмки одной VM

```mermaid
flowchart TD
  start[Открыть карточку VM] --> pick[Выбрать сценарий]
  pick --> check[Ansible check plus diff]
  check --> read[Человек читает diff и зачем]
  read --> confirm{Подтвердил apply?}
  confirm -->|нет| stop1[Стоп]
  confirm -->|да| needSnap{Контур lab или prod?}
  needSnap -->|local| apply[Ansible apply]
  needSnap -->|lab/prod| snap[Прогон снимок Proxmox]
  snap -->|ошибка| blocked[Прогон snapshot failed и apply blocked]
  snap -->|ok| apply
  apply -->|успех| recheck[Повторный check]
  apply -->|ошибка и был снимок| autoRoll[Авто-откат снимка]
  recheck --> accept[Отметить приёмку]
  autoRoll --> journal[Журнал прогонов]
  accept --> journal
```

### Шаги словами

1. Админ заводит **площадку**, **узел**, **VM**, кладёт **playbook** в git и регистрирует **сценарий**.
2. На карточке VM запускает **проверку** — Ansible `--check --diff` (или mock); в прогоне видны command и exit_code.
3. Смотрит diff и короткие «зачем» (по тегам из diff).
4. Явно подтверждает **применение**.
5. Для lab/prod создаётся отдельный **прогон снимка** на узле из карточки VM.
6. Если снимок не удался — apply **не** идёт (`blocked`), причина в прогоне снимка и blocked-apply.
7. Выполняется apply; при ошибке после снимка — **автоматический откат**.
8. Повторная проверка и отметка **приёмки**. После каждого шага на карточке — блок «Этот прогон».

## Где что живёт

```mermaid
flowchart LR
  ui[Веб UI Django]
  db[(SQLite карточки)]
  git[scenarios YAML в git]
  ans[ansible-playbook]
  pve[Proxmox API]

  ui --> db
  ui --> ans
  ui --> pve
  ans --> git
  ans -->|SSH ключ| vm[Debian VM]
  pve -->|snapshot rollback| vm
```

- **UI / БД** — кто, куда, какой сценарий, журнал прогонов.
- **Git `scenarios/`** — желаемое состояние (источник правды playbook).
- **Ansible** — приводит VM по SSH.
- **Proxmox** — снимок/откат целой ВМ на выбранном **узле**.

## Режимы

- **`FLEET_MOCK_RUNNER=1`** (по умолчанию) — без сети до парка: check/apply/снимок имитируются. Для разработки и демо. Бейдж **mock** на прогоне.
- **Live** (`FLEET_MOCK_RUNNER=0`) — реальные `ansible-playbook` и API Proxmox; нужен SSH-ключ в карточке и токен площадки (env предпочтительнее).

## Что сознательно не делает программа

- Не заменяет AWX/Semaphore как диспетчер всех playbook’ов.
- Не редактирует YAML playbook в браузере.
- Не угадывает площадку/узел по сценарию — только по карточке VM.
- Не синхронизирует список узлов из API автоматически (узлы заводятся вручную).
