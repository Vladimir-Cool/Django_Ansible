# Идеи учебного проекта: вайб-кодинг × работа Linux-админа

**Дата:** 27 ноября 2026  
**Режим:** исследование по первоисточникам; единственный артефакт на диске — этот файл.  
**Ограничение:** идеи **не** опираются на проект «вики/рецепты команд по дистрибутивам».

## TL;DR

- Нужен продукт, который одновременно **структурирует опыт админа**, **учит новичков**, **фиксирует «как мы делаем у себя»**, **проверяет следование** и по возможности **автоматизирует** — без клона Arch Wiki / чистого Ansible UI / чистого SCAP-viewer / чистого Anki.
- Готовые IaC (Ansible и др.) хорошо держат **desired state машин**, но **не заменяют** онбординг людей, «почему так», и обучение политике команды.
- Policy/compliance (OpenSCAP, InSpec, OPA) хорошо **проверяют правила**, но сами по себе слабо закрывают педагогику, командную концепцию «нашего» стандарта и безопасный lab.
- SRE/runbooks дают паттерн: playbook снижает MTTR и toil; deterministic шаги стоит **автоматизировать**, а не перечитывать вечно.
- Spaced repetition (Anki SM-2 / FSRS) полезна для **удержания фактов/решений**, но без привязки к живым проверкам хоста легко превращается в оторванные карточки.
- **Рекомендация:** **Host Concept Studio** («Студия концепции хоста») — YAML-стандарт команды → проверки → lab (Multipass/cloud-init) → карточки из rationale правил → опциональная генерация Ansible check/remediate.
- **Запасная:** **Onboarding Lab Path** — сценарии онбординга с измеримым «прошёл / не прошёл» на изолированных ВМ.
- MVP реалистичен за ~2–4 недели вечерами на Django/Python или CLI+лёгкий web, один человек + AI, с демо на защите.
- После курса продукт остаётся полезным на работе: стандарт команды, проверка новых систем, обучение стажёров.

---

## 1. Контекст нужд (переформулировка)

Автор — опытный системный администратор Linux. Ему нужно:

1. **Нормализовать и структурировать** собственный опыт и актуальную практику.
2. **Обучать новых сотрудников** и быстрее вводить их в «как у нас принято».
3. **Формировать и соблюдать концепцию** (стандарты/политика/процедуры команды).
4. **Проверять соответствие** концепции и **автоматизировать** настройку там, где это уместно.
5. Параллельно сделать **учебный/итоговый продукт вайб-кодинга** (AI-assisted), полезный на работе после курса.

Критерий идей: закрыть **минимум 3** из: структурирование опыта, обучение новичков, стандарт/концепция, проверка соответствия, автоматизация настройки, актуализация знаний — и **не** быть «вики с командами по дистрибутивам».

---

## 2. Ландшафт (первоисточники)

*Дата обращения ко всем ссылкам ниже: 2026-11-27. Ссылки приведены только к страницам, которые были открыты и подтверждают тезис.*

### 2.1. Infrastructure as Code / desired state

**Что решают**

- **Ansible** — open-source автоматизация; playbooks на YAML описывают desired state; идемпотентность у большинства модулей; agent-less (SSH); есть check mode (`--check`) для отчёта «что бы изменилось» без применения. Источники: [Introduction to Ansible](https://docs.ansible.com/ansible/latest/getting_started/introduction.html), [Ansible playbooks](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_intro.html).
- **Chef Infra** — infrastructure as code: ресурсы описывают *какое* состояние должно быть (пакет, файл, сервис), не «как дойти»; client на узлах периодически сходится к политике; есть InSpec как testing/compliance. Источник: [Chef Platform Overview](https://docs.chef.io/platform_overview/).
- **Salt** — configuration management (поддержание узлов в определённых состояниях) **и** distributed remote execution. Источник: [Introduction to Salt](https://docs.saltproject.io/en/latest/topics/index.html).
- **Puppet (Puppet Core docs)** — позиционируется как платформа configuration management и adherence to desired state. Источник: [Puppet Core Documentation / overview hub](https://www.puppet.com/docs/puppet/8/puppet_overview.html). *(Детальная «философия Puppet» на открытой странице обзора сейчас короткая; для глубины архитектуры см. также раздел platform в той же документации.)*

**Чего НЕ решают для «обучение людей + концепция команды»** *(оценка исследователя, поверх фактов из docs)*

- IaC отлично кодирует **машину**, слабо кодирует **педагогику**: «почему», типовые ошибки новичка, путь освоения, проверку понимания человеком.
- Playbook/manifest — не замена **политике в человекочитаемой форме** с обоснованиями и исключениями; check mode проверяет drift конфигурации, но не «сотрудник понял стандарт».
- Сами по себе не дают spaced repetition, онбординг-треков и безопасного учебного полигона (хотя их можно *вызвать* из такого продукта).

### 2.2. Policy as Code / compliance

- **OpenSCAP** — проверка security configuration по SCAP (XCCDF/OVAL и др.); нужны tool (`oscap`) + SCAP content; часто используют content из ComplianceAsCode / `scap-security-guide`. Источник: [OpenSCAP User Manual (GitHub)](https://github.com/OpenSCAP/openscap/blob/main/docs/manual/manual.adoc).
- **ComplianceAsCode/content** — security policy content в SCAP, Ansible, Bash и др. для RHEL/Fedora/Ubuntu/Debian/SLES и др.; profiles / remediations. Источники: [ComplianceAsCode docs](https://complianceascode.readthedocs.io/en/latest/), [ComplianceAsCode/content на GitHub](https://github.com/ComplianceAsCode/content).
- **CIS Benchmarks (официально что можно/нельзя)**  
  - PDF Benchmarks для non-members — в рамках CC BY-NC-SA 4.0 (см. Terms).  
  - Free PDF; дополнительные форматы (XCCDF, Word и т.д.) — для CIS SecureSuite Members.  
  - В Terms of Use for Non-Member CIS Products есть **дополнительные ограничения**, в т.ч. не выкладывать продукт на публичные сайты/ftp и т.п., не создавать derivative work «based directly» на Non-Member CIS Product, не заявлять уровень соответствия CIS Product.  
  - **Вывод для проекта:** не встраивать и не публиковать чужие CIS Benchmarks как «наш контент»; безопаснее опираться на **собственные** правила команды и/или открытый ComplianceAsCode content с корректной атрибуцией лицензий проекта. Юридическую трактовку CC vs Additional Restrictions здесь не закрываем — помечено в допущениях.  
  Источники: [Terms of Use for Non-Member CIS Products](https://www.cisecurity.org/terms-of-use-for-non-member-cis-products), [CIS Benchmarks FAQ](https://www.cisecurity.org/cis-benchmarks/cis-benchmarks-faq).
- **Chef InSpec** — human- and machine-readable язык для compliance/security/policy; те же тесты локально, по SSH/WinRM и др.; интеграция в pipeline. Источник: раздел Chef InSpec в [Platform Overview](https://docs.chef.io/platform_overview/).
- **Open Policy Agent (OPA)** — общий policy engine; политика отделена от сервиса; Rego; решения по structured data (`input`/`data`). Сильная сторона — API/K8s/admission и произвольные решения; для «сырых» Linux-хостов обычно нужна **своя** поставка фактов о хосте (inventory/facts), OPA сам по себе хост не сканирует как SCAP. Источник: [OPA Philosophy](https://www.openpolicyagent.org/docs/latest/philosophy/).

**Применимость к Linux-хостам:** OpenSCAP + ComplianceAsCode и InSpec — напрямую; OPA — через слой сбора фактов; CIS — как внешний ориентир с лицензионной осторожностью, не как «вшитый бенчмарк в продукт».

### 2.3. Runbooks / SRE

- **Toil** (Google SRE Book): работа, связанная с production, которая склонна быть manual, repetitive, automatable, tactical, без enduring value, O(n) с ростом сервиса; цель — держать operational work (toil) ниже ~50% времени SRE. Источник: [Eliminating Toil](https://sre.google/sre-book/eliminating-toil/).
- **Playbooks** улучшают emergency response: записанные best practices дают порядка **~3× улучшение MTTR** vs «winging it» (цифра из книги SRE, не обобщать на все команды). Источник: [Introduction (SRE Book)](https://sre.google/sre-book/introduction/).
- Поддержка playbooks: для каждого алерта — entry; если playbook = deterministic список команд — **рекомендуют автоматизировать**. Источник: [On-Call (SRE Workbook)](https://sre.google/workbook/on-call/).
- **Atlassian (first-party):** Playbooks в Jira Service Management — SOP с instructional + automation steps на work item; шаблон ITSM runbook в Confluence (архитектура, known errors, troubleshooting steps). Источники: [Get started with playbooks](https://support.atlassian.com/jira-service-management-cloud/docs/get-started-with-playbooks/), [ITSM runbook template](https://www.atlassian.com/software/confluence/templates/itsm-runbook).
- **PagerDuty:** документация Runbook Automation указывает на внешний хостинг docs.rundeck.com. Источник: [Runbook Automation | PagerDuty Docs](https://docs.pagerduty.com/ai-automation/runbook-automation).

### 2.4. Learning / spaced repetition

- Anki: алгоритмы на базе **SM-2** и альтернатива **FSRS** (с Anki 23.10); FSRS моделирует Retrievability / Stability / Difficulty; пользователь задаёт **desired retention** (выше retention → больше reviews/день); не выдумывать собственные % удержания — в первоисточнике нет универсальной «магической» цифры retention для всех. Источник: [What spaced repetition algorithm does Anki use?](https://docs.ankiweb.net/faqs/what-spaced-repetition-algorithm).
- **Стыковка с техзнанием** *(оценка)*: карточки лучше строить из **решений концепции** («почему sshd_config так», «что проверяет правило X»), из **проваленных checks** и из **шагов runbook**, а не из сырых man-страниц. Чистый Anki без связи с проверкой хоста слабо закрывает «концепция + автоматизация».

### 2.5. Onboarding инженеров

Отдельные первоисточники engineering blogs компаний в этом проходе **не** использовались как база (чтобы не смешивать с вторичными пересказами). Ниже — **оценка/общие паттерны**, согласованные с SRE/runbook docs выше:

- Письменный «как у нас» + безопасная песочница лучше устной передачи.
- Проверяемые задания («доведй хост до green») сильнее чеклиста «прочитал».
- Playbook/runbook рядом с реальной работой снижает ошибки новичков (SRE/Atlassian паттерн).

### 2.6. Lab / homelab для безопасного обучения

- **Vagrant** — CLI lifecycle VM; Vagrantfile + provisioners. Источник: [Vagrant Documentation](https://developer.hashicorp.com/vagrant/docs).
- **Multipass** — быстрые Ubuntu cloud-style VM на Linux/macOS/Windows; интеграция с **cloud-init**. Источник: [Multipass documentation](https://canonical.com/multipass/docs).
- **Incus** — system containers и VM; REST API; от одного инстанса до кластера. Источник: [Incus documentation](https://linuxcontainers.org/incus/docs/main/).
- **cloud-init** — стандартная инициализация инстанса на first boot (сеть, пакеты, SSH keys, cloud-config). Источник: [cloud-init documentation](https://cloudinit.readthedocs.io/en/latest/).

---

## 3. Идеи продукта (5)

### Идея A — Host Concept Studio («Студия концепции хоста»)

**Суть.** Команда описывает **свою** концепцию Linux-хоста набором правил (желаемое состояние + rationale + severity + исключения). Система: (1) показывает «конституцию» стандарта человеку, (2) запускает проверки на целевом хосте или lab-ВМ, (3) объясняет fail через rationale, (4) по желанию генерирует/вызывает Ansible tasks (check/apply), (5) превращает провалы и ключевые решения в карточки повторения. Это не каталог команд и не полный SCAP: фокус — **операционализация вашего стандарта**.

**Кто пользователь.** Ведущий админ (автор концепции), новички на онбординге, команда при приёмке новых систем.

**Ключевые сущности / экраны.** Concept (версия), Rule, Exception, Host/Target, ScanResult, Finding, LabInstance, ReviewCard, опционально PlaybookSnippet. Экраны: редактор концепции; diff версий; запуск проверки; отчёт fail/pass; «почему»; создание lab из профиля; очередь повторения; экспорт Ansible (опционально).

**Что автоматизируется.** Подъём lab (Multipass/cloud-init или Vagrant); запуск набора checks; опционально remediation через Ansible; напоминания о review.

**Что проверяет «концепцию».** Executable rules вашей политики (сервисы, пакеты, sysctl, sshd, пользователи, файлы, таймеры и т.д. — узкий набор в MVP).

**Обучение / запоминание.** Карточки из rationale + failed findings; простой scheduler (SM-2-подобная логика или экспорт в Anki); без заявлений о «точных % retention».

**Стек (кратко).** Python + Django (или FastAPI + HTMX); SQLite→Postgres; YAML для правил; SSH/`paramiko` или локальный runner; Multipass CLI; опционально Ansible.

**MVP vs «не делать».** MVP: 15–30 правил, 1–2 роли хоста, web-отчёт, 1 lab-провайдер, ручной review queue. Не делать: полный CIS/SCAP UI, multi-tenant SaaS, агенты на весь парк, мобильное приложение.

**Риски.** Расползание «ещё один CMDB»; соблазн скопировать CIS; безопасность SSH-ключей в демо.

**Полезность для работы автора:** **высокая**.  
**Защищаемость как учебный проект:** **высокая** (чёткая модель, демо «red→green», интеграция нескольких доменов).

---

### Идея B — Onboarding Lab Path («Трек онбординга на полигоне»)

**Суть.** Учебные **сценарии** (path): новичок получает задание («подготовь хост под роль web-bastion по нашей концепции»), система поднимает чистую ВМ, даёт подсказки уровня Socratic (не полный walkthrough), в конце гоняет **verifier** — набор проверок. Прогресс трека виден ментору. Знания из сценария уходят в spaced review.

**Кто пользователь.** Новички + ментор-админ.

**Ключевые сущности / экраны.** Path, Step, Hint, Lab, Attempt, VerifierResult, MentorDashboard, Card.

**Что автоматизируется.** Создание/destroy lab; verifier; выдача следующей карточки после fail.

**Что проверяет концепцию.** Verifier = executable subset концепции для роли.

**Обучение.** Scaffolded practice + cards по ошибкам attempt.

**Стек.** Django + Multipass/Incus + YAML сценариев; простой web UI.

**MVP.** 2 path × 5–8 шагов, один дистрибутив, без «умного» AI-тьютора (AI только при разработке контента). Не делать: LMS на весь отдел, геймификация, видеокурс.

**Риски.** Контент сценариев трудоёмкий; без хороших verifier превращается в чеклист.

**Полезность:** **высокая** (онбординг).  
**Защищаемость:** **высокая** (наглядное демо обучения).

---

### Идея C — Runbook Toil Desk («Runbook + учёт toil + кандидаты в автоматизацию»)

**Суть.** Структурированные runbook’и (симптом → шаги → ожидаемый результат → ссылка на автоматизацию). После выполнения фиксируется затраченное время/частота (**прокси toil**, в духе SRE). UI показывает кандидатов: «этот шаг выполняли N раз — пора автоматизировать». Для новичков — drill-режим на lab. Не клон PagerDuty/JSM: узкий Linux-admin scope.

**Кто пользователь.** Дежурные/админы; тимлид, смотрящий на toil.

**Ключевые сущности.** Runbook, Step (manual|script), ExecutionLog, ToilMetric, AutomationCandidate, Drill.

**Что автоматизируется.** Script-steps; создание ticket/issue «автоматизировать»; lab-drill.

**Что проверяет концепцию.** Post-check после runbook (хост снова соответствует стандарту) + обязательные шаги политики (например, «записать change»).

**Обучение.** Drill + cards по редким инцидентам.

**Стек.** Django/CLI; YAML runbooks; shell/Ansible hooks.

**MVP.** 8–12 runbook’ов, лог выполнений, простой toil-отчёт. Не делать: полноценный incident platform, paging, chatops enterprise.

**Риски.** Без дисциплины заполнения метрики «враньё»; пересечение с Jira/PagerDuty на работе.

**Полезность:** **средняя–высокая** (зависит от объёма инцидентов).  
**Защищаемость:** **средняя–высокая** (хорошая теория SRE, демо чуть «процесснее»).

---

### Идея D — Change Concept Gate («Ворота концепции на изменение»)

**Суть.** Перед/после изменения конфигурации: чеклист концепции + автоматический pre/post scan. Результат: «change разрешён / есть нарушения / принят exception». Новые решения (exception + обоснование) версионируются и попадают в обучение команды («когда можно отступать»). Автоматизация — генерация rollback hints / Ansible diff (check mode).

**Кто пользователь.** Админы, делающие изменения; ревьюер стандартов.

**Ключевые сущности.** ChangeRequest, PreScan, PostScan, Exception, Approval, DiffArtifact.

**Что автоматизируется.** Scans; опционально `ansible-playbook --check`; напоминания review исключений.

**Что проверяет концепцию.** Сравнение post-state с Concept; контроль срока exceptions.

**Обучение.** Cards по принятым exceptions и «типичным нарушениям после change».

**Стек.** FastAPI/Django + SSH checks + git storage для YAML концепции.

**MVP.** Один поток change, без сложного RBAC. Не делать: полноценный ITIL/ServiceNow.

**Риски.** Бюрократия; сопротивление команды, если gate слишком жёсткий.

**Полезность:** **средняя–высокая**.  
**Защищаемость:** **средняя** (демо сильнее, если есть живой before/after).

---

### Идея E — Drift Coach («Тренер по дрейфу»)

**Суть.** Периодический или по запросу сбор фактов с хоста → сравнение с концепцией → **обучающий** отчёт: не только «FAIL», но «что это значит», «риск», «как исправить вручную / автоматом», «карточка на неделю». Цель — актуализация знаний админа и команды на живом дрейфе, а не дашборд compliance ради галочки.

**Кто пользователь.** Админ-автор; команда на weekly review.

**Ключевые сущности.** FactSnapshot, DriftItem, Explanation, RemediationHint, WeeklyDigest, Card.

**Что автоматизируется.** Сбор фактов, digest, опционально safe remediations.

**Что проверяет концепцию.** Тот же rule-engine, что в A, но UX — coaching/digest.

**Обучение.** Главный акцент: spaced review именно по реальным drift’ам.

**Стек.** Python CLI + лёгкий web dashboard; cron.

**MVP.** CLI scan + markdown/HTML report + 1 digest. Не делать: enterprise agent fleet.

**Риски.** Похожесть на OpenSCAP report без уникальной педагогики — нужно явно делать «coach», не «viewer».

**Полезность:** **средняя–высокая**.  
**Защищаемость:** **средняя** (нужно подчеркнуть learning loop).

---

## 4. Рекомендация и запасная

### Рекомендуемая: **Host Concept Studio (идея A)**

**Почему (критерии):**

| Критерий | Оценка |
| --- | --- |
| Личная польза админу | Высокая: фиксирует и версионирует «как мы делаем», приёмка новых систем |
| Обучаемость новичков | Высокая: rationale + lab + cards из fails |
| Проверяемость концепции | Высокая: executable rules |
| Автоматизируемость | Высокая: lab + checks + опциональный Ansible |
| Размер для вайб-кодинга 2–4 недели | Реалистичный MVP при жёстком скоупе правил |
| Отличие от Ansible / OpenSCAP / Wiki | Не UI над Ansible; не SCAP-viewer; не вики команд — **слой концепции + педагогика + lab** поверх/рядом с инструментами |

### Запасная: **Onboarding Lab Path (идея B)**

Выбирать, если на работе **главная боль — поток новичков**, а «стандарт хоста» ещё сырой: тогда сначала треки и verifier, концепцию наращивать как библиотеку проверок. Слабее как «долгая» система стандартов для всего парка, но сильнее как чисто учебный демо-продукт.

---

## 5. Что не копировать

- **Клон Arch Wiki / «база команд по дистрибутивам»** — закрывает справочник, слабо закрывает проверку концепции, автоматизацию настройки «как у нас» и измеримый онбординг; быстро конкурирует с уже существующими wiki.
- **Pure Ansible UI** — Ansible уже умеет desired state и check mode; UI без слоя политики/обучения/lab не даёт уникальной ценности курса и легко выглядит «обёрткой».
- **Pure SCAP / OpenSCAP viewer** — OpenSCAP + ComplianceAsCode уже закрывают сканы и отчёты; без своей концепции команды и обучения людей это повтор существующего toolchain; плюс лицензионные риски вокруг CIS-контента.
- **Pure Anki** — spaced repetition без привязки к checks/lab/концепции не автоматизирует настройку и не проверяет соответствие хостов; слабо защищается как «продукт для работы админа».

---

## 6. Допущения / что не удалось проверить

- Не проверялась юридическая коллизия между CC BY-NC-SA на PDF CIS Benchmarks и пунктом Additional Use Restrictions про derivative works — **нужна осторожность / юрист организации**, если когда-либо касаться CIS-контента.
- Страница Puppet overview дала мало «философии»; детальные open-source tutorial pages в этом проходе не разбирались глубоко — для Puppet опирались на заявленный desired-state positioning в официальном хабе docs.
- URL `docs.chef.io/inspec/intro/` и некоторые PagerDuty deep-links вернули 404; InSpec подтверждён через Platform Overview; PagerDuty Runbook Automation — через docs.pagerduty.com → rundeck.
- Не оценивались конкретные дистрибутивы/наличие Ansible у автора — см. следующие шаги.
- Цифры retention памяти **не** выдумывались; из Anki docs использовались только качественные свойства SM-2/FSRS и смысл desired retention.
- Onboarding-паттерны компаний без первоисточников помечены как **оценка**.

---

## 7. Следующие шаги (уточнить у пользователя)

1. Какие **дистрибутивы** на работе (RHEL/Rocky/Debian/Ubuntu/…) и сколько «ролей» хостов реально нужно в MVP?
2. Есть ли уже **Ansible** (или другой CM) и inventory — продукт должен **надстраиваться** или стартовать с чистых checks?
3. Размер команды и поток новичков: сколько человек учить в квартал?
4. Можно ли деплоить учебный/внутренний инструмент во **внутреннюю сеть** (SSH к lab/стендам) или только localhost-демо?
5. Критерий оценки курса: что обязано быть на защите (web UI, тесты, документ, live-демо)?
6. Допустимы ли **исключения** из стандарта как first-class сущность (часто критично для реальной админки)?
7. Предпочтительный lab: **Multipass** (проще на Windows-хосте разработчика) vs **Incus/Vagrant** (ближе к серверному)?

---

*Конец отчёта.*
