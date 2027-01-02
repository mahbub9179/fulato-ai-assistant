"""What the live voice can ask Bloom for, on top of the tools for programs, files and the web."""
from __future__ import annotations


def _t(name: str, description: str, required: tuple = (), /, **props) -> dict:
    kinds = {"s": "STRING", "b": "BOOLEAN", "i": "INTEGER"}
    return {"name": name, "description": description, "parameters": {
        "type": "OBJECT", "properties": {k: {"type": kinds[v[0]], "description": v[1]} for k, v in props.items()},
        **({"required": list(required)} if required else {})}}


TOOLS = [
    _t("read_aloud", "Reads what is on the screen in exact words, at once and without a picture. For 'read this', 'what does it say', "
       "'where am I', 'what are the last messages', 'what can I press', 'read on'. You get the words; say them to the person.", ("what",),
       what=("s", "where (program, window, keyboard), text (page or document, part by part), messages (of the open chat), list (chats, "
             "mails or files in the list), buttons, links, fields, field (what stands in the field with the keyboard), selection."),
       action=("s", "For text: start, next, back or again."), find=("s", "For text: go to the part with these words."),
       count=("i", "For messages and list: how many.")),
    _t("explain_more", "Switches Bloom to speaking for a person who does not see the screen: it explains everything in words and sounds. "
       "Call it when the person says they are blind, see badly or cannot look at the screen, and with on=false when they want short answers again.",
       ("on",), on=("b", "true or false.")),
    _t("search_in", "Searches INSIDE a program or site that is open: YouTube, Spotify, Telegram, File Explorer, a shop, Chrome. Use it for "
       "'search ...', 'find ...' whenever a program is in front or named. Fills its own search field and presses Enter. Opens nothing new.",
       ("words",), words=("s", "What to search for."), app=("s", "The open program or site. Empty for the one in front.")),
    _t("click_on", "FASTEST way to press anything that has a name: a button, a menu, a tab, a link, a contact, a chat, a file. "
       "Finds it by its name in the window in front, at once.", ("name",), name=("s", "The name, as it stands on the screen if you know it."),
       also=("s", "The same name in other spellings and scripts, with | between them, e.g. Ivan|Iwan|Иван."), how=("s", "single, double or right.")),
    _t("open_chat", "Opens the chat with a person in Telegram, WhatsApp, Messenger, Discord, Instagram or another chat program, and starts "
       "that program first when needed. You get the last messages with it. To send words they already gave you: message_person, not this.", ("app", "person"), app=("s", "The chat program. Empty for the one in front."),
       person=("s", "Name of the contact or group."), also=("s", "Other spellings and scripts of the name, with | between them.")),
    _t("message_person", "Writes a message to a person in a chat program, from start to end: opens the program, the chat, types the text and "
       "asks before it is sent. Call it at once when the person says 'tell Sam that ...'.", ("app", "person", "text"),
       app=("s", "The chat program. Empty for the one in front."), person=("s", "Name of the contact or group."),
       also=("s", "Other spellings and scripts of the name, with | between them."),
       text=("s", "The message in the words the person would write, first person, in the language they want.")),
    _t("do_steps", "Does several steps in a row at once, in ANY program, without looking in between. One step per line: click \"name\" ; "
       "double_click \"name\" ; right_click \"name\" ; type \"text\" ; press ctrl+k ; scroll -400 ; wait 500 ; open_app \"name\" ; "
       "open_url \"https://...\". Use names from the screen and the keyboard shortcuts you know of the program (Premiere Pro, "
       "DaVinci Resolve, Photoshop, Excel, VS Code, a browser). It stops at the first step that does not work and says which.",
       ("steps",), steps=("s", "The steps, one per line.")),
    _t("most_viewed_videos", "The most viewed videos of a YouTube channel.", (), channel=("s", "Name, @handle or link. Empty for the "
       "person's own channel, once it is known."), mine=("b", "true when this is the person's own channel.")),
    _t("video_seo", "Writes titles, description and tags for a new YouTube video, in the manner of the most viewed videos of the channel, "
       "and saves them in a file.", ("about",), about=("s", "What the new video is about, in full."),
       channel=("s", "Name, @handle or link. Empty for the person's own channel."), mine=("b", "true when it is the person's own channel."),
       language=("s", "Language of the title and description.")),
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
    _t("remember", "What is kept about the person for all later talks. Save on your own, without being asked, when they tell something lasting: names of "
       "people, how they like things, their work, their channel, a correction ('not like that, always ...'). Recall before you say that you do not know.",
       ("action",), action=("s", "save, forget or recall."), text=("s", "save: one short full sentence. forget and recall: the words it is about; empty recall gives everything."),
       instead_of=("s", "save: what it replaces, when something changed.")),
    _t("project", "Notes about work that goes on for days: folder, goal, what was done, what is next, what was decided. For 'where were we', 'go on with my site', "
       "'remember where we stopped'. The coding agent keeps its own notes there.", ("action",), action=("s", "open, save, list or forget."),
       name=("s", "Name of the project as they said it. Empty: the last one."), folder=("s", "Its folder."), goal=("s", "What it is to become."), done=("s", "What was done now."),
       next=("s", "What comes next."), decided=("s", "A decision that stays.")),
    _t("find_in_files", "Finds the answer INSIDE files: one long PDF, or many PDF, Word, PowerPoint, Excel and text files at once. Gives the passages with file and page. "
       "For 'what does the contract say about ...', 'in which file is ...', comparing several files. Sums and charts of a table: analyze_data.", ("question",), question=("s", "What is looked for, in full."),
       where=("s", "File or folder names, several with |. Empty: Desktop, Documents and Downloads.")),
    _t("analyze_data", "Works with tables exactly, never by guessing: totals, averages, shares, growth, comparing, joining, finding mistakes, charts, and carrying data from one "
       "program to another. Reads Excel, CSV, JSON, SQLite, HTML and the clipboard. Without a question it tells what stands out. Use it for every sum over a table.", (),
       files=("s", "File or folder names, several with |. Empty: the table that was copied (clipboard)."), question=("s", "The question, in full. Empty for an overview."),
       output=("s", "Empty to only tell it; chart; xlsx, csv, json, md, html, sqlite for a new file; clipboard to paste it into another program.")),
    _t("collect_from_web", "Collects tables and lists from a web page, also over several pages: products with prices, rankings, jobs, results. The page in front: take its "
       "address from it first.", ("url",), url=("s", "Full address."), pages=("i", "How many following pages, up to 40."), question=("s", "A question about it, e.g. the cheapest five."),
       output=("s", "Empty to only tell it; chart, xlsx, csv, json or clipboard."), table=("s", "A word from the wanted table when there are several.")),
    _t("live_data", "Figures of this moment from open sources, with time and source: exchange rates, coins, weather, the time in a city, earthquakes, public holidays. "
       "Never say such figures from memory. Not for general knowledge; that you answer yourself.", ("kind",), kind=("s", "currency, crypto, weather, time, earthquakes or holidays."),
       what=("s", "currency: three letters, e.g. EUR. crypto: the coin. The others: city or country."), to=("s", "currency and crypto: into which currency."), amount=("i", "currency: how much.")),
]
