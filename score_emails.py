import os
import json
import time
import pandas as pd
import requests

API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
MODEL = "claude-haiku-4-5"
URL = "https://api.anthropic.com/v1/messages"

SYSTEM = (
    "Tu es analyste forensique pour une juge d'instruction. On te donne un email "
    "saisi dans une banque où 3 complices ont détourné 4,8 M€ via des comptes offshore "
    "Pégase (Îles Caïmans, code pays ISO : KY), Cerbère (Panama, PA), Hermès (Îles "
    "Vierges britanniques, VG), et où l'auditeur Marc Lefèvre a été empoisonné à la "
    "digoxine. Attention : KY est le code pays, pas un acronyme métier. Classe "
    "chaque email selon sa charge incriminante. "
    "Réponds en JSON strict, aucun texte avant ou après. "
    "Clés attendues : "
    '{"score": <int 0-10, 0=anodin, 10=preuve décisive>, '
    '"categorie": "<neutre|logistique|audit_legitime|compromettant|preuve_critique>", '
    '"motif": "<en 12 mots max : pourquoi>"}'
)

def score_email(subject: str, body: str) -> dict:
    prompt = f"Sujet : {subject}\n\nCorps :\n{body}"
    for attempt in range(3):
        try:
            r = requests.post(URL, headers={
                "x-api-key": API_KEY,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }, json={
                "model": MODEL,
                "max_tokens": 150,
                "system": SYSTEM,
                "messages": [{"role": "user", "content": prompt}],
            }, timeout=30)
            if r.status_code == 429:
                time.sleep(2 + attempt)
                continue
            r.raise_for_status()
            txt = r.json()["content"][0]["text"].strip()
            if txt.startswith("```"):
                txt = txt.strip("`").split("\n", 1)[-1].rsplit("```", 1)[0]
            d = json.loads(txt)
            return {
                "score": int(d.get("score", 0)),
                "categorie": str(d.get("categorie", "neutre")),
                "motif": str(d.get("motif", ""))[:140],
            }
        except Exception as e:
            if attempt == 2:
                return {"score": -1, "categorie": "erreur", "motif": str(e)[:140]}
            time.sleep(1)

def main():
    if not API_KEY:
        raise SystemExit("ANTHROPIC_API_KEY manquante dans l'environnement")
    df = pd.read_csv("emails.csv")
    out_path = "emails_scored.csv"
    if os.path.exists(out_path):
        done = pd.read_csv(out_path)
        done_ids = set(done["id_email"].tolist())
    else:
        done = pd.DataFrame()
        done_ids = set()
    todo = df[~df["id_email"].isin(done_ids)].reset_index(drop=True)
    print(f"À traiter : {len(todo)} / {len(df)}")
    rows = [] if done.empty else done.to_dict("records")
    for i, row in todo.iterrows():
        s = score_email(str(row["sujet"]), str(row["corps"]))
        rows.append({
            "id_email": row["id_email"],
            "expediteur_id": row["expediteur_id"],
            "destinataire_id": row["destinataire_id"],
            "sujet": row["sujet"],
            **s,
        })
        if (i + 1) % 25 == 0:
            pd.DataFrame(rows).to_csv(out_path, index=False)
            print(f"  {i+1}/{len(todo)} sauvegardé")
    pd.DataFrame(rows).to_csv(out_path, index=False)
    print("Terminé. Fichier :", out_path)

if __name__ == "__main__":
    main()
