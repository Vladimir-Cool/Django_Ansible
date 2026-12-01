from django.db import models
from django.urls import reverse


class ProxmoxSite(models.Model):
    """Площадка Proxmox (один из многих гипервизоров)."""

    name = models.CharField("название", max_length=120)
    api_url = models.URLField("URL API", help_text="Например https://pve.example:8006")
    token_id = models.CharField("token id", max_length=120, blank=True)
    token_secret = models.CharField(
        "token secret",
        max_length=255,
        blank=True,
        help_text="Не коммитьте секрет. Лучше задавать через окружение позже.",
    )
    verify_ssl = models.BooleanField("проверять SSL", default=True)
    is_lab = models.BooleanField("учебная площадка", default=False)
    notes = models.TextField("заметки", blank=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "площадка Proxmox"
        verbose_name_plural = "площадки Proxmox"

    def __str__(self):
        kind = "lab" if self.is_lab else "prod"
        return f"{self.name} ({kind})"


class ProxmoxNode(models.Model):
    """Узел Proxmox внутри площадки."""

    site = models.ForeignKey(
        ProxmoxSite,
        on_delete=models.CASCADE,
        related_name="nodes",
        verbose_name="площадка Proxmox",
    )
    name = models.CharField(
        "имя узла",
        max_length=64,
        help_text="Как в Proxmox, например pve1",
    )

    class Meta:
        ordering = ("site__name", "name")
        verbose_name = "узел Proxmox"
        verbose_name_plural = "узлы Proxmox"
        constraints = [
            models.UniqueConstraint(
                fields=("site", "name"),
                name="fleet_proxmoxnode_site_name_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.name} · {self.site.name}"


class Scenario(models.Model):
    """Сценарий приёмки = Ansible playbook/role в git."""

    slug = models.SlugField(unique=True)
    name = models.CharField("название", max_length=160)
    description = models.TextField("зачем", blank=True)
    playbook_path = models.CharField(
        "путь к playbook",
        max_length=255,
        help_text="Относительно каталога scenarios/, например baseline/playbook.yml",
    )
    allowed_tags = models.CharField(
        "белый список тегов",
        max_length=255,
        blank=True,
        help_text="Через запятую. Пусто = все теги сценария.",
    )
    is_active = models.BooleanField("активен", default=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "сценарий"
        verbose_name_plural = "сценарии"

    def __str__(self):
        return self.name

    def tag_list(self):
        return [t.strip() for t in self.allowed_tags.split(",") if t.strip()]


class Server(models.Model):
    """Карточка сервера: SSH + привязка к Proxmox."""

    class Environment(models.TextChoices):
        LAB = "lab", "Учебный"
        PROD = "prod", "Боевой"
        LOCAL = "local", "Локальный (без Proxmox)"

    class Acceptance(models.TextChoices):
        NONE = "none", "Не принимался"
        ACCEPTED = "accepted", "Принят"
        CONDITIONAL = "conditional", "С оговорками"

    name = models.CharField("имя", max_length=120)
    ssh_host = models.CharField("SSH хост", max_length=255)
    ssh_port = models.PositiveIntegerField("SSH порт", default=22)
    ssh_user = models.CharField("SSH пользователь", max_length=64, default="root")
    ssh_key_path = models.CharField(
        "путь к ключу",
        max_length=512,
        blank=True,
        help_text="Абсолютный путь на машине приложения. Каталог ssh/ в git не хранится.",
    )
    role_label = models.CharField("роль", max_length=64, default="обычный")
    environment = models.CharField(
        max_length=10,
        choices=Environment.choices,
        default=Environment.LAB,
        verbose_name="контур",
    )
    site = models.ForeignKey(
        ProxmoxSite,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="servers",
        verbose_name="площадка Proxmox",
    )
    node = models.ForeignKey(
        ProxmoxNode,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="servers",
        verbose_name="узел Proxmox",
    )
    proxmox_vmid = models.PositiveIntegerField("VMID", null=True, blank=True)
    default_scenario = models.ForeignKey(
        Scenario,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="servers",
        verbose_name="сценарий по умолчанию",
    )
    acceptance_status = models.CharField(
        max_length=12,
        choices=Acceptance.choices,
        default=Acceptance.NONE,
        verbose_name="приёмка",
    )
    acceptance_notes = models.TextField("оговорки приёмки", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "сервер"
        verbose_name_plural = "серверы"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("fleet:server", kwargs={"pk": self.pk})

    @property
    def proxmox_node_name(self) -> str:
        return self.node.name if self.node_id else ""

    @property
    def needs_snapshot(self):
        return self.environment in {self.Environment.LAB, self.Environment.PROD}

    @property
    def allow_apply_without_snapshot(self):
        return self.environment == self.Environment.LOCAL


class Run(models.Model):
    """Прогон проверки или применения."""

    class Kind(models.TextChoices):
        CHECK = "check", "Проверка"
        SNAPSHOT = "snapshot", "Снимок"
        APPLY = "apply", "Применение"
        ROLLBACK = "rollback", "Откат снимка"

    class Status(models.TextChoices):
        PENDING = "pending", "Ждёт"
        RUNNING = "running", "Идёт"
        SUCCESS = "success", "Успех"
        FAILED = "failed", "Ошибка"
        BLOCKED = "blocked", "Заблокирован"

    server = models.ForeignKey(Server, on_delete=models.CASCADE, related_name="runs")
    scenario = models.ForeignKey(
        Scenario,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="runs",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    snapshot_name = models.CharField("снимок Proxmox", max_length=120, blank=True)
    command = models.CharField("команда / API", max_length=512, blank=True)
    exit_code = models.IntegerField("код выхода", null=True, blank=True)
    log = models.TextField("лог", blank=True)
    diff_text = models.TextField("diff", blank=True)
    mock = models.BooleanField("mock-режим", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "прогон"
        verbose_name_plural = "прогоны"

    def __str__(self):
        return f"{self.get_kind_display()} · {self.server} · {self.get_status_display()}"
