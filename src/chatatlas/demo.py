"""Reproducible sample data for the read-only demo and documentation."""

import contextlib
import io
import json
import os
import tempfile
from pathlib import Path

from .archive import convert
from .viewer import serve

PROMPT = "Wie plane ich eine klare Nacht für die Astrofotografie?"
ANSWER = """## Eine Nacht unter den Sternen

Beginne mit **drei Entscheidungen**. Was möchtest du fotografieren, wann geht der Mond unter und wie lange kannst du belichten?

| Zeit | Motiv | Ausrüstung |
| --- | --- | --- |
| 20:30 | Blaue Stunde | Stativ, 24 mm |
| 22:00 | Milchstraße | Weitwinkel, f/2.8 |
| 00:15 | Sternspuren | Intervalltimer |

### Belichtungszeit abschätzen

Mit der 500er-Regel bekommst du einen ersten Richtwert für eine Vollformatkamera.

```python
def exposure(focal_length_mm):
    return round(500 / focal_length_mm, 1)

print(exposure(24))  # 20.8 Sekunden
```

Prüfe die erste Aufnahme bei voller Vergrößerung. Wenn die Sterne kleine Striche bilden, verkürze die Belichtungszeit."""

TOPICS = [
    ("Die erste Sternennacht", "Fotografie"),
    ("Eine kleine Wetterstation", "Werkstatt"),
    ("Etappen am Küstenweg", "Reiseplanung"),
    ("Feldnotizen strukturieren", "Forschung"),
    ("Brennweiten vergleichen", "Fotografie"),
    ("Was ist die blaue Stunde?", ""),
    ("Daten als CSV speichern", ""),
    ("Eine Route mit dem Rad planen", ""),
    ("Objektive für unterwegs", ""),
    ("Sterne im Frühling", ""),
]


def populate(base: Path) -> Path:
    source = base / "export" / "conversations.json"
    source.parent.mkdir()
    target = base / "demo-archive"
    chats = []
    for n, (title, project) in enumerate(TOPICS):
        messages = [
            ("user", title if n else PROMPT),
            (
                "assistant",
                "Das ist ein Beispielchat im lokalen Demoarchiv." if n else ANSWER,
            ),
        ]
        nodes = {
            str(k): {
                "parent": str(k - 1) if k else None,
                "message": {"author": {"role": role}, "content": {"parts": [text]}},
            }
            for k, (role, text) in enumerate(messages)
        }
        nodes["1"]["message"]["metadata"] = {
            "model_slug": "auto",
            "resolved_model_slug": "Demo" if n % 2 else "Demo Plus",
        }
        chats.append(
            {
                "id": f"demo-{n}",
                "title": title,
                "project_name": project,
                "create_time": 1773576000 - n * 86400 * 12,
                "update_time": 1773576000 - n * 86400,
                "mapping": nodes,
                "current_node": "1",
            }
        )
    source.write_text(json.dumps(chats), encoding="utf-8")
    task = {
        "id": "example",
        "title": "Belichtungszeit berechnen",
        "turns": [
            {
                "role": "user",
                "input_items": [
                    {"content": ["Schreibe eine Python-Funktion für die 500er-Regel."]}
                ],
            },
            {
                "role": "assistant",
                "output_items": [
                    {
                        "content": [
                            "~~~python\ndef seconds(mm):\n    return 500 / mm\n~~~"
                        ]
                    }
                ],
                "turn_status": "COMPLETED",
                "branch_name": "demo",
            },
        ],
    }
    (source.parent / "codex.json").write_text(json.dumps([task]))
    (source.parent / "user_settings.json").write_text(
        json.dumps([{"settings": {"default_model_config": {"model": "auto"}}}])
    )
    with contextlib.redirect_stdout(io.StringIO()):
        convert(target, [source.parent], False)
    return target


def run(*, default_language=None):
    with tempfile.TemporaryDirectory() as tmp:
        old = os.environ.get("CHATGPT_ARCHIVE_APP_SYNC")
        os.environ["CHATGPT_ARCHIVE_APP_SYNC"] = "0"
        try:
            serve(populate(Path(tmp)), demo=True, default_language=default_language)
        finally:
            if old is None:
                os.environ.pop("CHATGPT_ARCHIVE_APP_SYNC", None)
            else:
                os.environ["CHATGPT_ARCHIVE_APP_SYNC"] = old
