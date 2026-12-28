"""Ajustes do painel que valem para todas as telas."""
from django.contrib import admin
from django.contrib.admin.utils import quote
from django.urls import reverse
from django.utils.html import format_html

from core.templatetags.agendatec import at_icon

# Sem ações em lote: a caixa "selecionar vários e excluir" confundia os usuários.
# A exclusão é sempre de um registro por vez (RowDeleteMixin e o botão "Excluir"
# dentro do registro), confirmada num popup.
admin.site.disable_action("delete_selected")


class RowDeleteMixin:
    """Acrescenta à listagem uma lixeira por linha, para quem pode excluir."""

    def get_list_display(self, request):
        list_display = list(super().get_list_display(request))
        if self.has_delete_permission(request):
            list_display.append("row_delete")
        return list_display

    @admin.display(description="")
    def row_delete(self, obj):
        opts = obj._meta
        url = reverse(f"admin:{opts.app_label}_{opts.model_name}_delete", args=[quote(obj.pk)])
        return format_html(
            # data-at-delete: o clique abre o popup de confirmação (agendatec.js).
            '<a class="at-row-delete" href="{}" title="Excluir" aria-label="Excluir {}" '
            'data-at-delete data-name="{}">{}</a>',
            url, obj, obj, at_icon("trash"),
        )
