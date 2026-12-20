"""Reproducible sample data for the read-only demo and documentation."""

import contextlib
import io
import json
import os
import tempfile
from pathlib import Path

from .archive import convert
from .viewer import serve

PROMPT = "Ich halte mir freitags Zeit für meine Kinder frei. Wie kann ich das einem neuen Team erklären?"
ANSWER = """## So arbeite ich

Montags bis donnerstags bin ich erreichbar. **Freitags bin ich mit meinen Kindern unterwegs.** Bitte plant gemeinsame Termine an den anderen Tagen.

| Wann | Was |
| --- | --- |
| Montag | Ziele für die Woche festlegen |
| Dienstag und Mittwoch | Konzentriert arbeiten |
| Donnerstag | Offene Fragen und Übergabe |
| Freitag | Familienzeit |

### Für die Übergabe

Ich schreibe donnerstags auf, was entschieden wurde, welche Fragen offen sind und wer den nächsten Schritt übernimmt."""
TOPICS = [
    ("So arbeite ich", "Arbeitsalltag"),
    ("Unser erstes Zuhause", "Familie"),
    ("Ein neuer Beruf", "Arbeitsalltag"),
    ("Familienfotos sichern", "Digitales Archiv"),
    ("Meine Schreibgewohnheiten", "Arbeitsalltag"),
    ("Ein Wochenende am Meer", ""),
    ("Notizen in Markdown", ""),
    ("Eine Route mit dem Rad planen", ""),
    ("Den Umzug vorbereiten", ""),
    ("Was ich dieses Jahr gelernt habe", ""),
]

EN_PROMPT = "I keep Fridays free for my kids. Can you help me explain my schedule to a new team?"
EN_ANSWER = """## How I work

I work Monday through Thursday. **Fridays are for my kids.** Please schedule meetings during my four working days.

| When | Focus |
| --- | --- |
| Monday | Set priorities for the week |
| Tuesday and Wednesday | Focused work |
| Thursday | Resolve questions and hand off work |
| Friday | Family time |

### Before I sign off

Every Thursday I share a short note with decisions, open questions and who owns the next step."""
EN_TOPICS = [
    ("How I work", "Work routines"),
    ("Our first home", "Family"),
    ("A different career", "Work routines"),
    ("Backing up family photos", "Digital archive"),
    ("My writing habits", "Work routines"),
    ("A weekend by the sea", ""),
    ("Notes in Markdown", ""),
    ("Planning a bike route", ""),
    ("Getting ready to move", ""),
    ("What I learned this year", ""),
]


def populate(base: Path, *, language="de") -> Path:
    english = language == "en"
    topics, prompt, answer = (
        (EN_TOPICS, EN_PROMPT, EN_ANSWER) if english else (TOPICS, PROMPT, ANSWER)
    )
    sample = (
        "This is a sample conversation in the local demo archive."
        if english
        else "Das ist ein Beispielchat im lokalen Demoarchiv."
    )
    source = base / "export" / "conversations.json"
    source.parent.mkdir()
    target = base / "demo-archive"
    chats = []
    for n, (title, project) in enumerate(topics):
        messages = [
            ("user", title if n else prompt),
            (
                "assistant",
                sample if n else answer,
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
        "title": "Count working days" if english else "Arbeitstage zählen",
        "turns": [
            {
                "role": "user",
                "input_items": [
                    {
                        "content": [
                            "Write a Python function to count Monday through Thursday in a list of dates."
                            if english
                            else "Schreibe eine Python-Funktion zum Zählen der Arbeitstage von Montag bis Donnerstag."
                        ]
                    }
                ],
            },
            {
                "role": "assistant",
                "output_items": [
                    {
                        "content": [
                            "~~~python\ndef working_days(dates):\n    return sum(day.weekday() < 4 for day in dates)\n~~~"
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
            serve(
                populate(Path(tmp), language=default_language),
                demo=True,
                default_language=default_language,
            )
        finally:
            if old is None:
                os.environ.pop("CHATGPT_ARCHIVE_APP_SYNC", None)
            else:
                os.environ["CHATGPT_ARCHIVE_APP_SYNC"] = old
