from django.db import migrations


def add_coordinator_group(apps, schema_editor):
    alias = schema_editor.connection.alias
    ContentType = apps.get_model('contenttypes', 'ContentType')
    Permission = apps.get_model('auth', 'Permission')
    Group = apps.get_model('auth', 'Group')
    content_type, _ = ContentType.objects.using(alias).get_or_create(app_label='event', model='inactivitybatch')
    permission, _ = Permission.objects.using(alias).get_or_create(
        content_type=content_type, codename='send_inactivity_alerts',
        defaults={'name': 'Pode consultar e enviar alertas de inatividade'},
    )
    group, _ = Group.objects.using(alias).get_or_create(name='Coordenador')
    group.permissions.add(permission)


def remove_permission(apps, schema_editor):
    # Preserva o grupo e seus membros: podem ter sido administrados após a migração.
    alias = schema_editor.connection.alias
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    permission = Permission.objects.using(alias).filter(content_type__app_label='event', codename='send_inactivity_alerts').first()
    group = Group.objects.using(alias).filter(name='Coordenador').first()
    if permission and group:
        group.permissions.remove(permission)


class Migration(migrations.Migration):
    dependencies = [
        ('event', '0007_inactivity_alerts'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]
    operations = [migrations.RunPython(add_coordinator_group, remove_permission)]
