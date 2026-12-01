import django.db.models.deletion
from django.db import migrations, models


def forwards_node_from_text(apps, schema_editor):
    Server = apps.get_model("fleet", "Server")
    ProxmoxNode = apps.get_model("fleet", "ProxmoxNode")
    for server in Server.objects.all():
        name = (getattr(server, "proxmox_node", None) or "").strip()
        if not name or not server.site_id:
            continue
        node, _ = ProxmoxNode.objects.get_or_create(
            site_id=server.site_id,
            name=name,
        )
        server.node_id = node.pk
        server.save(update_fields=["node_id"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="run",
            name="command",
            field=models.CharField(
                blank=True, max_length=512, verbose_name="команда / API"
            ),
        ),
        migrations.AddField(
            model_name="run",
            name="exit_code",
            field=models.IntegerField(
                blank=True, null=True, verbose_name="код выхода"
            ),
        ),
        migrations.AlterField(
            model_name="run",
            name="kind",
            field=models.CharField(
                choices=[
                    ("check", "Проверка"),
                    ("snapshot", "Снимок"),
                    ("apply", "Применение"),
                    ("rollback", "Откат снимка"),
                ],
                max_length=10,
            ),
        ),
        migrations.CreateModel(
            name="ProxmoxNode",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "name",
                    models.CharField(
                        help_text="Как в Proxmox, например pve1",
                        max_length=64,
                        verbose_name="имя узла",
                    ),
                ),
                (
                    "site",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="nodes",
                        to="fleet.proxmoxsite",
                        verbose_name="площадка Proxmox",
                    ),
                ),
            ],
            options={
                "verbose_name": "узел Proxmox",
                "verbose_name_plural": "узлы Proxmox",
                "ordering": ("site__name", "name"),
            },
        ),
        migrations.AddField(
            model_name="server",
            name="node",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="servers",
                to="fleet.proxmoxnode",
                verbose_name="узел Proxmox",
            ),
        ),
        migrations.AddConstraint(
            model_name="proxmoxnode",
            constraint=models.UniqueConstraint(
                fields=("site", "name"),
                name="fleet_proxmoxnode_site_name_uniq",
            ),
        ),
        migrations.RunPython(forwards_node_from_text, noop_reverse),
        migrations.RemoveField(
            model_name="server",
            name="proxmox_node",
        ),
    ]
