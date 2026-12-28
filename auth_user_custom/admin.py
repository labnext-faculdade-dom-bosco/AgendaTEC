from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group

from core.admin import RowDeleteMixin
from .models import User


class UserAdmin(RowDeleteMixin, BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Informações Extras', {'fields': ('phone', 'notify_about_exams', 'notify_about_jobs')}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Informações Extras', {'fields': ('phone', 'notify_about_exams', 'notify_about_jobs')}),
    )


class GroupAdmin(RowDeleteMixin, BaseGroupAdmin):
    """Grupos do Django, só com a lixeira por linha acrescentada."""


admin.site.register(User, UserAdmin)
admin.site.unregister(Group)
admin.site.register(Group, GroupAdmin)
