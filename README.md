# Приёмка (Django + Ansible)

Доведение Debian-сервера до нужного состояния: **проверка → подтверждение → снимок Proxmox → применение → повторная проверка → приёмка**.

Спецификация: [server-acceptance-mvp.md](server-acceptance-mvp.md). Тикеты: `.scratch/server-acceptance/`.

## Быстрый старт (Windows)

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_fleet
python manage.py createsuperuser
python manage.py runserver
```

Откройте http://127.0.0.1:8000/ — тёмный интерфейс с золотыми акцентами.

По умолчанию `FLEET_MOCK_RUNNER=1`: Ansible и Proxmox не вызываются, прогоны имитируются (демо и тесты без доступа к боевому контуру).

`seed_fleet` создаёт площадку **Lab Proxmox (demo)**, сценарий **Обычный Debian-сервер**, учебный сервер **lab-debian-01** и локальный **local-dev**.

## Демо-прогон (mock, несколько минут)

1. **Список** — на главной откройте `lab-debian-01`.
2. **Check** — нажмите «Проверить (check + diff)»; прочитайте diff и блок «Зачем».
3. **Confirm** — отметьте «Подтверждаю применение после просмотра diff».
4. **Снимок → apply** — «Снимок и применить» (в mock снимок условный, без сети до Proxmox).
5. **Recheck** — на карточке нажмите «Повторная проверка»; diff должен стать «расхождений нет».
6. **Приёмка** — в блоке «Приёмка» выберите «Принят» и сохраните.

Альтернатива без Proxmox-привязки: тот же контур на `local-dev` (снимок всегда mock).

## Переменные окружения

См. [.env.example](.env.example). Ключи SSH кладите в `ssh/` (каталог в `.gitignore`).

Токен Proxmox лучше задавать через окружение, а не в админке: `PROXMOX_TOKEN_ID` / `PROXMOX_TOKEN_SECRET` (общие) или `PROXMOX_TOKEN_ID_<SITE>` / `PROXMOX_TOKEN_SECRET_<SITE>` для конкретной площадки (`Lab Proxmox (demo)` → `LAB_PROXMOX_DEMO`). Если env не задан, используются поля `token_id` / `token_secret` у площадки.

## Добавить гипервизор / VM / playbook

Пошаговые правила: [docs/how-to-add.md](docs/how-to-add.md).

Кратко с главной страницы UI:

1. **Добавить гипервизор** — площадка Proxmox (API URL; токен лучше в env).
2. **Добавить VM** — SSH + для lab/prod: площадка, узел, VMID.
3. Playbook в `scenarios/<имя>/playbook.yml` → **Добавить сценарий** (путь относительно `scenarios/`).

Алгоритм работы программы (схема): [docs/how-it-works.md](docs/how-it-works.md).

## Сценарии

Playbook’и лежат в `scenarios/`. Первый сценарий: `scenarios/baseline/playbook.yml` («обычный Debian-сервер»).

## Тесты

```powershell
python manage.py test fleet
```
