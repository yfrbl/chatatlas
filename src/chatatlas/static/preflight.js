// Only inspect the ZIP central directory. ZIP64 and unusually large directories
// are left to Python's zipfile during the actual import.
async function zipDirectory(file) {
    const invalid = () => {
        throw new Error(tr("js_zip_error"));
    };
    const tail = new DataView(await file.slice(-65557).arrayBuffer());
    let end = tail.byteLength - 22;
    while (
        end >= 0 &&
        (tail.getUint32(end, true) !== 0x06054b50 ||
            end + 22 + tail.getUint16(end + 20, true) !== tail.byteLength)
    )
        end--;
    if (end < 0) invalid();
    const count = tail.getUint16(end + 10, true),
        size = tail.getUint32(end + 12, true),
        offset = tail.getUint32(end + 16, true);
    if (
        count === 65535 ||
        size === 0xffffffff ||
        offset === 0xffffffff ||
        tail.getUint32(end + 4, true)
    )
        return null;
    if (offset + size > file.size - tail.byteLength + end) invalid();
    if (size > 8 * 1024 * 1024) return null;
    const data = new DataView(
        await file.slice(offset, offset + size).arrayBuffer(),
    );
    const decoder = new TextDecoder();
    const names = [];
    let pos = 0;
    for (let i = 0; i < count; i++) {
        if (pos + 46 > size || data.getUint32(pos, true) !== 0x02014b50)
            invalid();
        const len = data.getUint16(pos + 28, true);
        const next =
            pos +
            46 +
            len +
            data.getUint16(pos + 30, true) +
            data.getUint16(pos + 32, true);
        if (next > size) invalid();
        const name = decoder.decode(new Uint8Array(data.buffer, pos + 46, len));
        if (!ignored(name))
            addShard(names, name, data.getUint32(pos + 24, true));
        pos = next;
    }
    return names;
}
function ignored(path) {
    return /(^|\/)(\.DS_Store|__MACOSX)(\/|$)/.test(path);
}
function addShard(names, path, size) {
    const name = path.split("/").pop();
    if (!/^conversations(?:[-_]\d+)?\.json$/i.test(name)) return;
    if (!size) throw new Error(tr("js_empty_shard"));
    names.push(name);
}
function checkParts(names, pattern) {
    const matches = names.map((n) => n.match(pattern)).filter(Boolean);
    if (matches.some((m) => m[2] && Number(m[2]) !== matches.length))
        return "js_gaps";
    const numbers = matches.map((m) => Number(m[1])).sort((a, b) => a - b);
    if (!numbers.length) return "";
    if (
        numbers[0] > 1 ||
        numbers.some((n, i) => i > 0 && n !== numbers[i - 1] + 1)
    )
        return "js_gaps";
    return numbers.length > 1 ? "js_numbering" : "";
}
async function inspectItems(items) {
    const shards = [],
        zips = [],
        formats = new Set();
    let partial = false,
        size = 0;
    for (const { path, file } of items) {
        size += file.size;
        if (path) {
            formats.add(tr("js_folder"));
            addShard(shards, path, file.size);
        } else if (/\.zip$/i.test(file.name)) {
            formats.add("ZIP");
            zips.push(file.name);
            const names = await zipDirectory(file);
            if (!names) partial = true;
            else for (const name of names) shards.push(name);
        } else if (/\.json$/i.test(file.name)) {
            formats.add("JSON");
            const head = await file.slice(0, 128).text();
            if (!/^\s*[\[{]/.test(head))
                throw new Error(
                    tr("js_select_a_zip_json_file_or_an_entire_export_folder"),
                );
            const before = shards.length;
            addShard(shards, file.name, file.size);
            if (shards.length === before) throw new Error(tr("js_no_shard"));
        } else
            throw new Error(
                tr("js_select_a_zip_json_file_or_an_entire_export_folder"),
            );
    }
    if (!shards.length && !partial) throw new Error(tr("js_no_shard"));
    return {
        shards,
        partial,
        size,
        files: items.length,
        zips,
        formats: [...formats],
    };
}
