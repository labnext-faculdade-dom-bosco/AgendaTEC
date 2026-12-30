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

/* ---------------- Popup de confirmação (exclusão e envio) ----------------
   Links com data-at-delete (lixeira da listagem e botão "Excluir" do registro)
   apontam para a tela de exclusão do Django. Em vez de abrir essa tela, o clique
   mostra um popup; por trás, a tela é lida para saber o que mais será excluído
   junto e se a exclusão é permitida. Sem JavaScript, o link segue funcionando.
   Formulários com data-at-confirm usam o mesmo popup antes de serem enviados:
   data-title, data-text, data-button e, opcionais, data-label e data-items
   (lista em JSON mostrada no corpo). */
(function () {
    var overlay, title, text, extra, confirmBtn, cancelBtn, lastFocus, pending;

    function el(tag, className, content) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (content) node.textContent = content;
        return node;
    }

    function build() {
        overlay = el("div", "at-modal-overlay");
        overlay.hidden = true;
        var modal = el("div", "at-modal at-confirm");
        modal.setAttribute("role", "alertdialog");
        modal.setAttribute("aria-modal", "true");
        modal.setAttribute("aria-labelledby", "at-confirm-title");
        modal.setAttribute("aria-describedby", "at-confirm-text");
        var body = el("div", "at-modal-body");
        title = el("h2");
        title.id = "at-confirm-title";
        text = el("p");
        text.id = "at-confirm-text";
        extra = el("div", "at-confirm-extra");
        body.appendChild(title);
        body.appendChild(text);
        body.appendChild(extra);
        var footer = el("div", "at-modal-footer");
        cancelBtn = el("button", "btn btn-outline", "Cancelar");
        cancelBtn.type = "button";
        confirmBtn = el("button", "btn btn-danger", "Excluir");
        confirmBtn.type = "button";
        footer.appendChild(cancelBtn);
        footer.appendChild(confirmBtn);
        modal.appendChild(body);
        modal.appendChild(footer);
        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        cancelBtn.addEventListener("click", close);
        overlay.addEventListener("click", function (ev) { if (ev.target === overlay) close(); });
        document.addEventListener("keydown", function (ev) {
            if (overlay.hidden) return;
            if (ev.key === "Escape") close();
            /* Mantém o foco entre os dois botões. */
            if (ev.key === "Tab") {
                var buttons = confirmBtn.hidden ? [cancelBtn] : [cancelBtn, confirmBtn];
                var next = buttons[(buttons.indexOf(document.activeElement) + (ev.shiftKey ? buttons.length - 1 : 1)) % buttons.length];
                ev.preventDefault();
                (next || cancelBtn).focus();
            }
        });
        confirmBtn.addEventListener("click", function () {
            if (pending && pending.form) {
                confirmBtn.disabled = true;   /* evita envio em duplo clique */
                pending.form.submit();
                return;
            }
            if (!pending || !pending.token) return;
            confirmBtn.disabled = true;
            var form = el("form");
            form.method = "post";
            form.action = pending.url;
            [["csrfmiddlewaretoken", pending.token], ["post", "yes"]].forEach(function (pair) {
                var input = el("input");
                input.type = "hidden";
                input.name = pair[0];
                input.value = pair[1];
                form.appendChild(input);
            });
            document.body.appendChild(form);
            form.submit();
        });
    }

    function close() {
        overlay.hidden = true;
        pending = null;
        if (lastFocus && lastFocus.focus) lastFocus.focus();
    }

    function list(label, items) {
        extra.appendChild(el("p", "", label));
        var ul = el("ul");
        items.forEach(function (item) { ul.appendChild(el("li", "", item)); });
        extra.appendChild(ul);
    }

    function open(link) {
        if (!overlay) build();
        var name = link.dataset.name || "este registro";
        var request = pending = { url: link.href, token: null };
        lastFocus = link;
        confirmBtn.textContent = "Excluir";
        confirmBtn.className = "btn btn-danger";
        extra.className = "at-confirm-extra";
        title.textContent = "Excluir registro?";
        text.textContent = "\u201c" + name + "\u201d será excluído. Esta ação não pode ser desfeita.";
        extra.textContent = "";
        confirmBtn.hidden = false;
        confirmBtn.disabled = true;
        overlay.hidden = false;
        cancelBtn.focus();

        fetch(link.href, { credentials: "same-origin" })
            .then(function (response) {
                if (!response.ok) throw new Error(response.status);
                return response.text();
            })
            .then(function (html) {
                if (pending !== request) return;
                var doc = new DOMParser().parseFromString(html, "text/html");
                var content = doc.getElementById("content") || doc.body;
                var token = content.querySelector('form input[name="csrfmiddlewaretoken"]');
                var lists = content.querySelectorAll("ul");
                var texts = function (ul) {
                    return Array.prototype.map.call(ul ? ul.children : [], function (li) {
                        return li.textContent.replace(/\s+/g, " ").trim();
                    });
                };
                if (!token || !content.querySelector('form input[name="post"]')) {
                    /* O Django não ofereceu o formulário: há registros que dependem deste. */
                    title.textContent = "Não é possível excluir";
                    text.textContent = "\u201c" + name + "\u201d não pode ser excluído porque outros registros dependem dele.";
                    var blockers = texts(lists[0]);
                    if (blockers.length) list("Registros que impedem a exclusão:", blockers.slice(0, 8));
                    confirmBtn.hidden = true;
                    return;
                }
                /* Resumo do Django: "Tipo: quantidade". Mais de um item, ou mais de
                   um registro, significa que outros registros vão junto. */
                var summary = texts(lists[0]);
                var total = summary.reduce(function (sum, item) {
                    var match = item.match(/(\d+)\s*$/);
                    return sum + (match ? Number(match[1]) : 1);
                }, 0);
                if (total > 1) list("Registros ligados a ele também serão excluídos:", summary);
                request.token = token.value;
                confirmBtn.disabled = false;
            })
            .catch(function () {
                /* Não deu para preparar o popup: usa a tela de confirmação do Django. */
                if (pending === request) window.location.href = link.href;
            });
    }

    function ask(form) {
        if (!overlay) build();
        var data = form.dataset;
        pending = { form: form };
        lastFocus = document.activeElement;
        title.textContent = data.title || "Confirmar?";
        text.textContent = data.text || "";
        extra.textContent = "";
        extra.className = "at-confirm-extra plain";
        if (data.items) list(data.label || "", JSON.parse(data.items));
        confirmBtn.textContent = data.button || "Confirmar";
        confirmBtn.className = "btn btn-primary";
        confirmBtn.hidden = false;
        confirmBtn.disabled = false;
        overlay.hidden = false;
        cancelBtn.focus();
    }

    window.atConfirm = true;   /* páginas conferem isto antes de deixar enviar */
    document.addEventListener("submit", function (ev) {
        if (ev.defaultPrevented || !ev.target.hasAttribute("data-at-confirm")) return;
        ev.preventDefault();
        ask(ev.target);
    });

    document.addEventListener("click", function (ev) {
        var link = ev.target.closest ? ev.target.closest("a[data-at-delete]") : null;
        if (!link || ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
        ev.preventDefault();
        open(link);
    });
})();
