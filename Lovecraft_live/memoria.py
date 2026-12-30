"""A memoria do Lovecraft sobre as pessoas com quem conversa.

Fica em privado/lovecraft_memoria.json, que nunca sobe para o GitHub. Guarda so o que
a propria pessoa contou: nome, fatos e assuntos, com a data. Enquanto ela nao diz o
nome, o que conta fica na lembranca da conversa e nao vai para o arquivo.
"""
import json
import os
import re
import unicodedata
from datetime import date

MAX_FACTS = 40
MAX_TOPICS = 15
# Nunca guardar: numeros longos (documento, telefone, cartao), e-mail, senha
SECRET = re.compile(r"(?:\d[\s.\-/]?){7,}|\S+@\S+|senha|password|cart[aã]o de cr[eé]dito|\bcpf\b|\bpix\b", re.I)


def plain(text):
    text = unicodedata.normalize("NFD", str(text).lower())
    return " ".join(re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c))))


class Memory:
    def __init__(self, path):
        self.path = path
        self.people = self.load()
        self.leave()

    def load(self):
        try:
            return json.loads(self.path.read_text("utf-8"))["pessoas"]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as error:
            # Nao apagar um arquivo que alguem editou errado: guarda uma copia
            copy = self.path.with_suffix(".com-erro.json")
            try:
                os.replace(self.path, copy)
            except OSError:
                pass
            print(f"(A memoria estava com erro: {error}. Guardei o arquivo como {copy.name} e comecei outra.)")
            return []

    def save(self):
        draft = self.path.with_suffix(".tmp")
        try:
            draft.parent.mkdir(parents=True, exist_ok=True)
            draft.write_text(json.dumps({"pessoas": self.people}, ensure_ascii=False, indent=1) + "\n", "utf-8")
            os.replace(draft, self.path)
        except OSError as error:
            print(f"(Nao consegui guardar a memoria: {error})")

    def leave(self):
        """Fim da conversa: a proxima pessoa ainda nao disse quem e."""
        self.person = {"nome": "", "fatos": [], "assuntos": []}
        self.last_visit = None

    @property
    def known(self):
        return bool(self.person["nome"])

    def names(self):
        """Quem ele conhece, do mais recente ao mais antigo."""
        return [p["nome"] for p in sorted(self.people, key=lambda p: p.get("ultima_conversa", ""), reverse=True)]

    def find(self, name):
        name = plain(name)
        same = [p for p in self.people if plain(p["nome"]) == name]
        if not same:  # "Paulo" e "Paulo Reis" sao a mesma pessoa, se so houver um Paulo
            same = [p for p in self.people if plain(p["nome"]).split()[:1] == name.split()[:1]
                    and (" " not in name or " " not in plain(p["nome"]))]
        return same[0] if len(same) == 1 else None

    def meet(self, name):
        """A pessoa disse o nome. Devolve True se e alguem novo."""
        name = " ".join(str(name).split())[:60]
        if not plain(name) or SECRET.search(name) or plain(name) == plain(self.person["nome"]):
            return False
        today, before = date.today().isoformat(), self.person
        person = self.find(name)
        if person and person is before:  # so completou o nome
            if len(name) > len(person["nome"]):
                person["nome"] = name
            return False
        new = person is None
        if new:
            person = {"nome": name, "apelido": "", "conheceu": today, "ultima_conversa": today, "conversas": 0,
                      "fatos": [], "assuntos": []}
            self.people.append(person)
        elif len(name) > len(person["nome"]):
            person["nome"] = name
        self.last_visit = None if new else person.get("ultima_conversa")
        person["ultima_conversa"] = today
        person["conversas"] = person.get("conversas", 0) + 1
        self.person = person
        if not before["nome"]:  # o que contou antes de dizer o nome
            self.learn([f["fato"] for f in before["fatos"]], [a["assunto"] for a in before["assuntos"]])
        return new

    def learn(self, facts, topics):
        today = date.today().isoformat()
        for group, key, items, most in (("fatos", "fato", facts, MAX_FACTS), ("assuntos", "assunto", topics, MAX_TOPICS)):
            kept = self.person.setdefault(group, [])
            for item in items:
                item = " ".join(str(item).split())[:200]
                if item and not SECRET.search(item) and plain(item) not in {plain(k[key]) for k in kept}:
                    kept.append({"quando": today, key: item})
            del kept[:-most]

    def forget(self):
        """Apaga a pessoa que esta conversando."""
        name = self.person["nome"]
        self.people = [p for p in self.people if p is not self.person]
        self.leave()
        self.save()
        return name

    def facts(self):
        return [f["fato"] for f in self.person["fatos"]]

    def describe(self):
        """O que ele sabe de quem esta na frente dele, para a IA."""
        if not self.known:
            text = "You do not know yet who the visitor is."
            if self.names():
                text += " Those who have visited you before: " + ", ".join(self.names()[:8]) + "."
        else:
            p = self.person
            text = f"The visitor is {p['nome']}."
            if p.get("apelido"):
                text += (f" Call them {p['nome']}. Very seldom, in jest, you may use the outlandish name you gave them, as you do"
                         f" with friends: {p['apelido']}.")
            if self.last_visit:
                days = (date.today() - date.fromisoformat(self.last_visit)).days
                text += " You know each other; the last visit was " + (
                    "earlier today." if days < 1 else "yesterday." if days == 1 else f"{days} days ago.")
            else:
                text += " This is your first meeting."
        if self.person["fatos"]:
            text += "\nWhat they told you about themselves (the latest is the truest): " + "; ".join(self.facts()) + "."
        if self.known and self.person["assuntos"]:
            text += "\nWhat you two talked about lately: " + "; ".join(a["assunto"] for a in self.person["assuntos"][-6:]) + "."
        return text
