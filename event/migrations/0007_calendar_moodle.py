from django.db import migrations, models
from django.db.migrations.recorder import MigrationRecorder
from django.core.validators import MinValueValidator


class AdoptMoodleCourseId(migrations.AddField):
    """Reuse the course field when a local database has the inactivity migration."""

    @staticmethod
    def legacy_applied(connection):
        return MigrationRecorder(connection).migration_qs.filter(
            app='event', name='0007_inactivity_alerts',
        ).exists()

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        model = to_state.apps.get_model(app_label, self.model_name)
        connection = schema_editor.connection
        table = model._meta.db_table
        column_name = model._meta.get_field(self.name).column

        with connection.cursor() as cursor:
            columns = connection.introspection.get_table_description(cursor, table)
            existing = next((column for column in columns if column.name == column_name), None)
            if existing is not None:
                constraints = connection.introspection.get_constraints(cursor, table)
                valid = (
                    connection.introspection.get_field_type(existing.type_code, existing)
                    in ('IntegerField', 'PositiveIntegerField')
                    and existing.null_ok
                    and any(
                        constraint.get('unique') and constraint.get('columns') == [column_name]
                        for constraint in constraints.values()
                    )
                )
                if not valid or not self.legacy_applied(connection):
                    raise RuntimeError('A coluna Moodle existente não corresponde à migração de inatividade.')
                return

        super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if not self.legacy_applied(schema_editor.connection):
            super().database_backwards(app_label, schema_editor, from_state, to_state)


class Migration(migrations.Migration):
    dependencies = [('event', '0006_discipline_code')]

    operations = [
        AdoptMoodleCourseId(
            model_name='discipline',
            name='moodle_course_id',
            field=models.PositiveIntegerField(
                blank=True, null=True, unique=True, validators=[MinValueValidator(1)],
                verbose_name='ID da disciplina no Moodle',
                help_text='Número id da URL /course/view.php?id=... no Moodle.',
            ),
        ),
        migrations.AddField(
            model_name='event',
            name='moodle_activity_id',
            field=models.PositiveIntegerField(
                blank=True, null=True, validators=[MinValueValidator(1)],
                verbose_name='Atividade do Moodle (opcional)',
            ),
        ),
    ]

