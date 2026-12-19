from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('event', '0008_coordinator_group'),
    ]

    operations = [
        migrations.AlterField(
            model_name='discipline',
            name='code',
            field=models.CharField(
                blank=True, help_text='Código GVDASA.', max_length=50,
                null=True, unique=True, verbose_name='Código',
            ),
        ),
    ]
