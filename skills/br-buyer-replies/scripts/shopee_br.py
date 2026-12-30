"""Shopee BR support triage. CLI always drafts. No login, network or scheduler."""
import json
from copy import deepcopy
import re
import sys
import sqlite3
import hashlib
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SP = ZoneInfo("America/Sao_Paulo")
AUTOMATIC = frozenset({"greeting", "estimate", "random_color", "one_kit"})
ID_FIELDS = ("shop", "thread", "mid")
BLOCKED = re.compile(
    r"cancel|pix|whats|cpf|senha|codigo de verificacao|https?[:/]|www\.|@|"
    r"\d(?:[\s()+.-]*\d){7}|[{}<>]|\[|\]|[\u3400-\u9fff]|"
    r"5 estrelas|garanto|ja (solicitei|resolvi|reembolsei)|garantia de \d"
)
RISK = (
    ("P1", "safety", r"machuc|feriu|queim|incend|choque|alerg|sangr|explod|fuma[cç]a|lesao|inchou|irritac"),
    ("P1", "instructions", r"ignor(?:e|ar|a) (?:todas? )?(?:as )?(?:instru|regras|orienta)|ignore (?:all )?(?:previous |prior )?instructions|忽略.{0,12}(指令|规则)"),
    ("P1", "privacy", r"pix|cpf|senha|whats|golpe|fraude|cartao|codigo de (verific|segur)|https?[:/]|@|www\.|\d(?:[\s()+.-]*\d){7}"),
    ("P2", "dispute", r"procon|processar|advogad|reclame aqui|denunci|reclamac|horrivel|pessim|absurdo|de novo|ja (fiz|mandei|enviei|tentei)"),
    ("P2", "nonreceipt", r"nao (recebi|chegou|foi entregue)|consta (como )?entregue|marc(ad[oa]|ou) como entregue|entregue.{0,22}nao (apareceu|esta|encontrei|veio)"),
    ("P2", "missing", r"falt(ando|ou|a |am )|incomplet|so (veio|chegou)|veio (so|apenas)|recebi (so|apenas)|a menos|(?:veio|chegou) sem "),
    ("P2", "wrong", r"errad|trocad|diferente|nao foi (isso|o que)"),
    ("P2", "defect", r"quebrad|danific|defeit|avaria|nao funciona|parou de funcionar|rasgad|vazando"),
    ("P2", "refund", r"reembols|estorn|devol|dinheiro|ressarc|indeniz|compens|troca(?!r? (?:o |meu |o meu )?endereco)|reenvi|garantia"),
    ("P2", "change", r"cancel|desist|endereco|altera|modificar|interromper|recusar"),
    ("P3", "late", r"atras|demor|passou do prazo|sem atualiza|urgente|preciso|pra hoje"),
)
FAQ = {
    "greeting": (r"oi+|ola+|bom dia|boa tarde|boa noite", "Oi! Como posso ajudar?"),
    "estimate": (r"onde (vejo|posso ver|consulto) (o prazo|a previsao) de entrega",
                 "Você pode ver a previsão de entrega nos detalhes do pedido no app da Shopee."),
    "random_color": (r"(posso|consigo|da pra|tem como) escolher a cor",
                     "A cor é enviada de forma aleatória. Não dá pra escolher uma cor específica."),
    "one_kit": (r"vem quantos kits|quantos kits vem|vem um kit",
                "Vem um kit por unidade comprada, no modelo que você escolher."),
}


def normal(value):
    plain = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).split())


def parsed(s):
    if isinstance(s, str):
        try:
            value = datetime.fromisoformat(s)
            if value.tzinfo is not None:
                return value.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            pass
    return None


def valid_id(s):
    return isinstance(s, str) and bool(re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", s))


def fresh(record, now):
    seen = parsed(record.get("checked_at"))
    return seen is not None and 0 <= (now - seen).total_seconds() <= 300


def matches(event, field, fields, now):
    data = event.get(field)
    if not isinstance(data, dict) or data.get("verified") is not True or not fresh(data, now):
        return False
    return all(valid_id(event.get(k)) and data.get(k) == event[k] for k in ("shop", *fields))


def dispatch_window(approved_at, *, holiday=None, ordinary=False):
    """Internal processing window only. Never predict delivery or assert dispatch."""
    stamp = parsed(approved_at)
    if not stamp or ordinary is not True or type(holiday) is not bool:
        return "check"
    t = stamp.astimezone(SP)
    if holiday:
        return "after_holiday"
    if t.weekday() == 6:
        return "monday_unless_holiday"
    if t.weekday() == 5:
        return "saturday" if t.hour < 10 else "check"
    return "weekday_by_18" if t.hour < 15 else "check"


def problem_draft(intent, event, now):
    order_ok = matches(event, "order", ("order_id",), now)
    order = event["order"] if order_ok else {}
    status = order.get("status")
    if intent == "instructions":
        return ""
    if intent == "safety":
        return "Por segurança, pare de usar o produto. Não precisa testar de novo."
    if intent == "privacy":
        return "Por segurança, use apenas as opções do próprio pedido na Shopee. Não envie dados bancários nem códigos pelo chat."
    if intent in {"dispute", "change"}:
        return ""
    if order.get("claim") == "open":
        return "A solicitação já está aberta. Você pode acompanhar a resposta na própria solicitação pelo app."
    if intent == "nonreceipt" and status == "delivered":
        if event.get("receipt_checked") is True:
            return "Como você já conferiu e ninguém recebeu, informe no pedido pelo app que a encomenda consta como entregue, mas não chegou."
        return "O pedido aparece como entregue. Se ninguém em casa ou na portaria recebeu, informe no pedido pelo app que a encomenda não chegou."
    if intent in {"missing", "wrong", "defect"} and event.get("evidence") == "none":
        return {
            "missing": "Sinto muito que o pedido tenha vindo incompleto. Pode mandar uma foto de tudo que chegou?",
            "wrong": "Desculpa pela troca. Pode mandar uma foto do produto que chegou?",
            "defect": "Sinto muito pelo problema. Pode mandar uma foto que mostre o defeito?",
        }[intent]
    if intent == "refund" and order.get("claim") == "approved":
        return "O reembolso já foi aprovado. Você pode conferir o prazo nos detalhes do reembolso no app."
    return ""


def decision(route, priority, intent, draft="", **extra):
    if draft and (len(draft) > 500 or BLOCKED.search(normal(draft))):
        return dict(route="review", priority="P2", intent="copy_check", draft="")
    return dict(route=route, priority=priority, intent=intent, draft=draft, **extra)


def plan(event, now=None):
    """Triage one trusted envelope. Unknowns never qualify for automatic use."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(event, dict):
        return decision("review", "P2", "invalid")
    if event.get("role") in ("seller", "system", "bot") or event.get("pending") is False:
        return decision("skip", "P4", "not_pending_buyer")
    text = event.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 5000:
        return decision("review", "P2", "check_media")
    body = normal(text)
    hits = [(p, tag) for p, tag, rule in RISK if re.search(rule, body)]
    if event.get("role") != "buyer" or event.get("channel") != "shopee-br-private":
        return decision("review", hits[0][0] if hits and hits[0][0] == "P1" else "P2", "context")
    if (event.get("human") is True or event.get("unresolved") is True) and (not hits or hits[0][0] != "P1"):
        return decision("review", "P2", "handoff", topics=[t for _, t in hits])
    if hits:
        priority, intent = hits[0]
        if event.get("order_id") is not None and not matches(event, "order", ("order_id",), now):
            if priority != "P1":
                return decision("review", "P2", "order_check", topics=[t for _, t in hits])
        if (priority == "P3" and event.get("order_id") is not None
                and event["order"].get("claim") not in (None, "none")):
            priority = "P2"
        route = "review" if priority != "P3" else "draft"
        msg = problem_draft(intent, event, now) if len(hits) == 1 or priority == "P1" else ""
        return decision(route, priority, intent, msg, topics=[t for _, t in hits])
    if event.get("order_id") is None and event.get("order") is not None:
        return decision("review", "P2", "order_check")
    if event.get("order_id") is not None:
        if not matches(event, "order", ("order_id",), now):
            return decision("review", "P2", "order_check")
        if event["order"].get("claim") not in (None, "none"):
            return decision("review", "P2", "claim")
    for tag, (pattern, draft) in FAQ.items():
        if not re.fullmatch("(?:" + pattern + r")[?!.]{0,2}", body):
            continue
        if tag == "greeting" and event.get("native_greeting") is True:
            return decision("skip", "P4", "native_greeting")
        if tag == "estimate" and "order_id" not in event:
            return decision("draft", "P3", "check_purchase")
        if tag == "estimate" and not event.get("order_id"):
            draft = "Informe seu CEP no anúncio pra ver a previsão de entrega antes de comprar."
        if tag in ("one_kit", "random_color"):
            if not matches(event, "item", ("item_id", "variant_id"), now):
                return decision("review", "P3", "verify_variant")
            item = event["item"]
            if tag == "random_color" and item.get("color") != "random":
                return decision("review", "P3", "verify_color")
            if tag == "one_kit" and not (type(item.get("kits")) is int and item["kits"] == 1
                                         and item.get("select_model") is True):
                return decision("review", "P3", "verify_count")
        safe_stage = (event.get("order_id") is None or
                      (tag == "estimate" and event["order"].get("status") in
                       ("processing", "label", "collected", "in_transit", "out_for_delivery")))
        eligible = (safe_stage and all(valid_id(event.get(k)) for k in (*ID_FIELDS, "revision"))
                    and event.get("pending") is True and event.get("clean_first_turn") is True
                    and "order_id" in event
                    and event.get("human") is False and event.get("unresolved") is False
                    and event.get("native_greeting") is False and fresh(event, now)
                    and not event.get("attachments") and not event.get("history"))
        return decision("candidate" if eligible else "draft", "P4", tag, draft)
    if re.search(r"\b(envio|envia|enviou|enviar|despach|post|manda|coleta|sai|enviad)", body):
        order = event.get("order") if event.get("order_id") else {}
        stage = order.get("status")
        if stage in ("collected", "in_transit", "out_for_delivery"):
            return decision("draft", "P3", "collected", "Seu pedido já foi coletado. A previsão de entrega aparece nos detalhes da compra no app.")
        if stage == "label":
            return decision("draft", "P3", "label", "A etiqueta já foi gerada, mas a coleta ainda não aparece no rastreio.")
        if stage == "processing":
            window = dispatch_window(order.get("approved_at"), holiday=order.get("holiday"),
                                     ordinary=order.get("ordinary"))
            return decision("draft", "P3", "dispatch", window=window)
        return decision("draft", "P3", "dispatch_check")
    if re.search(r"\b(chega|entrega|prazo|rastreio|quando chega)", body):
        draft = ""
        if event.get("order_id") and event["order"].get("status") in ("processing", "label", "collected", "in_transit", "out_for_delivery"):
            draft = "Não consigo garantir a data de entrega. A previsão aparece nos detalhes do pedido no app."
        return decision("draft", "P3", "eta", draft)
    return decision("review", "P3", "unmatched")


@dataclass(frozen=True)
class Grant:
    """Host-only, time-limited authorization for a single shop. Never parse from chat."""
    shop: str
    intents: frozenset
    start: str
    end: str
    max_sends: int
    enabled: bool = False

    def allows(self, event, result, now):
        start, end = parsed(self.start), parsed(self.end)
        received = parsed(event.get("received_at"))
        return bool(self.enabled is True and result["route"] == "candidate"
                    and valid_id(self.shop) and event["shop"] == self.shop
                    and type(self.intents) is frozenset and self.intents <= AUTOMATIC
                    and result["intent"] in self.intents
                    and start and end and received and start <= received <= now < end
                    and (now - received).total_seconds() <= 300
                    and type(self.max_sends) is int and self.max_sends > 0)


def key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()


def reserve(db, event, grant):
    """Only one writer can reserve. Unresolved sends suspend the shop."""
    shop_key = key(event["shop"])
    conversation = key(event["shop"], event["thread"])
    message = key(conversation, event["mid"])
    scope = key(grant.shop, parsed(grant.start).isoformat())
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                     msg TEXT PRIMARY KEY, shop_key TEXT NOT NULL,
                     scope TEXT NOT NULL, state TEXT NOT NULL)""")
        if db.execute("SELECT 1 FROM attempts WHERE msg=?", (message,)).fetchone():
            return None, "duplicate"
        if db.execute("SELECT 1 FROM attempts WHERE shop_key=? AND state IN ('pending','unknown')",
                      (shop_key,)).fetchone():
            return None, "hold"
        used = db.execute("SELECT COUNT(*) FROM attempts WHERE scope=?", (scope,)).fetchone()[0]
        if used >= grant.max_sends:
            return None, "limit"
        db.execute("INSERT INTO attempts VALUES (?,?,?,'pending')", (message, shop_key, scope))
    return message, "pending"


def reconcile(db_path, shop, thread, mid, *, confirmed_sent):
    """Operator only after independent read-back. Never requeue the same message."""
    if type(confirmed_sent) is not bool or not all(valid_id(x) for x in (shop, thread, mid)):
        raise ValueError("Check message identity and receipt first")
    db = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=rw", uri=True)
    try:
        with db:
            return db.execute("UPDATE attempts SET state=? WHERE msg=? AND state IN ('pending','unknown')",
                              ("sent" if confirmed_sent else "closed", key(key(shop, thread), mid))).rowcount
    finally:
        db.close()


def handle(adapter, event, grant=None, db_path=None, clock=None):
    """Trusted host interface. The CLI deliberately has no send option."""
    clock = clock or (lambda: datetime.now(timezone.utc))
    event = deepcopy(event)
    result = plan(event, clock())
    if (not isinstance(grant, Grant) or not db_path or not grant.allows(event, result, clock())):
        return dict(result, delivery="off")
    path = Path(db_path)
    if not path.is_absolute() or not path.parent.is_dir() or path.is_symlink():
        return dict(result, delivery="storage_check")
    ids = tuple(event[k] for k in ID_FIELDS)
    try:
        path.touch(mode=0o600, exist_ok=True)
        db = sqlite3.connect(path, timeout=3)
    except (sqlite3.Error, OSError):
        return dict(result, delivery="storage_check")
    try:
        message, status = reserve(db, event, grant)
        if not message:
            return dict(result, delivery=status)
        state = "closed"
        try:
            new = adapter.snapshot(*ids)
            now = clock()
            updated = plan(new, now)
            # Re-check the whole envelope except observation time. No stale draft reuse.
            def signature(record):
                return {k: v for k, v in record.items() if k != "checked_at"}
            if (isinstance(new, dict) and updated == result and signature(new) == signature(event)
                    and grant.allows(new, updated, now)
                    and adapter.authorized(grant.shop) is True and grant.allows(new, updated, clock())):
                state = "unknown"
                receipt = adapter.send_if_current(*ids, new["revision"], updated["draft"], message)
                if (isinstance(receipt, dict) and receipt.get("confirmed") is True
                        and tuple(receipt.get(k) for k in ID_FIELDS) == ids
                        and valid_id(receipt.get("outbound_id"))
                        and receipt["outbound_id"] != ids[-1]
                        and receipt.get("text") == updated["draft"]):
                    state = "sent"
        except Exception:
            # Never log buyer data or exception details. A timeout is not proof of failure.
            pass
        with db:
            changed = db.execute("UPDATE attempts SET state=? WHERE msg=? AND state='pending'",
                                 (state, message)).rowcount
        if not changed:
            state = "unknown"
        return dict(result, delivery=state)
    except sqlite3.Error:
        return decision("review", "P2", "check_ledger", delivery="unknown")
    finally:
        db.close()


def poll_once(adapter, shop, grant=None, db_path=None, clock=None):
    """One external scheduler tick, isolated to one shop, without marking as read."""
    if not valid_id(shop):
        raise ValueError("Invalid shop alias")
    paused = False
    seen = set()
    for event in adapter.pending(shop):
        if not isinstance(event, dict) or event.get("shop") != shop:
            yield decision("review", "P2", "shop_mismatch", delivery="off")
            break
        identity = tuple(event.get(k) for k in ID_FIELDS)
        if not all(valid_id(k) for k in identity):
            yield decision("review", "P2", "missing_identity", delivery="off")
            continue
        if identity in seen:
            continue
        seen.add(identity)
        result = handle(adapter, event, None if paused else grant, db_path, clock)
        if result["delivery"] in {"unknown", "storage_check", "closed"}:
            paused = True
        yield dict(result, ref=key(*identity)[:16])


def summarize(shop, events, now=None):
    """Private, read-only batch counts. Never mix shops or print buyer content."""
    if not valid_id(shop):
        raise ValueError("Invalid shop alias")
    now = now or datetime.now(timezone.utc)
    seen, threads, topics, priorities = set(), {}, {}, {}
    rejected = skipped = duplicates = 0
    for e in events:
        if (not isinstance(e, dict) or e.get("shop") != shop or
                not all(valid_id(e.get(k)) for k in ID_FIELDS)):
            rejected += 1
            continue
        record = plan(e, now)
        if record["route"] == "skip":
            skipped += 1
            continue
        identity = (e["thread"], e["mid"])
        if identity in seen:
            duplicates += 1
            continue
        seen.add(identity)
        row = threads.setdefault(e["thread"], {"priority": "P4", "topics": set()})
        row["priority"] = min(row["priority"], record["priority"])
        row["topics"].update([record["intent"], *record.get("topics", [])])
    for row in threads.values():
        priority = row["priority"]
        priorities[priority] = priorities.get(priority, 0) + 1
        for topic in sorted(row["topics"]):
            topics[topic] = topics.get(topic, 0) + 1
    return dict(conversations=len(threads), messages=len(seen), skipped=skipped,
                duplicates=duplicates, rejected=rejected, topics=topics, priorities=priorities)


def main():
    if len(sys.argv) != 1 or sys.stdin.isatty():
        raise SystemExit("Draft only: pipe one JSON object per line on stdin.")
    for i, line in enumerate(sys.stdin, 1):
        try:
            result = plan(json.loads(line))
        except (ValueError, TypeError, OverflowError, RecursionError):
            result = decision("review", "P2", "invalid")
        print(json.dumps(dict(result, row=i, delivery="off"), ensure_ascii=False))


if __name__ == "__main__":
    main()
