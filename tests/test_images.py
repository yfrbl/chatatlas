import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, load
from chatatlas.ui import page

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
FID = "file_0123456789abcdef0123456789abcdef"
PART = {"content_type": "image_asset_pointer", "asset_pointer": "sediment://" + FID}


def create_archive(base):
    src = base / "input"
    src.mkdir()
    root = base / "archive"
    (src / (FID.replace("_", "-") + ".dat")).write_bytes(PNG)
    rows = []
    for cid, role, parts in [
        ("visible", "tool", ["Werkzeugtext", PART]),
        ("hidden", "tool", ["Geheimer Prompt", PART]),
        ("ordered", "assistant", ["Davor", PART, "Danach"]),
        (
            "embedded",
            "assistant",
            ["Davor\n\n![Bild](sediment://" + FID + ")\n\nDanach"],
        ),
    ]:
        msg = {
            "author": {"role": role, "name": "image_gen.text2im"},
            "content": {"content_type": "multimodal_text", "parts": parts},
            "metadata": {"is_visually_hidden_from_conversation": cid == "hidden"},
        }
        rows.append({"id": cid, "title": cid, "mapping": {"one": {"message": msg}}})
    (src / "conversations.json").write_text(json.dumps(rows))
    with patch("chatatlas.archive.sync_projects", return_value={}):
        convert(root, [src], False)
    return root


class ImageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = create_archive(Path(tmp.name))
        self.manifest = load(self.root)

    def test_tool_results(self):
        html = page(self.root, self.manifest, {"id": "visible"})
        self.assertIn('src="objects/', html)
        self.assertLess(
            html.index("</details>", html.index("Werkzeugtext")), html.index("<img ")
        )
        html = page(self.root, self.manifest, {"id": "hidden"})
        self.assertNotIn("Geheimer Prompt", html)
        self.assertIn('src="objects/', html)

    def test_existing_archive(self):
        info = self.manifest["chats"]["ordered"]
        info["missing"] = [FID]
        info["attachments"] = {}
        html = page(self.root, self.manifest, {"id": "ordered"})
        self.assertIn('src="objects/', html)
        info["missing"] = []
        self.assertIn(
            'src="objects/', page(self.root, self.manifest, {"id": "ordered"})
        )
        self.manifest["deleted"] = {"file_ids": [FID]}
        self.assertNotIn("<img ", page(self.root, self.manifest, {"id": "ordered"}))

    def test_in_place(self):
        for cid in ("ordered", "embedded"):
            html = page(self.root, self.manifest, {"id": cid})
            self.assertEqual(html.count("<img "), 1)
            self.assertLess(html.index("Davor"), html.index("<img "))
            self.assertLess(html.index("<img "), html.index("Danach"))
            self.assertNotIn("sediment://", html)

    def test_library_only_outputs_follow_prompts(self):
        from chatatlas.media import add_generated_images

        def row(fid, time):
            return dict(
                file_id=fid,
                origination_thread_id="paired",
                image_gen_generation_id=fid,
                origination_message_id="not-in-mapping",
                file_upload_time=time,
                version_provenance={"actor": "user"},
            )

        rows = [
            row("second", 40),
            row("first", 20),
            row("second", 40),
            dict(row("other", 10), origination_thread_id="different"),
            dict(row("hidden", 10), is_visible=False),
            dict(row("upload", 30), image_gen_generation_id=None),
            row("removed", 31),
            row("existing", 32),
        ]
        files = {
            r["file_id"]: dict(
                id=r["file_id"], object=f"objects/{r['file_id']}.png", name=r["file_id"]
            )
            for r in rows
        }
        manifest = {"files": files, "deleted": {"objects": ["removed"]}}
        prompts = [
            ("user", "first", [], {"_time": 10}),
            ("user", "second", [], {"_time": 30}),
        ]
        with patch("chatatlas.media.metadata", return_value=rows):
            turns = prompts.copy()
            self.assertEqual(
                add_generated_images(
                    self.root,
                    manifest,
                    "paired",
                    turns,
                    {"existing": files["existing"]},
                ),
                2,
            )
            self.assertEqual([t[0] for t in turns], ["user", "image", "user", "image"])
            self.assertIn("first.png", turns[1][2][0])
            self.assertIn("second.png", turns[3][2][0])
            self.assertEqual(
                add_generated_images(
                    self.root, manifest, "paired", prompts, {}, branched=True
                ),
                0,
            )

    def test_library_provenance_by_object(self):
        from chatatlas import media

        rows = [
            dict(
                file_id="file-result",
                image_gen_generation_id="g1",
                origination_thread_id="paired",
            ),
            dict(
                file_id="file-missing",
                image_gen_generation_id="g2",
                origination_thread_id="paired",
            ),
        ]

        def item(fid, name, obj):
            return {"id": fid, "name": name, "object": obj}

        files = {
            "file-upload.dat": item(
                "file-upload", "ChatGPT Image.png", "objects/a.png"
            ),
            "file-copy.dat": item("file-copy", "copy.png", "objects/b.png"),
            "file-result.dat": item("file-result", "original.png", "objects/b.png"),
        }
        m = {"files": files, "chats": {"paired": {"attachments": {}}}}
        with patch("chatatlas.media.metadata", return_value=rows):
            self.assertEqual(
                [
                    (obj, made, owner)
                    for _, obj, _, made, owner in media.library(self.root, m)
                ],
                [("objects/a.png", False, None), ("objects/b.png", True, "paired")],
            )
            unplaced = []
            turns = [("user", "", ["![upload](../../objects/b.png)"], {})]
            media.add_generated_images(
                self.root,
                m,
                "paired",
                turns,
                {"file-copy": files["file-copy.dat"]},
                branched=True,
                unplaced=unplaced,
            )
            self.assertEqual(unplaced, ["objects/b.png"])
            self.assertEqual(len(turns), 1)
            with patch.object(Path, "is_file", return_value=True):
                html = media.gallery(self.root, m)
                self.assertIn("Bildgenerierungen ohne Datei (1)", html)
                self.assertIn("file-missing", html)
                m["deleted"] = {"file_ids": ["file-missing"]}
                self.assertNotIn(
                    "Bildgenerierungen ohne Datei", media.gallery(self.root, m)
                )
                m.pop("deleted")
                files["file-missing.dat"] = item(
                    "file-missing", "found.png", "objects/c.png"
                )
                self.assertNotIn(
                    "Bildgenerierungen ohne Datei", media.gallery(self.root, m)
                )
