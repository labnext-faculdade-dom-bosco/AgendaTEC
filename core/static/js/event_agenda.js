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
    prev.disabled = next.disabled = true;
    yearLabel.textContent = year;
    container.append(node('p', 'agenda-message', 'Carregando eventos…'));
    fetch(container.dataset.eventsUrl)
        .then(response => {
            if (!response.ok) throw new Error('Agenda indisponível');
            return response.json();
        })
        .then(data => {
            events = data.map(event => ({
                ...event,
                start: new Date(event.start),
                extendedProps: { ...event.extendedProps, description: event.description },
            })).sort((a, b) => a.start - b.start);
            prev.disabled = next.disabled = false;
            render();
        })
        .catch(() => {
            const message = node('p', 'agenda-message', 'Não foi possível carregar os eventos.');
            message.setAttribute('role', 'alert');
            container.replaceChildren(message);
        });
    prev.addEventListener('click', () => { year--; render(); });
    next.addEventListener('click', () => { year++; render(); });
}
