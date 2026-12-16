"""One-turn voice context from explicit user speech; no model-inferred referents."""
import re
from .game_input_policy import normalized,background_allowed
from .intelligence import ship_names

def question_allowed(text,warnings=(),*,assisted=False):
    phrase=normalized(text)
    return bool(re.match(r'^(?:what|which|where|when|why|how|is|are|does|do|can|could|should|would)\s',phrase)) and background_allowed(text,warnings,assisted=assisted)

def reference(kb,previous,current):
    if not question_allowed(previous) or not question_allowed(current):return None
    phrase=normalized(current)
    # Narrowly scoped equipment/specification follow-ups; do not infer new goals.
    if not re.fullmatch(r'(?:what|which) (?:mining head|mining laser|salvage head|shield|shields|weapon|weapons|quantum drive|cooler|power plant) (?:should|can|could) i use',phrase) and not re.fullmatch(r'what (?:is|are) (?:its|that ship.s) (?:cargo capacity|shield health|hull health|speed|fuel capacity|hardpoints|weapons|specifications)',phrase):
        return None
    if ship_names(kb,current,{}):return None
    names=ship_names(kb,previous,{})
    if len(names)!=1:return None
    name=names[0]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .'\-]{0,99}",name):return None
    # Case-variant names in the database are ambiguous even when one matched first.
    with kb.connect() as db:
        variants=db.execute("SELECT DISTINCT name FROM records WHERE records MATCH ? AND category='ships' AND lower(name)=lower(?)",('category : "ships"',name)).fetchall()
    return name if len(variants)==1 else None
