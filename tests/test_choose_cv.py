"""Choosing the CV that emails carry, on the page: the file is kept in the cv folder, keeps its
own name, and becomes outreach.resume_path in the page's settings file."""

import urllib.parse
import urllib.request

import yaml

from jobagent.config import AgentConfig

from test_settings_page import serve

PDF = b"%PDF-1.4 a made-up CV"


def upload(server, name, data, token=None):
    request = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/api/cv-file", data=data,
                                     headers={"X-Token": token or server.token, "X-Filename": urllib.parse.quote(name)})
    try:
        with urllib.request.urlopen(request) as r:
            import json
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        import json
        return e.code, json.loads(e.read() or b"{}")


def test_a_chosen_cv_is_kept_and_attached_from_then_on(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config.yaml"
    config.write_text("outreach: {resume_path: /old/place/Old_CV.pdf}\n")
    server = serve(str(config))
    try:
        code, r = upload(server, "Alex Morgan CV (2026).pdf", PDF)
        kept = tmp_path / "cv" / "Alex Morgan CV (2026).pdf"
        assert code == 200 and r["message"] == "Emails will carry Alex Morgan CV (2026).pdf." and kept.read_bytes() == PDF
        assert AgentConfig.load(config).outreach.resume_path == str(kept.resolve())
        assert yaml.safe_load((tmp_path / "config.overrides.yaml").read_text())["outreach"]["resume_path"] == str(kept.resolve())
        assert "Old_CV.pdf" in config.read_text()  # config.yaml itself is never rewritten

        assert upload(server, "../../escape.pdf", PDF)[0] == 200 and (tmp_path / "cv" / "escape.pdf").exists()  # never outside the folder
        assert upload(server, "Alex.docx", b"PK\x03\x04 word")[0] == 200
        for name, data, said in (("notes.txt", b"hello", "Choose a PDF or a Word file"), ("empty.pdf", b"", "That file is empty"),
                                 ("fake.pdf", b"not a pdf", "not a real PDF")):
            code, r = upload(server, name, data)
            assert code == 400 and said in r["error"]
        assert upload(server, "Alex.pdf", PDF, token="wrong")[0] == 403
    finally:
        server.shutdown()
        server.server_close()
