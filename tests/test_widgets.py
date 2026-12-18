import unittest

from chatatlas.formatting import renderer
from chatatlas.ui import markdown


class WidgetTest(unittest.TestCase):
    def test_partial_widget(self):
        html = markdown(renderer(), "<card>\n<text>{unknown}</text>\n</card>")
        self.assertIn("widget-incomplete", html)
        self.assertNotIn("{unknown}", html)
        self.assertNotIn(
            "widget-incomplete",
            markdown(renderer(), "<card>\n<text>A — B</text>\n</card>"),
        )

    def test_broken_export_markdown(self):
        md = renderer()
        html = markdown(
            md, "![Photo [Source](https://example.org)](https://example.com/image)"
        )
        self.assertIn('href="https://example.org"', html)
        self.assertIn('href="https://example.com/image"', html)
        self.assertNotIn("<img", html)
        self.assertNotIn("https:", markdown(md, "![Photo](https://example.com/part"))
        self.assertIn("**", markdown(md, "`**Example → **a **b**`"))
        self.assertIn(
            "Example → a <strong>b</strong>", markdown(md, "#### **Example → **a **b**")
        )

    def test_comparison(self):
        source = """## Features

<table>
<table-row><table-cell>**Feature**</table-cell><table-cell align="center">Basic</table-cell></table-row>
{#each ["A","B & C","<script>"] as f}
<table-row>
<table-cell>{f}</table-cell>
<table-cell align="center"><icon name="check-circle-filled" color="success"/></table-cell>
</table-row>
{/each}
<table-row><table-cell>D</table-cell><table-cell><icon name="x" color="danger"/></table-cell></table-row>
</table>

**End**"""
        html = markdown(renderer(), source)
        self.assertEqual(html.count("<tr>"), 5)
        self.assertEqual(html.count('class="widget-yes"'), 3)
        self.assertEqual(html.count('class="widget-no"'), 1)
        self.assertIn("B &amp; C", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<strong>End</strong>", html)
        self.assertNotIn("{#each", html)
        self.assertNotIn("<script>", html)
        self.assertIn("{#each", markdown(renderer(), "```\n" + source + "\n```"))

    def test_literal_objects(self):
        html = markdown(
            renderer(),
            """<card>
<grid columns={2}>
{#each [{name:"Foo",score:4.7},{name:"Bar",score:3.1}] as item}
<grid-item><title>**{item.name}**</title><caption>{item.score.toFixed(1).replace(".",",")}</caption></grid-item>
{/each}
</grid>
</card>""",
        )
        self.assertIn("<strong>Foo</strong>", html)
        self.assertIn("4,7", html)
        self.assertIn("3,1", html)
        self.assertNotIn("{item", html)

    def test_never_run_code(self):
        html = markdown(
            renderer(),
            """<table>
{#each [call()] as f}
<table-row><table-cell>{f}</table-cell></table-row>
{/each}
</table>""",
        )
        self.assertIn("<details>", html)
        self.assertNotIn("<table>", html)
        html = markdown(
            renderer(),
            """<card onclick="alert(1)">
<title>Still here</title>
<svg onload="alert(2)"><text>85</text></svg>
</card>""",
        )
        self.assertIn("Still here", html)
        self.assertIn("85", html)
        self.assertNotIn("alert", html)

    def test_missing_cite_ids(self):
        html = markdown(
            renderer(),
            'Text <Cite refs={["turn3search1"]}/>',
            {
                "search_result_groups": [
                    {
                        "entries": [
                            {"url": "https://example.org/a"},
                            {"url": "javascript:alert(1)"},
                        ]
                    }
                ]
            },
        )
        self.assertIn("https://example.org/a", html)
        self.assertNotIn("turn3search1", html)
        self.assertNotIn("javascript:", html)

    def test_map_chart_and_unsafe_links(self):
        html = markdown(
            renderer(),
            """<MapWidgetV2 points={[{"name":"<City>","address":"A & B"}]}/>
<Chart content={{"data":[{"Day":"Mon","Score":4}]}}/>
<Link url="javascript:alert(1)">unsafe</Link>
<Link url="https://example.org">**More**</Link>""",
        )
        self.assertIn("&lt;City&gt;", html)
        self.assertIn("A &amp; B", html)
        self.assertIn('role="table"', html)
        self.assertIn(">Mon<", html)
        self.assertIn("<strong>More</strong>", html)
        self.assertNotIn("javascript:", html)

    def test_nested_literal_lists(self):
        html = markdown(
            renderer(),
            """<card>
{@body const groups = [
{title:"Group", options:["A","B"]}
]}
{#each groups as group,i}
<title>{group.title}</title>
{#each group.options as option,j}
<badge>{j} {option}</badge>
{/each}
{/each}
</card>""",
        )
        self.assertIn(">Group<", html)
        self.assertIn(">0 A<", html)
        self.assertIn(">1 B<", html)
        self.assertNotIn("#each", html)

    def test_user_xml_is_text(self):
        from chatatlas.ui import thread

        html = thread([("user", "<row>\n<title>Test</title>\n</row>", [], {})], {})
        self.assertIn("&lt;row&gt;", html)
        self.assertIn("&lt;title&gt;Test&lt;/title&gt;", html)
        self.assertNotIn('class="widget"', html)

    def test_code_and_writing_blocks(self):
        html = markdown(
            renderer(),
            """<WritingBlock id="1" subject="A & B">
**Body**
</WritingBlock>

<CodeBlock language="text">
<Cite ref="turn1search0"/>
</CodeBlock>""",
        )
        self.assertIn("A &amp; B", html)
        self.assertIn("<strong>Body</strong>", html)
        self.assertIn("&lt;Cite", html)
        self.assertNotIn("CodeBlock", html)

    def test_citations_and_table_pipe(self):
        html = markdown(
            renderer(),
            """<FileCite ref_id="turn1file0" line_range_start={1}/>
<Cite ref="turn1search0"/>

| Item | Cost |
|---|---|
| \ue200entity\ue202["kind","Demo","A | B"]\ue201 | 42 |
""",
            {"search_result_groups": [{"entries": [{"url": "https://example.org/"}]}]},
        )
        self.assertNotIn("turn1", html)
        self.assertIn("example.org", html)
        self.assertIn("Dateiquelle", html)
        self.assertIn('data-info="A | B"', html)
        self.assertIn("<td>42</td>", html)
