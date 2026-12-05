(() => {
    function initialize() {
        const discipline = document.getElementById('id_discipline');
        const input = document.getElementById('id_moodle_activity_id');
        if (!discipline || !input) return;

        const initialDiscipline = discipline.value;
        const initialActivity = input.value;
        const select = document.createElement('select');
        const hint = document.createElement('span');
        select.className = 'form-control';
        select.id = input.id;
        hint.className = 'form-text text-muted';
        hint.id = 'moodle-activity-message';
        hint.setAttribute('aria-live', 'polite');
        select.setAttribute('aria-describedby', hint.id);
        input.id = 'moodle-activity-value';
        input.type = 'hidden';
        input.after(select, hint);
        select.addEventListener('change', () => { input.value = select.value; });

        let controller;

        async function refresh() {
            controller?.abort();
            const selected = discipline.value;
            const previous = selected === initialDiscipline ? initialActivity : '';
            input.value = previous;
            select.replaceChildren(new Option('Sem atividade do Moodle', ''));
            if (previous) select.add(new Option('Atividade selecionada · ' + previous, previous, true, true));
            hint.textContent = '';
            select.disabled = !selected;
            if (!selected) return;

            const request = new AbortController();
            controller = request;
            select.disabled = true;
            hint.textContent = 'Carregando atividades do Moodle…';
            try {
                const url = input.dataset.activitiesUrl.replace('/0/', '/' + selected + '/');
                const response = await fetch(url, { signal: request.signal });
                if (!response.ok || response.redirected) throw new Error('Consulta indisponível');
                const data = await response.json();
                if (request.signal.aborted) return;
                select.replaceChildren(new Option('Sem atividade do Moodle', ''));
                for (const activity of data.activities) select.add(new Option(activity.name, activity.id));
                if (previous && !data.activities.some(activity => String(activity.id) === previous)) {
                    select.add(new Option('Atividade indisponível · ' + previous, previous, true, true));
                }
                select.value = previous;
                hint.textContent = data.linked
                    ? (data.activities.length ? '' : 'Nenhuma atividade disponível neste curso.')
                    : 'A disciplina ainda precisa ser vinculada ao Moodle.';
            } catch (error) {
                if (!request.signal.aborted) hint.textContent = 'Não foi possível consultar o Moodle.';
            } finally {
                if (!request.signal.aborted) select.disabled = false;
            }
        }

        if (window.django?.jQuery) {
            window.django.jQuery(discipline).on('change', refresh);
        } else {
            discipline.addEventListener('change', refresh);
        }
        refresh();
    }

    document.addEventListener('DOMContentLoaded', initialize);
})();
