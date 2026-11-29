"""An email template of its own for the jobs in one country, used in place of the usual one."""

import sys

from jobagent.config import AgentConfig, OutreachPrefs

from test_web import Page

UAE = "Dear Hiring Team,\nTrust you are well.\nMy name is [Your Full Name], applying for the [Job Title] position."


def test_a_country_uses_its_own_template_when_the_file_is_there(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "email_template.txt").write_text("Usual [Job Title]")
    o = OutreachPrefs()
    assert o.country_file("UAE") == "email_template_uae.txt" and o.country_file("Saudi Arabia") == "email_template_saudi_arabia.txt"
    assert o.template_for("UAE") == ("email_template.txt", "Usual [Job Title]")  # no UAE file yet
    (tmp_path / "email_template_uae.txt").write_text(UAE + "\n")
    assert o.template_for("UAE") == ("email_template_uae.txt", UAE)
    assert o.template_for("Qatar") == ("email_template.txt", "Usual [Job Title]")
    assert o.template_for("Remote") == ("email_template.txt", "Usual [Job Title]") and o.country_file("Remote") == ""
    (tmp_path / "email_template_uae.txt").write_text("  \n")
    assert o.template_for("UAE")[0] == "email_template.txt"  # an empty file counts as none
    assert OutreachPrefs(country_template_file="").template_for("UAE")[0] == "email_template.txt"  # switched off
    assert OutreachPrefs(country_template_file="mail/{country}.txt").country_file("Saudi Arabia") == "mail/saudi_arabia.txt"


def test_the_email_command_drafts_a_uae_job_with_the_uae_template(conn, monkeypatch, tmp_path, capsys):
    from test_dependable import send_setup

    pid, sent, settings, args = send_setup(conn, monkeypatch, tmp_path, jobs=2)
    conn.execute("UPDATE jobs SET location = 'Riyadh, Saudi Arabia' WHERE company = 'Acme2'")
    (tmp_path / "email_template.txt").write_text("Usual [Job Title]")
    (tmp_path / "email_template_uae.txt").write_text(UAE)
    from jobagent import cli

    used = []
    llm = cli._llm(settings)
    real = llm.recruiter_email
    monkeypatch.setattr(llm, "recruiter_email", lambda *a, template=None, **k: used.append(template) or real(*a, **k))  # the stand-in writes the same email either way
    monkeypatch.setattr(cli, "_llm", lambda s: llm)
    args.send = False
    cli.cmd_email(args, settings)
    out = capsys.readouterr().out
    assert "Jobs in these countries use their own template: UAE: email_template_uae.txt" in out
    assert "using the UAE template (email_template_uae.txt)" in out
    assert used == [UAE, "Usual [Job Title]"]  # Dubai job first, then the Saudi one


def test_the_page_lists_saves_and_removes_a_country_template(conn, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    page = Page(cfg=AgentConfig())
    try:
        listed = page.call("/api/settings")[1]["country_templates"]
        assert [(x["country"], x["file"], x["found"]) for x in listed] == [
            ("UAE", "email_template_uae.txt", False), ("Saudi Arabia", "email_template_saudi_arabia.txt", False),
            ("Qatar", "email_template_qatar.txt", False), ("India", "email_template_india.txt", False)]
        code, r = page.call("/api/template", {"kind": "country", "country": "UAE", "text": UAE})
        assert code == 200 and r["message"] == "Template saved. New drafts for UAE jobs will use it."
        assert (tmp_path / "email_template_uae.txt").read_text() == UAE + "\n"
        assert page.call("/api/settings")[1]["country_templates"][0]["text"] == UAE + "\n"
        assert page.call("/api/template", {"kind": "country", "country": "Oman", "text": UAE})[0] == 400
        assert page.call("/api/template", {"kind": "country", "country": "UAE", "text": " "})[0] == 400
        code, r = page.call("/api/template", {"kind": "country", "country": "UAE", "remove": True})
        assert code == 200 and not (tmp_path / "email_template_uae.txt").exists() and "use the Email template again" in r["message"]
    finally:
        page.close()
