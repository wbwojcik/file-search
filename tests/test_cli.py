import pytest

from file_search.cli import main


def test_cli_output(tree, capsys):
    assert main(["--cli", str(tree), "needle"]) == 0
    out, err = capsys.readouterr()
    assert f"/{tree.name}/notes.txt\tline 2\t[needle]\tthe Needle is here." in out
    assert "Sheet 'Sheet One', row 2, cell C2" in out
    assert "page 2, line 2" in out
    assert "8 hits" not in err and "files scanned" in err
    assert str(tree.parent) not in out + err  # the full root path is never printed


def test_cli_no_hits_exit_1(tree, capsys):
    assert main(["--cli", str(tree), "zzzznothing"]) == 1


def test_cli_options(tree, capsys):
    assert main(["--cli", str(tree), "Needle", "--case-sensitive"]) == 0
    out, _ = capsys.readouterr()
    assert out.count("\n") == 1


def test_cli_errors(tmp_path, capsys):
    assert main(["--cli", str(tmp_path)]) == 2
    assert main(["--cli", str(tmp_path), "(", "--regex"]) == 2
    assert main(["--cli", str(tmp_path / "missing"), "x"]) == 2


def test_help_exits_zero():
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0


def test_cli_merges_keywords_per_location(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("alpha and beta here\nonly beta\n")
    assert main(["--cli", str(tmp_path), "alpha", "beta"]) == 0
    out, _ = capsys.readouterr()
    lines = out.splitlines()
    assert len(lines) == 2
    assert lines[0].split("\t")[1:3] == ["line 1", "[alpha, beta]"]
    assert lines[1].split("\t")[2] == "[beta]"


def test_cli_types(tree, capsys):
    assert main(["--cli", str(tree), "needle", "--types", "excel, CSV"]) == 0
    out, err = capsys.readouterr()
    names = {ln.split("\t")[0].rsplit("/", 1)[1] for ln in out.splitlines()}
    assert names == {"book.xlsx", "data.csv", "data.tsv"}
    assert "filtered out" in err


def test_cli_bad_types(tree, capsys):
    assert main(["--cli", str(tree), "needle", "--types", "excel,nope"]) == 2
    assert "nope" in capsys.readouterr().err


def test_help_lists_type_keys(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    assert "--types" in out and "powerpoint" in out and "archive" in out


def test_cli_dedups_keywords(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("needle\n")
    assert main(["--cli", str(tmp_path), "needle", "needle"]) == 0
    out, _ = capsys.readouterr()
    assert out.split("\t")[2] == "[needle]"


def test_cli_path_with_tab_and_newline_stays_one_line(tmp_path, capsys):
    import zipfile

    with zipfile.ZipFile(tmp_path / "a.zip", "w") as zf:
        zf.writestr("a\tb\nc.txt", "needle\n")
    assert main(["--cli", str(tmp_path), "needle"]) == 0
    out, _ = capsys.readouterr()
    (line,) = out.splitlines()
    assert len(line.split("\t")) == 4
