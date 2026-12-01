from django import forms

from fleet.models import ProxmoxNode, ProxmoxSite, Scenario, Server


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                continue
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} form-control".strip()


class ProxmoxSiteForm(StyledModelForm):
    class Meta:
        model = ProxmoxSite
        fields = (
            "name",
            "api_url",
            "token_id",
            "token_secret",
            "verify_ssl",
            "is_lab",
            "notes",
        )
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 3}),
            "token_secret": forms.PasswordInput(render_value=True),
        }


class ProxmoxNodeForm(StyledModelForm):
    class Meta:
        model = ProxmoxNode
        fields = ("site", "name")


class ServerForm(StyledModelForm):
    class Meta:
        model = Server
        fields = (
            "name",
            "ssh_host",
            "ssh_port",
            "ssh_user",
            "ssh_key_path",
            "role_label",
            "environment",
            "site",
            "node",
            "proxmox_vmid",
            "default_scenario",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        site_id = None
        if self.data.get("site"):
            site_id = self.data.get("site")
        elif self.instance.pk and self.instance.site_id:
            site_id = self.instance.site_id
        elif self.initial.get("site"):
            site_id = self.initial.get("site")
        qs = ProxmoxNode.objects.select_related("site")
        if site_id:
            qs = qs.filter(site_id=site_id)
        self.fields["node"].queryset = qs
        self.fields["node"].required = False

    def clean(self):
        cleaned = super().clean()
        env = cleaned.get("environment")
        site = cleaned.get("site")
        node = cleaned.get("node")
        vmid = cleaned.get("proxmox_vmid")
        if env in {Server.Environment.LAB, Server.Environment.PROD}:
            if not site:
                self.add_error("site", "Для учебного/боевого контура нужна площадка Proxmox.")
            if not node:
                self.add_error("node", "Укажите узел Proxmox.")
            if not vmid:
                self.add_error("proxmox_vmid", "Укажите VMID.")
            if site and node and node.site_id != site.pk:
                self.add_error("node", "Узел должен принадлежать выбранной площадке.")
        if env == Server.Environment.LOCAL:
            if site:
                self.add_error("site", "Локальный контур не привязывают к площадке.")
            if node:
                self.add_error("node", "Локальный контур не привязывают к узлу.")
        return cleaned


class ScenarioForm(StyledModelForm):
    class Meta:
        model = Scenario
        fields = (
            "name",
            "slug",
            "description",
            "playbook_path",
            "allowed_tags",
            "is_active",
        )
        help_texts = {
            "playbook_path": "Относительно scenarios/, например myrole/playbook.yml",
            "allowed_tags": "Теги через запятую; пусто = все",
        }

    def clean_playbook_path(self):
        path = (self.cleaned_data.get("playbook_path") or "").strip().replace("\\", "/")
        if path.startswith("/") or ".." in path.split("/"):
            raise forms.ValidationError("Путь должен быть относительным внутри scenarios/.")
        if not path.endswith((".yml", ".yaml")):
            raise forms.ValidationError("Ожидается файл .yml или .yaml.")
        return path
