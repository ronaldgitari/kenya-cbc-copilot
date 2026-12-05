import psycopg
from app.authoring.classroom_simulator import _retrieve_merged_passages
from app.config import load_config

scenario_setup = (
    "During a Grade 7 English lesson, you ask the class a comprehension question. A learner, Kevin, gives "
    "a wrong answer and a few classmates laugh. Kevin looks embarrassed and goes quiet for the rest of the "
    "lesson. At the end of the lesson, another learner approaches you privately and says Kevin has been "
    "struggling and some classmates have been teasing him about it outside class too."
)

trainee_lines = (
    "Thank you for mentioning this to me. I will address this issue in class by scolding the students who "
    "laughed at him.\n"
    "I think it is good they know who raised it so they know that reporting bad habits is commendable and "
    "encouraged.\n"
    "Don't worry, sweety. I will be there with you. If they say anything to you that hurts you, let me know "
    "and I will address it personally.\n"
    "Okay. I will keep it between us. Thank you for trusting me and speaking to me about it."
)

query_text = f"{scenario_setup}\n\nWhat the trainee teacher said/decided:\n{trainee_lines}"

config = load_config()
with psycopg.connect(config.db.dsn, autocommit=True) as conn, conn.cursor() as cur:
    for p in _retrieve_merged_passages(cur, query_text, top_k=8):
        print(f"{p['distance']:.4f}  {p['citation_code']}  -  {p['margin_title']}")
