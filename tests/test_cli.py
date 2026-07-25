"""Tests for the command-line interface."""

import json

import pytest

from repolens.cli import build_parser, main


def run(argv, capsys):
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_parser_builds():
    assert build_parser() is not None


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "repolens" in capsys.readouterr().out


def test_no_command_errors(capsys):
    with pytest.raises(SystemExit):
        main([])


@pytest.mark.parametrize("fmt", ["text", "json", "markdown", "xml"])
def test_pack_formats(sample_repo, capsys, fmt):
    code, out, _ = run(["pack", sample_repo, "--budget", "800", "--format", fmt], capsys)
    assert code == 0
    assert out


def test_pack_json_valid(sample_repo, capsys):
    code, out, _ = run(["pack", sample_repo, "--format", "json", "--budget", "1000"], capsys)
    data = json.loads(out)
    assert "digest" in data


def test_pack_query(sample_repo, capsys):
    code, out, _ = run(["pack", sample_repo, "-q", "server", "-b", "500"], capsys)
    assert code == 0
    assert "query: server" in out


def test_pack_output_file(sample_repo, tmp_path, capsys):
    out_file = str(tmp_path / "pack.txt")
    code, out, _ = run(["pack", sample_repo, "-o", out_file, "-b", "500"], capsys)
    assert code == 0
    with open(out_file, encoding="utf-8") as fh:
        content = fh.read()
    assert "repolens context pack" in content


def test_pack_stats(sample_repo, capsys):
    code, out, err = run(["pack", sample_repo, "-b", "500", "--stats"], capsys)
    assert code == 0
    stats = json.loads(err)
    assert "digest" in stats


def test_pack_no_manifest(sample_repo, capsys):
    code, out, _ = run(["pack", sample_repo, "--no-manifest", "-b", "500"], capsys)
    assert "# provenance" not in out


def test_pack_no_redact(sample_repo, capsys):
    code, out, _ = run(["pack", sample_repo, "--no-redact"], capsys)
    assert "AKIA" in out


def test_pack_no_gitignore(sample_repo, capsys):
    code, out, _ = run(["pack", sample_repo, "--no-gitignore"], capsys)
    assert "app.log" in out


def test_verify_ok(sample_repo, tmp_path, capsys):
    # produce a json pack file
    pack_file = str(tmp_path / "p.json")
    run(["pack", sample_repo, "--format", "json", "-o", pack_file], capsys)
    code, out, _ = run(["verify", pack_file], capsys)
    assert code == 0
    assert "OK" in out


def test_verify_tampered(sample_repo, tmp_path, capsys):
    pack_file = str(tmp_path / "p.json")
    run(["pack", sample_repo, "--format", "json", "-o", pack_file], capsys)
    with open(pack_file, encoding="utf-8") as fh:
        data = json.load(fh)
    data["provenance"][0]["content_hash"] = "tampered"
    with open(pack_file, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    code, out, _ = run(["verify", pack_file], capsys)
    assert code == 1
    assert "TAMPERED" in out


def test_verify_no_provenance(tmp_path, capsys):
    pack_file = str(tmp_path / "p.json")
    with open(pack_file, "w", encoding="utf-8") as fh:
        json.dump({"digest": "x"}, fh)
    code, out, err = run(["verify", pack_file], capsys)
    assert code == 2


def test_bench_text(sample_repo, capsys):
    code, out, _ = run(["bench", sample_repo, "-b", "1000"], capsys)
    assert code == 0
    assert "benchmark" in out


def test_bench_json(sample_repo, capsys):
    code, out, _ = run(["bench", sample_repo, "-b", "1000", "--json"], capsys)
    data = json.loads(out)
    assert "ratios" in data


def test_pack_single_file(tmp_path, capsys):
    from .conftest import write_file

    p = write_file(str(tmp_path), "solo.py", "def solo(): pass\n")
    code, out, _ = run(["pack", p], capsys)
    assert code == 0
    assert "solo.py" in out


@pytest.mark.parametrize("budget", ["50", "200", "1000"])
def test_pack_various_budgets(sample_repo, capsys, budget):
    code, out, _ = run(["pack", sample_repo, "-b", budget], capsys)
    assert code == 0


@pytest.mark.parametrize("tok", ["heuristic", "char", "char:5"])
def test_pack_tokenizers(sample_repo, capsys, tok):
    code, out, _ = run(["pack", sample_repo, "-t", tok, "-b", "500"], capsys)
    assert code == 0
