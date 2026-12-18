const languageButton = document.querySelector(".language");

const $ = (s) => document.querySelector(s);
const drop = $("#drop"),
    input = $("input"),
    pick = $("#pick"),
    start = $("#start");
const title = $("#titleText"),
    detail = $("#detail"),
    bar = $("progress"),
    error = $("#error");
const folder = $("#folder"),
    directory = $("#directory"),
    timing = $("#timing");
let items = [],
    busy = false,
    native = null;
if (folder.dataset.native === "yes")
    detail.textContent = tr(
        "js_select_folder_reads_files_directly_from_your_mac_drag",
    );
function showFolder() {
    title.textContent = native.name;
    detail.textContent = tr("js_directly_from_your_mac_no_browser_upload");
    start.hidden = false;
}
function disable(value) {
    languageButton.disabled =
        busy =
        pick.disabled =
        folder.disabled =
        start.disabled =
            value;
}
function select(rows) {
    native = null;
    items = rows.filter(
        ({ path }) => !path || !/(^|\/)(\.DS_Store|__MACOSX)(\/|$)/.test(path),
    );
    error.textContent = timing.textContent = "";
    const dirs = [
        ...new Set(
            items.filter((r) => r.path).map((r) => r.path.split("/")[0]),
        ),
    ];
    const names = items.filter((r) => !r.path).map((r) => r.file.name);
    title.textContent =
        [...dirs, ...names].join("\n") || tr("js_no_files_found");
    const mb = items.reduce((sum, r) => sum + r.file.size, 0) / 1048576;
    detail.textContent =
        items.length +
        countLabel(items.length, tr("js_file_2"), tr("js_files_2")) +
        mb.toLocaleString(document.documentElement.lang, {
            maximumFractionDigits: 2,
        }) +
        " MB";
    start.hidden = !items.length;
    if (
        items.some(
            (r) =>
                !r.path &&
                (!r.file.size || !/\.(zip|json)$/i.test(r.file.name)),
        )
    ) {
        error.textContent = tr(
            "js_select_a_zip_json_file_or_an_entire_export_folder",
        );
        start.hidden = true;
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
    if (folder.dataset.native !== "yes") return directory.click();
    disable(true);
    error.textContent = "";
    timing.textContent = tr("js_choose_a_folder_in_the_macos_picker");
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
            items = [];
            native = data;
            showFolder();
        }
    } catch (e) {
        error.textContent = e.message;
    } finally {
        disable(false);
        timing.textContent = "";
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
    if (!busy) drop.classList.add("over");
};
window.ondragleave = (e) => {
    if (!e.relatedTarget) drop.classList.remove("over");
};
window.ondrop = async (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    if (busy) return;
    const entries = Array.from(e.dataTransfer.items, (i) =>
        i.webkitGetAsEntry?.(),
    );
    if (!entries.some((t) => t?.isDirectory)) {
        select(
            Array.from(e.dataTransfer.files, (file) => ({ file, path: "" })),
        );
        return;
    }
    disable(true);
    title.textContent = tr("js_scanning_folder");
    detail.textContent = error.textContent = "";
    try {
        const rows = [];
        for (const entry of entries) if (entry) await walk(entry, rows);
        select(rows);
    } catch {
        select([]);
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
start.onclick = () => {
    if (busy || (!native && !items.length)) return;
    disable(true);
    error.textContent = "";
    title.textContent = native
        ? tr("js_reading_folder")
        : tr("js_transferring_files_locally");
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
    async function poll() {
        try {
            const p = await (
                await fetch("progress", { cache: "no-store" })
            ).json();
            if (ended || !p.phase) return;
            title.textContent = p.phase;
            const chats = p.chatsTotal
                ? p.chats + " / " + p.chatsTotal + tr("js_chats_processed")
                : (p.found || 0) + tr("js_chats_found");
            detail.textContent = p.filesTotal
                ? p.files + " / " + p.filesTotal + tr("js_files_read") + chats
                : tr("js_keep_this_tab_open");
            meter(p.done, p.total, p.seconds);
        } catch {
            /* Retry while the import request is active. */
        } finally {
            if (!ended) setTimeout(poll, 500);
        }
    }
    const begin = performance.now();
    req.upload.onprogress = (e) => {
        if (e.lengthComputable)
            meter(e.loaded, e.total, (performance.now() - begin) / 1000);
    };
    if (!native)
        req.upload.onload = () => {
            title.textContent = tr("js_checking_export");
            bar.removeAttribute("value");
            timing.textContent = "";
            poll();
        };
    req.onloadend = () => {
        ended = true;
        bar.hidden = true;
        if (req.status !== 200 || !req.response) {
            disable(false);
            if (native) {
                showFolder();
                timing.textContent = "";
            } else select(items);
            error.textContent =
                req.response?.error ||
                (req.status === 409
                    ? tr("js_the_archive_is_busy")
                    : tr("js_connection_interrupted_check_your_archive"));
            return;
        }
        folder.hidden = pick.hidden = start.hidden = true;
        title.textContent = tr("js_import_complete");
        detail.textContent =
            req.response.files +
            countLabel(
                req.response.files,
                tr("js_file_read"),
                tr("js_files_read"),
            ) +
            req.response.count +
            countLabel(
                req.response.count,
                tr("js_chat_in_the_archive"),
                tr("js_chats_in_the_archive"),
            ) +
            req.response.missing +
            countLabel(
                req.response.missing,
                tr("js_missing_file_reference"),
                tr("js_missing_file_references"),
            );
        $("#sync").textContent = req.response.projectSync;
        timing.textContent =
            tr("js_total_time") + duration((performance.now() - begin) / 1000);
        const counts = req.response.summary.chats;
        $("#diff").textContent =
            counts.new.length +
            countLabel(
                counts.new.length,
                tr("js_new_chat"),
                tr("js_new_chats"),
            ) +
            counts.changed.length +
            tr("js_changed") +
            counts.missing.length +
            tr("js_absent_from_the_export");
        const report = document.createElement("a");
        report.href = "?report=1";
        report.textContent = tr("js_import_report");
        $("#diff").append(report);
        $(".action").hidden = false;
        items = [];
    };
    if (native) {
        bar.removeAttribute("value");
        req.send();
        setTimeout(poll, 150);
    } else req.send(new Blob([manifest, ...items.map((r) => r.file)]));
};
