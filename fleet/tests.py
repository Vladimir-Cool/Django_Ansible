from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from fleet.models import ProxmoxNode, ProxmoxSite, Run, Scenario, Server
from fleet.services.ansible import run_check
from fleet.services.proxmox import SnapshotError, create_snapshot


def _site_with_node(name="PVE-lab", node_name="pve1", **site_kwargs):
    site = ProxmoxSite.objects.create(
        name=name,
        api_url=site_kwargs.pop("api_url", "https://pve.example:8006"),
        **site_kwargs,
    )
    node = ProxmoxNode.objects.create(site=site, name=node_name)
    return site, node


class DemoWalkthroughTests(TestCase):
    """Smoke: seed → список → check → confirm/снимок/apply → recheck → приёмка."""

    def test_seed_creates_site_scenario_lab_and_local(self):
        call_command("seed_fleet")
        self.assertTrue(ProxmoxSite.objects.filter(name="Lab Proxmox (demo)").exists())
        self.assertTrue(Scenario.objects.filter(slug="baseline-debian", is_active=True).exists())
        lab = Server.objects.get(name="lab-debian-01")
        self.assertEqual(lab.environment, Server.Environment.LAB)
        self.assertIsNotNone(lab.site_id)
        self.assertEqual(lab.node.name, "pve1")
        self.assertEqual(lab.proxmox_vmid, 101)
        local = Server.objects.get(name="local-dev")
        self.assertEqual(local.environment, Server.Environment.LOCAL)
        self.assertIsNone(local.site_id)
        self.assertIsNone(local.node_id)

    def test_seeded_mock_demo_walkthrough_on_http(self):
        call_command("seed_fleet")
        lab = Server.objects.get(name="lab-debian-01")
        scenario = Scenario.objects.get(slug="baseline-debian")

        home = self.client.get(reverse("fleet:home"))
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, "lab-debian-01")
        self.assertContains(home, "local-dev")
        self.assertContains(home, "Приём")

        card = self.client.get(reverse("fleet:server", kwargs={"pk": lab.pk}))
        self.assertEqual(card.status_code, 200)
        self.assertContains(card, "Проверить (check + diff)")
        self.assertContains(card, "Снимок и применить")

        check = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": lab.pk}),
            {"scenario": scenario.pk},
        )
        self.assertEqual(check.status_code, 302)
        check_run = Run.objects.get(kind=Run.Kind.CHECK)
        self.assertEqual(check_run.status, Run.Status.SUCCESS)
        self.assertTrue(check_run.mock)

        after_check = self.client.get(
            reverse("fleet:server", kwargs={"pk": lab.pk}),
            {"scenario": scenario.pk},
        )
        self.assertContains(after_check, "Последняя проверка")
        self.assertContains(after_check, "Зачем")

        apply = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": lab.pk}),
            {"scenario": scenario.pk, "confirm": "1"},
        )
        self.assertEqual(apply.status_code, 302)
        snap_run = Run.objects.get(kind=Run.Kind.SNAPSHOT)
        self.assertEqual(snap_run.status, Run.Status.SUCCESS)
        apply_run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(apply_run.status, Run.Status.SUCCESS)
        self.assertTrue(apply_run.snapshot_name.startswith("before-accept-"))
        self.assertTrue(apply_run.mock)
        self.assertIsNotNone(apply_run.command)
        self.assertEqual(apply_run.exit_code, 0)

        after_apply = self.client.get(
            reverse("fleet:server", kwargs={"pk": lab.pk}),
            {"scenario": scenario.pk, "run": apply_run.pk},
        )
        self.assertContains(after_apply, "Повторная проверка")
        self.assertContains(after_apply, "Этот прогон")

        recheck = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": lab.pk}),
            {"scenario": scenario.pk},
        )
        self.assertEqual(recheck.status_code, 302)
        recheck_run = Run.objects.filter(kind=Run.Kind.CHECK).order_by("-pk").first()
        self.assertIsNotNone(recheck_run)
        self.assertIn("расхождений нет", recheck_run.diff_text)

        accept = self.client.post(
            reverse("fleet:server_accept", kwargs={"pk": lab.pk}),
            {"status": "accepted", "notes": ""},
        )
        self.assertEqual(accept.status_code, 302)
        lab.refresh_from_db()
        self.assertEqual(lab.acceptance_status, Server.Acceptance.ACCEPTED)
        done = self.client.get(reverse("fleet:server", kwargs={"pk": lab.pk}))
        self.assertContains(done, "Принят")
        self.assertContains(done, f"#{apply_run.pk}")
        self.assertContains(done, f"#{recheck_run.pk}")


class FleetFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.scenario = Scenario.objects.create(
            slug="baseline-debian",
            name="Обычный Debian",
            playbook_path="baseline/playbook.yml",
            allowed_tags="baseline,ssh",
        )
        cls.site, cls.node = _site_with_node(name="PVE-flow", is_lab=True)
        cls.lab = Server.objects.create(
            name="lab-1",
            ssh_host="10.0.0.1",
            environment=Server.Environment.LAB,
            site=cls.site,
            node=cls.node,
            proxmox_vmid=10,
            default_scenario=cls.scenario,
        )
        cls.prod = Server.objects.create(
            name="prod-1",
            ssh_host="10.0.0.2",
            environment=Server.Environment.PROD,
            site=cls.site,
            node=cls.node,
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

    def test_apply_requires_confirm(self):
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Run.objects.filter(kind=Run.Kind.APPLY).exists())

    def test_prod_skip_snapshot_rejected_without_apply_run(self):
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.prod.pk}),
            {
                "scenario": self.scenario.pk,
                "confirm": "1",
                "skip_snapshot": "1",
            },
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

    def test_snapshot_failure_blocks_apply_without_success(self):
        with patch(
            "fleet.services.proxmox.create_snapshot",
            side_effect=SnapshotError("Proxmox API недоступен"),
        ):
            response = self.client.post(
                reverse("fleet:server_apply", kwargs={"pk": self.prod.pk}),
                {"scenario": self.scenario.pk, "confirm": "1"},
            )
        self.assertEqual(response.status_code, 302)
        snap = Run.objects.get(kind=Run.Kind.SNAPSHOT)
        self.assertEqual(snap.status, Run.Status.FAILED)
        blocked = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(blocked.status, Run.Status.BLOCKED)
        self.assertFalse(
            Run.objects.filter(
                kind=Run.Kind.APPLY, status=Run.Status.SUCCESS
            ).exists()
        )
        card = self.client.get(reverse("fleet:server", kwargs={"pk": self.prod.pk}))
        self.assertContains(card, "Заблокирован")

    def test_rollback_from_card_creates_run(self):
        self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk, "confirm": "1"},
        )
        apply_run = Run.objects.get(kind=Run.Kind.APPLY)
        response = self.client.post(
            reverse("fleet:server_rollback", kwargs={"pk": self.lab.pk}),
            {"snapshot_name": apply_run.snapshot_name},
        )
        self.assertEqual(response.status_code, 302)
        rollback = Run.objects.get(kind=Run.Kind.ROLLBACK)
        self.assertEqual(rollback.status, Run.Status.SUCCESS)
        self.assertEqual(rollback.snapshot_name, apply_run.snapshot_name)
        card = self.client.get(reverse("fleet:server", kwargs={"pk": self.lab.pk}))
        self.assertContains(card, f"#{rollback.pk}")
        self.assertContains(card, "Успех")

    def test_acceptance_status_saved_from_card(self):
        response = self.client.post(
            reverse("fleet:server_accept", kwargs={"pk": self.lab.pk}),
            {"status": "conditional", "notes": "chrony позже"},
        )
        self.assertEqual(response.status_code, 302)
        self.lab.refresh_from_db()
        self.assertEqual(self.lab.acceptance_status, Server.Acceptance.CONDITIONAL)
        self.assertEqual(self.lab.acceptance_notes, "chrony позже")
        card = self.client.get(reverse("fleet:server", kwargs={"pk": self.lab.pk}))
        self.assertContains(card, "С оговорками")
        self.assertContains(card, "chrony позже")

        accepted = self.client.post(
            reverse("fleet:server_accept", kwargs={"pk": self.lab.pk}),
            {"status": "accepted", "notes": ""},
        )
        self.assertEqual(accepted.status_code, 302)
        self.lab.refresh_from_db()
        self.assertEqual(self.lab.acceptance_status, Server.Acceptance.ACCEPTED)
        card = self.client.get(reverse("fleet:server", kwargs={"pk": self.lab.pk}))
        self.assertContains(card, "Принят")

    def test_local_snapshot_is_mock_name(self):
        local = Server.objects.create(
            name="local-1",
            ssh_host="127.0.0.1",
            environment=Server.Environment.LOCAL,
            default_scenario=self.scenario,
        )
        name, log, command = create_snapshot(local)
        self.assertTrue(name.startswith("before-accept-"))
        self.assertIn("mock", log)
        self.assertTrue(command)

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

    def test_recheck_after_apply_is_obvious_and_logged(self):
        apply_response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk, "confirm": "1"},
        )
        self.assertEqual(apply_response.status_code, 302)
        apply_run = Run.objects.get(kind=Run.Kind.APPLY)

        card_after_apply = self.client.get(
            reverse("fleet:server", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        self.assertEqual(card_after_apply.status_code, 200)
        self.assertContains(card_after_apply, "Повторная проверка")
        self.assertContains(card_after_apply, f"#{apply_run.pk}")

        recheck_response = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        self.assertEqual(recheck_response.status_code, 302)
        check_run = Run.objects.get(kind=Run.Kind.CHECK)
        self.assertEqual(check_run.status, Run.Status.SUCCESS)
        self.assertTrue(check_run.mock)
        self.assertIn("расхождений нет", check_run.diff_text)

        card_after_recheck = self.client.get(
            reverse("fleet:server", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        self.assertEqual(card_after_recheck.status_code, 200)
        self.assertContains(card_after_recheck, f"#{apply_run.pk}")
        self.assertContains(card_after_recheck, f"#{check_run.pk}")
        self.assertContains(card_after_recheck, "расхождений нет")
        self.assertContains(card_after_recheck, "Применение")
        self.assertContains(card_after_recheck, "Проверка")
        self.assertNotContains(card_after_recheck, "<h3>Зачем</h3>", html=False)
        self.assertNotContains(
            card_after_recheck,
            "Вход по паролю легче перебрать; у нас вход только по ключу.",
        )

    def test_why_only_for_changed_items_when_diff_mentions_tags(self):
        self.client.post(
            reverse("fleet:server_check", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
        )
        check_run = Run.objects.get(kind=Run.Kind.CHECK)
        # Keep only ssh-related change so packages/time «зачем» stay hidden.
        check_run.diff_text = (
            "--- before\n+++ after\n"
            "-# PasswordAuthentication yes\n"
            "+PasswordAuthentication no\n"
            "# tag: ssh\n"
        )
        check_run.save(update_fields=["diff_text"])
        card = self.client.get(reverse("fleet:server", kwargs={"pk": self.lab.pk}))
        self.assertContains(
            card,
            "Вход по паролю легче перебрать; у нас вход только по ключу.",
        )
        self.assertNotContains(
            card,
            "Базовые утилиты и сертификаты нужны для обслуживания и HTTPS-проверок.",
        )
        self.assertNotContains(
            card,
            "Сбитое время ломает логи и сертификаты; chrony держит часы синхронными.",
        )

    @override_settings(
        FLEET_MOCK_RUNNER=False,
        ANSIBLE_PLAYBOOK_BIN="ansible-playbook-missing-for-tests",
    )
    def test_live_check_missing_ansible_explains_on_card(self):
        self.lab.ssh_key_path = "C:/keys/lab.pem"
        self.lab.save(update_fields=["ssh_key_path"])
        response = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        run = Run.objects.get(kind=Run.Kind.CHECK)
        self.assertEqual(run.status, Run.Status.FAILED)
        self.assertFalse(run.mock)
        self.assertIn("ansible-playbook", run.log)
        self.assertIn("не найден", run.log)
        flash = [str(m) for m in response.context["messages"]]
        self.assertTrue(
            any("ansible-playbook" in text and "не найден" in text for text in flash),
            flash,
        )
        self.assertContains(response, "ansible-playbook")
        self.assertContains(response, "не найден")

    @override_settings(
        FLEET_MOCK_RUNNER=False,
        ANSIBLE_PLAYBOOK_BIN="ansible-playbook-missing-for-tests",
    )
    def test_live_apply_missing_ansible_explains_failed_run(self):
        self.lab.ssh_key_path = "C:/keys/lab.pem"
        self.lab.save(update_fields=["ssh_key_path"])
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.lab.pk}),
            {
                "scenario": self.scenario.pk,
                "confirm": "1",
                "skip_snapshot": "1",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(run.status, Run.Status.FAILED)
        self.assertFalse(run.mock)
        self.assertIn("ansible-playbook", run.log)
        flash = [str(m) for m in response.context["messages"]]
        self.assertTrue(
            any("ansible-playbook" in text and "не найден" in text for text in flash),
            flash,
        )

    @override_settings(FLEET_MOCK_RUNNER=False)
    def test_live_check_without_ssh_key_explains_on_card(self):
        self.lab.ssh_key_path = ""
        self.lab.save(update_fields=["ssh_key_path"])
        response = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": self.lab.pk}),
            {"scenario": self.scenario.pk},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        run = Run.objects.get(kind=Run.Kind.CHECK)
        self.assertEqual(run.status, Run.Status.FAILED)
        self.assertFalse(run.mock)
        self.assertIn("SSH-ключ", run.log)
        flash = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("SSH-ключ" in text for text in flash), flash)
        self.assertContains(response, "SSH-ключ")

    @override_settings(
        FLEET_MOCK_RUNNER=False,
        ANSIBLE_PLAYBOOK_BIN="ansible-playbook-missing-for-tests",
    )
    def test_failed_apply_auto_rolls_back_when_snapshot_was_set(self):
        local = Server.objects.create(
            name="local-auto-rb",
            ssh_host="127.0.0.1",
            ssh_key_path="C:/keys/local.pem",
            environment=Server.Environment.LOCAL,
            default_scenario=self.scenario,
        )
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": local.pk}),
            {"scenario": self.scenario.pk, "confirm": "1"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        apply_run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(apply_run.status, Run.Status.FAILED)
        self.assertTrue(apply_run.snapshot_name.startswith("before-accept-"))
        rollback = Run.objects.get(kind=Run.Kind.ROLLBACK)
        self.assertEqual(rollback.snapshot_name, apply_run.snapshot_name)
        self.assertEqual(rollback.status, Run.Status.SUCCESS)
        flash = [str(m) for m in response.context["messages"]]
        self.assertTrue(
            any("откат" in text.lower() for text in flash),
            flash,
        )
        self.assertContains(response, "Откатить снимок")
        self.assertContains(response, f"#{rollback.pk}")

    @override_settings(FLEET_MOCK_RUNNER=False)
    def test_live_apply_incomplete_proxmox_binding_blocked(self):
        incomplete = Server.objects.create(
            name="lab-incomplete",
            ssh_host="10.0.0.9",
            environment=Server.Environment.LAB,
            proxmox_vmid=99,
            default_scenario=self.scenario,
        )
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": incomplete.pk}),
            {"scenario": self.scenario.pk, "confirm": "1"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        snap = Run.objects.get(kind=Run.Kind.SNAPSHOT)
        self.assertEqual(snap.status, Run.Status.FAILED)
        self.assertIn("площадка", snap.log.lower())
        run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(run.status, Run.Status.BLOCKED)
        flash = [str(m) for m in response.context["messages"]]
        self.assertTrue(
            any("площадка" in text.lower() for text in flash),
            flash,
        )
        self.assertContains(response, "Заблокирован")
        self.assertFalse(
            Run.objects.filter(
                kind=Run.Kind.APPLY, status=Run.Status.SUCCESS
            ).exists()
        )

    @override_settings(FLEET_MOCK_RUNNER=False)
    def test_live_apply_missing_proxmox_token_blocked(self):
        site, node = _site_with_node(
            name="pve-no-token",
            token_id="",
            token_secret="",
        )
        self.prod.site = site
        self.prod.node = node
        self.prod.save(update_fields=["site", "node"])
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": self.prod.pk}),
            {"scenario": self.scenario.pk, "confirm": "1"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        snap = Run.objects.get(kind=Run.Kind.SNAPSHOT)
        self.assertEqual(snap.status, Run.Status.FAILED)
        self.assertIn("токен", snap.log.lower())
        run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(run.status, Run.Status.BLOCKED)
        flash = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("токен" in text.lower() for text in flash), flash)
        self.assertContains(response, "Заблокирован")

    @override_settings(FLEET_MOCK_RUNNER=False)
    def test_live_apply_uses_proxmox_token_from_env(self):
        import os

        site, node = _site_with_node(
            name="pve-env",
            token_id="",
            token_secret="",
        )
        self.prod.site = site
        self.prod.node = node
        self.prod.ssh_key_path = "C:/keys/prod.pem"
        self.prod.save(update_fields=["site", "node", "ssh_key_path"])
        with patch.dict(
            os.environ,
            {
                "PROXMOX_TOKEN_ID": "user@pve!accept",
                "PROXMOX_TOKEN_SECRET": "env-secret-value",
            },
            clear=False,
        ), patch(
            "fleet.services.proxmox._api_request",
            return_value={"data": "ok"},
        ) as api_mock, patch(
            "fleet.services.ansible._run_ansible",
            return_value=("ok", "diff", True, "ansible-playbook mock-cmd", 0),
        ):
            response = self.client.post(
                reverse("fleet:server_apply", kwargs={"pk": self.prod.pk}),
                {"scenario": self.scenario.pk, "confirm": "1"},
                follow=True,
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Run.objects.filter(kind=Run.Kind.SNAPSHOT, status=Run.Status.SUCCESS).exists())
        apply_run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(apply_run.status, Run.Status.SUCCESS)
        self.assertTrue(apply_run.snapshot_name.startswith("before-accept-"))
        self.assertTrue(api_mock.called)
        self.assertNotContains(response, "Заблокирован")


class CatalogCreateTests(TestCase):
    """HTTP: добавление площадки Proxmox, VM и сценария (playbook)."""

    def test_can_add_proxmox_site_from_form(self):
        page = self.client.get(reverse("fleet:site_new"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "площадк")

        response = self.client.post(
            reverse("fleet:site_new"),
            {
                "name": "PVE-lab-2",
                "api_url": "https://pve2.example:8006",
                "is_lab": "on",
                "notes": "тестовая",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        site = ProxmoxSite.objects.get(name="PVE-lab-2")
        self.assertEqual(site.api_url, "https://pve2.example:8006")
        self.assertTrue(site.is_lab)
        self.assertFalse(site.verify_ssl)
        self.assertContains(response, "PVE-lab-2")

    def test_can_add_server_vm_from_form(self):
        site, node = _site_with_node(
            name="PVE-A",
            api_url="https://pve-a.example:8006",
            is_lab=True,
        )
        scenario = Scenario.objects.create(
            slug="baseline-debian",
            name="Обычный Debian",
            playbook_path="baseline/playbook.yml",
        )
        page = self.client.get(reverse("fleet:server_new"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "VM")

        response = self.client.post(
            reverse("fleet:server_new"),
            {
                "name": "web-01",
                "ssh_host": "10.0.0.50",
                "ssh_port": "22",
                "ssh_user": "debian",
                "ssh_key_path": "C:/keys/id_ed25519",
                "role_label": "обычный",
                "environment": "lab",
                "site": site.pk,
                "node": node.pk,
                "proxmox_vmid": "210",
                "default_scenario": scenario.pk,
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        server = Server.objects.get(name="web-01")
        self.assertEqual(server.proxmox_vmid, 210)
        self.assertEqual(server.site_id, site.pk)
        self.assertEqual(server.node_id, node.pk)
        self.assertContains(response, "web-01")

    def test_lab_server_requires_proxmox_binding(self):
        response = self.client.post(
            reverse("fleet:server_new"),
            {
                "name": "bad-lab",
                "ssh_host": "10.0.0.9",
                "ssh_port": "22",
                "ssh_user": "debian",
                "role_label": "обычный",
                "environment": "lab",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Server.objects.filter(name="bad-lab").exists())
        self.assertContains(response, "площадка")

    def test_lab_server_requires_node(self):
        site, _ = _site_with_node(name="PVE-need-node")
        response = self.client.post(
            reverse("fleet:server_new"),
            {
                "name": "lab-no-node",
                "ssh_host": "10.0.0.11",
                "ssh_port": "22",
                "ssh_user": "debian",
                "role_label": "обычный",
                "environment": "lab",
                "site": site.pk,
                "proxmox_vmid": "101",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Server.objects.filter(name="lab-no-node").exists())
        self.assertContains(response, "узел")

    def test_can_register_scenario_playbook(self):
        page = self.client.get(reverse("fleet:scenario_new"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "playbook")

        response = self.client.post(
            reverse("fleet:scenario_new"),
            {
                "name": "Веб-роль",
                "slug": "web-role",
                "description": "nginx baseline",
                "playbook_path": "web/playbook.yml",
                "allowed_tags": "web,packages",
                "is_active": "on",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        scenario = Scenario.objects.get(slug="web-role")
        self.assertEqual(scenario.playbook_path, "web/playbook.yml")
        self.assertContains(response, "Веб-роль")

    def test_scenario_rejects_path_escape(self):
        response = self.client.post(
            reverse("fleet:scenario_new"),
            {
                "name": "Bad",
                "slug": "bad",
                "playbook_path": "../etc/passwd.yml",
                "is_active": "on",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Scenario.objects.filter(slug="bad").exists())

    def test_can_add_proxmox_node_from_form(self):
        site, _ = _site_with_node(name="PVE-nodes")
        page = self.client.get(reverse("fleet:node_new"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "узел")

        response = self.client.post(
            reverse("fleet:node_new"),
            {"site": site.pk, "name": "pve2"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        node = ProxmoxNode.objects.get(site=site, name="pve2")
        self.assertEqual(node.name, "pve2")
        self.assertContains(response, "pve2")

    def test_node_name_unique_per_site(self):
        site, _ = _site_with_node(name="PVE-uniq", node_name="pve1")
        response = self.client.post(
            reverse("fleet:node_new"),
            {"site": site.pk, "name": "pve1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ProxmoxNode.objects.filter(site=site, name="pve1").count(), 1)

    def test_catalog_tabs_list_pages(self):
        home = self.client.get(reverse("fleet:home"))
        self.assertContains(home, 'href="/nodes/"')
        self.assertContains(home, 'href="/sites/"')
        self.assertContains(home, "tab-bar")
        for name in ("site_list", "node_list", "server_list", "scenario_list"):
            page = self.client.get(reverse(f"fleet:{name}"))
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, "Добавить")

    def test_mock_check_exposes_command_and_exit_code(self):
        site, node = _site_with_node(name="PVE-cmd")
        scenario = Scenario.objects.create(
            slug="cmd-check",
            name="Cmd",
            playbook_path="baseline/playbook.yml",
        )
        server = Server.objects.create(
            name="cmd-lab",
            ssh_host="10.0.0.8",
            environment=Server.Environment.LAB,
            site=site,
            node=node,
            proxmox_vmid=55,
            default_scenario=scenario,
        )
        response = self.client.post(
            reverse("fleet:server_check", kwargs={"pk": server.pk}),
            {"scenario": scenario.pk},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        run = Run.objects.get(kind=Run.Kind.CHECK)
        self.assertTrue(run.command)
        self.assertEqual(run.exit_code, 0)
        self.assertContains(response, "Этот прогон")
        self.assertContains(response, "exit 0")
        self.assertContains(response, "полный лог")

    def test_mock_apply_creates_snapshot_run(self):
        site, node = _site_with_node(name="PVE-snap-run")
        scenario = Scenario.objects.create(
            slug="snap-run",
            name="Snap",
            playbook_path="baseline/playbook.yml",
        )
        server = Server.objects.create(
            name="snap-lab",
            ssh_host="10.0.0.7",
            environment=Server.Environment.LAB,
            site=site,
            node=node,
            proxmox_vmid=56,
            default_scenario=scenario,
        )
        response = self.client.post(
            reverse("fleet:server_apply", kwargs={"pk": server.pk}),
            {"scenario": scenario.pk, "confirm": "1"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        snap = Run.objects.get(kind=Run.Kind.SNAPSHOT)
        self.assertEqual(snap.status, Run.Status.SUCCESS)
        self.assertEqual(snap.exit_code, 0)
        apply_run = Run.objects.get(kind=Run.Kind.APPLY)
        self.assertEqual(apply_run.status, Run.Status.SUCCESS)
        self.assertContains(response, "Этот прогон")
