function rememberScroll() {
    const side = document.querySelector(".scroll");
    if (side) sessionStorage.sideTop = side.scrollTop;
}
window.addEventListener("pagehide", rememberScroll);
document.addEventListener("htmx:beforeSwap", rememberScroll);
document.addEventListener("htmx:afterSwap", bindArchive);
function bindArchive(event) {
    if (event && event.detail.target !== document.body) return;
    document.body.classList.remove("opened");
    window.onscroll = window.onload = null;

    const $ = (s) => document.querySelector(s),
        dialog = $("dialog:not([id])"),
        side = $(".scroll");
    const mobile = matchMedia("(max-width:760px)");
    if (localStorage.hidePanel === "true")
        document.body.classList.add("collapsed");
    document.querySelectorAll(".toggle").forEach(
        (el) =>
            (el.onclick = () => {
                document.body.classList.toggle(
                    mobile.matches ? "opened" : "collapsed",
                );
                if (!mobile.matches)
                    localStorage.hidePanel =
                        document.body.classList.contains("collapsed");
            }),
    );
    function find() {
        dialog.showModal();
        dialog.querySelector("input").focus();
    }
    document.querySelectorAll(".find").forEach((el) => (el.onclick = find));
    $(".close").onclick = () => dialog.close();
    dialog.onclick = (e) => {
        if (e.target === dialog) dialog.close();
    };
    document.onkeydown = (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            find();
        }
        if (e.key === "Escape") document.body.classList.remove("opened");
    };
    if ($("#project-names")) bindNames($("#project-names"));
    if ($("#rename-project")) bindProjectEditor($("#rename-project"));
    const filter = $(".filter");
    if (filter) {
        const input = filter.querySelector("input");
        input.oninput = () => {
            const q = input.value.toLocaleLowerCase();
            let n = 0;
            for (const a of document.querySelectorAll(".list a")) {
                a.hidden = !a.textContent.toLocaleLowerCase().includes(q);
                if (!a.hidden) n++;
            }
            $(".list>small").textContent =
                n + countLabel(n, " Chat", tr("js_chats"));
        };
        if (filter.classList.contains("local"))
            filter.onsubmit = (e) => e.preventDefault();
    }
    const bottom = $(".bottom");
    if (bottom) {
        bottom.onclick = () =>
            window.scrollTo({
                top: document.body.scrollHeight,
                behavior: "smooth",
            });
        const update = () =>
            (bottom.hidden =
                window.innerHeight + scrollY >=
                document.documentElement.scrollHeight - 60);
        window.onscroll = update;
        window.onload = update;
        update();
    }
    document.querySelectorAll("article .copy").forEach(
        (btn) =>
            (btn.onclick = async () => {
                const saved = btn.innerHTML;
                const copy = btn.previousElementSibling.cloneNode(true);
                copy.querySelectorAll(".entity").forEach((el) =>
                    el.replaceWith(el.textContent),
                );
                copy.querySelectorAll(
                    "button,template,.model,.sources,.lang",
                ).forEach((el) => el.remove());
                copy.style.position = "fixed";
                copy.style.left = "-100000px";
                document.body.append(copy);
                const text = copy.innerText;
                copy.remove();
                await navigator.clipboard.writeText(text);
                btn.innerHTML = "✓";
                setTimeout(() => (btn.innerHTML = saved), 1200);
            }),
    );
    for (const pre of document.querySelectorAll("pre:has(code)")) {
        const btn = document.createElement("button");
        btn.textContent = tr("js_copy_code");
        btn.style.float = "right";
        btn.onclick = async () => {
            await navigator.clipboard.writeText(
                pre.querySelector("code").textContent,
            );
            btn.textContent = tr("js_copied");
            setTimeout(() => (btn.textContent = tr("js_copy_code")), 1300);
        };
        pre.prepend(btn);
    }
    if (sessionStorage.sideTop) side.scrollTop = Number(sessionStorage.sideTop);

    const grid = document.querySelector(".grid");
    if (grid) {
        const search = document.querySelector(".media-search"),
            tabs = document.querySelectorAll(".tabs button"),
            preview = document.querySelector("#preview");
        let category = "Alle";
        function show() {
            let count = 0;
            for (const btn of tabs)
                btn.classList.toggle("on", btn.dataset.tab === category);
            for (const tile of grid.children) {
                const kind = tile.dataset.kind;
                const ok =
                    category === "Alle"
                        ? kind !== "Intern"
                        : category === "Generierte Bilder"
                          ? kind === "Bilder" && tile.dataset.made === "1"
                          : category === "Generiert"
                            ? tile.dataset.made === "1"
                            : category === kind;
                tile.hidden =
                    !ok ||
                    !tile
                        .querySelector("strong")
                        .textContent.toLowerCase()
                        .includes(search.value.toLowerCase());
                if (!tile.hidden) count++;
            }
            document.querySelector("#media-count").textContent =
                count + countLabel(count, tr("js_file"), tr("js_files"));
        }
        tabs.forEach(
            (b) =>
                (b.onclick = () => {
                    category = b.dataset.tab;
                    show();
                }),
        );
        search.oninput = show;
        show();
        const stage = preview.querySelector("div");
        preview.onclose = () => stage.replaceChildren();
        grid.onclick = (e) => {
            const cover = e.target.closest(".cover");
            if (!cover) return;
            const tile = cover.parentElement,
                a = tile.querySelector("a"),
                kind = tile.dataset.kind;
            let tag =
                kind === "Bilder"
                    ? "img"
                    : kind === "PDF"
                      ? "iframe"
                      : kind === "Audio & Video"
                        ? /\.(mp4|webm)$/.test(a.href)
                            ? "video"
                            : "audio"
                        : null;
            if (!tag) {
                a.click();
                return;
            }
            const el = document.createElement(tag);
            el.src = a.href;
            el.controls = true;
            el.title = cover.title;
            preview.querySelector("strong").textContent = cover.title;
            stage.replaceChildren(el);
            preview.showModal();
        };
    }

    const reader = document.querySelector("#reader");
    function readDetail(title, body) {
        reader.querySelector("strong").textContent = title;
        reader.querySelector("div").replaceChildren(body);
        reader.showModal();
    }
    reader.onclose = () => reader.querySelector("div").replaceChildren();
    for (const link of document.querySelectorAll(".message a.attachment")) {
        const match =
            /^objects\/[a-f0-9]{2}\/[a-f0-9]{64}\.(pdf|mp4|webm|mp3|wav|ogg|m4a|flac)$/.exec(
                link.getAttribute("href"),
            );
        if (!match) continue;
        const tag =
            match[1] === "pdf"
                ? "iframe"
                : ["mp4", "webm"].includes(match[1])
                  ? "video"
                  : "audio";
        const btn = document.createElement("button");
        btn.className = "preview-file";
        btn.textContent = tag === "iframe" ? tr("js_preview") : tr("js_play");
        btn.onclick = () => {
            const el = document.createElement(tag);
            el.src = link.href;
            el.title = link.textContent;
            el.controls = true;
            readDetail(link.textContent, el);
            if (tag !== "iframe") el.play().catch(() => {});
        };
        link.after(btn);
    }
    reader.onclick = (e) => {
        if (e.target === reader) reader.close();
    };
    for (const el of document.querySelectorAll(
        ".message button.entity,.message button.citation",
    )) {
        el.onclick = () =>
            el.classList.contains("entity")
                ? readDetail(el.textContent, el.dataset.info)
                : readDetail(
                      tr("js_sources"),
                      el.nextElementSibling.content.cloneNode(true),
                  );
    }
    for (const img of document.querySelectorAll(
        '.message img[src^="objects/"]',
    )) {
        if (img.closest("a")) continue;
        img.tabIndex = 0;
        img.setAttribute("role", "button");
        img.setAttribute("aria-label", tr("js_enlarge_image") + img.alt);
        img.onclick = () => {
            const large = new Image();
            large.src = img.src;
            large.alt = img.alt;
            readDetail(img.alt || tr("js_image"), large);
        };
        img.onkeydown = (e) => {
            if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                img.click();
            }
        };
    }
    for (const pre of document.querySelectorAll(".message pre:has(code)")) {
        const toggle = document.createElement("button");
        toggle.className = "wrap-toggle";
        toggle.textContent = tr("js_wrap_lines");
        toggle.style.float = "right";
        toggle.setAttribute("aria-pressed", "false");
        toggle.onclick = () =>
            toggle.setAttribute(
                "aria-pressed",
                String(pre.classList.toggle("wrap")),
            );
        pre.prepend(toggle);
    }
    for (const table of document.querySelectorAll(".message table")) {
        const btn = document.createElement("button");
        btn.className = "table-copy";
        btn.textContent = tr("js_copy_table");
        btn.onclick = async () => {
            const rows = Array.from(table.rows, (row) =>
                Array.from(row.cells, (cell) =>
                    cell.innerText.replace(/[\t\n]+/g, " "),
                ).join("\t"),
            );
            await navigator.clipboard.writeText(rows.join("\n"));
            btn.textContent = tr("js_copied");
            setTimeout(() => (btn.textContent = tr("js_copy_table")), 1300);
        };
        table.after(btn);
    }

    const removal = $("#confirm-delete"),
        confirmButton = removal.querySelector(".confirm");
    const verify = removal.querySelector("label input");
    function canDelete() {
        return deletion.kind !== "all" || verify.value === "DELETE";
    }
    verify.oninput = () => { confirmButton.disabled = !canDelete(); };
    let deletion, busy = false;
    for (const btn of document.querySelectorAll("button.delete")) {
        btn.onclick = () => {
            const { kind, id, label } = btn.dataset;
            deletion = { kind, id };
            const chat = kind === "chat";
            removal.querySelector("h2").textContent = chat
                ? tr("js_delete_chat")
                : tr("js_delete_file_everywhere");
            removal.querySelector("strong").textContent = label;
            removal.querySelector("p").textContent = chat
                ? tr(
                      "js_all_conversation_branches_will_be_removed_from_the_loc",
                  )
                : tr(
                      "js_the_file_will_be_removed_from_the_library_and_all_link",
                  );
            const all = kind === "all";
            verify.value = "";
            verify.disabled = false;
            verify.parentElement.hidden = !all;
            removal.querySelector(".single-note").hidden = all;
            confirmButton.disabled = !canDelete();
            if (all) {
                removal.querySelector("h2").textContent = tr("js_clear_title");
                removal.querySelector("p").textContent = btn.parentElement.querySelector("p").textContent;
            }
            removal.querySelector("[role=alert]").textContent = "";
            removal.showModal();
        };
    }
    removal.querySelector("button").onclick = () => removal.close();
    removal.oncancel = (e) => {
        if (busy) e.preventDefault();
    };
    confirmButton.onclick = async () => {
        if (busy || !canDelete()) return;
        busy = true;
        if (deletion.kind === "all") deletion.confirmation = verify.value;
        verify.disabled = true;
        const buttons = removal.querySelectorAll("button");
        buttons.forEach((b) => (b.disabled = true));
        confirmButton.textContent = tr("js_deleting");
        try {
            const response = await fetch("delete", {
                method: "POST",
                headers: {
                    "X-Archive-Delete": "confirm",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(deletion),
            });
            if (!response.ok) {
                if (response.status === 409)
                    throw new Error(tr("js_the_archive_is_busy"));
                const data = await response.json();
                throw new Error(data.error);
            }
            if (deletion.kind === "all") location.replace("./?import=1&guide=1");
            else if (deletion.kind === "media") location.reload();
            else location.replace("./");
        } catch (error) {
            removal.querySelector("[role=alert]").textContent = error.message;
            busy = false;
            verify.disabled = false;
            buttons.forEach((b) => (b.disabled = false));
            confirmButton.textContent = tr("js_delete_permanently");
        }
    };

    const grip = document.querySelector(".resize");
    function resizePanel(px) {
        const width = Math.max(210, Math.min(520, px));
        document.documentElement.style.setProperty("--panel", width + "px");
        grip.setAttribute("aria-valuenow", width);
        localStorage.panelWidth = width;
    }
    resizePanel(Number(localStorage.panelWidth) || 260);
    grip.onpointerdown = (e) => {
        grip.setPointerCapture(e.pointerId);
        e.preventDefault();
    };
    grip.onpointermove = (e) => {
        if (grip.hasPointerCapture(e.pointerId)) resizePanel(e.clientX);
    };
    grip.ondblclick = () => resizePanel(260);
    grip.onkeydown = (e) => {
        if (["ArrowRight", "ArrowLeft", "Home"].includes(e.key)) {
            e.preventDefault();
            resizePanel(
                e.key === "Home"
                    ? 260
                    : Number(localStorage.panelWidth) +
                          (e.key === "ArrowRight" ? 12 : -12),
            );
        }
    };
    const localQuery = document.querySelector(".local-query");
    if (localQuery)
        localQuery.oninput = () => {
            for (const a of document.querySelectorAll(".record"))
                a.hidden = !a.textContent
                    .toLowerCase()
                    .includes(localQuery.value.toLowerCase());
        };
    const matchArticle = document.querySelector("#match");
    if (matchArticle) {
        const query = document.querySelector(
            ".thread-search input[name=find]",
        ).value;
        const walker = document.createTreeWalker(
            matchArticle.querySelector(".message"),
            NodeFilter.SHOW_TEXT,
        );
        const nodes = [];
        while (walker.nextNode()) nodes.push(walker.currentNode);
        const pattern = new RegExp(
            query.replace(/[.*+?^{}$()|[\]\\]/g, "\\$&"),
            "giu",
        );
        for (const node of nodes) {
            if (node.parentElement.closest("button,.model,math")) continue;
            const txt = node.data,
                frag = document.createDocumentFragment();
            let start = 0;
            for (const hit of txt.matchAll(pattern)) {
                const mark = document.createElement("mark");
                mark.textContent = hit[0];
                frag.append(txt.slice(start, hit.index), mark);
                start = hit.index + hit[0].length;
            }
            if (start) {
                frag.append(txt.slice(start));
                node.replaceWith(frag);
            }
        }
        const first = matchArticle.querySelector("mark");
        if (first?.closest("details")) first.closest("details").open = true;
        (first || matchArticle).scrollIntoView({ block: "center" });
    }
}
bindArchive();

function bindNames(form) {
    const file = form.querySelector('[type="file"]');
    const fields = [...form.querySelectorAll("[data-pid]")];
    const status = form.querySelector("output");
    const save = form.querySelector('[type="submit"]');
    function changes() {
        const entries = fields.filter((el) => {
            const changed = el.value.trim() && el.value.trim() !== el.defaultValue;
            el.classList.toggle("changed", Boolean(changed));
            return changed;
        });
        save.disabled = !entries.length;
        status.textContent = tr("js_names_changes") + entries.length;
        return Object.fromEntries(entries.map(el => [el.dataset.pid, el.value.trim()]));
    }
    form.oninput = changes;
    for (const button of form.querySelectorAll("[data-proposal]")) {
        button.onclick = () => {
            const field = button.closest(".name-entry").querySelector("input");
            field.value = button.dataset.proposal;
            field.focus();
            changes();
        };
    }
    form.querySelector("#pick-names").onclick = () => file.click();
    file.onchange = async () => {
        const selected = file.files[0];
        if (!selected) return;
        file.value = "";
        try {
            if (selected.size > 1048576) throw Error();
            const data = JSON.parse(await selected.text());
            if (data.format !== "chatatlas-project-names-v1" || !data.names ||
                typeof data.names !== "object" || Array.isArray(data.names) ||
                Object.values(data.names).some(v => typeof v !== "string" ||
                    !v.trim() || v.length > 200 || /[\x00-\x1f]/.test(v))) throw Error();
            let count = 0;
            for (const el of fields) {
                const pid = el.dataset.pid;
                if (!el.defaultValue && !el.value.trim() && Object.hasOwn(data.names, pid)
                    && data.names[pid].trim() !== pid) {
                    el.value = data.names[pid].trim();
                    count++;
                }
            }
            changes();
            status.textContent = count ? tr("js_names_preview") + count : tr("js_names_none");
        } catch {
            status.textContent = tr("js_names_invalid");
        }
    };
    form.onsubmit = async (e) => {
        e.preventDefault();
        const names = changes();
        if (save.disabled) return;
        await saveNames(form, names);
    };
}

async function saveNames(form, names) {
    const save = form.querySelector('[type="submit"]');
    const status = form.querySelector("output");
    save.disabled = true;
    form.inert = true;
    status.textContent = tr("js_names_saving");
    try {
        const res = await fetch("project-names", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-Project-Names": "1"},
            body: JSON.stringify({revision: form.dataset.revision, names}),
        });
        if (!res.ok) throw Error();
        location.reload();
    } catch {
        form.inert = false;
        save.disabled = false;
        status.textContent = tr("js_names_error");
    }
}

function bindProjectEditor(dialog) {
    const form = dialog.querySelector("form");
    const input = form.querySelector("input");
    const save = form.querySelector('[type="submit"]');
    const bulk = document.querySelector("#project-names");
    let key, original;
    input.oninput = () => {
        save.disabled = !input.value.trim() || input.value.trim() === original;
    };
    dialog.oncancel = (event) => {
        if (form.inert) event.preventDefault();
    };
    form.querySelector('[type="button"]').onclick = () => dialog.close();
    for (const button of document.querySelectorAll(".edit-project")) {
        button.onclick = () => {
            key = button.dataset.key;
            // Keep any pending bulk edits intact on the project names page.
            if (bulk) {
                const field = [...bulk.querySelectorAll("[data-pid]")].find(
                    el => el.dataset.pid === key
                );
                const details = field.closest("details");
                if (details) details.open = true;
                document.body.classList.remove("opened");
                if (!field.value && button.dataset.name) {
                    field.value = button.dataset.name;
                    field.dispatchEvent(new Event("input", {bubbles: true}));
                }
                field.focus();
                field.select();
                return;
            }
            const missing = button.dataset.missing === "1";
            original = missing ? "" : button.dataset.name;
            input.value = button.dataset.name;
            form.querySelector("small").hidden = !missing || !input.value;
            form.querySelector("output").textContent = "";
            input.oninput();
            dialog.showModal();
            input.select();
        };
    }
    form.onsubmit = async (e) => {
        e.preventDefault();
        if (!save.disabled) await saveNames(form, {[key]: input.value.trim()});
    };
}
