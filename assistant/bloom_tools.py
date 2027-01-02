"""What the live voice can ask Bloom for, on top of the tools for programs, files and the web."""
from __future__ import annotations


def _t(name: str, description: str, required: tuple = (), /, **props) -> dict:
    kinds = {"s": "STRING", "b": "BOOLEAN", "i": "INTEGER"}
    return {"name": name, "description": description, "parameters": {
        "type": "OBJECT", "properties": {k: {"type": kinds[v[0]], "description": v[1]} for k, v in props.items()},
        **({"required": list(required)} if required else {})}}


TOOLS = [
    _t("answer", "Passes on what the person answered to a yes-or-no question a running task asked. Only after the person has "
       "really spoken; never answer for them.", ("yes",), yes=("b", "true only when the person clearly agreed.")),
    _t("change_task", "The person adds or changes something while a task is running on the screen ('no, the other one', 'make it "
       "blue instead'). The task goes on with it.", ("instruction",), instruction=("s", "What the person said, in full.")),
    _t("bloom_status", "What is running now, also in the background, and what was done last."),
    _t("point_at", "Shows the person where something is: draws a circle or an arrow with a few words on the real screen. Use it "
       "when they ask how or where to do something themselves, or want to learn. Call it once for each thing, in order. It "
       "does not click.", ("target",),
       target=("s", "The exact name of the button, field or thing."), label=("s", "A few words beside it, in the person's language."),
       shape=("s", "circle or arrow."), x=("i", "0 to 1000 across the front window's monitor, when you can see it in the picture."),
       y=("i", "0 to 1000 down, likewise."), keep=("b", "true adds it to the marks that are there.")),
    _t("clear_drawing", "Takes the circles and arrows away."),
    _t("undo_last", "Takes back the last thing Bloom did, where that is possible: a file, a move, a setting, a closed app."),
    _t("learn_start", "The person wants to show Bloom a task once, so it can do it later. Watches their clicks and typing until "
       "learn_stop. Passwords are never recorded.", ("name",), name=("s", "A short name for the task.")),
    _t("learn_stop", "The person has finished showing. Saves the task."),
    _t("list_lessons", "The tasks the person has shown Bloom."),
    _t("run_lesson", "Does a task the person has shown before.", ("name",), name=("s", "Its name."),
       changes=("s", "What is different this time, as old text => new text, several separated by ;")),
    _t("send_to_phone", "Sends a file from this PC to the person's phone with FULATO.", ("path",),
       path=("s", "The file: a full path, or its name in Desktop, Documents or Downloads.")),
    _t("phone_task", "Has Bloom on the person's phone do something there. The phone must be on with FULATO running.", ("task",),
       task=("s", "The task, in full.")),
]
