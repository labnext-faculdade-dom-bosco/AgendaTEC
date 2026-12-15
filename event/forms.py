from django import forms
from django.urls import reverse

from .models import Event
from .moodle import MoodleClient, MoodleError


class ExcelImportForm(forms.Form):
    file = forms.FileField(label="Arquivo Excel (.xlsx)")


class EventAdminForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = '__all__'

    class Media:
        js = ('event/js/moodle_activity.js',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields.get('moodle_activity_id')
        if field:
            field.widget.attrs['data-activities-url'] = reverse('moodle-activities', args=[0])

    def clean(self):
        cleaned = super().clean()
        discipline = cleaned.get('discipline')
        activity_id = cleaned.get('moodle_activity_id')
        if not activity_id or not discipline or not discipline.moodle_course_id:
            return cleaned
        if not {'discipline', 'moodle_activity_id'}.intersection(self.changed_data):
            return cleaned
        try:
            activities = MoodleClient().activities(discipline.moodle_course_id)
        except MoodleError:
            self.add_error('moodle_activity_id', 'Não foi possível validar a atividade no Moodle. Tente novamente.')
            return cleaned
        if not any(activity['id'] == activity_id for activity in activities):
            self.add_error('moodle_activity_id', 'Selecione uma atividade do curso vinculado à disciplina.')
        return cleaned
