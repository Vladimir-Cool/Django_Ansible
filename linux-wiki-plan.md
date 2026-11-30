# Linux Wiki / Ассистент по Linux — архитектура и модель данных

> Итоговый проект по вайб-кодингу. Стек: Python + Django + Django Templates + JS.
> Документ отвечает на вопросы: **что именно строим, как хранить данные, как устроить приложение, что не делать.**
> Версия: 2026-11-17

---

## 0. TL;DR — моё мнение коротко

1. **Ваша идея хорошая, но её надо переформулировать.** Это не «вики» (вики = свободные правки, история, тысячи страниц). Это **курируемая база рецептов** — «одна задача → разные решения для разных дистрибутивов». Курируемая = пишете только вы/админ, читатели дают обратную связь. Это резко уменьшает объём работы и повышает ценность.
2. **Главная архитектурная мысль: задача — сущность, решение на дистрибутиве — вариант (variant).** Нельзя делать «заметку на каждый дистрибутив» — получите дубли, рассинхрон и невозможность фильтрации. Одна `Note` + N `Variant` + N `Snippet`.
3. **Django Admin — ваш редактор на 80% времени.** Свой редактор контента — это 1–2 недели на contenteditable/санитайзинг/превью плюс вечные баги. Пишите контент в админке, а красивый публичный сайт — отдельно.
4. **Не делайте LLM-чатбота в v1.** Это дорого, непроверяемо и на защите спросят «а как вы оцениваете качество ответов?». Ваша фишка — **структурированные проверенные команды**, а не генерация. RAG — в разделе «что дальше».
5. **PostgreSQL с первого дня.** Нужен полнотекстовый поиск (`tsvector`, русский + английский), триграммы для опечаток, `nulls_distinct` в уникальных индексах. SQLite вас упрёт в первом же спринте.
6. **HTMX вместо SPA.** Вы просили «+ JS» — HTMX это и есть JS (атрибуты + серверные партиалы), но без API-слоя, без JSON-сериализации, без состояния на клиенте. Для Django Templates это идеальная пара. Alpine.js — максимум для мелочей.
7. **Ключевой UX — 3 действия до команды:** поиск → страница задачи → кнопка «копировать». Плюс запоминание выбранного дистрибутива и сравнение «бок о бок».
8. **Скоуп на защиту: 5 дистрибутивов (включая `generic`), 15–20 заметок, 3–4 фичи-фишки.** Не 200 заметок. Оценка не за количество контента.
9. **Юридическая деталь:** Arch Wiki и большинство вики — CC BY-SA. Не копируйте тексты, пишите своё и давайте ссылки на источники. У вас будет модель `Source` — это ещё и плюс на защите.

---

## 1. Что за продукт (и чем он НЕ является)

### 1.1 Проблема пользователя

Человек переехал с Ubuntu на Fedora. Он знает **что** хочет («открыть порт», «поставить Docker», «найти, кто занял порт 80»), но не знает **как** это делается в новом дистрибутиве. Гугл выдаёт 10 статей, половина для CentOS 7, половина — устаревшая, и нигде нет пометки «проверено на Fedora 40».

### 1.2 Решение

Первая страница — поиск по задаче. Результат — страница задачи, где:
- сверху «TL;DR» — одна команда;
- ниже — вариант для **вашего** дистрибутива (выбранного в шапке и запомненного);
- рядом — вкладки/ссылки на другие дистрибутивы и кнопка «сравнить»;
- у каждого дистрибутива — статус проверки и «сработало / не сработало» от читателей.

### 1.3 Что это НЕ

| Не делаем | Почему |
| --- | --- |
| Свободная правка анонимами | Модерация, спам, конфликты, версии — проект утонет |
| WYSIWYG-редактор | Дорого, багов много, выгода нулевая |
| LLM-чат «спроси что угодно» | Непроверяемо, дорого, не оценивается |
| Мультиязычность (i18n) | `{% trans %}` везде + перевод контента = +30% работы |
| Своя аутентификация, OAuth, профили | `django.contrib.auth` + админка достаточно |
| Мобильное приложение / API для него | Не нужно на защите |
| Комментарии-обсуждения | Заменили на «работает / не работает + комментарий» |

### 1.4 Роли

- **Читатель** (аноним) — ищет, копирует, голосует по варианту.
- **Редактор** (`is_staff=True`) — создаёт/правит заметки в админке.
- **Админ** (`is_superuser`) — то же + пользователи + миграции контента.

Регистрация закрыта. Это снимает 40% бэклога.

---

## 2. Концептуальная модель: два измерения

Главная ошибка новичка — «таблица заметок, в каждой заметке поле `distro`». Тогда «открыть порт» на Ubuntu и на Fedora — две независимые заметки: дубли текста, нет сравнения, нет матрицы покрытия, при правке надо править N раз.

Правильно — **матрица «задача × дистрибутив»**, где ячейка = вариант решения:

```
                     Ubuntu  Debian  Fedora  Arch  openSUSE
Открыть порт 80        ✓       ✓       ✓      ✓       ✓
Поставить Docker       ✓       ✓       ✓      ✓       –
Найти процесс на :80   ✓(generic, работает везде) ─────────
```

Из этого следуют сущности:

```
Note (задача/утилита/концепция)  ──1:N──  Variant (решение для дистрибутива)  ──1:N──  Snippet (команда)
   │                                            │
   ├── M2M Tag                                  ├── FK Distro / DistroRelease
   ├── M2M Note (related)                       ├── Feedback (сработало/нет)
   └── Source (ссылки на документацию)          └── verification, verified_at
```

Одно `Note` может иметь вариант `generic` — для вещей, не зависящих от дистрибутива (`ss -tlnp`, `journalctl -u`, `tar -xzf`). Это не костыль, а важный кейс: **большинство «команд Linux» дистрибутив-независимы**, и их не надо дублировать 5 раз.

---

## 3. Модель данных

### 3.1 Обзор таблиц

| Модель | Назначение | Ключевые поля |
| --- | --- | --- |
| `Distro` | Дистрибутив (включая псевдо-дистрибутив `generic`) | `slug`, `family`, `package_manager` |
| `DistroRelease` | Релиз (24.04, 40, rolling) — опционально в v1 | `distro`, `version`, `eol_on` |
| `Note` | Статья: задача / утилита / концепция | `slug`, `kind`, `title`, `summary`, `body_md`, `status` |
| `Variant` | Решение задачи на конкретном дистрибутиве | `note`, `distro`, `release`, `verification` |
| `Snippet` | Команда/конфиг внутри варианта | `code`, `shell`, `danger` |
| `Tag` | Тема: networking, storage, systemd, packages… | `slug`, `name` |
| `Source` | Ссылка на официальную документацию | `url`, `kind`, `checked_at` |
| `Feedback` | «Сработало / не сработало» + комментарий | `variant`, `worked`, `fingerprint` |

История изменений — через `django-simple-history` (см. §3.4), отдельную таблицу не пишем.

### 3.2 Код моделей (черновик, почти готов к копированию)

```python
# apps/wiki/models.py
from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from django.urls import reverse


class Distro(models.Model):
    """Дистрибутив. Строка slug='generic' — «работает везде»."""

    class Family(models.TextChoices):
        DEBIAN = "debian", "Debian / Ubuntu"
        REDHAT = "redhat", "RHEL / Fedora"
        ARCH = "arch", "Arch"
        SUSE = "suse", "SUSE"
        OTHER = "other", "Другое"

    slug = models.SlugField(unique=True)          # ubuntu, fedora, arch, opensuse, generic
    name = models.CharField(max_length=64)
    family = models.CharField(max_length=16, choices=Family.choices)
    package_manager = models.CharField(max_length=16, blank=True)  # apt, dnf, pacman, zypper
    docs_url = models.URLField(blank=True)
    accent_color = models.CharField(max_length=7, default="#6b7280")  # для UI-бейджей
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ("order", "name")

    def __str__(self):
        return self.name


class DistroRelease(models.Model):
    """Релиз дистрибутива. В v1 можно не заполнять и жить на Variant.applies_to."""

    distro = models.ForeignKey(Distro, on_delete=models.CASCADE, related_name="releases")
    version = models.CharField(max_length=32)            # "24.04", "40", "rolling"
    codename = models.CharField(max_length=32, blank=True)  # "noble", "heisenbug"
    released_on = models.DateField(null=True, blank=True)
    eol_on = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=True)

    class Meta:
        ordering = ("distro__name", "-released_on")
        constraints = [
            models.UniqueConstraint(fields=("distro", "version"), name="uniq_release_per_distro"),
        ]

    def __str__(self):
        return f"{self.distro.name} {self.version}"


class Tag(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=64)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Note(models.Model):
    """Статья. Одна заметка = одна задача/утилита/концепция (атомарно!)."""

    class Kind(models.TextChoices):
        TASK = "task", "Задача"
        TOOL = "tool", "Утилита"
        CONCEPT = "concept", "Концепция"

    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        REVIEW = "review", "На проверке"
        PUBLISHED = "published", "Опубликовано"
        STALE = "stale", "Устарело"

    class Difficulty(models.TextChoices):
        EASY = "easy", "Просто"
        MEDIUM = "medium", "Средне"
        HARD = "hard", "Сложно"

    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.TASK)
    slug = models.SlugField(max_length=120, unique=True)   # латиница, генерируется транслитом
    title = models.CharField(max_length=160)               # «Открыть порт 80 в файрволе»
    summary = models.CharField(max_length=300)             # одно предложение для выдачи
    body_md = models.TextField(blank=True)                 # markdown, общая часть

    tags = models.ManyToManyField(Tag, blank=True, related_name="notes")
    related = models.ManyToManyField("self", blank=True, symmetrical=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    difficulty = models.CharField(max_length=6, choices=Difficulty.choices, default=Difficulty.EASY)
    # для kind == TOOL
    binary_name = models.CharField(max_length=64, blank=True)
    man_url = models.URLField(blank=True)

    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                               on_delete=models.SET_NULL, related_name="notes")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    # денормализованный поисковый блоб (пересобирается сервисом) + tsvector
    search_document = models.TextField(blank=True, editable=False)
    search_vector = SearchVectorField(null=True, editable=False)

    class Meta:
        ordering = ("-updated_at",)
        indexes = [
            models.Index(fields=("status", "-updated_at")),
            models.Index(fields=("kind", "status")),
            GinIndex(fields=["search_vector"], name="note_search_gin"),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("wiki:note_detail", kwargs={"slug": self.slug})


class Variant(models.Model):
    """Решение задачи на конкретном дистрибутиве. Ячейка матрицы."""

    class Verification(models.TextChoices):
        UNVERIFIED = "unverified", "Не проверено"
        TESTED = "tested", "Проверено"
        OUTDATED = "outdated", "Устарело"

    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name="variants")
    distro = models.ForeignKey(Distro, on_delete=models.PROTECT, related_name="variants")
    release = models.ForeignKey(DistroRelease, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="variants")

    title = models.CharField(max_length=160, blank=True)   # если формулировка отличается
    body_md = models.TextField(blank=True)                 # нюансы именно этого дистрибутива
    applies_to = models.CharField(max_length=120, blank=True)  # «с 22.04», если не заводим релизы
    caveats = models.TextField(blank=True)                 # «сломает X, если Y»

    verification = models.CharField(max_length=10, choices=Verification.choices,
                                    default=Verification.UNVERIFIED)
    verified_at = models.DateField(null=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    worked_count = models.PositiveIntegerField(default=0)   # денормализация для сортировки
    failed_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("position", "distro__order")
        constraints = [
            # одна ячейка на (заметка, дистрибутив, релиз); NULL = «все релизы»
            models.UniqueConstraint(
                fields=("note", "distro", "release"),
                name="uniq_variant_note_distro_release",
                nulls_distinct=False,   # Django >= 5.0, PostgreSQL >= 15
            ),
        ]

    def __str__(self):
        return f"{self.note.title} @ {self.distro.name}"


class Snippet(models.Model):
    """Команда или фрагмент конфига внутри варианта."""

    class Shell(models.TextChoices):
        BASH = "bash", "bash"
        SH = "sh", "sh"
        POWERSHELL = "pwsh", "PowerShell"
        CONFIG = "config", "конфиг"
        TEXT = "text", "текст"

    class Danger(models.TextChoices):
        SAFE = "safe", "Безопасно"
        SUDO = "sudo", "Нужен root"
        DESTRUCTIVE = "destructive", "Разрушительно"
        IRREVERSIBLE = "irreversible", "Необратимо"

    variant = models.ForeignKey(Variant, on_delete=models.CASCADE, related_name="snippets")
    label = models.CharField(max_length=140, blank=True)   # «Проверить, что порт слушается»
    code = models.TextField()
    shell = models.CharField(max_length=8, choices=Shell.choices, default=Shell.BASH)
    danger = models.CharField(max_length=12, choices=Danger.choices, default=Danger.SAFE)
    is_primary = models.BooleanField(default=False)        # выводится в блоке TL;DR
    expected_output = models.TextField(blank=True)         # «как понять, что сработало»
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "id")

    def __str__(self):
        return self.label or self.code[:40]


class Source(models.Model):
    class Kind(models.TextChoices):
        OFFICIAL = "official", "Официальная документация"
        MAN = "man", "man page"
        COMMUNITY = "community", "Сообщество"
        BOOK = "book", "Книга/курс"

    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name="sources")
    title = models.CharField(max_length=200)
    url = models.URLField()
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.OFFICIAL)
    checked_at = models.DateField(null=True, blank=True)   # когда ссылку проверяли


class Feedback(models.Model):
    variant = models.ForeignKey(Variant, on_delete=models.CASCADE, related_name="feedback")
    worked = models.BooleanField()
    comment = models.TextField(blank=True)
    distro_seen = models.CharField(max_length=64, blank=True)  # что реально стояло у читателя
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL)
    fingerprint = models.CharField(max_length=64, blank=True)  # hash(ip + ua + SECRET)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("variant", "-created_at"))]
```

### 3.3 Спорные решения и почему так

**Одна модель `Note` для задач, утилит и концепций (`kind`).** Альтернатива — три таблицы. Плюс одной: единый поиск, единые теги, единые связи, один роут `/n/<slug>/`. Минус: часть полей не используется (у концепции нет `binary_name`). Это дешевле, чем три почти одинаковых CRUD. Если на защите спросят «почему не нормализовали» — ответ: *«дискриминатор + редкие опциональные поля дешевле трёх таблиц с одинаковым поведением; при росте я вынесу `ToolProfile` в OneToOne»*.

**`generic` как строка в `Distro`, а не `NULL` в `Variant.distro`.** `NULL` в FK ломает фильтры и уникальные индексы, плюс заставляет везде писать `Q(distro=x) | Q(distro__isnull=True)`. Строка `slug='generic'` с `family='other'` решает всё за 0 строк кода. В `Distro` она помечается `order=0` и не показывается в переключателе как «дистрибутив» — только как фолбэк.

**`release` — опционально.** В v1 хватит `applies_to = "с 22.04"`. Полноценные релизы (с EOL и предупреждением «Ubuntu 20.04 больше не поддерживается») — это v2. Заводить таблицу релизов сразу стоит только если хотите фичу «покажи, что устарело» — она красивая, но съест день.

**`nulls_distinct=False`.** Нужен, чтобы `('порт-80', ubuntu, NULL)` нельзя было завести дважды. Требует Django ≥ 5.0 и PostgreSQL ≥ 15. Если БД старее — либо два частичных уникальных индекса (`release IS NULL` / `release IS NOT NULL`), либо sentinel-релиз `rolling`. Упомяните это в README — такие детали любят на защите.

**Счётчики `worked_count` / `failed_count` денормализованы.** Иначе сортировка «самые полезные» делает `COUNT(*)` подзапросом на каждую строку. Обновляем через `F()` в сервисе `record_feedback()` — одна строка, атомарно.

**`search_document` — денормализованный блоб.** Поиск должен находить **команды** («ufw allow 80»), а они лежат в `Snippet`, через два join'а от `Note`. `SearchVector` по связанным таблицам в индексе не построить. Поэтому при сохранении собираем текст заметки + всех вариантов + всех сниппетов в одно поле и индексируем его. Это классический и абсолютно рабочий приём.

**Теги — своя M2M, а не `django-taggit`.** Нужны страницы тегов, описания, сортировка, иконки. `taggit` сэкономит 20 строк и добавит зависимость и неудобный API.

**История — `django-simple-history`, а не своя `Revision`.** Своя история = снапшоты JSON, диффы, восстановление, UI. Библиотека даёт `note.history.all()`, `as_of`, `diff_against` из коробки. На защите это выглядит как «продумано», а не как «схалявил».

### 3.4 ER-диаграмма

```mermaid
erDiagram
    DISTRO ||--o{ DISTRO_RELEASE : has
    DISTRO ||--o{ VARIANT : "solved on"
    DISTRO_RELEASE |o--o{ VARIANT : "narrows"
    NOTE ||--o{ VARIANT : "has"
    VARIANT ||--o{ SNIPPET : contains
    VARIANT ||--o{ FEEDBACK : receives
    NOTE ||--o{ SOURCE : cites
    NOTE }o--o{ TAG : tagged
    NOTE }o--o{ NOTE : related
    USER ||--o{ NOTE : authors
```

---

## 4. Логика выбора варианта (самое важное место в приложении)

Пользователь заходит на `/n/open-port-80/`, у него в куке `preferred_distro=fedora`. Сервер должен отрендерить **правильный** вариант сразу, без мигания и без JS-догрузки.

```python
# apps/wiki/selectors.py
def resolve_variant(note, distro, release=None):
    """Возвращает (variant, match_kind). match_kind нужен для честного бейджа в UI."""
    qs = note.variants.exclude(verification=Variant.Verification.OUTDATED)

    if release:
        v = qs.filter(distro=distro, release=release).first()
        if v:
            return v, "exact"          # «точно для Fedora 41»
    v = qs.filter(distro=distro, release__isnull=True).first()
    if v:
        return v, "distro"             # «для Fedora, версия не уточнена»
    v = qs.filter(distro__family=distro.family, release__isnull=True).first()
    if v:
        return v, "family"             # «для Debian-семейства» (apt подходит и Ubuntu)
    v = qs.filter(distro__slug="generic", release__isnull=True).first()
    if v:
        return v, "generic"            # «работает в любом дистрибутиве»
    return None, "none"                # «для Fedora пока нет решения» → CTA «предложить»
```

Правила:
- **Приоритет:** точный релиз → дистрибутив → семейство → generic → пусто.
- **Бейдж обязателен.** Если показан fallback, пользователь должен видеть «Это решение для Debian, на Ubuntu должно работать — apt тот же», иначе он скопирует `dnf` на Ubuntu и обвинит вас.
- **`match_kind` не хранится в БД**, вычисляется на лету. Не пытайтесь «сохранить похожесть».

---

## 5. Поиск

### 5.1 Почему не `icontains`

`icontains` не знает про морфологию: «порты», «портов», «порт» — разные строки. На русском это критично. Плюс нет ранжирования: заголовок и тело весят одинаково.

### 5.2 Рабочая схема на PostgreSQL

**Индекс** — собираем в `Note.save()`:

```python
def rebuild_search_document(note: Note) -> None:
    parts = [note.title, note.summary, note.body_md]
    for v in note.variants.select_related("distro").prefetch_related("snippets"):
        parts += [v.title, v.body_md, v.applies_to, v.caveats, v.distro.name]
        parts += [f"{s.label}\n{s.code}\n{s.expected_output}" for s in v.snippets.all()]
    Note.objects.filter(pk=note.pk).update(
        search_document="\n".join(p for p in parts if p),
        search_vector=(
            SearchVector("search_document", config="russian", weight="A")
            + SearchVector("search_document", config="english", weight="B")
        ),
    )
```

`SearchVector` в `update()` работает через SQL-выражение на стороне БД — то есть индексируется **уже сохранённый** `search_document`. Поэтому два `update`-поля в одном вызове корректны: PostgreSQL вычисляет `search_vector` из значения `search_document` в той же строке. (Если сомневаетесь — сначала `update(search_document=...)`, потом отдельно `update(search_vector=SearchVector(...))`.)

**Запрос:**

```python
def search_notes(q: str):
    if not q.strip():
        return Note.objects.none()
    query = (
        SearchQuery(q, config="russian", search_type="websearch")
        | SearchQuery(q, config="english", search_type="websearch")
    )
    return (
        Note.objects.filter(status=Note.Status.PUBLISHED)
        .annotate(rank=SearchRank("search_vector", query))
        .filter(rank__gt=0.01)
        .order_by("-rank")
    )
```

Два конфига в одном запросе — правильный компромисс для смешанного RU/EN контента: «настройка сети» находится русским стеммером, `systemctl` — английским (а `systemctl` ещё и не стеммится, остаётся как есть).

**Фолбэк от опечаток** — `pg_trgm`:

```python
# миграция: from django.contrib.postgres.operations import TrigramExtension; TrigramExtension()
qs.annotate(sim=TrigramSimilarity("title", q)).filter(sim__gt=0.25)
```

Показываем блоком «Возможно, вы имели в виду…». Это 20 строк и выглядит очень выигрышно на демо.

**Если FTS начнёт сопротивляться** (бывает при агрессивных стоп-словах): упростите до `icontains(f" {q}")` по `search_document` + `rank` через `Case/When` по совпадению в заголовке. Работает, честно, но хуже. Не застревайте на поиске больше одного вечера — это не ядро проекта.

### 5.3 Поиск по дистрибутиву

Фильтр `?distro=arch` не должен прятать задачи, у которых есть только `generic`-вариант. Поэтому:

```python
qs = qs.filter(
    Q(variants__distro=distro) | Q(variants__distro__slug="generic")
).distinct()
```

И в выдаче бейдж «универсальное» / «для Arch».

---

## 6. Архитектура приложения

### 6.1 Слои

```
HTTP  →  views (тонкие)  →  selectors (чтение) / services (запись)  →  models  →  PostgreSQL
                ↓
        templates + HTMX-партиалы
```

Правило, которое стоит записать в `AGENTS.md` и требовать от ИИ-агента:

- **`views`** — только разбор запроса, вызов селектора/сервиса, выбор шаблона. Никакой бизнес-логики.
- **`selectors.py`** — все «умные» чтения: `resolve_variant`, `search_notes`, `list_notes`, `coverage_matrix`. Возвращают queryset/датаклассы.
- **`services.py`** — все «умные» записи: `save_note`, `publish_note`, `record_feedback`, `rebuild_search_document`. Транзакции здесь.
- **`models`** — поля, констрейнты, `__str__`, `get_absolute_url`, короткие свойства. Без `requests`, без писем, без `print`.

Это не «корпоративная архитектура ради архитектуры»: у вас будет 3–4 места, где нужна одинаковая логика (админка, публичная вьюха, management-команда, тесты). Без селекторов вы её продублируете и разойдётесь.

### 6.2 Структура проекта

```
linuxwiki/
├── manage.py
├── pyproject.toml            # uv, ruff, pytest, deps
├── docker-compose.yml        # web + postgres
├── Dockerfile
├── .env.example
├── AGENTS.md                 # конвенции для ИИ-агента (важно!)
├── README.md                 # запуск, архитектура, ERD, скриншоты
├── config/
│   ├── settings/{base,dev,prod}.py
│   ├── urls.py
│   ├── wsgi.py / asgi.py
├── apps/
│   ├── wiki/
│   │   ├── models.py  admin.py  selectors.py  services.py  views.py  urls.py
│   │   ├── forms.py   signals.py
│   │   ├── templatetags/wiki_tags.py
│   │   └── management/commands/
│   │       ├── seed_demo.py          # демо-контент за 1 команду
│   │       ├── rebuild_search.py     # пересобрать все search_vector
│   │       └── coverage.py           # матрица покрытия в консоль
│   ├── search/            # views + urls (или просто внутри wiki/)
│   └── feedback/          # приём голосов + rate limit
├── templates/
│   ├── base.html
│   ├── components/{_header,_search,_distro_switch,_snippet,_variant,_feedback,_pagination}.html
│   ├── wiki/{note_list,note_detail,note_compare,tag_detail,distro_detail,coverage}.html
│   └── search/results.html
├── static/{css/app.css, js/app.js, img/}
├── content/               # опционально: markdown-сиды для seed_demo
└── tests/{test_models,test_selectors,test_views,test_search,test_feedback}.py
```

Два приложения (`wiki`, `feedback`) — достаточно. Не плодите `core/`, `common/`, `utils/` — туда складывают мусор.

### 6.3 URL-схема

| URL | Что |
| --- | --- |
| `/` | поиск + популярные задачи + переключатель дистрибутива |
| `/n/<slug>/` | заметка; вариант выбирается по куке `preferred_distro` |
| `/n/<slug>/?distro=arch` | тот же экран, явный дистрибутив (шарящаяся ссылка) |
| `/n/<slug>/compare/?d=ubuntu,fedora,arch` | сравнение вариантов бок о бок |
| `/tasks/` | список задач с фильтрами `?distro=&tag=&difficulty=` |
| `/tools/` | справочник утилит |
| `/tags/<slug>/`, `/distros/<slug>/` | навигация по второму измерению |
| `/search/?q=...` | полная выдача |
| `/coverage/` | матрица «задача × дистрибутив» (публичная, это фича!) |
| `/feedback/<variant_id>/` | POST, HTMX-ответ — партиал |
| `/about/` | что это, методология, дисклеймер «проверяйте на тестовой машине» |

Слаги латиницей: `/n/open-port-80/`, а не `/n/открыть-порт-80/`. Django `slugify` на кириллице вернёт пустую строку — **обязательно** транслит (`python-slugify` + `unidecode`) либо ручной ввод слага в админке с валидацией. Это грабли, на которые наступают все русскоязычные проекты.

### 6.4 HTMX vs SPA vs ванильный JS

Вы просили «Django Template + JS». Три варианта:

| Вариант | Плюсы | Минусы | Вердикт |
| --- | --- | --- | --- |
| Чистый SSR + минимум JS | Просто, быстро, SEO | Перезагрузка при смене дистрибутива | Базовый уровень (обязателен) |
| **HTMX** | Обмен партиалами, 0 JSON-API, работает с формами Django, прогрессивное улучшение | Нужно аккуратно с `hx-*` и CSRF | **Рекомендую** |
| SPA (React/Vue) + DRF | «Модно» | +2 слоя, +неделя, SEO, дублирование логики | Не для этого проекта |

HTMX-сценарии (каждый — 5–15 строк):
1. Переключение дистрибутива в шапке → `hx-get="/n/<slug>/?distro=fedora"` → `hx-target="#variant-panel"` → `hx-swap="innerHTML"` → `hx-push-url="true"`. Заодно `hx-set` куки через ответ (`HX-Trigger` или просто Set-Cookie на сервере).
2. Поиск с задержкой: `hx-get="/search/" hx-trigger="keyup changed delay:300ms" hx-target="#results"`.
3. Голос «сработало/не сработало» → `hx-post` → возвращаем партиал со счётчиками.
4. Кнопка «копировать» — **не HTMX**, 10 строк ванильного JS + `navigator.clipboard.writeText`.

Важно: **всё должно работать без JS**. Формы — обычный POST с редиректом, поиск — обычный GET. HTMX только ускоряет. Это и SEO, и запас прочности на демо (если JS упадёт — сайт жив).

### 6.5 Настройки

- `config/settings/base.py` + `dev.py` + `prod.py`, выбор через `DJANGO_SETTINGS_MODULE`.
- Секреты — только из env (`django-environ` или `dj-database-url` + `os.environ`), `.env.example` в репозитории.
- `DEBUG=False` в prod, `ALLOWED_HOSTS` из env, `SECURE_*` включены, `CSRF_TRUSTED_ORIGINS`.
- Статика: `collectstatic` + WhiteNoise (не нужен nginx для статики на старте).
- Логи — в stdout (12-factor), ошибки — Sentry (бесплатный тариф, 15 минут на подключение).
- Кэш: `LocMemCache` в dev, Redis — только если реально понадобится.

### 6.6 Зависимости (минимум, всё с обоснованием)

```
Django>=5.2,<6.0          # LTS на момент старта; если выйдет 6.2 LTS — берите её
psycopg[binary]           # драйвер PostgreSQL
gunicorn                  # WSGI-сервер
whitenoise                # статика без nginx
django-environ            # настройки из .env
django-simple-history     # история правок
markdown-it-py            # markdown → html (или mistune)
nh3                       # санитайзинг HTML (Rust ammonia), критично для XSS
django-htmx               # необязательно, но удобные хелперы
python-slugify            # транслит слагов
django-ratelimit          # антиспам на feedback
# dev
pytest, pytest-django, factory_boy, ruff, django-debug-toolbar
```

Чего **не** ставить: DRF (нет API), Celery (нет фоновых задач), Redis (нет), django-allauth (не нужно), Bootstrap/Tailwind CDN-сборку (свой CSS на 300 строк быстрее, чем борьба с утилитами). Если очень хочется CSS-фреймворк — возьмите **Pico.css** или **Simple.css** (classless, 10 КБ) и переопределите переменные.

---

## 7. Админка как основной инструмент

80% времени вы будете **писать контент**, а не код. Значит админка должна быть удобной.

```python
# apps/wiki/admin.py
class SnippetInline(admin.TabularInline):
    model = Snippet
    extra = 0
    fields = ("position", "label", "code", "shell", "danger", "is_primary", "expected_output")

class VariantInline(admin.StackedInline):
    model = Variant
    extra = 0
    show_change_link = True         # сниппеты редактируются на странице варианта
    fields = ("distro", "release", "verification", "verified_at", "position",
              "title", "applies_to", "body_md", "caveats")

@admin.register(Variant)
class VariantAdmin(admin.ModelAdmin):
    list_display = ("note", "distro", "verification", "worked_count", "failed_count")
    list_filter = ("distro", "verification")
    search_fields = ("note__title",)
    autocomplete_fields = ("note",)
    inlines = [SnippetInline]

@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "status", "updated_at")
    list_filter = ("kind", "status", "difficulty", "tags")
    search_fields = ("title", "summary", "search_document")
    prepopulated_fields = {"slug": ("title",)}   # только для латинских заголовков!
    filter_horizontal = ("tags", "related")
    inlines = [VariantInline]
    fieldsets = (
        ("Основное", {"fields": ("kind", "title", "slug", "summary", "status", "difficulty")}),
        ("Текст", {"fields": ("body_md",)}),
        ("Метаданные", {"fields": ("tags", "related", "author", "published_at")}),
    )
```

Грабли: **вложенные инлайны в Django не поддерживаются** (сниппеты внутри вариантов внутри заметки). Не тащите `django-nested-admin` — вместо этого `show_change_link=True` и редактирование варианта на его странице. Пользователь админки (вы) переживёт два клика, а вы сэкономите день.

Второй грабли: `prepopulated_fields` с кириллицей даёт пустой слаг. Решение — переопределить `save_model` и генерировать слаг транслитом, либо (проще) держать английские `title` в админке и русский `title_ru`… нет, не надо. Просто транслит:

```python
from slugify import slugify
note.slug = note.slug or slugify(note.title)   # python-slugify умеет транслит
```

---

## 8. Шаблоны и UI

### 8.1 Ключевые компоненты

- **`_snippet.html`** — самое важное в приложении. Содержит: `label`, `<pre><code>` с горизонтальным скроллом, кнопку «копировать», бейдж опасности (`sudo` / «разрушительно»), опционально «ожидаемый вывод». Без него проект не имеет смысла.
- **`_variant.html`** — карточка «дистрибутив / статус проверки / тело / сниппеты / голосование».
- **`_distro_switch.html`** — селект в шапке; активный дистрибутив подсвечен цветом (`accent_color`).
- **`_note_card.html`** — карточка в выдаче: заголовок, summary, бейджи «есть для вашего дистрибутива» / «только универсальное», теги.

### 8.2 UX-принципы (это и есть «удобно использовать»)

1. **Поиск в центре главной**, автофокус. `/` фокусирует поиск.
2. **Дистрибутив запоминается** (cookie + сессия), но **не запирает**: на каждой странице видно, какой выбран, и меняется одним кликом.
3. **TL;DR сверху.** Одна команда, которую можно скопировать не читая. 90% визитов — за этим.
4. **Честные бейджи**: «Проверено на Fedora 40», «Не проверено», «Устарело (2023)». Никакой лжи — это ваша репутация.
5. **Сравнение дистрибутивов** — одна кнопка, две-три колонки, разница видна глазом. Сильно на демо и почти бесплатно (данные уже есть).
6. **Матрица покрытия** `/coverage/` — таблица «задача × дистрибутив» с галочками. Показывает и пользователю (что вообще есть), и вам (что писать дальше). Фича-визитка.
7. **Тёмная тема** через `prefers-color-scheme` + переключатель в `localStorage`. Дёшево, а выглядит дорого.
8. **Мобильный**: команды не переносятся, скроллятся; кнопка копирования не уезжает.
9. **Никаких модалок**, никаких «примите cookies» (вы не собираете cookies для трекинга — только `preferred_distro`).

### 8.3 Санитайзинг Markdown — обязательное правило

```python
import nh3
from markdown_it import MarkdownIt

_md = MarkdownIt("commonmark", {"html": False}).enable("table")

ALLOWED = {
    "p", "br", "strong", "em", "code", "pre", "ul", "ol", "li", "blockquote",
    "h2", "h3", "h4", "a", "table", "thead", "tbody", "tr", "th", "td", "hr",
}
ATTRS = {"a": {"href", "title", "rel"}, "code": {"class"}}

def render_markdown(text: str) -> str:
    html = _md.render(text or "")
    return nh3.clean(html, tags=ALLOWED, attributes=ATTRS, link_rel="noopener nofollow")
```

Используйте `mark_safe` **только** на результате этой функции. Никогда — на сыром поле из БД. Даже если пишете контент только вы: однажды захотите пустить редактора, и это станет дырой.

Также: **сервер никогда не исполняет команды из сниппетов**. Никаких «кнопка запустить» — это мгновенный RCE и провал на защите.

---

## 9. Контент: что писать и в каком объёме

### 9.1 Стандарт заметки (шаблон, зафиксируйте его)

```
## Проблема
Что болит, в каком виде формулирует пользователь.

## Решение кратко
Одна команда (она же is_primary сниппет).

## Шаги
1. ...
2. ...

## Проверка
Как убедиться, что сработало (обязательный сниппет).

## Откат
Как вернуть как было.

## Частые ошибки
- «Permission denied» → забыли sudo.
- ...

## Источники
- официальная документация (модель Source)
```

Обязательный минимум для каждой заметки: **проблема + решение + проверка + откат + источник**. Без «проверки» заметка не публикуется — это то, что отличает базу рецептов от случайных постов.

### 9.2 Стартовый набор (15–20 заметок, идеально ложится на матрицу)

| # | Задача | generic | Ubuntu | Debian | Fedora | Arch |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Обновить систему | – | ✓ | ✓ | ✓ | ✓ |
| 2 | Установить пакет | – | ✓ | ✓ | ✓ | ✓ |
| 3 | Найти пакет по файлу | – | ✓ | ✓ | ✓ | ✓ |
| 4 | Установить Docker | – | ✓ | ✓ | ✓ | ✓ |
| 5 | Открыть порт в файрволе | – | ✓ | ✓ | ✓ | ✓ |
| 6 | Включить/запустить службу | ✓ (systemd) | ✓ | ✓ | ✓ | ✓ |
| 7 | Посмотреть логи службы | ✓ (journalctl) | ✓ | ✓ | ✓ | ✓ |
| 8 | Кто занял порт 80 | ✓ (ss) | ✓ | ✓ | ✓ | ✓ |
| 9 | Что съело диск | ✓ (du/ncdu) | ✓ | ✓ | ✓ | ✓ |
| 10 | Сменить часовой пояс | – | ✓ | ✓ | ✓ | ✓ |
| 11 | Сменить hostname | – | ✓ | ✓ | ✓ | ✓ |
| 12 | Добавить пользователя в sudo | – | ✓ | ✓ | ✓ | ✓ |
| 13 | SSH-ключи | ✓ | ✓ | ✓ | ✓ | ✓ |
| 14 | Смонтировать диск (fstab) | – | ✓ | ✓ | ✓ | ✓ |
| 15 | Настроить статический IP | – | ✓ | ✓ | – | ✓ |
| 16 | Посмотреть версию ОС | ✓ | ✓ | ✓ | ✓ | ✓ |
| 17 | Найти большие файлы | ✓ | ✓ | ✓ | ✓ | ✓ |
| 18 | Cron / systemd timer | – | ✓ | ✓ | ✓ | ✓ |

Заметки 6, 7, 8, 9, 13, 16, 17 — чистый `generic`, одна колонка. Остальные — 4 варианта. Итого ~15 заметок и ~55 вариантов: **это уже выглядит как полноценный продукт**, а пишется за 2–3 вечера, если не перфекционировать.

### 9.3 Дистрибутивы для v1

`generic`, `ubuntu`, `debian`, `fedora`, `arch`. openSUSE (zypper) — бонус, если останется время: добавляет третий пакетный менеджер и делает матрицу «настоящей».

Ubuntu и Debian технически почти идентичны, но **держать их отдельно всё равно нужно** — это разные имена пакетов, разные репозитории (PPA vs backports) и разные версии. Плюс поле `family` даёт фолбэк «решение для Debian подойдёт Ubuntu».

### 9.4 Импорт/экспорт

- `seed_demo.py` — создаёт 5 дистрибутивов, теги и 15 заметок из `content/*.md` с YAML-фронтматтером. Одна команда — и на защите есть наполненный сайт, даже если БД потеряли.
- `dumpdata` / markdown-экспорт — бэкап контента в git. Это ваш аргумент «контент не заперт в базе».
- **Не копируйте Arch Wiki дословно** (CC BY-SA требует той же лицензии на производное). Пересказывайте и ссылайтесь.

---

## 10. Обратная связь — фича, которая даёт данные

```python
# apps/wiki/services.py
from django.db.models import F

def record_feedback(variant: Variant, *, worked: bool, comment: str = "", fingerprint: str = "") -> Feedback:
    fb = Feedback.objects.create(
        variant=variant, worked=worked, comment=comment[:2000], fingerprint=fingerprint
    )
    Variant.objects.filter(pk=variant.pk).update(
        worked_count=F("worked_count") + int(worked),
        failed_count=F("failed_count") + int(not worked),
    )
    return fb
```

Плюс:
- `django-ratelimit` — 5 голосов/час с IP; `fingerprint = sha256(ip + ua + SECRET)`.
- Комментарий обязателен при «не сработало» — иначе вы не узнаете, почему.
- В админке — список «варианты с `failed_count > worked_count`» и «не проверено > 60 дней». Это ваш TODO-лист по контенту.

Почему это важно для оценки: вы показываете **петлю обратной связи** (данные → приоритизация правок). Это ровно то, чего нет у «просто вики».

---

## 11. Тесты (минимум, который реально нужен)

```python
# tests/test_selectors.py
def test_exact_release_wins(ubuntu_release_2404, ubuntu_release_2204):
    ...
def test_falls_back_to_family_for_debian():
    # Ubuntu без варианта получает вариант Debian с match_kind="family"
def test_generic_is_last_resort():
    # Arch без вариантов получает generic
def test_outdated_variant_is_never_served():
    ...
```

Обязательно покрыть:
1. `resolve_variant` — все 5 ветвей приоритета (это логика, на которой всё держится).
2. Уникальность варианта `(note, distro, release IS NULL)`.
3. `rebuild_search_document` включает код сниппетов (иначе поиск по командам молча ломается).
4. Поиск находит по русской морфологии («порты» → «порт»).
5. Публичная страница возвращает 404 для `status=draft` и 200 для `published`.
6. POST `feedback` без CSRF → 403; с CSRF → 302 и инкремент счётчика.

`pytest-django` + `factory_boy`. Это ~150 строк тестов и они спасут вас, когда ИИ-агент «улучшит» селектор.

---

## 12. Деплой

```
docker-compose:
  web    → gunicorn config.wsgi, healthcheck /healthz
  db     → postgres:16, volume, pg_dump по cron
  caddy  → reverse proxy + автоматический HTTPS (или Fly.io/Render)
```

- `python manage.py check --deploy` в CI.
- Миграции — отдельным шагом при деплое, не в `entrypoint` (иначе гонки).
- Бэкап: ночной `pg_dump | gzip` + ротация 7 дней. Плюс `dumpdata` контента в git раз в неделю.
- Бесплатные варианты для студента: Fly.io (web + Postgres), Render (free web засыпает — для демо нормально), или VPS за 200 ₽ + Caddy.
- **Обязательно** публичный URL на защите. Работающий сайт по ссылке производит в разы большее впечатление, чем 20 скриншотов.

---

## 13. План работ (вечера по 2–3 часа)

| Этап | Что | Вечера | Результат |
| --- | --- | --- | --- |
| M0 | Каркас: uv, settings split, docker-compose, Postgres, пустой `base.html`, `/healthz` | 1 | `runserver` видит БД |
| M1 | Модели + миграции + админка + тесты констрейнтов | 2 | Можно вбивать контент |
| M2 | 10–15 заметок (сначала generic, потом 4 дистрибутива) | 2–3 | Есть данные для UI |
| M3 | Публичные страницы: список, detail, теги, дистрибутивы, `resolve_variant` | 2 | Сайт работает без JS |
| M4 | Поиск (FTS + триграмма) + HTMX-переключение дистрибутива | 2 | Главная фича |
| M5 | Feedback + счётчики + сравнение + `/coverage/` | 2 | Фичи-визитки |
| M6 | Полировка: тёмная тема, копирование, пустые состояния, 404, about | 1–2 | Выглядит как продукт |
| M7 | Тесты, деплой, README + ERD + скриншоты + сценарий демо | 2 | Готово к защите |

Итого ~14–16 вечеров. **Что резать первым, если не успеваете:** `/coverage/` → сравнение → триграммы → `DistroRelease` → тёмная тема. **Что резать нельзя:** `resolve_variant`, копирование сниппетов, поиск, админка, деплой.

---

## 14. Вайб-кодинг: как не утонуть с ИИ-агентом

Это половина вашей оценки, поэтому отдельный раздел.

1. **`AGENTS.md` в корне** — 30 строк конвенций: стек и версии, структура, «views тонкие, логика в selectors/services», «не добавляй зависимости без спроса», «после изменений в моделях — миграция + тест», «весь текст UI на русском, код на английском», «никогда не `mark_safe` без `nh3`». Агент читает это каждый раз — экономит кучу токенов и правок.
2. **Один шаг = один коммит.** «Добавь модель Variant + миграцию + тест на уникальность» — да. «Сделай мне вики» — нет.
3. **Сначала план, потом код.** Просите: «предложи план из 5 шагов, ничего не меняй». Читаете, правите, потом «делай шаг 1».
4. **Никогда не принимайте миграции вслепую.** Открывайте файл, смотрите `AddField`/`AlterField`. Агенты любят «починить» миграцию руками и получить расхождение с моделями.
5. **Гоняйте тесты после каждого шага.** `pytest -q` + `manage.py check`. Если тест упал — не просите «исправь всё», просите объяснить.
6. **Осторожно с галлюцинациями API.** Типичные: `nulls_distinct` (нужен Django ≥ 5.0 + PG ≥ 15), `SearchVectorField` на SQLite, `TrigramExtension` без прав на `CREATE EXTENSION`, `hx-*` атрибуты, которых нет. Проверяйте в документации.
7. **Пишите тесты до фичи, а не после** — и просите агента их не трогать, когда он «улучшает» код. Тест — ваш детектор регрессий.
8. **Держите `seed_demo` рабочим.** Это ваш «сброс к демо-состоянию» за 10 секунд до защиты.
9. **Не давайте агенту доступ к прод-БД и секретам.** `.env` в `.gitignore`, ключи только в окружении.

---

## 15. Что дальше (после защиты, не в v1)

1. **RAG-ассистент** поверх своих же заметок: `pgvector` + эмбеддинги + «ответ с цитатами на заметки». Осмысленно **потому что** у вас есть структурированная, проверенная база — в отличие от «чат по интернету».
2. **Генератор команд**: выбрали задачу + дистрибутив → получили готовый скрипт с комментариями (из сниппетов, не из LLM).
3. **Релизы и EOL**: предупреждения «Ubuntu 20.04 EOL, обновитесь», фильтр по актуальным версиям.
4. **Проверка в контейнере**: сниппет прогоняется в `docker run ubuntu:24.04` и получает бейдж «автоматически проверено». Технически реально, но это уже дипломная, а не курсовой масштаб.
5. **Публичные предложения правок** (не свободная вики): читатель присылает diff → вы approve.
6. **Импорт man-страниц** для раздела утилит.

---

## 16. Риски и как их снимать

| Риск | Вероятность | Что делать |
| --- | --- | --- |
| Утонули в контенте, нет времени на код | Высокая | Сначала код + 5 заметок, остальное добивать в M6 |
| Поиск «не ищет» | Средняя | Фолбэк на `icontains` за 20 минут, не более одного вечера |
| Дизайн съел неделю | Высокая | Pico.css / Simple.css + 300 строк своего CSS, и хватит |
| Агент сломал селектор | Средняя | Тесты из §11 + коммиты |
| XSS через markdown | Средняя | `nh3` всегда, `mark_safe` только после него |
| Забыли про мобильные | Средняя | Проверяйте каждую страницу в DevTools на 375px |
| Сравнение с Arch Wiki «зачем это нужно» | Средняя | Ответ в `/about/`: кросс-дистрибутивная карта + русский язык + проверенность + минимальный путь, а не 40 экранов |
| Копирование чужих текстов | Низкая, но больно | Свои формулировки + `Source` со ссылками |

---

## 17. Вопросы, которые стоит решить до старта (мои рекомендации в скобках)

1. **Оценка за что?** Если это курс по Django — усильте бэкенд (тесты, сервисы, поиск, деплой). Если по фронтенду/UX — усильте HTMX, дизайн, доступность. (Уточните у преподавателя формулировку критериев и подстройте акценты.)
2. **Демо-контент руками или `seed_demo`?** (И то, и то: сид для воспроизводимости, пара заметок вручную через админку на демо.)
3. **Нужна ли авторизация читателей?** (Нет. Голос анонимный по fingerprint. Экономит неделю.)
4. **Русский интерфейс + русский контент?** (Да, и только так. i18n не добавляем. Но код, имена переменных, слаги — английские.)
5. **Hosting?** (VPS + Caddy или Fly.io. Публичный URL обязателен.)
6. **Название?** Что-то короткое и произносимое: `distrowiki`, `linuxrecipes`, `manos`, `ru-linux-howto`. Домен для защиты не обязателен, поддомен хостинга сойдёт.

---

## 18. Резюме одной страницей

- **Продукт:** курируемая база «задача → решение для дистрибутива», с копированием команд, статусом проверки и сравнением дистрибутивов.
- **Ядро модели:** `Note` (задача) × `Variant` (решение на дистрибутиве) × `Snippet` (команда). Плюс `Distro`, `Tag`, `Source`, `Feedback`.
- **Ядро логики:** `resolve_variant()` — приоритет «точный релиз → дистрибутив → семейство → generic».
- **Ядро UX:** поиск → страница → копирование. Дистрибутив запоминается. Бейджи не врут.
- **Стек:** Django 5.2 LTS, PostgreSQL 16, Django Templates + HTMX + 100 строк ванильного JS, WhiteNoise, Gunicorn, docker-compose.
- **Что не делаем:** SPA, DRF, LLM-чат, WYSIWYG, свободные правки, i18n, регистрация.
- **Скоуп:** 5 дистрибутивов (включая `generic`), 15–20 заметок, ~55 вариантов, 14–16 вечеров.
- **Фича-визитка на демо:** матрица покрытия `/coverage/` + сравнение дистрибутивов бок о бок + честные статусы проверки.
