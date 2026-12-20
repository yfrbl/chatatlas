const $ = (s) => document.querySelector(s);
const drop = $("#drop"),
    input = $("input"),
    pick = $("#pick"),
    start = $("#start"),
    folder = $("#folder"),
    directory = $("#directory"),
    change = $("#change");
const title = $("#titleText"),
    detail = $("#detail"),
    error = $("#error"),
    checks = $("#checks"),
    bar = $("progress"),
    timing = $("#timing");
const onServer = $("main").dataset.server === "yes";
const pages = ["welcome", "export", "selection", "working", "done"];
const initialTitle = title.textContent;
const initialDetail =
    folder.dataset.native === "yes"
        ? tr("js_select_folder_reads_files_directly_from_your_mac_drag")
        : detail.textContent;
detail.textContent = initialDetail;
let guided = $("main").dataset.guided === "yes",
    previous = 1,
    items = [],
    native = null,
    busy = false;
function show(step, focus = true) {
    pages.forEach((id, i) => {
        $("#" + id).hidden = i + 1 !== step;
    });
    $("#steps").hidden = !guided;
    if ($("#shortcuts")) $("#shortcuts").hidden = guided || step === 4;
    $("#guide").hidden = guided;
    $("#back").hidden = !guided;
    document.querySelectorAll("#steps li").forEach((li, i) => {
        li.classList.toggle("past", i + 1 < step);
        if (i + 1 === step) li.setAttribute("aria-current", "step");
        else li.removeAttribute("aria-current");
    });
    if ($("#archive")) $("#archive").hidden = step >= 4;
    if (focus) $("#" + pages[step - 1] + " h1").focus();
}
show(guided ? 1 : 3, false);
$("#guide").onclick = () => {
    guided = true;
    show(1);
};
$("#request").onclick = () => show(2);
$("#return").onclick = () => show(1);
$("#already").onclick = () => {
    previous = 1;
    show(3);
};
$("#ready").onclick = () => {
    previous = 2;
    show(3);
};
$("#back").onclick = () => show(previous);
function disable(value) {
    busy = value;
    for (const el of document.querySelectorAll("button")) el.disabled = value;
}
function reset() {
    items = [];
    native = null;
    title.textContent = initialTitle;
    detail.textContent = initialDetail;
    checks.textContent = error.textContent = "";
    folder.hidden = pick.hidden = false;
    start.hidden = change.hidden = true;
}
change.onclick = () => {
    reset();
    folder.focus();
};
function review({
    files,
    size,
    shards,
    partial = false,
    zips = [],
    formats = [tr("js_folder")],
}) {
    detail.textContent =
        formats.join(" + ") +
        " · " +
        files +
        countLabel(files, tr("js_file_2"), tr("js_files_2")) +
        (size < 1048576 ? size : size / 1048576).toLocaleString(
            document.documentElement.lang,
            {
                maximumFractionDigits: 2,
            },
        ) +
        (size < 1048576 ? " B" : " MiB");
    function line(text, warn = false) {
        const el = document.createElement("div");
        if (warn) el.className = "warning";
        el.textContent = text;
        checks.append(el);
    }
    checks.replaceChildren();
    if (native)
        line(
            tr(
                onServer
                    ? "js_server_selected"
                    : "js_directly_from_your_mac_no_browser_upload",
            ),
        );
    if (shards.length) line(tr("js_shards") + " · " + shards.length);
    const parts = [
        checkParts(shards, /[-_](\d+)\.json$/i),
        checkParts(
            zips,
            /(?:part[-_ ]?|[-_](?=\d{1,3}\.zip$))(\d+)(?:[-_ ]?of[-_ ]?(\d+))?\.zip$/i,
        ),
    ];
    if (parts.includes("js_gaps")) line(tr("js_gaps"), true);
    else if (parts.includes("js_numbering")) line(tr("js_numbering"));
    else if (!partial) line(tr("js_unverified"));
    if (partial) line(tr("js_partial"), true);
    if (formats.includes("JSON")) line(tr("js_single"), true);
    folder.hidden = pick.hidden = true;
    start.hidden = change.hidden = false;
}
async function select(rows) {
    reset();
    disable(true);
    try {
        const clean = rows.filter(({ path }) => !ignored(path));
        title.textContent = tr("js_inspect");
        detail.textContent = "";
        if (!clean.length) throw new Error(tr("js_no_files_found"));
        const info = await inspectItems(clean);
        items = clean;
        title.textContent = [
            ...new Set(
                items.map(({ file, path }) =>
                    path ? path.split("/")[0] : file.name,
                ),
            ),
        ].join("\n");
        review(info);
    } catch (e) {
        reset();
        error.textContent =
            e.name === "Error" ? e.message : tr("js_unreadable");
    } finally {
        disable(false);
    }
}
function choose(input) {
    if (input.files.length)
        select(
            Array.from(input.files, (file) => ({
                file,
                path: file.webkitRelativePath || "",
            })),
        );
    input.value = "";
}
pick.onclick = () => input.click();
folder.onclick = async () => {
    if (folder.dataset.native === "no") return directory.click();
    disable(true);
    error.textContent = "";
    detail.textContent = tr(
        onServer
            ? "js_server_select"
            : "js_choose_a_folder_in_the_macos_picker",
    );
    try {
        const response = await fetch("choose-folder", {
            method: "POST",
            headers: { "X-Choose-Folder": "1" },
        });
        if (response.status === 409)
            throw new Error(tr("js_the_archive_is_busy"));
        const data = await response.json();
        if (!response.ok) throw new Error(data.error);
        if (data.token) {
            reset();
            native = data;
            title.textContent = data.name;
            review(data);
        }
    } catch (e) {
        error.textContent = e.message;
    } finally {
        disable(false);
        if (!native) detail.textContent = initialDetail;
    }
};
input.onchange = () => choose(input);
directory.onchange = () => choose(directory);
async function walk(entry, rows, nested = false) {
    if (entry.isFile) {
        const file = await new Promise((ok, fail) => entry.file(ok, fail));
        rows.push({ file, path: nested ? entry.fullPath.slice(1) : "" });
        if (rows.length % 100 === 0)
            detail.textContent = rows.length + tr("js_files_found");
        return;
    }
    const reader = entry.createReader();
    while (true) {
        const batch = await new Promise((ok, fail) =>
            reader.readEntries(ok, fail),
        );
        if (!batch.length) break;
        for (const child of batch) await walk(child, rows, true);
    }
}
window.ondragover = (e) => {
    e.preventDefault();
    if (!busy && !$("#selection").hidden) drop.classList.add("over");
};
window.ondragleave = (e) => {
    if (!e.relatedTarget) drop.classList.remove("over");
};
window.ondrop = async (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    if (busy || !$("#done").hidden) return;
    if ($("#selection").hidden) {
        previous = $("#welcome").hidden ? 2 : 1;
        show(3);
    }
    const entries = Array.from(e.dataTransfer.items, (i) =>
        i.webkitGetAsEntry?.(),
    );
    if (!entries.some((t) => t?.isDirectory)) {
        select(
            Array.from(e.dataTransfer.files, (file) => ({ file, path: "" })),
        );
        return;
    }
    reset();
    disable(true);
    title.textContent = tr("js_scanning_folder");
    detail.textContent = error.textContent = "";
    try {
        const rows = [];
        for (const entry of entries) if (entry) await walk(entry, rows);
        await select(rows);
    } catch {
        reset();
        error.textContent = tr(
            "js_could_not_read_the_folder_use_select_folder",
        );
    } finally {
        disable(false);
    }
};
function duration(seconds) {
    const s = Math.ceil(seconds);
    return s < 60
        ? s + tr("js_sec")
        : Math.floor(s / 60) + tr("js_min") + (s % 60) + tr("js_sec");
}
function meter(done, total, seconds) {
    if (total) bar.value = done / total;
    else bar.removeAttribute("value");
    const percent = total ? Math.floor((100 * done) / total) + " % · " : "";
    const eta =
        done && done < total && seconds >= 1
            ? tr("js_about") +
              duration((seconds * (total - done)) / done) +
              tr("js_in_this_step")
            : tr("js_elapsed") + duration(seconds) + tr("js_in_this_step");
    timing.textContent = percent + eta;
}
function complete(result, elapsed) {
    bar.hidden = true;

    for (const key of ["count", "projects", "files"])
        $("#" + key).textContent = result[key].toLocaleString(
            document.documentElement.lang,
        );
    $("#duration").textContent = duration(elapsed);
    $("#sync").textContent = result.projectSync;
    $("#missing").textContent =
        result.missing +
        countLabel(
            result.missing,
            tr("js_missing_file_reference"),
            tr("js_missing_file_references"),
        );
    const counts = result.summary.chats;
    $("#diff").textContent =
        counts.new.length +
        countLabel(counts.new.length, tr("js_new_chat"), tr("js_new_chats")) +
        counts.changed.length +
        tr("js_changed") +
        counts.missing.length +
        tr("js_absent_from_the_export").replace(/ · $/, "");
    items = [];
    native = null;
    disable(false);
    show(5);
}
// Keep one worker available for progress and another for normal browsing.
async function sendZip(file, req, failed) {
    const controller = new AbortController();
    let key;
    try {
        const response = await fetch("upload", {
            method: "POST",
            headers: {"X-Zip-Size": String(file.size)},
        });
        if (!response.ok) throw new Error();
        const session = await response.json();
        key = session.key;
        const size = session.part;
        const loaded = Array(Math.ceil(file.size / size)).fill(0);
        let next = 0;
        async function worker() {
            while (next < loaded.length && !controller.signal.aborted) {
                const index = next++;
                const part = file.slice(index * size, (index + 1) * size);
                await new Promise((resolve, reject) => {
                    const xhr = new XMLHttpRequest();
                    xhr.open("POST", "upload");
                    xhr.setRequestHeader("X-Upload-Key", key);
                    xhr.setRequestHeader("X-Part", String(index));
                    const stop = () => xhr.abort();
                    controller.signal.addEventListener("abort", stop);
                    xhr.upload.onprogress = (event) => {
                        loaded[index] = event.loaded;
                        req.upload.onprogress({
                            loaded: loaded.reduce((a, b) => a + b, 0),
                            total: file.size, lengthComputable: true,
                        });
                    };
                    xhr.onloadend = () => {
                        controller.signal.removeEventListener("abort", stop);
                        if (xhr.status === 204) resolve();
                        else reject(new Error());
                    };
                    xhr.send(part);
                });
            }
        }
        await Promise.all(Array.from({length: 4}, worker));
        req.setRequestHeader("X-Upload-Key", key);
        req.upload.onload();
        req.send();
    } catch {
        controller.abort();
        if (key) fetch("upload", {method:"POST", headers:{
            "X-Upload-Key":key, "X-Upload-Cancel":"1",
        }}).catch(() => {});
        failed(tr("js_connection_interrupted_check_your_archive"));
    }
}

function follow(resume = false) {
    if (!resume && !native && !items.length) return;

    if (busy) return;
    disable(true);
    error.textContent = "";
    show(4);
    $("#phases").replaceChildren();
    timing.textContent = "";
    const title = $("#phase"),
        detail = $("#counts");
    detail.textContent = tr("js_keep_this_tab_open");
    title.textContent = native
        ? tr("js_reading_folder")
        : tr(onServer ? "js_server_transfer" : "js_transferring_files_locally");
    bar.hidden = false;
    bar.value = 0;
    const req = new XMLHttpRequest();
    const manifest = new Blob([
        JSON.stringify(items.map((r) => [r.path, r.file.size])),
    ]);
    req.open("POST", "import");
    if (native) req.setRequestHeader("X-Folder-Token", native.token);
    else req.setRequestHeader("X-Manifest-Length", String(manifest.size));
    req.responseType = "json";
    let ended = false;
    let failures = 0;
    function failed(message) {
        ended = true;
        disable(false);
        show(3);
        error.textContent = message;
    }
    async function poll() {
        try {
            const p = await (
                await fetch("progress", { cache: "no-store" })
            ).json();
            if (ended) return;
            if (onServer && !p.running) {
                if (!p.result) return failed(p.error || tr("js_server_lost"));
                ended = true;
                return complete(p.result, p.duration);
            }
            failures = 0;
            if (!p.phase) return;
            title.textContent = p.phase;
            const phases = $("#phases");
            for (const phase of p.phases.slice(phases.childElementCount, -1)) {
                const li = document.createElement("li");
                li.textContent = phase;
                phases.append(li);
            }
            const chats = p.chatsTotal
                ? p.chats + " / " + p.chatsTotal + tr("js_chats_processed")
                : (p.found || 0) + tr("js_chats_found");
            detail.textContent = p.filesTotal
                ? p.files + " / " + p.filesTotal + tr("js_files_read") + chats
                : tr("js_keep_this_tab_open");
            meter(p.done, p.total, p.seconds);
        } catch {
            if (onServer && ++failures >= 5) failed(tr("js_server_lost"));
        } finally {
            if (!ended) setTimeout(poll, 500);
        }
    }
    const begin = performance.now();
    req.upload.onprogress = (e) => {
        if (e.lengthComputable)
            meter(e.loaded, e.total, (performance.now() - begin) / 1000);
        const elapsed = (performance.now() - begin) / 1000;
        if (elapsed > 0.4)
            detail.textContent =
                (e.loaded / 1048576 / elapsed).toFixed(1) +
                " MiB/s · " +
                tr("js_keep_this_tab_open");
    };
    if (!native)
        req.upload.onload = () => {
            title.textContent = tr("js_checking_export");
            bar.removeAttribute("value");
            timing.textContent = "";
            if (!onServer) poll();
        };
    req.onloadend = () => {
        if (onServer && req.status === 202) return poll();
        ended = true;
        bar.hidden = true;
        if (req.status !== 200 || !req.response) {
            disable(false);
            show(3);
            error.textContent =
                req.response?.error ||
                (req.status === 409
                    ? tr("js_the_archive_is_busy")
                    : tr("js_connection_interrupted_check_your_archive"));
            return;
        }
        complete(req.response, (performance.now() - begin) / 1000);
    };
    if (resume) {
        bar.removeAttribute("value");
        poll();
        return;
    }
    if (native) {
        bar.removeAttribute("value");
        req.send();
        if (!onServer) setTimeout(poll, 150);
    } else if (onServer && items.length === 1 && !items[0].path &&
               items[0].file.size >= 32 * 1048576 && /\.zip$/i.test(items[0].file.name)) {
        sendZip(items[0].file, req, failed);
    } else req.send(new Blob([manifest, ...items.map((r) => r.file)]));
}

start.onclick = () => follow();
if ($("main").dataset.running === "yes") follow(true);
