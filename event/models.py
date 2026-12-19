from django.db import models
from auth_user_custom.models import User
from django.core.exceptions import ValidationError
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
    description = models.TextField(null=True, blank=True, verbose_name="Descrição")
    moodle_course_id = models.PositiveIntegerField(
        null=True, blank=True, unique=True, verbose_name="ID da disciplina no Moodle",
        help_text="Número id da URL /course/view.php?id=... no Moodle.",
    )
    teacher = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, verbose_name="Professor(a)")
    students = models.ManyToManyField(
        User,
        through='Registration',
        related_name='disciplines',
        verbose_name='Disciplinas'
    )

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

    class Meta:
        verbose_name = "Evento"
        verbose_name_plural = "Eventos"

    def __str__(self):
        return self.title

    def clean(self):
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


class InactivityBatch(models.Model):
    discipline = models.ForeignKey(Discipline, on_delete=models.PROTECT)
    requested_by = models.ForeignKey(User, on_delete=models.PROTECT)
    checked_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, default='preview', choices=[
        ('preview', 'Aguardando envio'), ('queued', 'Na fila'), ('sending', 'Enviando'),
        ('complete', 'Concluído'), ('failed', 'Falha'),
    ])
    simulated = models.BooleanField(default=False)
    error = models.CharField(max_length=250, blank=True)
    excluded = models.JSONField(default=list)

    class Meta:
        permissions = [('send_inactivity_alerts', 'Pode consultar e enviar alertas de inatividade')]


class InactivityRecipient(models.Model):
    batch = models.ForeignKey(InactivityBatch, related_name='recipients', on_delete=models.CASCADE)
    moodle_user_id = models.PositiveIntegerField()
    name = models.CharField(max_length=255)
    email = models.EmailField(blank=True)
    last_access = models.DateTimeField()
    status = models.CharField(max_length=20, default='ready', choices=[
        ('ready', 'Aguardando envio'), ('sending', 'Enviando'), ('sent', 'Enviado'),
        ('simulated', 'Simulado'), ('failed', 'Falha'), ('skipped', 'Não enviado: dados alterados'),
    ])

    class Meta:
        constraints = [models.UniqueConstraint(fields=['batch', 'moodle_user_id'], name='unique_inactivity_recipient')]


class InactivityDashboard(models.Model):
    class Meta:
        managed = False
        default_permissions = ()
        verbose_name = 'Alertas de inatividade'
        verbose_name_plural = 'Alertas de inatividade'
