/* AgendaTEC - comportamentos do tema: menu lateral, menu do usuário e seletores. */
(function () {
    "use strict";

    /* ---------------- Menu lateral ---------------- */
    var burger = document.getElementById("at-burger");
    if (burger) {
        burger.addEventListener("click", function () {
            if (window.matchMedia("(max-width: 1100px)").matches) {
                document.body.classList.toggle("at-sidebar-open");
                return;
            }
            var closed = document.body.classList.toggle("at-sidebar-closed");
            try { localStorage.setItem("at-sidebar", closed ? "closed" : "open"); } catch (e) { /* sem armazenamento */ }
        });
    }

    /* Em telas pequenas o menu abre por cima da página: um fundo escuro
       fecha o menu ao ser tocado, assim como a tecla Esc. */
    var backdrop = document.createElement("div");
    backdrop.className = "at-sidebar-backdrop";
    backdrop.addEventListener("click", function () {
        document.body.classList.remove("at-sidebar-open");
    });
    document.body.appendChild(backdrop);
    document.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") document.body.classList.remove("at-sidebar-open");
    });

    /* ---------------- Tabelas responsivas ----------------
       Cada tabela ganha uma moldura com rolagem horizontal e cada célula
       recebe o nome da sua coluna (data-label), usado no celular, onde as
       linhas viram blocos empilhados. */
    function labelRow(tr, labels) {
        for (var i = 0; i < tr.children.length; i++) {
            var cell = tr.children[i];
            if (labels[i] && !cell.hasAttribute("data-label")) cell.setAttribute("data-label", labels[i]);
        }
    }

    function responsiveTable(table) {
        if (table.dataset.atTable) return;
        table.dataset.atTable = "1";
        var wrap = document.createElement("div");
        wrap.className = "at-table-wrap";
        table.parentNode.insertBefore(wrap, table);
        wrap.appendChild(table);

        var labels = [];
        var heads = table.querySelectorAll("thead th");
        for (var i = 0; i < heads.length; i++) labels.push(heads[i].textContent.replace(/\s+/g, " ").trim());
        var body = table.tBodies[0];
        if (!body || !labels.length) return;
        for (var r = 0; r < body.rows.length; r++) labelRow(body.rows[r], labels);
        if (window.MutationObserver) {
            new MutationObserver(function () {
                for (var r = 0; r < body.rows.length; r++) labelRow(body.rows[r], labels);
            }).observe(body, { childList: true });
        }
    }

    var tables = document.querySelectorAll(".at-table, #result_list, #change-history table, .module table");
    for (var t = 0; t < tables.length; t++) responsiveTable(tables[t]);

    /* ---------------- Menu do usuário ---------------- */
    var userBtn = document.getElementById("at-usermenu-btn");
    var userPanel = document.getElementById("at-usermenu-panel");
    if (userBtn && userPanel) {
        userBtn.addEventListener("click", function (ev) {
            ev.stopPropagation();
            var open = userPanel.hidden;
            userPanel.hidden = !open;
            userBtn.setAttribute("aria-expanded", open ? "true" : "false");
        });
        document.addEventListener("click", function (ev) {
            if (!userPanel.hidden && !userPanel.contains(ev.target)) {
                userPanel.hidden = true;
                userBtn.setAttribute("aria-expanded", "false");
            }
        });
    }

    /* ---------------- Seletor personalizado ----------------
       Troca cada <select> simples por um botão + lista com o visual do tema.
       O <select> original continua no formulário e recebe o valor escolhido. */
    var openSelect = null;

    function closeSelect() {
        if (!openSelect) return;
        openSelect.wrap.classList.remove("open");
        openSelect.panel.hidden = true;
        openSelect.btn.setAttribute("aria-expanded", "false");
        openSelect = null;
    }

    function enhance(select) {
        if (select.multiple || select.size > 1 || select.dataset.atSelect || select.closest(".selector")) return;
        select.dataset.atSelect = "1";

        var wrap = document.createElement("div");
        wrap.className = "at-select";
        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
        select.tabIndex = -1;

        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "at-select-btn";
        btn.setAttribute("aria-haspopup", "listbox");
        btn.setAttribute("aria-expanded", "false");
        var label = document.createElement("span");
        btn.appendChild(label);
        wrap.appendChild(btn);

        var panel = document.createElement("div");
        panel.className = "at-select-panel";
        panel.setAttribute("role", "listbox");
        panel.hidden = true;
        wrap.appendChild(panel);

        if (select.id) {
            var forLabel = document.querySelector('label[for="' + select.id + '"]');
            if (forLabel) {
                forLabel.addEventListener("click", function (ev) { ev.preventDefault(); btn.focus(); });
                btn.setAttribute("aria-label", forLabel.textContent.replace(/[:*\s]+$/, ""));
            }
        }

        function render() {
            var current = select.options[select.selectedIndex];
            label.textContent = current ? (current.dataset.buttonLabel || current.textContent) : "";
            panel.textContent = "";
            Array.prototype.forEach.call(select.options, function (opt, index) {
                var item = document.createElement("div");
                item.className = "at-select-option" + (index === select.selectedIndex ? " selected" : "");
                item.setAttribute("role", "option");
                item.setAttribute("aria-selected", index === select.selectedIndex ? "true" : "false");
                item.dataset.index = index;
                item.textContent = opt.textContent;
                item.hidden = opt.hidden;
                panel.appendChild(item);
            });
        }

        function choose(index) {
            if (index !== select.selectedIndex) {
                select.selectedIndex = index;
                select.dispatchEvent(new Event("change", { bubbles: true }));
            }
            render();
            closeSelect();
            btn.focus();
        }

        function setFocus(index) {
            var items = panel.children;
            if (!items.length) return;
            index = Math.max(0, Math.min(items.length - 1, index));
            Array.prototype.forEach.call(items, function (el) { el.classList.remove("focus"); });
            items[index].classList.add("focus");
            items[index].scrollIntoView({ block: "nearest" });
            panel.dataset.focus = index;
        }

        function open() {
            closeSelect();
            render();
            wrap.classList.add("open");
            panel.hidden = false;
            btn.setAttribute("aria-expanded", "true");
            openSelect = { wrap: wrap, panel: panel, btn: btn };
            setFocus(select.selectedIndex);
        }

        btn.addEventListener("click", function (ev) {
            ev.stopPropagation();
            if (openSelect && openSelect.wrap === wrap) closeSelect(); else open();
        });
        panel.addEventListener("click", function (ev) {
            ev.stopPropagation();
            var item = ev.target.closest(".at-select-option");
            if (item) choose(Number(item.dataset.index));
        });
        btn.addEventListener("keydown", function (ev) {
            var isOpen = openSelect && openSelect.wrap === wrap;
            var focus = Number(panel.dataset.focus || select.selectedIndex);
            if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
                ev.preventDefault();
                if (!isOpen) { open(); return; }
                setFocus(focus + (ev.key === "ArrowDown" ? 1 : -1));
            } else if ((ev.key === "Enter" || ev.key === " ") && isOpen) {
                ev.preventDefault();
                choose(focus);
            } else if (ev.key === "Escape" && isOpen) {
                ev.preventDefault();
                closeSelect();
            } else if (ev.key === "Tab") {
                closeSelect();
            }
        });
        select.addEventListener("change", render);
        select.atRefresh = render;
        render();
    }

    function enhanceAll(root) {
        Array.prototype.forEach.call((root || document).querySelectorAll("select"), enhance);
    }

    document.addEventListener("click", closeSelect);
    window.AgendaTEC = { enhanceSelects: enhanceAll, closeSelect: closeSelect };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () { enhanceAll(); });
    } else {
        enhanceAll();
    }

    /* Filtros da listagem: escolher uma opção navega para a URL do filtro. */
    document.addEventListener("change", function (ev) {
        var select = ev.target;
        if (select.matches && select.matches("select[data-at-filter]")) {
            var option = select.options[select.selectedIndex];
            if (option && option.dataset.href) window.location.href = option.dataset.href;
        }
    });
})();
