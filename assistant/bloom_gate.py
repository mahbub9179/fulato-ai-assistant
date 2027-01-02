"""What Bloom asks about before it does it: sending, deleting, paying.

The name of the button decides, in the languages people really have on their buttons, and the keys and commands that do
the same thing. Nothing here talks to a model: a page cannot talk its way around it."""
from __future__ import annotations

import re

# whole words only; long phrases count anywhere
_WORDS = {
    "send": """send submit post publish reply tweet share transfer forward enviar publicar responder compartir envoyer publier
        répondre partager senden veröffentlichen antworten teilen absenden invia pubblica rispondi condividi verzenden
        gönder paylaş yayınla kirim bagikan wyślij отправить опубликовать ответить поделиться إرسال نشر رد
        भेजें पोस्ट পাঠান পাঠাও পোস্ট 发送 发布 提交 送信 投稿 보내기 게시""",
    "delete": """delete remove erase discard uninstall trash wipe format reset eliminar borrar quitar supprimer effacer
        retirer löschen entfernen deinstallieren elimina cancella rimuovi verwijderen sil kaldır hapus usuń удалить
        стереть حذف إزالة हटाएं मिटाएं মুছুন মুছে ডিলিট 删除 移除 卸载 削除 삭제 제거""",
    "pay": """pay buy purchase checkout subscribe donate withdraw deposit bid pagar comprar suscribirse payer acheter
        commander abonner bezahlen kaufen bestellen abonnieren paga acquista compra betalen kopen öde satınal bayar beli
        zapłać kup оплатить купить دفع شراء खरीदें भुगतान কিনুন পেমেন্ট 支付 购买 付款 購入 支払う 결제 구매""",
}
_PHRASES = {
    "send": ("send message", "reply all", "post now", "go live"),
    "delete": ("empty recycle bin", "move to trash", "clear all", "clear history", "sign out everywhere", "close account",
               "factory reset", "delete account"),
    "pay": ("place order", "place your order", "buy now", "pay now", "confirm payment", "confirm purchase",
            "complete order", "start trial", "add funds", "proceed to payment", "order now"),
}
SAYS = {"send": "send this", "delete": "delete this", "pay": "pay for this", "close": "close this",
        "command": "run a command that changes or removes things"}
# the name also fits things that only open something
_HARMLESS = re.compile(r"(?i)\b(format painter|payment methods?|share screen|shared with|posts?\s+by|send feedback|"
                       r"undo|recently deleted|trash can settings|number format|format cells|buyers?|paypal settings|"
                       r"don.?t (send|delete|save|share)|cancel)\b")
_LATIN = re.compile(r"^[a-zà-ÿğışçöüłśżź]+$")
_SETS = {k: set(v.split()) for k, v in _WORDS.items()}

# in e-mail Enter only starts a new line, so the mail programs are not here
CHAT = ("whatsapp", "telegram", "discord", "slack", "messenger", "teams", "skype", "wechat", "viber", "instagram", "zalo")
CHAT_PROGRAMS = ("signal", "line", "imo", "messages", "ms-teams")
TERMINALS = ("powershell", "pwsh", "cmd", "windowsterminal", "conhost", "wsl", "bash", "mintty")
SEARCHY = re.compile(r"(?i)search|find|filter|address and search|url|omnibox|buscar|recherche|suche|cerca|ara|поиск|بحث|खोज|খুঁজ|搜索|検索|검색")
_SHELL_RISK = re.compile(
    r"(?i)\b(remove-item|rm|del|erase|rd|rmdir|clear-content|clear-recyclebin|remove-\w+|uninstall-\w+|stop-computer|"
    r"restart-computer|shutdown|logoff|format|diskpart|reg\s+(add|delete)|set-itemproperty|new-itemproperty|stop-process|taskkill|"
    r"stop-service|disable-\w+|set-executionpolicy|send-mailmessage|git\s+(push|reset|clean)|move-item|invoke-expression|iex|"
    r"invoke-webrequest|iwr|curl|wget|start-bitstransfer)\b|(?<![-0-9*])>{1,2}\s*[^&$\s>]")


def risk(name: str) -> str:
    """`send`, `delete`, `pay` or nothing, from the words on a button."""
    low = " ".join((name or "").lower().split())
    if not low or len(low) > 90 or _HARMLESS.search(low):
        return ""
    for kind in ("pay", "delete", "send"):
        if any(p in low for p in _PHRASES[kind]):
            return kind
    words = re.findall(r"[^\W\d_]+", low)
    for kind in ("pay", "delete", "send"):
        for w in _SETS[kind]:
            if _LATIN.match(w) or " " not in low and len(low) > 12:
                if w in words and len(words) <= 5:
                    return kind
            elif w in low and len(low) <= 24:
                return kind
    return ""


def enter_sends(program: str, title: str, field_name: str, text: str) -> bool:
    """Enter in the message box of a chat is the Send button."""
    where = f"{program} {title}".lower()
    if (program or "").lower() not in CHAT_PROGRAMS and not any(re.search(rf"\b{c}\b", where) for c in CHAT):
        return False
    if SEARCHY.search(field_name or ""):
        return False
    return bool((text or "").strip())


def shell_risk(command: str) -> bool:
    return bool(_SHELL_RISK.search(command or ""))


_YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "go", "do", "allow", "send", "si", "sí", "oui", "ja",
        "sim", "evet", "ya", "tak", "да", "نعم", "हाँ", "हां", "ঠিক", "হ্যাঁ", "হ্যা", "হা", "জি", "是", "好", "はい", "네", "예"}
_NO = {"no", "nope", "not", "don't", "dont", "stop", "cancel", "wait", "never", "non", "nein", "não", "hayır", "tidak", "nie",
       "нет", "لا", "नहीं", "না", "থামো", "বাতিল", "不", "不要", "いいえ", "아니", "아니요"}


def said(text: str) -> bool | None:
    """Yes, no, or neither. A sentence with both is a no."""
    # split at spaces and signs, not at everything that is no letter: vowel signs of many scripts are none
    words = [w for w in re.split(r"[\s.,!?;:।、。！？،\"“”()-]+", (text or "").lower().replace("’", "'")) if w]
    if not words or len(words) > 12:
        return None
    if any(w in _NO for w in words):
        return False
    return True if any(w in _YES for w in words) else None
