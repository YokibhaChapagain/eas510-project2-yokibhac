"""Load the retention playbook and retrieve the plays that fit an account."""
import re
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass(frozen=True)
class Play:
    id: str
    title: str
    profiles: tuple
    text: str  # the full play, as shown to the model


def load_plays(path: Path) -> list:
    """Each '## id: title' section of the playbook is one play."""
    plays = []
    for section in re.split(r"^## ", path.read_text(), flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        play_id, _, title = heading.partition(": ")
        profiles = re.search(r"^Profiles: (.+)$", body, flags=re.MULTILINE).group(1)
        plays.append(Play(play_id.strip(), title.strip(),
                          tuple(p.strip() for p in profiles.split(",")), section.strip()))
    return plays


def account_query(facts: dict) -> str:
    """Describe the account in the playbook's words: its profile and the signals raising risk."""
    reasons = re.sub(r"\([^)]*\)", "", facts["top_reasons"]).replace("_", " ").replace(";", " ")
    account = facts["account"]
    words = [facts["profile"], reasons, f"{account['plan_type']} account"]
    if account["tenure_month"] <= 3:
        words.append("new customer tenure 3 months or less onboarding")
    if account["product_incident"]:
        words.append("product incident")
    return " ".join(words)


def retrieve(plays: list, query: str, k: int) -> list:
    """The k plays most similar to the query (TF-IDF, cosine similarity).

    With nine plays this is closer to a lookup than a search; it keeps the model from
    choosing among plays that have nothing to do with the account.
    """
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([play.text for play in plays])
    similarity = cosine_similarity(vectorizer.transform([query]), matrix)[0]
    ranked = sorted(range(len(plays)), key=lambda i: (-similarity[i], i))
    return [plays[i] for i in ranked[:k]]
