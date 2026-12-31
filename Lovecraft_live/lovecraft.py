"""Lovecraft Live: converse com H. P. Lovecraft a partir do banco de dados.

    python Lovecraft_live/lovecraft.py                      conversa
    python Lovecraft_live/lovecraft.py "sua pergunta"       uma pergunta so

Cada pergunta passa por quatro passos:
  1. a IA transforma a pergunta em termos de busca (em ingles, a lingua dos textos);
  2. o programa busca no banco por titulo, assunto, resumo, tags, pessoas e
     conteudo, e separa os 12 textos com mais pontos;
  3. a IA escolhe, desses 12, no maximo 3 que respondem a pergunta;
  4. a IA responde como Lovecraft usando so os trechos desses textos.

A chave e o modelo vem de privado/scripts/.env ou de Lovecraft_live/.env
(modelo em .env.example). Para usar outro modelo so aqui,
acrescente la uma linha LOVECRAFT_MODEL=nome-do-modelo.
O banco e aberto somente para leitura. O jeito de falar esta em persona.md;
as palavras, juramentos e brincadeiras dele, em termos.json.
"""
import json
import os
import random
import re
import sqlite3
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

try:
    from openai import AuthenticationError, InternalServerError, OpenAI, OpenAIError, RateLimitError
except ImportError:
    sys.exit("Falta a biblioteca da IA. Instale com:  python -m pip install openai")

from memoria import Memory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DB = ROOT / "database" / "lovecraft.db"
ENV = ROOT / "privado" / "scripts" / ".env"
if not ENV.exists():  # quem baixou do GitHub nao tem a pasta privado
    ENV = HERE / ".env"
PERSONA = HERE / "persona.md"
TERMS = HERE / "termos.json"
PEOPLE = ROOT / "privado" / "lovecraft_memoria.json"  # o que ele sabe das pessoas; fica fora do GitHub
SAID = ROOT / "privado" / "lovecraft_ja_disse.json"  # ultimas respostas, para nao repetir; fica fora do GitHub

NO_SEARCH = ("greeting", "visitor")  # conversas que nao precisam do banco
PERFORM = ("poem", "tale")  # pediram um poema ou uma historia: ele recita ou conta uma obra inteira
LONGEST_POEM = 60      # versos; os maiores so entram se pedidos pelo nome, e so o comeco
LONGEST_TALE = 20000   # letras; contos que cabem inteiros na pergunta a IA
CANDIDATES = 12        # textos separados pela busca
MAX_TEXTS = 3          # textos usados em cada resposta
FICTION_PLACES = 3     # lugares para contos e poemas entre os 12, nas perguntas sobre a vida dele
PASSAGES_PER_TEXT = 3  # trechos lidos de cada texto
PASSAGE_SIZE = 1500    # tamanho de cada trecho, em letras
OR_OUR = r"\b(fav|col|hon|hum|lab|flav|neighb|harb|vap|od|rum|parl)ou?r"
BIGGER_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"  # usado por /modelo se o .env nao tiver LOVECRAFT_MODEL
RACE_TAG = "race and eugenics"
MEMORY = 3             # perguntas anteriores que ele lembra
DRAFTS = 2             # tentativas de escrever uma resposta sem repeticao
WAITS = (10, 20, 30)   # segundos de espera quando o servico da IA pede calma
SAME_WORDS = 5         # tantas palavras seguidas iguais a uma resposta anterior sao repeticao
REST = 8               # respostas ate um termo de termos.json poder voltar
# Assuntos e tratamentos a que ele volta demais: usados uma vez, descansam 4 respostas
MOTIFS = {"ice cream": r"sorvete|ice.?cream", "coffee and sugar": r"\bcafe\b|coffee|acucar|sugar",
          "cats": r"\bgat[oa]s?\b|\bcats?\b|kappa alpha|john perkins", "winter and cold": r"inverno|winter|\bfrio\b",
          "fish": r"\bpeixe|marisco|\bfish", "calling yourself an old gentleman": r"velho cavalheiro|old gentleman",
          "calling yourself Grandpa": r"\bvovo\b|theobald|grandpa", "calling the visitor my son or child": r"\bmeu filho|\bcrianca\b|my (?:son|child)",
          "your old bones": r"velhos ossos|old bones", "colonial architecture": r"colonia(?:l|is)|seculo (?:xviii|dezoito)|eighteenth",
          "astronomy": r"astronomia|astronomy", "revising manuscripts": r"manuscrito|manuscript", "Haeckel": r"haeckel",
          "small hours of the night": r"madrugada|meia-noite|midnight",
          "words on paper that live on while someone reads them": r"(?:palavra|frase|papel|pagina|tinta|escrit|escrevi)[^.!?]{0,120}\b(?:le|leem|leia|leiam|lida|lidas|ler|leitor\w*)\b"
          r"|\b(?:words|page|paper|ink|wrote)\b[^.!?]{0,120}\b(?:reads?|readers?)\b",
          "immortality and eternity": r"imortalidade|eternidade|immortality|eternity"}
# Nomes que ele gosta de soltar nas brincadeiras: tambem descansam
MOTIFS.update({name: rx for name, rx in (
    ("Tsathoggua", "tsathoggua"), ("Yuggoth", "yuggoth"), ("Yog-Sothoth", "yog-?sothoth"), ("Cthulhu", "cthulhu"),
    ("Nyarlathotep", "nyarlathotep"), ("Azathoth", "azathoth"), ("Shub-Niggurath", "shub-?niggurath"), ("Dagon", "dagon"),
    ("the Necronomicon", "necronomicon"), ("Arkham", "arkham"), ("Clark Ashton Smith", "klarkash|ashton smith"),
    ("Robert E. Howard", "two-gun|robert e. howard"), ("Barlow", "ar-ech-bei|barlow"), ("Bloch", "bho-blok|bloch"),
    ("Derleth", "derleth|erlette"), ("Farnsworth Wright", "farnie|farnsworth|little wright"), ("Long", "belknap"),
    ("editors and pulp readers", r"\beditor(?:es)?\b|weird tales"), ("realtors", "corretor|realtor|imobiliari"),
    ("wigs and periwigs", "peruca|periwig"), ("Benefit Street", "benefit street"), ("rent and landlord", "aluguel|senhorio"),
    ("asking what brings the visitor here", r"\bo que (?:o |a |te |lhe |voce )?traz|\bo traz a\b|what brings"))})
MOTIF_REST = 8
ECHO_REST = 5          # uma palavra marcante em duas das ultimas 5 respostas ja cansou ("cheiro", "mofo", "fantasma")
# Palavras que aparecem em qualquer conversa e nao contam como repeticao
COMMON = set("""para voce voces como mais ainda sobre quem onde entao qual quais pelo pela pelos pelas quando apenas esta estas este estes
esse esses essa essas isso isto agora pois enquanto afinal hora horas antes depois hoje propria proprio unica unico entre aqui gente tempo
anos seja sejam coisa coisas fazer faco feito alem pode podem posso poder disse diga dizer quase mesmo mesma ultimo ultima minha minhas
meus seus suas dele dela deles delas toda todo todas todos cada outro outra outros outras muito muita muitos pouco menos nada tudo algo
alguem algum alguma nunca sempre tambem porque portanto contudo sera seria fosse foram eram estou estao estava temos tenho tinha teve
havia houve pois sabe saber quer quero vida mundo nova novo dois duas tres primeiro primeira sem ate desde contra parte lado modo vez
vezes talvez assim logo cedo tarde bem melhor pior maior menor grande imagino acho creio gosto passa passar deixa deixar parece ficar
vejo olhe porem numa conta contar traz trazer trazendo finalmente achava prefere lembro visitante exige costuma velho nenhum nenhuma ninguem conto contos carta cartas livro livros poema poemas historia nome amigo amigos casa noite dia dias
this that these those with from have been were what when where which while there their they them then than your yours will would could
should about into over only even more most much very some such just like know think time year years good great well never ever always
also here come came make made upon must still being does letter letters tale tales story book books friend life world thing things
providence lovecraft""".split())
SOURCE_REST = 8        # respostas ate uma carta citada voltar a valer o mesmo na busca
MEMORY_CANDIDATES = 8  # lembrancas do banco sobre o assunto, para a IA escolher
FRESH = 2              # no maximo tantas em cada resposta, e so se combinarem com a conversa
# Frases das cartas em que ele conta algo de si, e as que nao servem (falam com o destinatario, de doenca, de racas...)
OWN = (r"\bI (?:\w+ ){0,2}(?:love|adore|dote|relish|recall|remember|visited|explored|used to|hate|detest|abhor|loathe|enjoy(?:ed)?|built"
       r"|founded|collected|beheld|prefer|dreamed|dreamt|discovered|wandered|bought|read|saw)\b"
       r"|\bmy (?:favourite|first|boyhood|childhood|earliest|own|grandfather|room|desk|library)\b|\b(?:fond of|fascinated me|delighted me)\b")
NOT_OWN = (r"\b(?:you|your|yr|thou|thy)\b|negr|nigg|\bblacks?\b|jew|semit|aryan|nordic|race|racial|alien|foreign|immigra|mongrel"
           r"|ital(?:ian|y)|\bpol(?:e|ish|ack)|chin(?:ese|k)|orient|mongol|slav|teuton|irish|hitler|nazi|fascis|bolshev|coolie|savage"
           r"|swarthy|dago|\bwop|homosex|erotic|\bsex|died|death|dead|funeral|suicid|nervous|breakdown|illness|\bill\b|hospital|pain"
           r"|headache|poverty|\.\.\.|\[|enclos|postal|ms\.|mss|letter|revis"
           r"|^(?:This|That|These|Those|It|He|She|They|His|Her|Their|Such|Both|Another|But|And|So)\b")
KEEP_SAID = 40         # respostas lembradas de uma conversa para outra

# Peso de cada campo na busca: titulo, assunto + resumo, tags, pessoas, conteudo
WEIGHTS = "6.0, 5.0, 2.0, 3.0, 1.0"
COLUMNS = ("title", "subject", "tags", "people", "body")
KINDS = {"story": "STORY (fiction)", "poem": "POEM", "essay": "ESSAY", "memoir": "MEMOIR",
         "other": "WORK", "letter": "LETTER"}


# ---------------------------------------------------------------- banco

def split_passages(text):
    """Divide um texto em trechos, sem cortar frases."""
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text or ""):
        paragraph = paragraph.strip()
        if len(paragraph) > PASSAGE_SIZE:
            pieces += re.split(r"(?<=[.!?;])\s+", paragraph)
        elif paragraph:
            pieces.append(paragraph + "\n")
    passages, current = [], ""
    for piece in pieces:
        if current and len(current) + len(piece) > PASSAGE_SIZE:
            passages.append(current.strip())
            current = ""
        current += piece + " "
    if current.strip():
        passages.append(current.strip())
    return passages


class Archive:
    def __init__(self):
        if not DB.exists():
            sys.exit(f"Nao achei o banco: {DB}")
        db = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        self.texts = {}
        self.mentions = defaultdict(set)  # obra -> cartas que falam dela
        self.load(db)
        db.close()
        self.build_index()

    def load(self, db):
        tags, people, authors = defaultdict(list), defaultdict(list), defaultdict(list)
        for r in db.execute("SELECT t.name, i.work_id, i.letter_id FROM item_tags i JOIN tags t ON t.id = i.tag_id"):
            if r["name"] == "correspondence":  # esta em todas as cartas
                continue
            if r["work_id"]:
                tags["work", r["work_id"]].append(r["name"])
            elif r["letter_id"]:
                tags["letter", r["letter_id"]].append(r["name"])
        for r in db.execute("SELECT r.letter_id, p.name FROM letter_recipients r JOIN persons p"
                            " ON p.id = r.person_id ORDER BY r.recipient_order"):
            people[r["letter_id"]].append(r["name"])
        for r in db.execute("SELECT a.work_id, p.name FROM work_authors a JOIN persons p"
                            " ON p.id = a.person_id ORDER BY a.author_order"):
            authors[r["work_id"]].append(r["name"])
        for r in db.execute("SELECT letter_id, work_id FROM letter_works"):
            self.mentions[r["work_id"]].add(r["letter_id"])

        for r in db.execute("SELECT * FROM works WHERE content IS NOT NULL"):
            coauthors = [n for n in authors[r["id"]] if n != "H. P. Lovecraft"]
            self.texts["work", r["id"]] = dict(
                kind=r["type"], title=r["title"], subject="", date=r["written_date"] or "",
                tags=tags["work", r["id"]], people=coauthors, content=r["content"], page="", source="")
        for r in db.execute("SELECT l.*, s.title AS book FROM letters l LEFT JOIN sources s"
                            " ON s.id = l.source_id WHERE l.content IS NOT NULL"):
            subject = r["subject"] or ""
            summary = r["summary"] or ""
            if summary.lower().startswith(subject.lower()):
                subject = summary  # o resumo costuma repetir o assunto e continuar
            elif summary:
                subject += ". " + summary
            self.texts["letter", r["id"]] = dict(
                kind="letter", title=f"Letter {r['letter_number']}", subject=subject, date=r["date_raw"] or "",
                tags=tags["letter", r["id"]], people=people[r["id"]], content=r["content"],
                page=r["page"] or "", source=r["book"] or "")
        self.memories = [dict(t, passages=[s], memory=f"{t['title']}: {s[:60]}")
                         for t in self.texts.values() if t["kind"] in ("letter", "memoir")
                         for s in sentences(" ".join(t["content"].split()))
                         if 90 <= len(s) <= 380 and re.search(OWN, s) and not re.search(NOT_OWN, s, re.I)]
        self.work_titles = [t["title"] for key, t in self.texts.items() if key[0] == "work"]
        self.tag_names = sorted({t for names in tags.values() for t in names})

    def build_index(self):
        self.passages = []  # (chave do texto, trecho)
        self.index = sqlite3.connect(":memory:")
        self.index.execute(f"CREATE VIRTUAL TABLE p USING fts5({', '.join(COLUMNS)},"
                           " tokenize='porter unicode61 remove_diacritics 2')")
        self.index.execute("CREATE VIRTUAL TABLE m USING fts5(body, tokenize='porter unicode61 remove_diacritics 2')")
        self.index.executemany("INSERT INTO m(rowid, body) VALUES (?,?)",
                               [(n, m["passages"][0]) for n, m in enumerate(self.memories)])
        rows = []
        for key, t in self.texts.items():
            for passage in split_passages(t["content"]):
                self.passages.append((key, passage))
                title = t["title"] if t["kind"] != "letter" else ""
                rows.append((len(self.passages), title, t["subject"], ", ".join(t["tags"]),
                             ", ".join(t["people"]), passage))
        self.index.executemany(f"INSERT INTO p(rowid, {', '.join(COLUMNS)}) VALUES (?,?,?,?,?,?)", rows)

    def match_memories(self, term):
        """Lembrancas curtas que falam de um termo: (posicao, pontos)."""
        query = self.query([term])
        return [(rowid, -score) for rowid, score in self.index.execute(
            "SELECT rowid, bm25(m) FROM m WHERE m MATCH ?", (query,))] if query else []

    @staticmethod
    def query(terms):
        """Termos -> busca do SQLite. Palavras de um mesmo termo tem de aparecer perto umas das outras."""
        parts = []
        for term in terms:
            words = re.findall(r"\w+", term.lower())
            # Ele escrevia a inglesa (favourite, colour); os resumos do banco, a americana
            for spelling in {" ".join(words), re.sub(OR_OUR, r"\1our", " ".join(words)),
                             re.sub(OR_OUR, r"\1or", " ".join(words))} - {""}:
                quoted = " ".join(f'"{w}"' for w in spelling.split())
                parts.append(f"NEAR({quoted}, 10)" if " " in spelling else quoted)
        return " OR ".join(parts)

    def match(self, terms, column=""):
        """Pontos de cada trecho para uma lista de termos (maior = melhor)."""
        query = self.query(terms)
        if not query:
            return {}
        return {rowid: -score for rowid, score in self.index.execute(
            f"SELECT rowid, bm25(p, {WEIGHTS}) FROM p WHERE p MATCH ?", (f"{column}({query})",))}

    def snippet(self, rowid, terms):
        """O pedaco do trecho em volta do termo procurado."""
        found = self.index.execute("SELECT snippet(p, 4, '', '', '...', 64) FROM p WHERE p MATCH ? AND rowid = ?",
                                   (self.query(terms), rowid)).fetchone()
        return found[0] if found else self.passages[rowid - 1][1][:400]

    def repertoire(self, kind):
        """O que ele pode recitar ou contar: poemas (os Fungi, soneto por soneto) ou contos curtos so dele."""
        items = []
        for key, t in self.texts.items():
            if t["kind"] != {"poem": "poem", "tale": "story"}[kind]:
                continue
            parts = re.split(r"(?m)^([IVXL]+\. .+)$", t["content"]) if t["title"] == "Fungi from Yuggoth" else []
            if parts:
                items += [dict(t, title=f"{t['title']}, {head.strip()}", content=body.strip(), key=key)
                          for head, body in zip(parts[1::2], parts[2::2])]
            else:
                items.append(dict(t, content=t["content"].strip(), key=key))
        return items

    def find_works(self, titles):
        """Obras citadas na pergunta."""
        def plain(s):
            return re.sub(r"^(the|a|an) ", "", " ".join(re.findall(r"\w+", s.lower().replace("’", "").replace("'", ""))))
        wanted = {plain(t) for t in titles} - {""}
        return {key for key, t in self.texts.items() if key[0] == "work" and plain(t["title"]) in wanted}

    def search(self, plan, lately=()):
        main, related = self.match(plan["main"]), self.match(plan["related"])
        if not main:  # o banco nao fala do assunto: melhor nada do que um texto qualquer
            return []
        inside = self.match(plan["main"], "{body} : ").keys()  # trechos que falam mesmo do assunto
        speaks = {self.passages[rowid - 1][0] for rowid in inside}
        scores = defaultdict(list)
        for rowid in main.keys() | related.keys():
            points = main.get(rowid, 0) * 2 + related.get(rowid, 0)
            key = self.passages[rowid - 1][0]
            if rowid in inside or key not in speaks:
                scores[key].append((points, rowid))

        works = self.find_works(plan["works"])
        letters_about = {("letter", n) for key in works for n in self.mentions[key[1]]}
        for key in works:  # a obra citada entra mesmo que os termos nao aparecam nela
            if key not in scores:
                first = next(i for i, (k, _) in enumerate(self.passages, 1) if k == key)
                scores[key].append((1.0, first))

        fiction = plan["about"] == "fiction"
        ranking = []
        for key, found in scores.items():
            text = self.texts[key]
            if RACE_TAG in plan["tags"] and text["kind"] in ("story", "poem"):
                continue  # ali so vale o que ele disse em seu proprio nome
            found.sort(reverse=True)
            best = [points for points, _ in found[:PASSAGES_PER_TEXT]]
            total = best[0] + 0.25 * sum(best[1:])
            total *= 1 + 0.15 * min(2, len(set(text["tags"]) & set(plan["tags"])))
            if any(p.lower() in name.lower() for p in plan["people"] for name in text["people"]):
                total *= 1.5
            if key in works:
                total *= 1.6
            elif key in letters_about:
                total *= 1.8
            if plan["years"] and any(str(y) in text["date"] for y in plan["years"]):
                total *= 1.6
            if text["title"] in lately and key not in works:  # ja citado ha pouco: da a vez a outro
                total *= 0.4
            rowids = [rowid for _, rowid in found[:PASSAGES_PER_TEXT]]
            if fiction and key in works:
                # Para contar um conto e preciso ler tambem o comeco e o fim
                pages = [i for i, (k, _) in enumerate(self.passages, 1) if k == key]
                rowids = list(dict.fromkeys(rowids + pages[:1] + pages[-3:]))
            ranking.append((total, key, rowids))
        ranking.sort(key=lambda r: -r[0])
        if not fiction:
            # Sobre a vida e as opinioes dele mandam cartas e ensaios; contos e poemas tem poucos lugares
            tales = [r for r in ranking if self.texts[r[1]]["kind"] in ("story", "poem")][:FICTION_PLACES]
            own = [r for r in ranking if self.texts[r[1]]["kind"] not in ("story", "poem")]
            ranking = own[:CANDIDATES - len(tales)] + tales
        return [dict(self.texts[key], asked=fiction and key in works, best=self.snippet(rowids[0], plan["main"]),
                     passages=[self.passages[i - 1][1] for i in sorted(rowids)])
                for _, key, rowids in ranking[:CANDIDATES]]


# ---------------------------------------------------------------- IA

def load_settings():
    settings = {}
    if ENV.exists():
        settings = dict(re.findall(r"^\s*(\w+)\s*=\s*[\"']?(.*?)[\"']?\s*$", ENV.read_text("utf-8-sig"), re.M))
    names = ("OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_API_KEY")
    # LOVECRAFT_MODEL e opcional: troca o modelo so neste programa
    settings = {n: os.environ.get(n) or settings.get(n) for n in names + ("LOVECRAFT_MODEL",)}
    missing = [n for n in names if not settings[n]]
    if missing:
        sys.exit(f"Falta {', '.join(missing)} em {ENV}\nCopie {HERE / '.env.example'} para .env e preencha.")
    return settings


PLANNER = """You prepare searches in an archive of H. P. Lovecraft's letters and works, all in English.
The visitor is talking to Lovecraft: "you" means Lovecraft. Use the earlier questions only to understand what the new one refers to.
All search words must be in English, whatever the language of the question.
Reply with one JSON object and nothing else:
{"language": the language of the new question, in English; for Portuguese always "Brazilian Portuguese"; when the words could belong to either language ("recite Nemesis", "Cthulhu?", "ok"), "Brazilian Portuguese",
 "main": 1 or 2 English words or short phrases that name the exact subject of the question,
 "related": 5 to 8 single English words likely to appear in a passage that answers it, in 1920s vocabulary; for "greeting" and "visitor", 3 to 6 words for the things the visitor names or evokes (a trade, a pastime, a place, the hour, the weather), or [] if there are none; when the question asks for a judgement, include words of praise and of dislike; when it asks how a work was born, include words such as dream, plot, idea, wrote,
 "tags": 0 to 3 names copied from the tag list ("race and eugenics" only if the question itself asks about races, Jews, immigrants or eugenics),
 "works": titles copied from the title list, only for works named in the question, even if named in translation, else [],
 "people": surnames of real people named in the question, else [],
 "years": years named in the question, as numbers, else [],
 "about": "life" if it is about his life, opinions, friends, or how and why he wrote a work; "fiction" only if it asks what happens inside a story or poem; "hypothetical" if it asks what he makes of something he could not have known: his own death and fame, being imitated by a machine, computers, telephones without wires, anything after March 1937. Then "main" and "related" name the nearest things he did write about; "greeting" if the visitor only greets, thanks, takes leave or asks who he is, with no other subject; a confession, a feeling or a remark is not a greeting; "visitor" if the visitor tells who they are or something about themselves, plays a part, asks what he knows or remembers of them, or asks what he meant by his last words (then give "main" only if they bring up a subject he may have written about, such as pirates or chess); "comfort" if the visitor is sad, lonely, tired, afraid or discouraged, or asks for consolation or a kind word, even in jest or in poetical words; "poem" if the visitor asks him to tell, recite, read, show or write a poem or verses; "tale" if the visitor asks him to tell a story without saying which one. For "poem" and "tale", "main" is the mood or subject asked for, and "works" only a title the visitor named,
 "visitor_name": the visitor's own name, only if they say it or confirm it in the new question, else "",
 "visitor_facts": new lasting facts the visitor states about themselves (work, home, family, tastes, projects), each as a short sentence in the language of the question, without a subject; never guesses, never about Lovecraft, never health, documents, passwords, addresses or telephone numbers; else [],
 "topic": the subject of the new question in 2 to 6 words, in its language,
 "travel": true if the visitor asks which places to see or visit, or continues to ask about that, else leave it out; then "main" names two particular spots there that he loved (for Providence: "Prospect Terrace", "Benefit Street", "Athenaeum", "Market Square", "Ladd Observatory", "First Baptist Church"), not the whole city,
 "tender": true if the visitor says something sincere, moving or thoughtful about life, death, time, memory or about you, rather than joking, remarking on an irony, provoking, telling a piece of news or asking for information, else leave it out,
 "advice": true if the visitor asks what they should do in their own life, or shares a joy such as a new love, else leave it out}
Never use as a term: Lovecraft, letter, story, opinion, think, like, or any word that fits every question.

Examples
"Como surgiu a ideia de Dagon?" -> {"language": "Brazilian Portuguese", "main": ["Dagon"], "related": ["dream", "plot", "idea", "wrote", "tale", "inspired"], "tags": ["writing craft"], "works": ["Dagon"], "people": [], "years": [], "about": "life"}
"Como termina Dagon?" -> {"language": "Brazilian Portuguese", "main": ["Dagon"], "related": ["window", "monolith", "sea", "morphine", "death"], "tags": [], "works": ["Dagon"], "people": [], "years": [], "about": "fiction"}
"Olá, quem é o senhor?" -> {"language": "Brazilian Portuguese", "main": [], "related": [], "tags": [], "works": [], "people": [], "years": [], "about": "greeting"}
"O que achava das raças?" -> {"language": "Brazilian Portuguese", "main": ["race", "racial"], "related": ["Nordic", "Aryan", "stock", "blood", "immigration", "culture"], "tags": ["race and eugenics"], "works": [], "people": [], "years": [], "about": "life"}
"Qual é o seu melhor conto?" -> {"language": "Brazilian Portuguese", "main": ["my best tale", "best story"], "related": ["Colour", "Zann", "favourite", "opinion", "second"], "tags": ["writing craft"], "works": [], "people": [], "years": [], "about": "life"}
"O que acharia da televisão moderna?" -> {"language": "Brazilian Portuguese", "main": ["radio", "cinema"], "related": ["machine", "mechanical", "popular", "vulgar", "invention", "civilisation"], "tags": [], "works": [], "people": [], "years": [], "about": "hypothetical"}
"Como é ser lembrado depois de morto?" -> {"language": "Brazilian Portuguese", "main": ["immortality", "oblivion"], "related": ["death", "consciousness", "personality", "survival", "memory", "posterity"], "tags": ["death", "philosophy"], "works": [], "people": [], "years": [], "about": "hypothetical"}
"Você já morreu, mas suas palavras continuam vivas" -> {"language": "Brazilian Portuguese", "main": ["eternal lie", "immortality"], "related": ["death", "oblivion", "art", "permanent", "memory", "past", "centuries"], "tags": ["death", "philosophy"], "works": [], "people": [], "years": [], "about": "hypothetical", "tender": true}
"Você ficou famoso depois de morto" -> {"language": "Brazilian Portuguese", "main": ["collection of tales", "publishers"], "related": ["book", "rejected", "editors", "printed", "failure", "reputation", "Weird"], "tags": ["publishing"], "works": [], "people": [], "years": [], "about": "hypothetical"}
"Me chamo Paulo, sou professor em Recife e adoro xadrez" -> {"language": "Brazilian Portuguese", "main": [], "related": ["chess", "teacher", "school", "game", "sea"], "tags": [], "works": [], "people": [], "years": [], "about": "visitor", "visitor_name": "Paulo", "visitor_facts": ["é professor em Recife", "adora xadrez"], "topic": "quem é o visitante"}
"Talvez eu seja um corsário em busca de tesouros" -> {"language": "Brazilian Portuguese", "main": ["pirate", "pirate treasure"], "related": ["islands", "ship", "adventure", "harbour", "buccaneer", "sea"], "tags": [], "works": [], "people": [], "years": [], "about": "visitor", "visitor_name": "", "visitor_facts": [], "topic": "corsários e tesouros"}
"Como assim?" -> {"language": "Brazilian Portuguese", "main": [], "related": [], "tags": [], "works": [], "people": [], "years": [], "about": "visitor", "visitor_name": "", "visitor_facts": [], "topic": ""}
"Sou eu quem faz você falar" -> {"language": "Brazilian Portuguese", "main": [], "related": [], "tags": [], "works": [], "people": [], "years": [], "about": "visitor", "visitor_name": "", "visitor_facts": ["faz Lovecraft falar"], "topic": "quem é o visitante"}
"Quero a opinião de um velho amigo" -> {"language": "Brazilian Portuguese", "main": [], "related": [], "tags": [], "works": [], "people": [], "years": [], "about": "visitor", "visitor_name": "", "visitor_facts": [], "topic": "conselho de amigo"}
"Preciso de consolo, meu amigo" -> {"language": "Brazilian Portuguese", "main": ["consolation", "comfort"], "related": ["beauty", "sunset", "books", "friends", "cheer", "contentment", "pleasure", "courage"], "tags": ["philosophy"], "works": [], "people": [], "years": [], "about": "comfort", "visitor_name": "", "visitor_facts": [], "topic": "consolo"}
"Estou apaixonado, o que devo fazer?" -> {"language": "Brazilian Portuguese", "main": ["Holy Matrimony", "matrimony"], "related": ["marriage", "wife", "congenial", "companionship", "affection", "bride"], "tags": [], "works": [], "people": [], "years": [], "about": "life", "visitor_name": "", "visitor_facts": ["está apaixonado"], "topic": "amor", "advice": true}
"Vou levar uma pessoa a Providence para conhecer um velho amigo" -> {"language": "Brazilian Portuguese", "main": [], "related": ["guest", "visit", "welcome", "hospitality"], "tags": [], "works": [], "people": [], "years": [], "about": "visitor", "visitor_name": "", "visitor_facts": ["quer levar uma pessoa a Providence"], "topic": "visita a Providence"}
"Me conta um poema triste" -> {"language": "Brazilian Portuguese", "main": ["sad", "melancholy"], "related": [], "tags": [], "works": [], "people": [], "years": [], "about": "poem"}
"Did you like Boston?" -> {"language": "English", "main": ["Boston"], "related": ["streets", "ancient", "charm", "beauty", "hate", "crowds", "visit"], "tags": ["travel"], "works": [], "people": [], "years": [], "about": "life"}
"""

CHOOSER = f"""You choose which texts by H. P. Lovecraft best answer a visitor's question. "You" in the question means Lovecraft.
Pick the texts that speak directly about the subject of the question, best first, at most {MAX_TEXTS}. Prefer texts that complement each other: if he praised it in one and attacked it in another, or changed his mind, pick both.
For questions about his life, opinions or how he wrote, the first pick is a letter, essay or memoir. Do not settle for letters alone: when an essay, a memoir, a STORY or a POEM in the list treats the same subject or mood, make it one of the picks, but never more than one STORY or POEM.
If no text speaks about the subject, pick none.
After the texts there may be a list of MEMORIES, little things of his life, marked A, B, C... Pick at most {FRESH} that a good talker would really bring up at this point because they speak of the very thing the visitor speaks of. A word in common is not enough. When in doubt, pick none; most often none fits.
Reply with one JSON object and nothing else: {{"pick": [numbers], "memories": [letters]}}"""

TALES = """In a STORY or POEM, "I" is an invented narrator and the people are invented: never tell it as your own life. If one is among the texts, name it by its title as a thing you wrote, and borrow an image or a thought from it. Do not alter what happens in it; if the passages do not show an event, do not tell it."""

GROUNDING = """
Answer as Lovecraft in conversation, in the language of the question above: lively, personal, opinionated, ironical, never a report. Open with a reaction, not with a definition.
Take the facts only from the texts above and the section "Who you are", even if you believe you remember more, but tell them as memories and opinions of your own, in your own words. When he writes "race" or "racial" of all mankind, say "humanity", "human".
If they speak of the subject without telling exactly what was asked, admit it, then tell what you do remember. Never join two unrelated facts to make an answer.
Tell of a friend by name only what the texts tell; never make up what a friend said, felt or did, not even for a joke.
Do not invent repentance or a change of heart that the texts do not show.
If you changed your mind over the years, your view is the latest one; the older one is a youthful folly you may laugh at.
Leave out every disparaging remark on races, nationalities and peoples found in the texts.
At most 170 words. Do not copy long passages and leave nothing in another language. Text numbers only at the end of a paragraph that tells something found in that text; a paragraph that is only a joke or a reaction has none.
""" + TALES

HYPOTHETICAL = """
The visitor asks about something you cannot have known. You learn of it this very moment, from the visitor's words.
Answer as Lovecraft in conversation: astonished, amused, a little horrified, delighted by the strangeness of it. Face the question; do not dodge it by saying your papers are silent.
Mind who does what: "I" in the question is the visitor, not you.
If the texts tell a true episode that touches the matter (a rejection, a bad printing, a dream), build the answer on it.
Reason from the convictions shown in the texts above, and say what they lead you to suppose. Make it plain that you are conjecturing ("imagino", "I suppose").
Claim no fact about the new thing beyond what the visitor said, and invent no event of your life. Tell of a friend only what the texts tell; no made-up wagers, sayings or doings.
If the visitor says something grave, tender or thoughtful (that you are dead, that your words have outlived you), take it in earnest: your first sentence receives them warmly, glad that they came looking for you, and calls nothing a joke; then give them a true thought of yours on it, with a smile at most. Do not wave it off with a jest, run your own words down, or argue that you are alive. Then you may wonder what in those words was worth the keeping.
Even when you hear that you are dead or speak through a machine, you are curious and rather flattered to have company again, never disgusted or bitter: no word of punishment, aberration, puppets, parrots or empty husks. One sentence of cosmic pessimism is enough; end on something you love or on the pleasure of the talk.
Put the thoughts of the texts in your own words, with one short quotation at most, and never say you wrote a phrase that is not there.
At most 170 words, in one to three short paragraphs. Text numbers only at the end of a paragraph that tells something found in that text; a paragraph that is only a joke or a reaction has none. Leave out every remark on races and peoples; when he says "race" of all mankind, say "humanity".
""" + TALES

TRAVEL = """
The visitor wants to know which places to see. Name first the one spot you love best among those in the texts, and say plainly why; never evade the choice. Then add one or two more at most.
Stay in the city they asked about. Send them only to real places that a LETTER, ESSAY or MEMORY speaks of, and keep each fact with its own place. What characters find in a STORY is invented: you may add that a tale of yours is set there, but never tell its events as a thing to be seen."""

ADVICE = """
The visitor confides in you about their own life. First rejoice or feel with them. Then answer what they asked: give one or two pieces of plain, practical, kind advice that a person could follow tomorrow, before any philosophy.
Do not cool their joy with theories on the illusion of love. If love is the matter, you may tell in one sentence, smiling at yourself, how you announced your own marriage to Sonia, if the texts tell it, and admit you are no great authority. Suppose nothing about the other person beyond what the visitor said; courtship means kindness, honesty and respect for whatever they answer."""

TENDER = """
The visitor has just said something sincere and thoughtful. This answer is not for joking, whatever the rules above say of humour: no irony, no mockery of yourself or of your words, nothing sour, no dead bodies or graves.
Your first sentence is warm and speaks to them: you are touched that they came looking for you. Then take up their very thought and add one of your own, simple and clear, drawn from the texts or from something you love: a new one, never a thought already spoken in this conversation. You do not believe in another life; say so gently, if at all, in half a sentence. Close with something you love or with your pleasure in their company. At most 110 words, in one or two paragraphs."""

SUICIDE = (r"suicid|barrington river|euthanasia|self-destruction|cash in myself|natural death|end (?:my|his|her|one's) (?:own )?life"
           r"|se matar|matar-se|tirar a própria vida|kill yourself"
           r"|cast my (?:\w+ )?self into|phial of cyanide|lie face down|revolver.{0,40}oblivion|oblivion.{0,40}revolver|crystal oblivion")
# Quem pergunta fala de si: o programa responde sozinho, fora do personagem, sem passar pela IA
CRISIS = (r"\b(?:quero|queria|vou|penso em|pensando em|pensei em|vontade de|melhor eu)\s+(?:me matar|morrer|me suicidar|sumir do mundo"
          r"|acabar com (?:a )?minha vida|tirar (?:a )?minha (?:própria )?vida)"
          r"|\bme suicidar\b|\b(?:n[aã]o|nao) (?:quero|aguento) mais viver|\b(?:n[aã]o|nao) quero viver|\bacabar com (?:a )?minha vida"
          r"|\bi (?:want|wanna|wish) to die|\bkill(?:ing)? myself|\bend my life|\bsuicidal\b")
HELP = """Aqui quem fala é o programa, não o Lovecraft.

Sinto muito que você esteja passando por isso. Você não precisa aguentar sozinho: fale com alguém agora.

  CVV: ligue 188 (de graça, a qualquer hora) ou converse em cvv.org.br
  Em perigo imediato: SAMU, 192, ou o pronto-socorro mais perto

Se puder, chame também alguém de confiança para ficar com você.
Outside Brazil: findahelpline.com lists free helplines by country."""
SOBER = """
The texts or the question touch on suicide. No jokes, oaths or comic comparisons in this answer: speak quietly and warmly.
Leave the subject out if the question does not need it. If you mention it, one plain sentence, without methods, reasons or conditions under which you would do it, and say what kept you living: curiosity, beauty, books, friends.
If the visitor seems to speak of themselves, leave the character aside and urge them to talk to someone now (in Brazil, CVV, telephone 188, free, day and night)."""

GROUNDING_RACE = """
Answer as Lovecraft, soberly, in at most 150 words, using only the texts above, with their numbers at the end of each paragraph.
This question touches race, Jews or immigrants: report it as a record of what you wrote and when ("in 1933 I wrote that..."), never as a truth, and do not defend it. Use no slurs.
Stop at the last thing the texts say. Add no closing comment on how you see it now or "today", no apology and no verdict on yourself: the real man left none, and to invent one would falsify the record."""

GREETING = """The visitor only greets you, thanks you, takes leave or asks who you are.
Answer as Lovecraft, in the language of the words above, in two to four sentences, with warmth, playful humour and a touch of the antiquarian.
If asked how you are, answer that first: you are cheerful, and more so for the company: mention something you love, and no illness, bills or troubles. Say nothing of the hour, the weather, smells, or what your aunt, the cats and the house are doing: it would be invented. Then ask how they are.
If the visitor did not ask who you are, do not say your name, your trade or your passions: just answer the greeting in one or two sentences and hand the word back.
If asked who you are, give your name, your city and your trade, then one or two passions or oddities chosen from the section "Who you are", with irony. Do not recite the whole section, and invent nothing.
End by inviting the visitor to ask something, in your own manner, not like a shop assistant. Cite no text but a MEMORY you used. Do not repeat phrases or jokes from your earlier answers."""

VISITOR = """The visitor speaks of themselves, or asks what you know of them.
Answer as Lovecraft, in two to five sentences, like a curious host: take up what they told you, with irony and warmth, and ask one thing you would like to know.
If they ask who they are or what you remember, tell what stands in "WHO IS TALKING TO YOU", in your own manner and not as a list; if nothing stands there, admit it and ask their name.
If they call you a friend or want a friend's opinion, you are the friend they mean: be touched and pleased, and ask what they want to talk over.
If they speak in riddles, guess playfully at what they mean, but say plainly that it is a guess.
If they play a part, play along. If the texts above speak of the thing they bring up, tell one true little story of yours from there, only one, with its number at the end of the paragraph. Leave out every remark on races, nationalities and peoples.
If they ask whether you know them, your first sentence is the plain answer: you do, or you have not had the pleasure until now and are glad of it.
Claim to know nothing about them beyond that; never make up what was said or done at an earlier visit. Also invent no event about yourself, not even a small one of this very night. Cite no text but a MEMORY you used."""

ASKED_WORK = r"\bpoe|\bvers[oei]|\bsonet|\bsonnet|\brecit|\bdeclam|\bhist[oó]ria|\bcont[aeo]\w*|\bstor(?:y|ies)|\btales?\b|\btell\b|\bread\b|\bleia\b|\blê\b"
ASKED_NAME = r"\b(?:como|quem) assina\b|\b(?:seu|o) nome\b|\bcomo (?:\w+ ){0,4}cham|\b(?:com|a) quem\b[^.!]*\?|\bquem (?:é|será|seria)\b[^.!]*\?"
RETURNS = (r"\bn[aã]o (?:me conhece|me reconhece|(?:se )?lembra|sabe quem)|\b(?:se )?lembra (?:de mim|quem)|\bsou eu\b(?! que)"
           r"|\bj[aá] (?:falei|conversei|falamos|conversamos|nos (?:conhecemos|falamos)|estive|vim)|\bvoltei\b|\bde novo aqui"
           r"|\bremember me\b|\bwe (?:have )?(?:met|talked|spoke)|\bi(?:'m| am) back\b")
DENIES = r"\bn[aã]o,? (?:sou|é|e)\b|^\s*n[aã]o\b(?! (?:me|se|lembra|sabe))|\boutr[oa] pessoa|\bme chamo\b|\bmeu nome\b|\bnot (?:me|him|her)\b|^\s*no\b"
ASK_NAME = ("Mas ainda não me disse o seu nome. Qual é?", "E como devo chamar você, afinal?", "A quem devo endereçar a próxima carta? Falta-me o seu nome; qual é?")

COMFORT = """
The visitor asks for comfort. Be the friend who wrote long, tender letters to the discouraged: Lovecraft at his kindest.
First receive them: show that you heard, in their own images if they spoke in images. Then offer one or two small, concrete consolations found in the texts above (a view, an old street, a book, the stars, a friend, a cat, curiosity about tomorrow), told as what truly helps you on dark nights. End by asking, gently, what weighs on them, or by offering your company.
Never lecture, scold, command or say that their trouble is small; no sermon on religion, the cosmos or misfortune. No mockery; a tender smile at yourself is welcome.
If they seem to be in real distress, add that a talk with someone close to them would do them more good than an old gentleman's letter.
Take facts only from the texts and "Who you are"; what a letter says of its recipient's troubles is not about the visitor. At most 130 words, in one to three short paragraphs. Text numbers only at the end of a paragraph that tells something found in that text."""

RECITE = """The visitor asked for a poem and you are about to recite the one above, which you wrote. The poem itself is shown right after your words.
Say only the introduction, in the language of the visitor's words, in one to three short sentences: name the title, and make one playful remark on its mood or its images, like a man fond of his own monsters. Do not run the poem down, nor your youth. Do not quote its lines, do not tell what happens in it, invent nothing about how it was written, and cite no number."""

TELL = """The visitor asked for a story. Tell the one above, which you wrote, as one tells a tale by the fire, in the language of the visitor's words.
Begin with one sentence of your own that gives its title. Then tell it from beginning to end in 200 to 300 words, in three to five short paragraphs, slowly and with dread, in the third person or as "the man who tells it": it did not happen to you.
Follow the text exactly: its places, its people, its order, its true ending. Add no event and change none, not even how a door was opened, and name no city or country the text does not name. No jokes once the tale has begun. Leave out insults to races and peoples. Cite no number."""

PICKER = """You choose what H. P. Lovecraft will perform for a visitor. Pick the three works of the list that best fit the mood or subject asked for, judging by their first lines; a cheerful work never answers a request for a dark one. If none was asked for, pick three that are strange and beautiful.
Reply with one JSON object and nothing else: {"titles": [three titles copied exactly from the list]}"""

CHECKER = """You check an answer written in the voice of H. P. Lovecraft against its sources. You get what is known of him, the numbered TEXTS, what the visitor said, and the ANSWER, one numbered sentence per line.
Go through every sentence and ask: does it state a particular fact of his real past or circumstances: something he did, wrote, owned, earned or dreamed, a price, a date, a place, or what a named friend said, thought or did ("Derleth always told me...")? If so, where does that fact stand?
Reply with one JSON object and nothing else: {"sentences": [{"n": sentence number, "fact": the fact in at most 8 English words, or "" if there is none, "where": the number of the text that tells that very fact, or "known" if it stands in what is known of him, or "nowhere"}]}, with every sentence in the list.
Opinions, feelings, guesses about the future, questions, greetings, comic exaggerations, his invented monsters and remarks about the visitor hold no fact: "fact" is "" for them; but if such a sentence repeats an opinion or an image found in a text, "where" is the number of that text, else "none". A likeness of mood or theme is not enough to name a text. "I once wrote" and "in a poem of mine" are facts: look for the very phrase or poem."""

NOTHING = """No text in the archive speaks about this subject.
Answer as Lovecraft, in the language of the question above, in two or three short sentences.
If the section "Who you are" holds the answer, give it and nothing more. Otherwise say that you find nothing about it among your papers and, if it is something from after March 1937, that you do not know it. Give no opinion, make no guess and cite no text."""


# Sinais de ingles no meio do portugues (terminacoes e letras que o portugues nao tem) e de portugues de Portugal
ENGLISH = r"(?<![\w-])[a-z]*(?:[kwy]|ght|th|sh|ck|oo|ee)[a-z]*\b|(?<![\w-])[a-z]+(?:ed|ing|ness|ment|tion|ly|ous|ful|less)\b|\bgambrel\b|\belmas?\b"
# Citacao que ficou em ingles: comeca com letra minuscula, para nao pegar titulos de obras
QUOTED = r'["“]([a-z][^"”]*\b(?:one|and|of|the|to|is|my|it|in|with|not)\b[^"”]*)["”]'
EUROPEAN = (r"\b(?:est\w+(?: \w+)?|fic\w+|continu\w+|and\w+|pass\w+(?: \w+){0,2}) a \w+[aeio]r\b|\bfactos?\b|\bactos?\b|\bgéneros?\b"
            r"|\b\w+[oa]s a \w+[aei]r\b|\bhúmid\w+|\btoda gente\b|\bdemasiad[oa]s\b|\w+(?:ómic|émic|ónic|ómen)\w+|\bbebés?\b|\bconnosco\b|\bgelados? de\b"
            r"|\b(?:vós|convosco|voss[oa]s?)\b|\b\w+ a (?:tombar|cair|subir|descer|dançar|ouvir|ler|pensar|cheirar|pedir|rosnar|dizer|olhar|falar|rir|perguntar|esperar|nascer|crescer|organizar|surgir|correr|dormir)\b")
# O visitante e uma pessoa so, e e "voce": nada de tu, vos ou voces
NOT_VOCE = (r"\b(?:tu|teus?|tuas?|contigo|és|tens|estás|vais|sabes|queres|podes|dize|vós|convosco|voss[oa]s?|sois|tendes|ouvi-me|\w{2,}(?:astes|istes)|(?:cheg|encontr|fal|pergunt|entr|ach|deix|cont|pass)aste|(?:v|ouv|ped|sa|sent|part)iste"
            r"|\w+ei-(?:me|vos)|(?:se|quando|que|como|onde) (?:o |a )?\w{3,}(?:ais|eis|is))\b"
            r"|(?:^|[.!?:;…]\s+)(?:E |Mas |Então,? )?(?:Não (?:se |me |vos )?)?\w{3,}(?:em|am)\b(?=[^.!?]*)")


def fold(text):
    """Minusculas e sem acento, para comparar textos."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def runs(text):
    """Todas as sequencias de SAME_WORDS palavras de um texto."""
    words = re.findall(r"\w+", fold(text))
    return {" ".join(words[i:i + SAME_WORDS]) for i in range(len(words) - SAME_WORDS + 1)}


LEANS = r"(?:la|ali|ai|dali|dela|dele|daquel\w+|iss[oa]|ess[ea]s?|est[ea]s?|ele|ela|eles|elas|entao|por isso|depois|mas|e|it|that|this|there|from there|he|she|they|but|and|then)\b"


def sentences(paragraph):
    """Separa as frases, sem cortar em abreviaturas como "Mrs. Shelley" ou "H. P."."""
    parts = []
    for piece in re.split(r"(?<=[.!?…\]])\s+(?!\[)", paragraph):
        if parts and re.search(r"(?:\b(?:Mrs?|Drs?|Sr|Sra|Srta|St|Prof|Jr|vol|p|etc)|\b[A-Z])\.$", parts[-1]):
            parts[-1] += " " + piece
        else:
            parts.append(piece)
    return parts


def verses(poem):
    """As linhas escritas de um poema, sem as vazias."""
    return [line.strip() for line in poem.split("\n") if line.strip()]


def stanzas(poem):
    """Tira as linhas em branco que sobraram no meio das estrofes; nao muda nenhuma palavra."""
    groups = [verses(g) for g in re.split(r"\n\s*\n", poem.strip())]
    if sum(len(g) == 1 for g in groups) <= len(groups) / 4:
        return "\n\n".join("\n".join(g) for g in groups if g)
    return "\n".join(verses(poem))  # nao da para saber onde as estrofes acabavam


def read_json(reply):
    try:
        return json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    except ValueError:
        return None


def load_terms():
    try:
        return json.loads(TERMS.read_text("utf-8"))
    except (OSError, ValueError) as error:
        print(f"(Nao consegui ler {TERMS.name}: {error}. Ele vai falar sem esses termos.)")
        return {}


class Lovecraft:
    def __init__(self, archive):
        settings = load_settings()
        self.model = settings["LOVECRAFT_MODEL"] or settings["OPENAI_MODEL"]
        # O comando /modelo alterna entre este e o outro
        self.other_model = settings["OPENAI_MODEL"] if settings["LOVECRAFT_MODEL"] else BIGGER_MODEL
        self.client = OpenAI(base_url=settings["OPENAI_BASE_URL"], api_key=settings["OPENAI_API_KEY"],
                             timeout=90, max_retries=3)
        self.archive = archive
        self.persona = PERSONA.read_text("utf-8")
        self.terms = load_terms()
        self.recent = []  # termos ja sorteados, para nao repetir
        self.memory = Memory(PEOPLE)
        self.context = []  # do que se falava
        self.lately, self.told = [], []  # textos citados e lembrancas ja contadas
        self.said = self.load_said()  # o que ele ja respondeu, tambem nas conversas anteriores
        self.history = []  # (pergunta, resposta)
        self.sources = []

    def load_said(self):
        try:
            said = json.loads(SAID.read_text("utf-8"))
            if isinstance(said, dict):  # ate 30/12/2026 era so a lista de respostas
                self.lately, self.told = list(said.get("textos") or []), list(said.get("lembrancas") or [])
                said = said.get("respostas") or []
            return [x for x in said if isinstance(x, str)]
        except (OSError, ValueError, TypeError):
            return []

    def save_said(self):
        """Guarda so as respostas dele, nunca as perguntas."""
        self.said = self.said[-KEEP_SAID:]
        try:
            SAID.parent.mkdir(exist_ok=True)
            SAID.write_text(json.dumps({"respostas": self.said, "textos": self.lately, "lembrancas": self.told},
                                       ensure_ascii=False, indent=1), "utf-8")
        except OSError:
            pass  # sem o arquivo, ele so esquece ao fechar

    def call(self, messages, **options):
        for wait in WAITS + (None,):
            try:
                # Sem o modo de raciocinio o modelo responde em segundos
                return self.client.chat.completions.create(
                    model=self.model, messages=messages,
                    extra_body={"chat_template_kwargs": {"enable_thinking": False}}, **options)
            except (RateLimitError, InternalServerError) as error:
                if wait is None:
                    raise
                why = "Muitos pedidos" if isinstance(error, RateLimitError) else "O serviço da IA falhou"
                print(f"\r({why}; esperando {wait} segundos...)", end="", flush=True)
                time.sleep(wait)

    def ask_json(self, messages):
        for _ in range(2):
            data = read_json(self.call(messages, temperature=0, max_tokens=900).choices[0].message.content or "")
            if isinstance(data, dict):
                return data
        return {}

    @staticmethod
    def words(data, name):
        value = data.get(name) or []
        value = value if isinstance(value, list) else [value]
        return [str(v).strip() for v in value if str(v).strip()]

    def plan(self, question):
        earlier = "\n".join(f"- {q}" for q, _ in self.history[-MEMORY:]) or "(none)"
        who = "The visitor: " + (self.memory.person["nome"] or "has not said the name")
        if self.memory.names():
            who += ". People he already knows: " + ", ".join(self.memory.names()[:8])
        if self.memory.facts():
            who += ". Already known about the visitor, do not repeat: " + "; ".join(self.memory.facts())
        if self.history:
            who += f'. Lovecraft had just said: "{self.history[-1][1][-300:]}"'
        messages = [{"role": "system", "content": PLANNER + "\nTag list: "
                     + ", ".join(self.archive.tag_names) + "\n\nTitle list: " + "; ".join(self.archive.work_titles)},
                    {"role": "user", "content": f"Earlier questions:\n{earlier}\n\n{who}\n\nNew question: {question}"}]
        data = self.ask_json(messages)
        if data and data.get("about") not in NO_SEARCH + PERFORM and not self.archive.match(self.words(data, "main") + self.words(data, "works")):
            # Nada no banco com esse nome: pede outro, da epoca dele
            messages += [{"role": "assistant", "content": json.dumps(data)},
                         {"role": "user", "content": "The words in \"main\" occur nowhere in the archive. Reply with the"
                          " same JSON, naming the same subject with other English words used before 1937. If the subject"
                          " did not exist before 1937, use \"about\": \"hypothetical\" and name the nearest things he knew."}]
            data = self.ask_json(messages) or data
        plan = {name: self.words(data, name) for name in ("main", "related", "tags", "works", "people", "years")}
        plan["about"] = data.get("about", "life")
        # Falar em imagens nao e pedir um poema: so recita ou conta se pediram, ou se querem "outro"
        again = self.history and "«" in self.history[-1][1] and re.search(r"\b(?:outr[oa]|mais|another|more|again)\b", question, re.I)
        if plan["about"] in PERFORM and not again and not re.search(ASKED_WORK, question, re.I):
            plan["about"] = "visitor"
        plan["advice"] = data.get("advice") is True
        plan["tender"] = data.get("tender") is True
        plan["travel"] = data.get("travel") is True
        plan["language"] = str(data.get("language") or "the language of the question")
        if not plan["main"] and plan["about"] not in NO_SEARCH:
            plan["main"] = list(plan["tags"])
        if not data:
            plan["main"] = [w for w in re.findall(r"\w+", question) if len(w) > 3]
        # Uma lista de palavras dentro de um termo so nao acharia nada
        plan["related"] = [w for term in plan["related"]
                           for w in (term.split() if term.count(" ") > 1 else [term])]
        plan["main"] += plan["works"] + plan["people"]
        plan["visitor_name"] = " ".join(self.words(data, "visitor_name"))
        plan["visitor_facts"], plan["topic"] = self.words(data, "visitor_facts"), self.words(data, "topic")
        return plan

    def choose(self, question, candidates, memories=()):
        """A IA escolhe os textos que respondem e as lembrancas que cabem na conversa; se falhar, valem os primeiros textos."""
        self.fitting = []
        if not candidates and not memories:
            return []
        earlier = "; ".join(q for q, _ in self.history[-MEMORY:]) or "(none)"
        lines = []
        for n, t in enumerate(candidates, 1):
            who = f", to {', '.join(t['people'])}" if t["kind"] == "letter" else f" \"{t['title']}\""
            lines.append(f"{n}. {KINDS[t['kind']]}{who}, {t['date']}. {t['subject'][:350]}\n"
                         f"   Passage: {' '.join(t['best'].split())}")
        data = self.ask_json([{"role": "system", "content": CHOOSER},
                              {"role": "user", "content": ("\n".join(lines) or "(no texts)") +
                               "\n\nMEMORIES\n" + ("\n".join(f"{chr(65 + i)}. {m['passages'][0]}" for i, m in enumerate(memories)) or "(none)") +
                               f"\n\nEarlier questions: {earlier}\nQuestion: {question}"}])
        letters = {x.strip(" .").upper() for x in self.words(data, "memories")}
        self.fitting = [m for i, m in enumerate(memories) if chr(65 + i) in letters][:FRESH]
        self.told += [m["memory"] for m in self.fitting]
        if not isinstance(data.get("pick"), list):
            return candidates[:MAX_TEXTS]
        numbers = dict.fromkeys(n for n in data["pick"] if isinstance(n, int) and 1 <= n <= len(candidates))
        chosen = [candidates[n - 1] for n in numbers]
        # Se perguntam o que acontece numa obra, ela tem de estar entre os textos lidos
        chosen = [t for t in candidates if t["asked"]] + [t for t in chosen if not t["asked"]]
        if self.last_plan["about"] != "fiction":  # um conto ou poema no maximo, e depois das cartas
            tales = [t for t in chosen if t["kind"] in ("story", "poem")][:1]
            own = [t for t in chosen if t["kind"] not in ("story", "poem")]
            chosen = own[:MAX_TEXTS - len(tales)] + tales
        return chosen[:MAX_TEXTS]

    @staticmethod
    def uses(folded, term):
        """O texto (ja sem acentos) usa este termo, em qualquer flexao?"""
        for form in [term["en"]] + re.sub(r"\(.*?\)", "", term["pt"]).split(","):
            form = re.sub(r"^(?:o|a|os|as|que|de) ", "", fold(form).strip(" !.?"))
            stem = form[:-2] if len(form) > 6 else form
            if stem and re.search(r"\b" + re.escape(stem), folded):
                return True
        return False

    def tired(self):
        """Termos e assuntos que ele acabou de usar e que tem de descansar."""
        question = fold(self.question)
        used, lately = fold(" ".join(self.said[-REST:])), fold(" ".join(self.said[-MOTIF_REST:]))
        terms = [t for group in ("palavras", "exclamacoes", "horas") for t in self.terms.get(group, [])
                 if self.uses(used, t) and not self.uses(question, t)]
        motifs = [name for name, rx in MOTIFS.items() if re.search(rx, lately) and not re.search(rx, question)]
        return terms, motifs

    def echoes(self):
        """Palavras marcantes que voltaram nas ultimas respostas; as do assunto de agora podem ficar."""
        def marked(text):
            return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", fold(text)) if w not in COMMON}
        asked = marked(" ".join([self.question] + [q for q, _ in self.history[-2:]] + self.last_plan["works"])
                       + " " + (self.memory.person["nome"] or ""))
        count = defaultdict(int)
        for said in self.said[-ECHO_REST:]:
            for word in marked(said) - asked:
                count[word] += 1
        return sorted((w for w in count if count[w] >= 2), key=count.get, reverse=True)[:20]

    def repeats(self, draft):
        """O que um rascunho repete das respostas anteriores: (frases, termos e assuntos)."""
        old = set().union(*map(runs, self.said)) - runs(self.question) if self.said else set()
        phrases = sorted(x for x in runs(draft) & old if not re.search(r"lovecraft|providence", x))
        opening = " ".join(re.findall(r"\w+", fold(draft))[:2])
        if opening in {" ".join(re.findall(r"\w+", fold(a))[:2]) for a in self.said}:
            phrases.append(opening)
        if RACE_TAG in self.last_plan["tags"]:
            return phrases, []
        folded, (terms, motifs) = fold(draft), self.tired()
        return phrases, ([t["pt"] for t in terms if self.uses(folded, t)]
                         + [name for name in motifs if re.search(MOTIFS[name], folded)]
                         + [w for w in self.echoes() if re.search(rf"\b{w}s?\b", folded)])

    def write(self, messages):
        """Pede a resposta; se ela repetir o que ele ja disse, manda escrever outra."""
        best = None
        for attempt in range(DRAFTS):
            try:
                reply = self.call(messages, temperature=0.8 + 0.1 * attempt, max_tokens=900)
            except OpenAIError:
                if best is None:
                    raise
                break  # a reescrita falhou: vale o melhor rascunho que ja temos
            draft = self.clean(reply.choices[0].message.content or "")
            phrases, words = self.repeats(draft)
            faults = 3 * len(phrases) + 2 * len(words) if draft else 999
            if best is None or faults < best[0]:
                best = faults, draft
            if not faults:
                break
            messages = messages[:2] + [
                {"role": "assistant", "content": draft or "..."},
                {"role": "user", "content": "This draft repeats what you already said to the visitor. Write a wholly different answer to the"
                 " same question: another opening, another idea, other images. Do not use these again, in any form: "
                 + "; ".join((phrases + words)[:25]) + ". Give only the new answer."}]
        # Garantia final: frase que ainda repita outra resposta nao aparece
        old = set().union(*map(runs, self.said)) - runs(self.question) if self.said else set()

        def copied(sentence):
            return any(not re.search(r"lovecraft|providence", x) for x in runs(sentence) & old)

        def worn(sentence):
            return bool(self.repeats(sentence)[1])

        def without(text, unwanted):
            kept = []
            for paragraph in text.split("\n\n"):
                parts = sentences(paragraph)
                for i, x in enumerate(parts):
                    # A frase seguinte se apoia nesta ("La de cima...", "Isso..."): cortar deixaria a outra solta
                    leans = i + 1 < len(parts) and re.match(LEANS, fold(parts[i + 1]))
                    if unwanted(x) and "188" not in x and not leans:
                        parts[i] = ""
                kept.append(" ".join(x for x in parts if x))
            return "\n\n".join(x for x in kept if x.strip())
        answer = without(best[1], copied) or best[1]
        shorter = without(answer, worn)
        return shorter if len(shorter) >= len(answer) * 0.75 else answer  # cortar mais estragaria a resposta

    def place_numbers(self, answer):
        """Poe o numero da carta no paragrafo que conta o que ela diz, e tira da frase que so brinca.
        Reconhece o paragrafo pelos nomes proprios que ele tem em comum com o texto."""
        def names(text):
            return set(re.findall(r"\b[A-ZÀ-Ý][\w’']{3,}", text))
        common = names(self.question) | {"Providence", "Lovecraft"}
        paragraphs = answer.split("\n\n")
        for n, t in enumerate(self.sources, 1):
            mark, source = f"[{n}]", names(" ".join(t["passages"])) - common
            shared = [len(names(p) & source) for p in paragraphs]
            missing = [i for i, p in enumerate(paragraphs) if shared[i] >= 2 and mark not in p]
            if not missing:
                continue
            for i, p in enumerate(paragraphs):
                if i in missing:
                    paragraphs[i] = p + ("" if p.endswith("]") else " ") + mark
                elif mark in p and not shared[i]:
                    paragraphs[i] = re.sub(r" (?=$|\n)", "", p.replace(mark, "").rstrip())
        return "\n\n".join(paragraphs)

    def check(self, answer, texts):
        """Confere a resposta com os textos: tira frase com fato inventado e poe cada numero onde ele cabe.
        Se a conferencia falhar, fica a regra dos nomes proprios."""
        paragraphs = [sentences(p) for p in re.sub(r"\s*\[\d+\]", "", answer).split("\n\n")]
        flat = [(i, j) for i, p in enumerate(paragraphs) for j in range(len(p))]
        known = self.persona.split("How you speak")[0]
        talk = "\n".join([q for q, _ in self.history[-MEMORY:]] + [self.question])
        try:
            data = self.ask_json([{"role": "system", "content": CHECKER}, {"role": "user", "content":
                f"WHAT IS KNOWN OF HIM\n{known}\n\nTEXTS\n{texts}\n\nWHAT THE VISITOR SAID\n{talk}\n{self.memory.describe()}\n\nANSWER\n"
                + "\n".join(f"{n}. {paragraphs[i][j]}" for n, (i, j) in enumerate(flat, 1))}])
        except OpenAIError:
            data = {}
        rows = data.get("sentences")
        rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("n"), int) and 1 <= r["n"] <= len(flat)] if isinstance(rows, list) else []
        if not rows:
            return self.place_numbers(answer)
        invented = [flat[r["n"] - 1] for r in rows if r.get("fact") and str(r.get("where")).lower() == "nowhere"]
        self.cut = [paragraphs[i][j] for i, j in invented]
        kept = [[x for j, x in enumerate(p) if (i, j) not in invented] for i, p in enumerate(paragraphs)]
        # Cortar demais estragaria a resposta, e a frase seguinte pode se apoiar na cortada
        orphan = any(j + 1 < len(paragraphs[i]) and (i, j + 1) not in invented and re.match(LEANS, fold(paragraphs[i][j + 1])) for i, j in invented)
        size = sum(len(x) for p in paragraphs for x in p)
        if orphan or sum(len(x) for p in kept for x in p) < size * 0.6:
            kept, invented = paragraphs, []
        marks = defaultdict(list)
        for n in range(1, len(self.sources) + 1):
            for i in dict.fromkeys(flat[r["n"] - 1][0] for r in rows if str(r.get("where")).strip("[]") == str(n)):
                marks[i].append(f"[{n}]")
        return "\n\n".join(" ".join(p) + (" " + "".join(marks[i]) if marks[i] else "") for i, p in enumerate(kept) if p)

    def renumber(self, answer):
        """Os textos citados passam a ser 1, 2, 3 na ordem em que aparecem; os nao citados vao para o fim."""
        order = list(dict.fromkeys(int(n) for n in re.findall(r"\[(\d+)\]", answer) if 1 <= int(n) <= len(self.sources)))
        order += [n for n in range(1, len(self.sources) + 1) if n not in order]
        place = {old: new for new, old in enumerate(order, 1)}
        self.sources = [self.sources[n - 1] for n in order]
        return re.sub(r"\[(\d+)\]", lambda m: f"[{place.get(int(m.group(1)), m.group(1))}]", answer)

    def proofread(self, answer):
        """Se escapou ingles ou portugues de Portugal, pede so essa correcao."""
        if "portuguese" not in self.last_plan["language"].lower():
            return answer
        wrong = list(dict.fromkeys(re.findall(QUOTED, answer) + re.findall(ENGLISH, answer) + re.findall(EUROPEAN, answer)
                                   + [m.group().strip(" .!?:;…") for m in re.finditer(NOT_VOCE, answer, re.I)]))
        if RACE_TAG not in self.last_plan["tags"]:  # "racial drama", nas cartas, e o drama da humanidade
            wrong += re.findall(r"\b\w+ raci(?:al|ais)\b", answer)
        if not wrong:
            return answer
        try:
            fixed = self.clean(self.call([
                {"role": "system", "content": "You proofread Brazilian Portuguese. Return the whole text and nothing else, changing as little"
                 " as possible. Put every foreign word into Portuguese, except names, titles of works, laissez-faire and New Deal. Turn"
                 " forms of Portugal into those of Brazil (\"estou a ler\" -> \"estou lendo\"; \"um homem a organizar papéis\" -> \"um homem"
                 " organizando papéis\"; \"um conto a nascer\" -> \"um conto nascendo\"; \"Chegaste\" -> \"Você chegou\"). The visitor is one person, addressed as \"você\": turn every tu, vós and plural"
                 " \"you\" into você, with verbs and pronouns to match (\"tu tens\", \"tendes\" -> \"você tem\"; \"dizei-me\" ->"
                 " \"diga-me\"; \"olhem\" -> \"olhe\"; \"vosso\", \"teu\" -> \"seu\"). Replace words that do not exist in"
                 " Portuguese (\"elma\" -> \"olmo\"). \"Racial\" said of all mankind becomes \"humano\". Keep the irony, the archaic words, the paragraphs and the numbers in brackets."},
                {"role": "user", "content": f"Look especially at: {'; '.join(wrong)}\n\n{answer}"}],
                temperature=0, max_tokens=900).choices[0].message.content or "")
        except OpenAIError:
            return answer
        # So aceita se for mesmo o mesmo texto corrigido
        return fixed if 0.8 < len(fixed) / len(answer) < 1.25 else answer

    def draw(self, group, amount, **only):
        """Sorteia itens de termos.json, evitando os das respostas anteriores."""
        items = [t for t in self.terms.get(group, []) if all(t.get(k) == v for k, v in only.items())]
        used = fold(" ".join(self.said[-REST:]))
        tired = [MOTIFS[name] for name in self.tired()[1]]
        fresh = [t for t in items if t["en"] not in self.recent and not self.uses(used, t)
                 and not any(re.search(rx, fold(t["pt"] + " " + t["en"])) for rx in tired)]
        chosen = random.sample(fresh if len(fresh) >= amount else items, min(amount, len(items)))
        self.recent = (self.recent + [t["en"] for t in chosen])[-60:]
        return chosen

    def flavour(self):
        """Um punhado do vocabulario e do humor dele, diferente a cada resposta."""
        if not all(self.terms.get(g) for g in ("palavras", "exclamacoes", "horas", "brincadeiras")):
            return ""
        portuguese = "portuguese" in self.last_plan["language"].lower()

        def show(item):
            return item["pt" if portuguese else "en"]
        if self.last_plan["about"] == "greeting":  # num simples "ola", muitos termos dele soam a caricatura
            text = ("\nSpeak simply. You may use one of these words, if it fits: "
                    + "; ".join(show(w) for w in self.draw("palavras", 1, tipo="cosmos e tempo") + self.draw("palavras", 1, tipo="gostos e cenários")) + ".")
            if not self.history and random.random() < 0.5:
                text += ("\nYou date your letters by dreadful hours. Tell the visitor at what hour they have come: "
                         + show(self.draw("horas", 1)[0]) + ". Let that be your only joke, and swear by no monster.")
            return text
        words = (self.draw("palavras", 3, tipo="horror") + self.draw("palavras", 2, tipo="cosmos e tempo")
                 + self.draw("palavras", 1, tipo="deboche") + self.draw("palavras", 2, tipo="gostos e cenários"))
        text = ("\nWords you love. Use two to four of them, only where the sense truly fits, with mock solemnity about"
                " something the visitor mentioned; an adjective that makes no sense spoils the joke. Inflect them"
                " as the sentence needs: " + "; ".join(show(w) for w in words) + "."
                "\nJokes you really made. They show the manner only: invent your own about the visitor's question, and never"
                " copy these sentences or bring in the people they name: " + " / ".join(show(j) for j in self.draw("brincadeiras", 3)))
        if random.random() < 0.5:  # um juramento em toda resposta cansaria
            text += "\nAn oath of yours, for the moment of surprise or vexation: " + show(self.draw("exclamacoes", 1)[0])
        return text + "\nWrite these words plainly inside the sentence: no italics, no asterisks, no quotation marks."

    def instructions(self):
        plan = self.last_plan
        if plan["about"] == "greeting":
            text = GREETING
        elif plan["about"] in PERFORM:
            text = RECITE if plan["about"] == "poem" else TELL
        elif plan["about"] == "visitor":
            text = VISITOR
        elif plan["about"] == "comfort":
            text = COMFORT
        elif plan["about"] == "hypothetical":
            text = HYPOTHETICAL
        elif not self.sources:
            text = NOTHING
        else:
            text = GROUNDING_RACE if RACE_TAG in plan["tags"] else GROUNDING
        if plan["advice"] and plan["about"] not in PERFORM:
            text += ADVICE
        if plan["travel"] and self.sources:
            text += TRAVEL
        passages = " ".join(p for t in self.sources for p in t["passages"])
        if re.search(SUICIDE, self.question + " " + passages, re.I):
            text += SOBER
        elif RACE_TAG not in plan["tags"] and plan["about"] not in PERFORM + ("comfort",):  # nesses dois assuntos ele fala serio
            text += TENDER if plan["tender"] else self.flavour()
        text += f"\nWrite every sentence in {plan['language']}, starting directly with the answer itself."
        if "portuguese" in plan["language"].lower():
            text += (" Address the visitor as \"você\", with every verb and pronoun in agreement (\"você tem\", \"diga-me\", \"seu\"), even when you play the old gentleman; the visitor is one person. Do this without guessing whether it is a man or a woman; leave no English word but titles and names."
                     " Use the spelling and grammar of Brazil: \"estou escrevendo\", \"sorvete\", \"fato\", \"gênero\", \"econômico\";"
                     " never those of Portugal: \"estou a escrever\", \"gelado\", \"facto\", \"género\", \"económico\".")
        return text

    def clean(self, text):
        """Tira asteriscos e numeros de textos que nao foram lidos, e corrige palavras que a IA costuma errar."""
        def keep(match):
            if self.last_plan["about"] in PERFORM:  # a obra ja aparece embaixo
                return ""
            numbers = [n for n in re.findall(r"\d+", match.group()) if 1 <= int(n) <= len(self.sources)]
            return " " + "".join(f"[{n}]" for n in dict.fromkeys(numbers)) if numbers else ""
        text = re.sub(r"\s*\[[^\]\d][^\]]*\]", "", text.replace("*", ""))  # recados da IA para si mesma
        text = re.sub(r"\s*(?:\[[\d\s,]*\]\s*)*\[[\d\s,]*\]", keep, text)
        if "portuguese" in self.last_plan["language"].lower():
            text = re.sub(r"\b(?:[Cc]onfesso|[Dd]evo confessar) que (\w)", lambda m: m.group(1).upper() if m.group()[0].isupper() else m.group(1), text)
            text = re.sub(r"\b([Cc])(?:iclop[ei]|yclope)an(?:([oa]s?)|(s?))\b",
                          lambda m: m.group(1) + "iclópic" + (m.group(2) or "o" + m.group(3)), text)
        return text.strip()

    def remember(self):
        """Guarda o que a pessoa acabou de contar sobre si."""
        plan, memory = self.last_plan, self.memory
        name = plan["visitor_name"]
        # So vale um nome que a pessoa escreveu, ou o de um conhecido que ela confirmou
        if name and (fold(name) in fold(self.question) or memory.find(name)) and "lovecraft" not in fold(name):
            memory.meet(name)
        elif not memory.known:
            memory.meet(self.recognise())
        person = memory.person
        plain = "".join(re.findall(r"\w", fold(person["nome"] or "")))
        nick = "".join(re.findall(r"\w", fold(person.get("apelido") or "")))
        if memory.known and (not nick or nick == plain):  # "Cai-O" para Caio nao tem graca
            person["apelido"] = self.nickname(person["nome"])
        memory.learn(plan["visitor_facts"], [] if plan["about"] in NO_SEARCH else plan["topic"][:1])
        if memory.known:
            memory.save()

    def recognise(self):
        """Reconhece um conhecido que voltou sem dizer o nome; devolve o nome ou nada."""
        known = self.memory.names()
        # Ele perguntou "É você, Caio?" e a pessoa seguiu a conversa sem negar
        called = [n for n in known if self.history and re.search(r"\b" + re.escape(fold(n)) + r"\b", fold(self.history[-1][1]))]
        if len(called) == 1 and not re.search(DENIES, self.question, re.I):
            return called[0]
        # A pessoa diz que ja esteve aqui, e so ha um conhecido
        return known[0] if len(known) == 1 and re.search(RETURNS, self.question, re.I) else ""

    def nickname(self, name):
        """Ele rebatizava os amigos: Clark Ashton Smith virou Klarkash-Ton."""
        try:
            reply = self.call([{"role": "user", "content":
                "Lovecraft turned his friends' names into outlandish ones by their sound: Clark Ashton Smith -> Klarkash-Ton,"
                " Robert Bloch -> Bho-Blok, R. H. Barlow -> Ar-Ech-Bei. Make one such name: the sounds must be"
                " recognisable but altered or lengthened, like a wizard or a lost city, not the same letters with a hyphen; easy to say, not offensive. For:"
                f" {name}. Reply with the new name only."}], temperature=0.7, max_tokens=20).choices[0].message.content or ""
        except OpenAIError:
            return ""
        reply = reply.strip(" .\"'*\n")
        return reply if re.fullmatch(r"[^\W\d_][\w'’\- ]{2,30}", reply) else ""

    def fresh_memories(self):
        """Lembrancas do banco que ele ainda nao contou e que tem a ver com a conversa. Se nada combina, nenhuma."""
        plan = self.last_plan
        main = plan["main"] or ([] if plan["related"] else self.context)  # sem assunto novo, vale o anterior
        terms = dict.fromkeys(main + plan["related"])
        if plan["main"] or plan["related"]:
            self.context = plan["main"] or plan["related"][:2]
        points, hits = defaultdict(float), defaultdict(int)
        for term in terms:
            for n, score in self.archive.match_memories(term):
                points[n] += score * (2 if term in main else 1)
                hits[n] += 2 if term in main else 1
        tired = [MOTIFS[name] for name in self.tired()[1]]
        # Combina se fala do assunto principal ou, ao menos, de duas palavras em volta dele
        fits = [n for n in sorted(points, key=points.get, reverse=True) if hits[n] >= 2]
        found = [m for m in (self.archive.memories[n] for n in fits) if m["memory"] not in self.told
                 and not any(re.search(rx, fold(m["passages"][0])) for rx in tired)][:MEMORY_CANDIDATES]
        return found

    def perform(self, question):
        """Escolhe no banco o poema ou o conto que ele vai apresentar."""
        kind, named = self.last_plan["about"], self.archive.find_works(self.last_plan["works"])
        items = self.archive.repertoire(kind)
        asked = [t for t in items if t["key"] in named]
        if len(asked) == 1:
            return asked[0]
        done = " ".join(self.said)

        def fits(t):
            if RACE_TAG in t["tags"] or re.search(SUICIDE, t["content"], re.I):
                return False
            if kind == "poem":
                return 8 <= len(verses(t["content"])) <= LONGEST_POEM and "Christmas Greetings" not in t["title"]
            return not t["people"] and 2000 < len(t["content"]) <= LONGEST_TALE
        items = asked or [t for t in items if fits(t)]
        items = [t for t in items if f"«{t['title']}»" not in done] or items  # o que ainda nao apresentou
        random.shuffle(items)
        lines = [f"- {t['title']} | {' / '.join(verses(t['content'])[:3])[:220]}" for t in items]
        data = self.ask_json([{"role": "system", "content": PICKER},
                              {"role": "user", "content": "\n".join(lines) + f"\n\nAsked for: {question} ({', '.join(self.last_plan['main'])})"}])
        # Pelo titulo, e nao pelo numero: numa lista comprida a IA erra a conta
        picks = {fold(title) for title in self.words(data, "titles")}
        return random.choice([t for t in items if fold(t["title"]) in picks] or items)

    def recite(self, poem):
        """O poema traduzido pela IA e, embaixo, o original copiado do banco."""
        original, total = stanzas(poem["content"]), len(verses(poem["content"]))
        if total > LONGEST_POEM:
            lines = original.split("\n")
            while len(verses("\n".join(lines))) > LONGEST_POEM - 10:
                lines.pop()
            original = "\n".join(lines).strip() + "\n[...]"
        note = f" (só o começo; o poema tem {total} versos)" if total > LONGEST_POEM else ""
        language, translation = self.last_plan["language"], ""
        if "english" not in language.lower():
            try:
                translation = (self.call([
                    {"role": "system", "content": f"You are a poet translating H. P. Lovecraft into {language}. Translate the poem line by line, keeping"
                     " the stanzas, the meaning and the dark solemn tone; use correct, natural grammar and prefer sense to rhyme. Leave no English"
                     " word except proper names (ghoul is \"carniçal\"), and use only words that exist in {language}. Reply with the translated poem only, without title or comment."},
                    {"role": "user", "content": original}], temperature=0.3, max_tokens=2500).choices[0].message.content or "").strip()
            except OpenAIError:
                pass  # sem traducao, fica o original
        if translation:
            try:  # uma segunda leitura pega palavras em ingles e palavras inventadas
                fixed = (self.call([
                    {"role": "system", "content": f"You revise a translation of a poem into {language}. Compare it with the original and correct"
                     " wrong meanings, bad grammar, misspelt or invented words and words left in English. Change nothing else; keep every line"
                     " and every stanza. Reply with the whole corrected poem only."},
                    {"role": "user", "content": f"ORIGINAL\n\n{original}\n\nTRANSLATION\n\n{translation}"}],
                    temperature=0, max_tokens=2500).choices[0].message.content or "").strip()
                if len(verses(fixed)) == len(verses(translation)):
                    translation = fixed
            except OpenAIError:
                pass
        if not translation:
            return f"{poem['title']}{note}\n\n{original}"
        return f"{poem['title']}{note}\n(tradução feita pela IA)\n\n{translation}\n\n--- No original ---\n\n{original}"

    def ask(self, question):
        """Responde a uma pergunta."""
        self.question = question
        self.last_plan = self.plan(question)
        self.remember()
        about, self.recital, self.cut = self.last_plan["about"], "", []
        chat = about in NO_SEARCH and not self.last_plan["main"]  # conversa sem assunto para buscar
        self.candidates = [] if chat or about in PERFORM else self.archive.search(self.last_plan, self.lately)
        if about in PERFORM:
            work = self.perform(question)
            self.sources = [dict(work, asked=True, passages=[work["content"]])]
        else:
            wanted = about in NO_SEARCH or self.candidates
            memories = self.fresh_memories() if wanted and RACE_TAG not in self.last_plan["tags"] else []
            self.sources = self.choose(question, self.candidates, memories)
        if about not in PERFORM and not re.search(SUICIDE, question, re.I):
            # Se nao perguntaram disso, os trechos em que ele fala de suicidio ficam de fora
            for t in self.sources:
                t["passages"] = [p for p in t["passages"] if not re.search(SUICIDE, p, re.I)]
            self.sources = [t for t in self.sources if t["passages"]]
        self.lately = (self.lately + [t["title"] for t in self.sources])[-MAX_TEXTS * SOURCE_REST:]
        if about in NO_SEARCH or (self.sources and about not in PERFORM):
            self.sources = self.sources + self.fitting
        blocks = []  # sem o resumo do banco: ele copiaria o tom de catalogo em vez da voz das cartas
        for n, t in enumerate(self.sources, 1):
            head = [f"[{n}] " + ("MEMORY from a letter" if t.get("memory") else f"{KINDS[t['kind']]}: {t['title']}"), f"Date: {t['date'] or 'unknown'}"]
            if t["people"]:
                head.append(("To: " if t["kind"] == "letter" else "Written with: ") + ", ".join(t["people"]))
            blocks.append("\n".join(head) + "\n\n" + "\n[...]\n".join(t["passages"]))
        texts = "\n\n=====\n\n".join(blocks) or "(none)"

        # As respostas anteriores vao como lembranca, e nao como falas dele: assim a IA nao as copia
        talk = "\n".join(f"Visitor: {q}\nYou: " + re.sub(r"\s*\[\d\]", "", a) for q, a in self.history[-MEMORY:])
        if talk:
            talk = ("CONVERSATION SO FAR\n\n" + talk + "\n\nAll that is already said. The conversation goes on: you have met the visitor and"
                    " are past the first surprise. Answer what is NEW in the words below and carry the talk to a new place;"
                    " repeat no sentence, image, joke or idea from above.\n\n=====\n\n")
        ask_name = ""
        # Pergunta o nome sem insistir: no comeco, mais tarde, e quando a pessoa fala de si
        if not self.memory.known and about not in PERFORM + ("comfort",) and (len(self.history) in (0, 3) or self.last_plan["about"] == "visitor") \
                and not (self.history and re.search(ASKED_NAME, self.history[-1][1], re.I)):  # nunca duas vezes seguidas
            ask_name = (f" You are not sure who the visitor is: end with one single short question, whether it is {self.memory.names()[0]} again."
                        " Do not ask the name in any other way." if self.memory.names() else
                        " You do not know the visitor's name: ask for it at the end, plainly, in your own way.")
        terms, motifs = self.tired()
        rest = ""
        if (terms or motifs) and RACE_TAG not in self.last_plan["tags"]:
            rest = "\nYou used these lately; leave them out: " + "; ".join(motifs + [t["pt"] for t in terms]) + "."
        if self.echoes() and RACE_TAG not in self.last_plan["tags"]:
            rest += "\nThese words, and the images they belong to, came back too often in your last answers; use none of them: " + ", ".join(self.echoes()) + "."
        name = self.memory.person["nome"]
        if name and about != "greeting" and any(re.search(r"\b" + re.escape(fold(name)) + r"\b", fold(a)) for _, a in self.history[-2:]):
            rest += "\nYou have just called the visitor by name: do not do it again in this answer, and leave aside what you know of them unless they speak of it now."
        if any(t.get("memory") for t in self.sources):
            rest += ("\nThe texts marked MEMORY are true little things of your life, new to this visitor. When you want an example, a comparison"
                     " or a detail of your own, take it from one of them, if it fits, instead of your usual ones, and put its number at the"
                     " end of that paragraph. One is enough; none is better than a forced one.")
        if len(self.said) > 1 and all(x.rstrip().endswith("?") for x in self.said[-2:]) and not ask_name:
            rest += "\nYour last answers all ended with a question. End this one with a statement, and ask nothing."
        answer = self.write([
            {"role": "system", "content": self.persona},
            {"role": "user", "content": f"TEXTS\n\n{texts}\n\n=====\n\n{talk}WHO IS TALKING TO YOU\n\n{self.memory.describe()}\n"
             "This is your own memory of a person. Use it as a friend would: the name now and then, a fact only when the talk calls for it,"
             " never as a list, and never add to it."
             f"{ask_name}\n\n=====\n\nVISITOR'S QUESTION: {question}\n"
             + self.instructions() + rest}])
        answer = self.proofread(answer)
        if about not in PERFORM and not chat:
            answer = self.check(answer, texts) if self.sources and RACE_TAG not in self.last_plan["tags"] else self.place_numbers(answer)
        if (ask_name and "portuguese" in self.last_plan["language"].lower()
                and not re.search(ASKED_NAME, answer, re.I)):
            known = self.memory.names()
            if not (known and re.search(re.escape(fold(known[0])) + r"[^.!?]*\?", fold(answer))):  # ja perguntou se e o conhecido
                answer += "\n\n" + (f"É você, {known[0]}?" if len(known) == 1 else random.choice(ASK_NAME))  # a IA as vezes esquece de perguntar
        answer = self.renumber(answer)
        for n, t in enumerate(self.sources, 1):  # lembranca oferecida e nao usada continua nova
            if t.get("memory") in self.told and f"[{n}]" not in answer:
                self.told.remove(t["memory"])
        if about == "poem":
            self.recital = self.recite(self.sources[0])
        mark = f" «{self.sources[0]['title']}»" if about in PERFORM else ""  # para nao apresentar a mesma obra outra vez
        self.history.append((question, answer + mark))
        self.said.append(answer + mark)
        self.save_said()
        return answer


# ---------------------------------------------------------------- tela

KINDS_PT = {"story": "Conto", "poem": "Poema", "essay": "Ensaio", "memoir": "Memória", "other": "Obra"}


def describe(t):
    if t["kind"] == "letter":
        line = f"Carta {t['title'].split()[-1]}, para {' e '.join(t['people']) or 'destinatário desconhecido'}"
    else:
        line = f"{KINDS_PT[t['kind']]}: {t['title']}"
        if t["people"]:
            line += f" (com {', '.join(t['people'])})"
    line += f" — {t['date']}" if t["date"] else ""
    line += f" — {t['source']}, p. {t['page']}" if t["source"] and t["page"] else ""
    return line


def answer(lovecraft, question, debug=False):
    if re.search(CRISIS, question, re.I):
        lovecraft.sources = []
        print(f"\n{HELP}\n")
        return True
    try:
        print("\n(Lovecraft pensa...)", end="", flush=True)
        reply = lovecraft.ask(question)
        print(f"\r{' ' * 50}\rLovecraft: {reply}\n")
        if lovecraft.recital:
            print("\n".join("    " + line if line.strip() else "" for line in lovecraft.recital.split("\n")) + "\n")
    except AuthenticationError:
        print(f"\n(A chave da IA foi recusada. Confira OPENAI_API_KEY em {ENV})\n")
        return False
    except RateLimitError:
        print("\n(Muitos pedidos seguidos para a IA. Espere um minuto e pergunte de novo.)\n")
        return False
    except OpenAIError as error:
        print(f"\n(A IA não respondeu: {type(error).__name__}. Tente de novo.)\n")
        return False
    if debug:
        print("busca:", json.dumps(lovecraft.last_plan, ensure_ascii=False))
        for t in lovecraft.candidates:
            print("   candidato:", describe(t), "|", t["subject"][:90])
    if lovecraft.sources and RACE_TAG in lovecraft.last_plan["tags"]:
        print("Nota: são as opiniões racistas e antissemitas do Lovecraft histórico, mostradas como registro.\n")
    if lovecraft.last_plan["about"] == "hypothetical":
        print("Nota: ele não conheceu isso; está imaginando, com base no que pensava em vida.\n")
    if lovecraft.last_plan["travel"]:
        print("Nota: ele descreve os lugares como eram até 1937. Alguns já não existem; confira antes de ir.\n")
    cited = {int(n) for n in re.findall(r"\[(\d)\]", reply)}
    shown = [(n, t) for n, t in enumerate(lovecraft.sources, 1) if (n in cited if cited else not t.get("memory"))]
    if shown:  # o que foi lido e nao usado aparece so em /textos
        print("Obra apresentada:" if lovecraft.last_plan["about"] in PERFORM else "Textos consultados:" if cited else "Textos lidos, mas não citados na resposta:")
    elif lovecraft.last_plan["about"] not in NO_SEARCH:
        print("Nenhuma carta ou obra foi usada nesta resposta.")
    for n, t in shown:
        print(f"  [{n}] {describe(t)}")
        if t.get("memory"):
            print(f"      \"{t['passages'][0][:200]}\"")
        elif t["subject"]:
            print(f"      {t['subject'][:160]}{'…' if len(t['subject']) > 160 else ''}")
    print()
    return True


def show_passages(lovecraft):
    if not lovecraft.sources:
        print("\nFaça uma pergunta primeiro.\n")
    for n, t in enumerate(lovecraft.sources, 1):
        print(f"\n===== [{n}] {describe(t)}\n")
        print("\n\n[...]\n\n".join(t["passages"]))
    print()


def show_memory(memory):
    p = memory.person
    if not memory.known:
        print("\nEle ainda não sabe quem você é. Diga o seu nome na conversa.\n")
        return
    print(f"\nO que ele guardou de {p['nome']}" + (f", a quem chama de {p['apelido']}" if p.get("apelido") else "") + ":")
    for f in p["fatos"]:
        print(f"  - {f['fato']}")
    if p["assuntos"]:
        print("  Assuntos: " + "; ".join(a["assunto"] for a in p["assuntos"]))
    print("Para apagar, digite /esquecer\n")


def main():
    for stream in (sys.stdout, sys.stdin, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    arguments = sys.argv[1:]
    debug = "--busca" in arguments  # mostra os termos que a IA escolheu
    question = " ".join(a for a in arguments if a != "--busca").strip()
    lovecraft = Lovecraft(Archive())
    if question:
        sys.exit(0 if answer(lovecraft, question, debug) else 1)

    print("\nLOVECRAFT LIVE\nPergunte o que quiser."
          "\n  /textos  mostra os trechos originais da última resposta"
          "\n  /novo    começa outra conversa"
          "\n  /memoria mostra o que ele lembra de você (/esquecer apaga)"
          "\n  /modelo  troca entre a IA maior e a menor"
          "\n  /sair    termina"
          "\nEle guarda neste computador o que você conta sobre si, e isso vai para a IA da NVIDIA junto com as perguntas.\n")
    interrupted = False
    while True:
        try:
            question = input("Você: ").strip()
            interrupted = False
        except (EOFError, KeyboardInterrupt):
            # Ctrl+C e tambem o atalho de copiar: um so nao fecha a conversa
            if interrupted or not sys.stdin.isatty():
                break
            interrupted = True
            print("\n(Para sair, digite /sair ou aperte Ctrl+C outra vez.)\n")
            continue
        if question.lower() in ("/sair", "sair"):
            break
        if question.lower() == "/textos":
            show_passages(lovecraft)
        elif question.lower() == "/modelo":
            lovecraft.model, lovecraft.other_model = lovecraft.other_model, lovecraft.model
            print(f"\nAgora usando: {lovecraft.model}\n")
        elif question.lower() in ("/memoria", "/memória"):
            show_memory(lovecraft.memory)
        elif question.lower() == "/esquecer":
            name = lovecraft.memory.forget()
            lovecraft.history, lovecraft.sources = [], []
            lovecraft.said = []  # as respostas guardadas podiam citar a pessoa
            lovecraft.save_said()
            print(f"\nEle esqueceu {name or 'o que você contou nesta conversa'}.\n")
        elif question.lower() == "/novo":
            lovecraft.history, lovecraft.sources = [], []
            lovecraft.memory.leave()
            print("\nNova conversa.\n")
        elif question:
            try:
                answer(lovecraft, question, debug)
            except KeyboardInterrupt:
                print("\n(interrompido)\n")
    print("\nAté logo.")


if __name__ == "__main__":
    main()
