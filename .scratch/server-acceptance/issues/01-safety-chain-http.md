# 01: Цепочка безопасности на карточке (HTTP)

**What to build:** На карточке **сервера** полный безопасный контур приёмки в mock-режиме: без подтверждения применение не стартует; на боевом контуре нельзя применить «без снимка»; если снимок не удался — **прогон** со статусом blocked и применение не идёт; откат снимка и сохранение статуса **приёмки** работают и видны в журнале. Поведение закрыто тестами на HTTP-шове.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] POST apply без confirm не создаёт прогон apply
- [x] На prod apply с skip_snapshot отклоняется, apply-прогона нет
- [x] Сбой снимка даёт прогон blocked (или эквивалент) без успешного apply
- [x] Rollback и сохранение приёмки (принят / с оговорками) работают с карточки
- [x] Покрыто тестами Django Test Client при FLEET_MOCK_RUNNER


## Answer

Done on integrate/server-acceptance; see map.md Decisions-so-far.

