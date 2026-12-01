# 02: Прозрачность прогонов (снимок + контроль Ansible)

**What to build:** Отдельный **прогон** «снимок»; у прогонов видны command и exit_code; после действий — блок прогона на карточке сервера со ссылкой на полный лог; how-to по диагностике и FLEET_MOCK_RUNNER.

**Blocked by:** None (can start immediately; согласовать миграции с 01 при merge).

**Status:** resolved

- [x] Apply с снимком создаёт прогон kind=snapshot
- [x] Ошибка снимка видна как failed/blocked прогон, apply не success
- [x] Check/apply заполняют command и exit_code (в т.ч. mock)
- [x] Карточка сервера показывает блок последнего прогона после действия
- [x] Документация how-to / how-it-works обновлена
