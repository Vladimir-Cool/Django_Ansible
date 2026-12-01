from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from fleet.forms import ProxmoxNodeForm, ProxmoxSiteForm, ScenarioForm, ServerForm
from fleet.models import ProxmoxNode, ProxmoxSite, Run, Scenario, Server
from fleet.services.ansible import run_apply, run_check
from fleet.services.proxmox import record_rollback_run, record_snapshot_run
from fleet.services.why import load_why_for_diff


def home(request):
    servers = Server.objects.select_related("site", "node", "default_scenario")
    return render(
        request,
        "fleet/home.html",
        {
            "servers": servers,
            "nav_tab": "servers",
        },
    )


def site_list(request):
    return render(
        request,
        "fleet/catalog_list.html",
        {
            "nav_tab": "sites",
            "title": "Площадки",
            "lead": "Точки входа в API Proxmox. Токен лучше держать в env.",
            "add_url": "fleet:site_new",
            "add_label": "Добавить площадку",
            "rows": [
                {
                    "title": site.name,
                    "meta": site.api_url,
                    "badge": "учебная" if site.is_lab else "боевая",
                    "badge_ok": site.is_lab,
                }
                for site in ProxmoxSite.objects.all()
            ],
        },
    )


def node_list(request):
    return render(
        request,
        "fleet/catalog_list.html",
        {
            "nav_tab": "nodes",
            "title": "Узлы",
            "lead": "Имена хостов Proxmox внутри площадки. На VM выбираются из этого списка.",
            "add_url": "fleet:node_new",
            "add_label": "Добавить узел",
            "rows": [
                {
                    "title": node.name,
                    "meta": node.site.name,
                    "badge": node.site.name,
                    "badge_ok": False,
                }
                for node in ProxmoxNode.objects.select_related("site")
            ],
        },
    )


def server_list(request):
    servers = Server.objects.select_related("site", "node", "default_scenario")
    return render(
        request,
        "fleet/catalog_list.html",
        {
            "nav_tab": "vms",
            "title": "VM",
            "lead": "Карточки серверов: SSH и привязка к площадке/узлу.",
            "add_url": "fleet:server_new",
            "add_label": "Добавить VM",
            "rows": [
                {
                    "title": server.name,
                    "meta": f"{server.ssh_user}@{server.ssh_host}:{server.ssh_port}",
                    "badge": server.get_environment_display(),
                    "badge_ok": False,
                    "url": server.get_absolute_url(),
                }
                for server in servers
            ],
        },
    )


def scenario_list(request):
    return render(
        request,
        "fleet/catalog_list.html",
        {
            "nav_tab": "scenarios",
            "title": "Сценарии",
            "lead": "Сначала YAML в scenarios/, затем регистрация пути здесь.",
            "add_url": "fleet:scenario_new",
            "add_label": "Добавить сценарий",
            "rows": [
                {
                    "title": scenario.name,
                    "meta": scenario.playbook_path,
                    "badge": scenario.slug,
                    "badge_ok": False,
                }
                for scenario in Scenario.objects.all()
            ],
        },
    )


def site_new(request):
    if request.method == "POST":
        form = ProxmoxSiteForm(request.POST)
        if form.is_valid():
            site = form.save()
            messages.success(request, f"Площадка «{site.name}» добавлена.")
            return redirect("fleet:site_list")
    else:
        form = ProxmoxSiteForm(initial={"verify_ssl": True})
    return render(
        request,
        "fleet/form_page.html",
        {
            "form": form,
            "title": "Добавить площадку Proxmox",
            "lead": "Справочник площадок. Токен лучше держать в env, не в git.",
            "nav_tab": "sites",
            "cancel_url": "fleet:site_list",
        },
    )


def node_new(request):
    if request.method == "POST":
        form = ProxmoxNodeForm(request.POST)
        if form.is_valid():
            node = form.save()
            messages.success(request, f"Узел «{node.name}» добавлен.")
            return redirect("fleet:node_list")
    else:
        form = ProxmoxNodeForm()
    return render(
        request,
        "fleet/form_page.html",
        {
            "form": form,
            "title": "Добавить узел Proxmox",
            "lead": "Имя как в дереве Proxmox (например pve1), привязка к площадке.",
            "nav_tab": "nodes",
            "cancel_url": "fleet:node_list",
        },
    )


def server_new(request):
    if request.method == "POST":
        form = ServerForm(request.POST)
        if form.is_valid():
            server = form.save()
            messages.success(request, f"VM «{server.name}» добавлена.")
            return redirect(server.get_absolute_url())
    else:
        form = ServerForm()
    return render(
        request,
        "fleet/form_page.html",
        {
            "form": form,
            "title": "Добавить VM (сервер)",
            "lead": "SSH + привязка к площадке и узлу Proxmox (для lab/prod).",
            "nav_tab": "vms",
            "cancel_url": "fleet:server_list",
        },
    )


def scenario_new(request):
    if request.method == "POST":
        form = ScenarioForm(request.POST)
        if form.is_valid():
            scenario = form.save()
            messages.success(request, f"Сценарий «{scenario.name}» зарегистрирован.")
            return redirect("fleet:scenario_list")
    else:
        form = ScenarioForm(initial={"is_active": True})
    return render(
        request,
        "fleet/form_page.html",
        {
            "form": form,
            "title": "Добавить сценарий (playbook)",
            "lead": "Сначала положите YAML в scenarios/, затем зарегистрируйте путь здесь.",
            "nav_tab": "scenarios",
            "cancel_url": "fleet:scenario_list",
        },
    )


def server_detail(request, pk):
    server = get_object_or_404(
        Server.objects.select_related("site", "node", "default_scenario"),
        pk=pk,
    )
    scenario_id = request.GET.get("scenario") or (
        server.default_scenario_id and str(server.default_scenario_id)
    )
    scenario = None
    if scenario_id:
        scenario = Scenario.objects.filter(pk=scenario_id, is_active=True).first()
    runs = server.runs.select_related("scenario")[:20]
    last_check = server.runs.filter(kind=Run.Kind.CHECK).select_related("scenario").first()
    last_apply = server.runs.filter(kind=Run.Kind.APPLY).first()
    needs_recheck = bool(
        last_apply
        and last_apply.status == Run.Status.SUCCESS
        and (last_check is None or last_check.created_at < last_apply.created_at)
    )
    why_texts = []
    if last_check is not None:
        why_texts = load_why_for_diff(
            last_check.scenario or scenario,
            last_check.diff_text,
        )
    focus_run = None
    focus_id = request.GET.get("run")
    if focus_id:
        focus_run = server.runs.filter(pk=focus_id).first()
    return render(
        request,
        "fleet/server_detail.html",
        {
            "server": server,
            "scenario": scenario,
            "scenarios": Scenario.objects.filter(is_active=True),
            "runs": runs,
            "last_check": last_check,
            "last_apply": last_apply,
            "needs_recheck": needs_recheck,
            "why_texts": why_texts,
            "focus_run": focus_run,
            "nav_tab": "servers",
        },
    )


def _redirect_server(server: Server, scenario: Scenario | None, run: Run | None = None):
    params = []
    if scenario:
        params.append(f"scenario={scenario.pk}")
    if run:
        params.append(f"run={run.pk}")
    qs = ("?" + "&".join(params)) if params else ""
    return redirect(f"{server.get_absolute_url()}{qs}")


@require_POST
def server_check(request, pk):
    server = get_object_or_404(Server, pk=pk)
    scenario = _scenario_from_post(request, server)
    if scenario is None:
        messages.error(request, "Выберите сценарий.")
        return redirect("fleet:server", pk=pk)
    run = run_check(server, scenario)
    if run.status == Run.Status.SUCCESS:
        messages.success(request, "Проверка завершена.")
    else:
        messages.error(
            request,
            run.log.strip() or "Проверка завершилась с ошибкой.",
        )
    return _redirect_server(server, scenario, run)


@require_POST
def server_apply(request, pk):
    server = get_object_or_404(Server, pk=pk)
    scenario = _scenario_from_post(request, server)
    if scenario is None:
        messages.error(request, "Выберите сценарий.")
        return redirect("fleet:server", pk=pk)

    confirm = request.POST.get("confirm") == "1"
    if not confirm:
        messages.error(request, "Нужно явное подтверждение применения.")
        return _redirect_server(server, scenario)

    skip_snapshot = request.POST.get("skip_snapshot") == "1"
    snapshot_name = ""
    focus = None

    if server.needs_snapshot:
        if skip_snapshot and server.environment == Server.Environment.LAB:
            messages.warning(request, "Применение без снимка (учебный контур).")
        elif skip_snapshot and server.environment == Server.Environment.PROD:
            messages.error(request, "На боевом сервере нельзя применять без снимка.")
            return _redirect_server(server, scenario)
        else:
            snap_run = record_snapshot_run(server, scenario)
            focus = snap_run
            if snap_run.status != Run.Status.SUCCESS:
                blocked = Run.objects.create(
                    server=server,
                    scenario=scenario,
                    kind=Run.Kind.APPLY,
                    status=Run.Status.BLOCKED,
                    log=snap_run.log,
                    command=snap_run.command,
                    exit_code=snap_run.exit_code,
                    mock=snap_run.mock,
                )
                messages.error(
                    request,
                    f"Снимок не создан — применение запрещено: {snap_run.log}",
                )
                return _redirect_server(server, scenario, snap_run)
            snapshot_name = snap_run.snapshot_name
            messages.info(request, snap_run.log)
    elif server.allow_apply_without_snapshot:
        snap_run = record_snapshot_run(server, scenario)
        focus = snap_run
        snapshot_name = snap_run.snapshot_name

    run = run_apply(server, scenario, snapshot_name=snapshot_name)
    focus = run
    if run.status == Run.Status.SUCCESS:
        messages.success(request, "Применение завершено.")
    else:
        messages.error(
            request,
            run.log.strip() or "Применение завершилось с ошибкой.",
        )
        if snapshot_name:
            rollback = record_rollback_run(server, snapshot_name)
            focus = rollback
            if rollback.status == Run.Status.SUCCESS:
                messages.warning(
                    request,
                    f"Автоматический откат к снимку {snapshot_name} выполнен.",
                )
            else:
                messages.error(
                    request,
                    f"Автоматический откат к снимку {snapshot_name} не удался: "
                    f"{rollback.log}",
                )
    return _redirect_server(server, scenario, focus)


@require_POST
def server_rollback(request, pk):
    server = get_object_or_404(Server, pk=pk)
    snapshot_name = request.POST.get("snapshot_name", "").strip()
    if not snapshot_name:
        last = server.runs.filter(kind=Run.Kind.APPLY).exclude(snapshot_name="").first()
        snapshot_name = last.snapshot_name if last else ""
    if not snapshot_name:
        messages.error(request, "Нет имени снимка для отката.")
        return redirect("fleet:server", pk=pk)
    run = record_rollback_run(server, snapshot_name)
    if run.status == Run.Status.SUCCESS:
        messages.success(request, "Откат выполнен.")
    else:
        messages.error(request, run.log)
    return _redirect_server(server, server.default_scenario, run)


@require_POST
def server_accept(request, pk):
    server = get_object_or_404(Server, pk=pk)
    status = request.POST.get("status", Server.Acceptance.ACCEPTED)
    if status not in Server.Acceptance.values:
        status = Server.Acceptance.ACCEPTED
    server.acceptance_status = status
    server.acceptance_notes = request.POST.get("notes", "")[:2000]
    server.save(update_fields=["acceptance_status", "acceptance_notes", "updated_at"])
    messages.success(request, "Статус приёмки сохранён.")
    return redirect("fleet:server", pk=pk)


def run_detail(request, pk):
    run = get_object_or_404(Run.objects.select_related("server", "scenario"), pk=pk)
    return render(
        request,
        "fleet/run_detail.html",
        {"run": run, "nav_tab": "servers"},
    )


def _scenario_from_post(request, server: Server) -> Scenario | None:
    scenario_id = request.POST.get("scenario")
    if scenario_id:
        return Scenario.objects.filter(pk=scenario_id, is_active=True).first()
    return server.default_scenario
