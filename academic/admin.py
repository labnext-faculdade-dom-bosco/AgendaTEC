import os

from django.db import models
from django import forms
from django.utils.html import format_html
from django.contrib import admin
from core.admin import RowDeleteMixin
from academic.models import AcademicContent, AcademicFaq, JobOpportunity

# Cor da etiqueta de cada categoria (classes .at-pill do tema).
CATEGORY_COLORS = {
    "matriz_ads": "blue",
    "matriz_si":  "purple",
    "horas_comp": "amber",
    "info_inst":  "green",
}


class PdfClearableFileInput(forms.ClearableFileInput):
    """ ClearableFileInput com o link do arquivo atual estilizado como botão
    (em vez do texto "Atualmente: <caminho interno>" padrão do Django). """
    template_name = "academic/widgets/pdf_clearable_file_input.html"


@admin.register(AcademicContent)
class AcademicContentAdmin(RowDeleteMixin, admin.ModelAdmin):
    list_display = ("title", "description", "colored_category", "pdf_link",)
    search_fields = ("title", "description", "category",)
    search_placeholder = "Título ou descrição"
    list_filter = ()
    formfield_overrides = {
        models.FileField: {
            'widget': PdfClearableFileInput(attrs={'accept': 'application/pdf'})
        },
    }

    def get_fields(self, request, obj=None):
        # Quem só pode visualizar vê a categoria como etiqueta e o arquivo
        # pelo nome, em vez dos valores crus dos campos.
        if obj is not None and not self.has_change_permission(request, obj):
            return ("colored_category", "title", "description", "pdf_name_link")
        return super().get_fields(request, obj)

    @admin.display(description="Categoria")
    def colored_category(self, obj):
        return format_html(
            '<span class="at-pill {}">{}</span>',
            CATEGORY_COLORS.get(obj.category, ""), obj.get_category_display(),
        )

    @admin.display(description="Arquivo")
    def pdf_link(self, obj):
        if not obj.pdf_file:
            return "-"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">Abrir arquivo</a>',
            obj.pdf_file.url,
        )

    @admin.display(description="Arquivo")
    def pdf_name_link(self, obj):
        if not obj.pdf_file:
            return "-"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">{}</a>',
            obj.pdf_file.url, os.path.basename(obj.pdf_file.name),
        )


@admin.register(AcademicFaq)
class AcademicFaqAdmin(RowDeleteMixin, admin.ModelAdmin):
    list_display = ("question", "answer",)
    search_fields = ("question", "answer",)
    search_placeholder = "Pergunta ou resposta"
    list_filter = ()


@admin.register(JobOpportunity)
class JobOpportunityAdmin(RowDeleteMixin, admin.ModelAdmin):
    list_display = ("title", "description", "contract_type",)
    search_fields = ("title", "description", "contract_type", )
    search_placeholder = "Título ou descrição"
    list_filter = ("contract_type",)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        placeholders = {"title": "Título da vaga", "description": "Descrição da vaga"}
        for name, text in placeholders.items():
            if name in form.base_fields:
                form.base_fields[name].widget.attrs["placeholder"] = text
        return form
