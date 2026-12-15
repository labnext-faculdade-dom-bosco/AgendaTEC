function initializeEventAgenda(container, showEvent) {
    const today = new Date();
    let year = today.getFullYear();
    let events = [];
    const monthName = new Intl.DateTimeFormat('pt-BR', { month: 'long' });
    const yearLabel = document.getElementById('agenda-year');

    function node(tag, className, value) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (value !== undefined) element.textContent = value;
        return element;
    }

    function miniCalendar(month) {
        const first = new Date(year, month, 1);
        const last = new Date(year, month + 1, 0).getDate();
        const mini = node('div', 'agenda-mini');
        mini.append(node('h2', null, monthName.format(first)));
        const table = node('table');
        table.setAttribute('aria-label', monthName.format(first) + ' de ' + year);
        const header = table.createTHead().insertRow();
        for (let weekday = 0; weekday < 7; weekday++) {
            const date = new Date(2024, 0, 7 + weekday);
            const format = new Intl.DateTimeFormat('pt-BR', { weekday: 'long' });
            const label = format.format(date);
            const th = node('th', null, label.slice(0, 1).toUpperCase());
            th.scope = 'col';
            th.setAttribute('aria-label', label);
            header.append(th);
        }
        const body = table.createTBody();
        let day = 1 - first.getDay();
        while (day <= last) {
            const row = body.insertRow();
            for (let weekday = 0; weekday < 7; weekday++, day++) {
                const cell = row.insertCell();
                if (day < 1 || day > last) continue;
                cell.textContent = day;
                if (year === today.getFullYear() && month === today.getMonth() && day === today.getDate()) {
                    cell.setAttribute('aria-current', 'date');
                }
            }
        }
        mini.append(table);
        return mini;
    }

    function render() {
        yearLabel.textContent = year;
        container.replaceChildren();
        for (let month = 0; month < 12; month++) {
            const card = node('article', 'agenda-month');
            card.append(miniCalendar(month));
            const entries = events.filter(event => event.start.getFullYear() === year && event.start.getMonth() === month);
            if (!entries.length) {
                card.append(node('p', 'agenda-empty', 'Sem eventos'));
            } else {
                const list = node('ul', 'agenda-events');
                for (const event of entries) {
                    const item = node('li');
                    const button = node('button');
                    button.type = 'button';
                    button.append(node('span', 'agenda-date', event.start.getDate() + ' · '), event.title);
                    button.addEventListener('click', () => showEvent(event));
                    item.append(button);
                    list.append(item);
                }
                card.append(list);
            }
            container.append(card);
        }
    }

    const prev = document.getElementById('agenda-prev');
    const next = document.getElementById('agenda-next');
    let controller;

    async function load() {
        controller?.abort();
        const request = new AbortController();
        controller = request;
        yearLabel.textContent = year;
        prev.disabled = year <= 1900;
        next.disabled = year >= 9998;
        container.replaceChildren(node('p', 'agenda-message', 'Carregando eventos.'));
        container.setAttribute('aria-busy', 'true');

        const url = new URL(container.dataset.eventsUrl, window.location.origin);
        url.searchParams.set('start', new Date(year, 0, 1).toISOString());
        url.searchParams.set('end', new Date(year + 1, 0, 1).toISOString());
        try {
            const response = await fetch(url, {signal: request.signal});
            if (!response.ok || response.redirected) throw new Error('Agenda indisponível');
            const data = await response.json();
            if (request.signal.aborted) return;
            events = data.map(event => ({
                ...event,
                start: new Date(event.start),
                extendedProps: { ...event.extendedProps, description: event.description },
            })).sort((a, b) => a.start - b.start);
            render();
        } catch (error) {
            if (request.signal.aborted) return;
            const message = node('p', 'agenda-message', 'Não foi possível carregar os eventos.');
            message.setAttribute('role', 'alert');
            const retry = node('button', 'btn btn-light', 'Tentar novamente');
            retry.type = 'button';
            retry.addEventListener('click', load);
            container.replaceChildren(message, retry);
        } finally {
            if (controller === request) container.setAttribute('aria-busy', 'false');
        }
    }

    function setYear(value) {
        if (value < 1900 || value >= 9999 || value === year) return;
        year = value;
        load();
    }

    prev.addEventListener('click', () => setYear(year - 1));
    next.addEventListener('click', () => setYear(year + 1));
    load();
    return {getYear: () => year, setYear};
}
