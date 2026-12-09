import subprocess

from tools.scrub_check import find_hits, main


def git(repo, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=repo, check=True, capture_output=True,
    )


def test_matches_case_and_separators():
    assert find_hits("see Acme-Health docs", ["acmehealth"]) == ["acmehealth"]
    assert find_hits("Zebra_Portal app", ["zebra portal"]) == ["zebra portal"]


def test_matches_inside_domain():
    assert find_hits("https://www.acmehealth.org/x", ["acmehealth"]) == ["acmehealth"]


def test_clean_text_has_no_hits():
    assert find_hits("Epic on FHIR sandbox", ["acmehealth"]) == []


def test_missing_terms_file_exits_2(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SCRUB_TERMS", raising=False)
    assert main([str(tmp_path)]) == 2


def test_empty_terms_file_exits_2(tmp_path):
    t = tmp_path / "terms"
    t.write_text("\n  \n")
    assert main(["--terms", str(t), str(tmp_path)]) == 2


def test_hit_in_file_exits_1(tmp_path):
    t = tmp_path / "terms"
    t.write_text("secretclient\n")
    (tmp_path / "doc.md").write_text("built for Secret Client\n")
    assert main(["--terms", str(t), str(tmp_path / "doc.md")]) == 1


def test_history_mode_finds_deleted_term(tmp_path, monkeypatch):
    t = tmp_path / "terms"
    t.write_text("secretclient\n")
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "doc.md").write_text("built for SecretClient\n")
    git(repo, "add", "doc.md")
    git(repo, "commit", "-q", "-m", "add")
    git(repo, "rm", "-q", "doc.md")
    git(repo, "commit", "-q", "-m", "remove")
    (repo / "clean.md").write_text("nothing here\n")
    monkeypatch.chdir(repo)
    assert main(["--terms", str(t), "--history"]) == 1
    assert main(["--terms", str(t), str(repo)]) == 0


def test_matches_dot_and_slash_separators():
    assert find_hits("Acme.Health portal", ["acme health"]) == ["acme health"]
    assert find_hits("acme/health", ["acme health"]) == ["acme health"]


def test_history_mode_scans_commit_messages(tmp_path, monkeypatch):
    t = tmp_path / "terms"
    t.write_text("secretclient\n")
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "doc.md").write_text("clean\n")
    git(repo, "add", "doc.md")
    git(repo, "commit", "-q", "-m", "work for SecretClient")
    monkeypatch.chdir(repo)
    assert main(["--terms", str(t), "--history"]) == 1


def test_history_mode_scans_content_lines_that_look_like_headers(tmp_path, monkeypatch):
    t = tmp_path / "terms"
    t.write_text("secretclient\n")
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "notes.txt").write_text("++ SecretClient note\n")
    git(repo, "add", "notes.txt")
    git(repo, "commit", "-q", "-m", "add")
    monkeypatch.chdir(repo)
    assert main(["--terms", str(t), "--history"]) == 1
