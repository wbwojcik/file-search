from file_search.markdown_export import clean_cell, to_markdown_table


def test_exact_output():
    out = to_markdown_table(
        ["File", "Type", "Location", "Keyword", "Match"],
        [
            ["/a/b.txt", "txt", "line 3", "foo, baz", "a foo b"],
            ["/c.csv", "csv", "row 2", "bar", "x"],
        ],
    )
    assert out == (
        "|File |Type |Location |Keyword |Match |\n"
        "|--|--|--|--|--|\n"
        "| /a/b.txt | txt | line 3 | foo, baz | a foo b |\n"
        "| /c.csv | csv | row 2 | bar | x |\n"
    )


def test_escaping_and_whitespace():
    out = to_markdown_table(["A", "B"], [["a|b\\c", "l1\r\nl2\t\tl3\n"]])
    assert out.splitlines()[2] == "| a\\|b\\\\c | l1 l2 l3 |"


def test_empty_cell_keeps_columns():
    out = to_markdown_table(["A", "B", "C"], [["x", "", "  "]])
    assert out.splitlines()[2] == "| x |   |   |"


def test_untrusted_markup_is_defused():
    cases = {
        "![x](http://e/a.png)": "\\![x](http://e/a.png)",
        "<img src=x onerror=alert(1)>": "&lt;img src=x onerror=alert(1)&gt;",
        "<script>alert(1)</script>": "&lt;script&gt;alert(1)&lt;/script&gt;",
        "{{collapse(x)}}": "{&#123;collapse(x)}}",
        "a|b <b>![i](u)</b> {{macro}}": "a\\|b &lt;b&gt;\\![i](u)&lt;/b&gt; {&#123;macro}}",
        "[link](https://e.com/p) https://e.com": "[link](https://e.com/p) https://e.com",
        "wow!  [x]": "wow! [x]",
    }
    for raw, expected in cases.items():
        assert clean_cell(raw) == expected
