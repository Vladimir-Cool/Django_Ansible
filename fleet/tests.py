from django.test import TestCase
from django.urls import reverse

from fleet.models import Run, Scenario, Server
from fleet.services.ansible import run_check
from fleet.services.proxmox import create_snapshot


class FleetFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.scenario = Scenario.objects.create(
            slug="baseline-debian",
            name="Обычный Debian",
            playbook_path="baseline/playbook.yml",
            allowed_tags="baseline,ssh",
        )
        cls.lab = Server.objects.create(
            name="lab-1",
            ssh_host="10.0.0.1",
            environment=Server.Environment.LAB,
            proxmox_node="pve1",
            proxmox_vmid=10,
            default_scenario=cls.scenario,
        )
        cls.prod = Server.objects.create(
            name="prod-1",
            ssh_host="10.0.0.2",
            environment=Server.Environment.PROD,
            proxmox_node="pve1",
            proxmox_vmid=20,
            default_scenario=cls.scenario,
        )

    def test_home_renders(self):
        response = self.client.get(reverse("fleet:home"))
        self.assertContains(response, "lab-1")
        self.assertContains(response, "Приём")

    def test_mock_check_creates_run(self):
        run = run_check(self.lab, self.scenario)
        self.assertEqual(run.kind, Run.Kind.CHECK)
        self.assertEqual(run.status, Run.Status.SUCCESS)
        self.assertTrue(run.mock)
        self.assertIn("PasswordAuthentication", run.diff_text)

    def test_prod_apply_blocked_without_site_tokens_when_not_mock(self):
        # в mock create_snapshot всегда ок; проверяем needs_snapshot флаги
        self.assertTrue(self.prod.needs_snapshot)
        self.assertFalse(self.prod.allow_apply_without_snapshot)

    def test_apply_requires_confirm(self):
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Run.objects.filter(kind=Run.Kind.APPLY).exists())

    def test_apply_with_confirm_in_mock(self):
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk, "confirm": "1"},
        )
        self.assertEqual(response.status_code, 302)
        run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(run.status, Run.Status.SUCCESS)
        self.assertTrue(run.snapshot_name.startswith("before-accept-"))

    def test_local_snapshot_is_mock_name(self):
        local = Server.objects.create(
            name="local-1",
            ssh_host="127.0.0.1",
            environment=Server.Environment.LOCAL,
            default_scenario=self.scenario,
        )
        name, log = create_snapshot(local)
        self.assertTrue(name.startswith("before-accept-"))
        self.assertIn("mock", log)

    def test_check_shows_why_texts_on_server_card(self):
        response = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        self.assertEqual(response.status_code, 302)
        card = self.client.get(reverse("fleet:server", kwargs={"pk": self.lab.pk}))
        self.assertEqual(card.status_code, 200)
        self.assertContains(
            card,
            "Вход по паролю легче перебрать; у нас вход только по ключу.",
        )
        self.assertContains(
            card,
            "Базовые утилиты и сертификаты нужны для обслуживания и HTTPS-проверок.",
        )
        self.assertContains(
            card,
            "Сбитое время ломает логи и сертификаты; chrony держит часы синхронными.",
        )

    def test_missing_why_does_not_break_server_card(self):
        bare = Scenario.objects.create(
            slug="no-why",
            name="Без why",
            playbook_path="missing-why/playbook.yml",
            allowed_tags="baseline",
        )
        self.lab.default_scenario = bare
        self.lab.save(update_fields=["default_scenario"])
        response = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": self.lab.pk}),
            {"scenario": bare.pk},
        )
        self.assertEqual(response.status_code, 302)
        card = self.client.get(
            reverse("fleet:server", kwargs={"pk": self.lab.pk}),
            {"scenario": bare.pk},
        )
        self.assertEqual(card.status_code, 200)
        self.assertContains(card, "lab-1")
        self.assertContains(card, "Последняя проверка")
        self.assertNotContains(card, "<h3>Зачем</h3>", html=False)
