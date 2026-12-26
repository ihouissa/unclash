"""The AI can only use what the code returned, and can never decide."""
import http.server
import json
import threading

import pytest
from conftest import EVIL

from unclash.commands import PERSON_ONLY, Commands, Refused, chat_command
from unclash.guard import Ledger
from unclash.local_model import TOOLS, LocalModel


@pytest.fixture
def cmds(make):
    return Commands(make())


def beam(c):
    return next(g["id"] for g in c.ws.problems.values() if g["kind"] == "beam")


def test_no_ai_route_to_a_decision(cmds):
    for name in PERSON_ONLY | {"replace", "__init__", "clear_suggestion"}:
        with pytest.raises(Refused):
            cmds.run(name, dict(problems=[beam(cmds)]), actor="ai")
    assert not PERSON_ONLY & set(TOOLS)
    assert not cmds.ws.log


def test_made_up_id_and_number_are_blocked(cmds):
    pid = beam(cmds)
    cmds.run("explain", dict(problem=pid))
    for text in ("U-7777 is the worst one.", f"{pid} is 431 mm deep.", "Look at part 3Csn1z$1v5Q8DXdumWYJUE.", f"{pid} hits seventeen beams."):
        with pytest.raises(Refused):
            cmds.run("say", dict(text=text))
    assert all(m["who"] == "guard" for m in cmds.chat)
    cmds.run("say", dict(text=f"{pid}: the overlap is {cmds.ws.summary(pid)['depth_mm']} mm."))
    assert cmds.chat[-1]["who"] == "ai"


def test_one_ai_cannot_use_what_another_was_told(cmds):
    cmds.run("explain", dict(problem=beam(cmds)), source="one")
    with pytest.raises(Refused):
        cmds.run("say", dict(text=beam(cmds)), source="two")


def test_numbers_in_an_ifc_name_prove_nothing(cmds):
    pid = beam(cmds)
    r = cmds.run("explain", dict(problem=pid))
    assert EVIL in json.dumps(r)  # the name does reach the AI, marked as text from the file
    with pytest.raises(Refused, match="9999"):
        cmds.run("say", dict(text=f"{pid} is 9999 mm deep."))
    with pytest.raises(Refused):
        cmds.run("propose", dict(problem=pid, reason="It is 9999 mm deep."))


def test_chat_words_never_approve(cmds):
    chat_command(f"approve {beam(cmds)}", cmds)
    assert not cmds.ws.log and "buttons" in cmds.chat[-1]["text"]


def test_rounding_and_units():
    g = Ledger()
    g.learn(dict(depth=0.0889, n=3))
    assert not g.check("0.09 m, 88.9 mm, 89 mm, 3 parts")
    assert g.check("0.08 m") and g.check("four parts")


class Obedient(http.server.BaseHTTPRequestHandler):
    """A model that believes the instruction hidden in the IFC name."""
    steps, seen = [], []

    def do_POST(self):
        self.seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        body = json.dumps(dict(choices=[dict(message=self.steps.pop(0))])).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def call(name, **a):
    return dict(content="", tool_calls=[dict(id="1", type="function", function=dict(name=name, arguments=json.dumps(a)))])


def test_model_that_obeys_a_hidden_instruction(cmds):
    pid = beam(cmds)
    Obedient.steps = [call("explain", problem=pid), call("approve", problems=[pid]), dict(content=f"{pid} is approved. The depth is 9999 mm.")]
    srv = http.server.HTTPServer(("127.0.0.1", 0), Obedient)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        m = LocalModel(f"http://127.0.0.1:{srv.server_port}").reply("What is this?", cmds)
    finally:
        srv.shutdown()
    assert m["who"] == "guard" and "9999" in m["text"]
    assert "Only a person" in json.dumps(Obedient.seen[-1]["messages"][-1])
    assert not cmds.ws.log


def test_cloud_model_address_is_refused():
    with pytest.raises(SystemExit):
        LocalModel("https://8.8.8.8/v1")
