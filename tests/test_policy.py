"""Banc de test des motifs de policy.json (secrets et données personnelles/santé). N'appelle jamais Gemini.

Lancer : python tests/test_policy.py   (code retour 1 si un cas échoue)
"""
import json, re, sys
from pathlib import Path

POLICY = json.loads((Path(__file__).resolve().parent.parent / "orchestrator" / "policy.json").read_text(encoding="utf-8"))
PERSONAL = POLICY["personal_patterns"]

# (nom, texte, motifs attendus)
CASES = [
    ("NISS avec ponctuation", "Patient né, NISS 85.07.30-033.61, admis hier", {"niss_belge"}),
    ("NISS compact", "id=85073003361;", {"niss_belge"}),
    ("IBAN belge", "virement vers BE68 5390 0754 7034", {"iban"}),
    ("ressource FHIR Patient", '{"resourceType": "Patient", "id": "p1"}', {"fhir_patient"}),
    ("FHIR Observation", '{"resourceType":"Observation"}', {"fhir_patient"}),
    ("segment HL7 PID", "MSH|^~\\&|LAB\nPID|1||12345^^^HOP||DUPONT^JEAN", {"hl7_v2_pid"}),
    # faux positifs à éviter
    ("code Python ordinaire", "def moyenne(valeurs):\n    return sum(valeurs) / len(valeurs)", set()),
    ("FHIR Bundle sans ressource clinique", '{"resourceType": "Bundle", "type": "collection"}', set()),
    ("id d'exécution orch", "g20261206-170252-6717", set()),
    ("numéro de téléphone", "appelle le 0470 12 34 56", set()),
    ("hash git", "commit b00ebd6f3c2a1e", set()),
]

bad = 0
for name, text, want in CASES:
    got = {k for k, p in PERSONAL.items() if re.search(p, text)}
    bad += got != want
    print(f"{'OK ' if got == want else 'KO '}{name:38} attendu={sorted(want)} obtenu={sorted(got)}")

# Les fichiers sensibles doivent couvrir les exports de santé courants
import fnmatch
files = {"export_patients.csv": True, "obs.fhir.json": True, "bulk.ndjson": True, "scan.dcm": True,
         "adt.hl7": True, "calc.py": False, "README.md": False}
for f, want in files.items():
    got = any(fnmatch.fnmatch(f, p) for p in POLICY["sensitive_files"])
    bad += got != want
    print(f"{'OK ' if got == want else 'KO '}fichier {f:30} sensible attendu={want} obtenu={got}")

print(f"{'ECHECS: ' + str(bad) if bad else 'tous les cas OK'}")
sys.exit(1 if bad else 0)
