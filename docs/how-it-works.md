# Как работает «Приёмка»

Продукт — оболочка над **Ansible** и **Proxmox**: приводит Debian-VM к состоянию из сценария с явным подтверждением и снимком ВМ.

## Сущности

| Сущность | Смысл |
| --- | --- |
| **Площадка Proxmox** | Гипервизор / API (`https://…:8006`) |
| **Сервер (VM)** | SSH + опционально узел/VMID на площадке |
| **Сценарий** | Ссылка на playbook в `scenarios/` |
| **Прогон** | Результат check / apply / rollback / blocked |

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
  needSnap -->|lab/prod| snap[Снимок Proxmox]
  snap -->|ошибка| blocked[Прогон blocked]
  snap -->|ok| apply
  apply -->|успех| recheck[Повторный check]
  apply -->|ошибка и был снимок| autoRoll[Авто-откат снимка]
  recheck --> accept[Отметить приёмку]
  autoRoll --> journal[Журнал прогонов]
  accept --> journal
```

### Шаги словами

1. Админ заводит **площадку**, **VM**, кладёт **playbook** в git и регистрирует **сценарий**.
2. На карточке VM запускает **проверку** — Ansible `--check --diff` (или mock).
3. Смотрит diff и короткие «зачем» (по тегам из diff).
4. Явно подтверждает **применение**.
5. Для lab/prod создаётся **снимок** на площадке из карточки VM (не из сценария).
6. Если снимок не удался на бою — apply **не** идёт (`blocked`).
7. Выполняется apply; при ошибке после снимка — **автоматический откат**.
8. Повторная проверка и отметка **приёмки**.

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

- **UI / БД** — кто, куда, какой сценарий, журнал.
- **Git `scenarios/`** — желаемое состояние (источник правды playbook).
- **Ansible** — приводит VM по SSH.
- **Proxmox** — снимок/откат целой ВМ.

## Режимы

- **`FLEET_MOCK_RUNNER=1`** (по умолчанию) — без сети до парка: check/apply/снимок имитируются. Для разработки и демо.
- **Live** — реальные `ansible-playbook` и API Proxmox; нужен SSH-ключ в карточке и токен площадки (env предпочтительнее).

## Что сознательно не делает программа

- Не заменяет AWX/Semaphore как диспетчер всех playbook’ов.
- Не редактирует YAML playbook в браузере.
- Не угадывает гипервизор по сценарию — только по карточке VM.
