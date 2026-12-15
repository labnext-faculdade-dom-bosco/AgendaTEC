from django.db import models
from auth_user_custom.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.utils import timezone


class Discipline(models.Model):
    name = models.CharField(max_length=100, blank=False, verbose_name="Nome")
    code = models.CharField(
        max_length=50,
        unique=True,
        null=True, blank=True,
        verbose_name="Código",
        help_text="Código GVDASA.",
    )
    moodle_course_id = models.PositiveIntegerField(
        blank=True, null=True, unique=True, validators=[MinValueValidator(1)],
        verbose_name="ID da disciplina no Moodle",
        help_text="Número id da URL /course/view.php?id=... no Moodle.",
    )
    description = models.TextField(null=True, blank=True, verbose_name="Descrição")
    teacher = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, verbose_name="Professor(a)")
    students = models.ManyToManyField(
        User,
        through='Registration',
        related_name='disciplines',
        verbose_name='Disciplinas'
    )

    def clean(self):
        if self.pk and self.event_set.filter(moodle_activity_id__isnull=False).exclude(
            discipline__moodle_course_id=self.moodle_course_id,
        ).exists():
            raise ValidationError({
                "moodle_course_id": "Remova os vínculos dos eventos antes de alterar o curso do Moodle.",
            })

    class Meta:
        verbose_name = "Disciplina"
        verbose_name_plural = "Disciplinas cadastradas"

    def __str__(self):
        return self.name


class Event(models.Model):
    title = models.CharField(max_length=100, blank=False, verbose_name="Título")
    description = models.TextField(null=True, blank=True, verbose_name="Descrição")
    event_date = models.DateTimeField(verbose_name="Data e hora do evento")
    event_local = models.TextField(verbose_name="Local do evento")
    discipline = models.ForeignKey(Discipline, on_delete=models.PROTECT, verbose_name="Disciplina")

    moodle_activity_id = models.PositiveIntegerField(
        blank=True, null=True, validators=[MinValueValidator(1)],
        verbose_name="Atividade do Moodle (opcional)",
    )

    class Meta:
        verbose_name = "Evento"
        verbose_name_plural = "Eventos"

    def __str__(self):
        return self.title

    def clean(self):
        if self.moodle_activity_id and self.discipline_id and not self.discipline.moodle_course_id:
            raise ValidationError({"moodle_activity_id": "Vincule a disciplina a um curso do Moodle."})
        if self.event_date and self.event_date.date() < timezone.localdate():
            raise ValidationError({"event_date": "A data não pode ser no passado."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Registration(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Aluno")
    discipline = models.ForeignKey(Discipline, on_delete=models.CASCADE, verbose_name="Disciplina")

    class Meta:
        verbose_name = "Matrícula"
        verbose_name_plural = "Disciplinas do semestre"
        unique_together = ('student', 'discipline')

    def __str__(self):
        return f"{self.student} - {self.discipline}"


class CalendarModelView(models.Model):
    class Meta:
        managed = False  # Não cria tabela no banco
        verbose_name = "Calendário"
