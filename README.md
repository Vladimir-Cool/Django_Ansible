# Приёмка (Django + Ansible)

Доведение Debian-сервера до нужного состояния: **проверка → подтверждение → снимок Proxmox → применение → откат при беде**.

Спецификация и бэклог: [server-acceptance-mvp.md](server-acceptance-mvp.md).

## Быстрый старт (Windows)

```powershell
cd C:\Users\KochinovVE_dev\Cursor\Project
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_fleet
python manage.py createsuperuser
python manage.py runserver
```

Откройте http://127.0.0.1:8000/ — тёмный интерфейс с золотыми акцентами.

По умолчанию `FLEET_MOCK_RUNNER=1`: Ansible и Proxmox не вызываются, прогоны имитируются (удобно с ПК без доступа к контуру).

## Переменные окружения

См. [.env.example](.env.example). Ключи SSH кладите в `ssh/` (каталог в `.gitignore`).

## Сценарии

Playbook’и лежат в `scenarios/`. Первый сценарий: `scenarios/baseline/playbook.yml` («обычный Debian-сервер»).

Новый сценарий = новая папка + запись в админке (путь к playbook, теги).

## Тесты

```powershell
python manage.py test fleet
```
