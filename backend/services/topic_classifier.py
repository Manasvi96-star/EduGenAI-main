"""
EduGenAI - Smart Topic Classifier

Categorizes any educational topic into a video format:

  ANIMATED    -> Full biological / process animation (blockchain, photosynthesis, solar system, DNA, physics)
  DOCUMENTARY -> Educational slide with text + authentic photo (history, biography, geography)
  SCIENCE     -> Generic science (chemistry equations, physics formulas)

Used at the very start of generate_video() to decide the rendering strategy.
"""

from __future__ import annotations

import logging
import re
from typing import Literal

logger = logging.getLogger(__name__)

TopicCategory = Literal["ANIMATED", "DOCUMENTARY", "SCIENCE"]

_ANIMATED_KEYWORDS = {
    "photosynthesis", "chlorophyll", "chloroplast", "stomata", "xylem", "phloem",
    "plant", "plants", "leaf", "leaves", "roots", "seed", "germination", "botany",
    "algae", "moss", "fern", "tree", "flower", "pollination",
    "chemical reaction", "molecule", "atom", "compound", "periodic table",
    "acid", "base", "oxidation", "reduction", "electrolysis", "titration",
    "covalent", "ionic", "combustion", "respiration", "fermentation",
    "newton", "force", "momentum", "velocity", "acceleration", "projectile",
    "wave", "frequency", "wavelength", "electromagnetic", "refraction", "diffraction",
    "thermodynamics", "entropy", "heat", "conduction", "convection", "radiation",
    "nuclear", "radioactive", "quantum", "relativity", "electricity", "circuit",
    "dna", "rna", "gene", "genetics", "chromosome", "mitosis", "meiosis",
    "cell", "cells", "nucleus", "membrane", "protein", "transcription", "translation",
    "evolution", "mutation", "heredity",
    "solar", "planet", "orbit", "moon", "sun", "galaxy", "universe",
    "asteroid", "comet", "black hole", "nebula", "star", "constellation",
    "big bang", "telescope", "gravity", "space", "atmosphere",
    "volcano", "earthquake", "tectonic", "erosion", "weather", "climate",
    "water cycle", "carbon cycle", "nitrogen cycle", "food chain", "ecosystem",
    "water", "rain", "evaporation", "condensation",
    "blockchain", "bitcoin", "ethereum", "crypto", "cryptocurrency",
    "distributed ledger", "smart contract", "web3", "mining", "consensus",
    "algorithm", "sorting", "fibonacci", "neural", "machine learning",
}

_DOCUMENTARY_KEYWORDS = {
    "history", "ancient", "medieval", "empire", "civilization", "dynasty",
    "war", "battle", "revolution", "independence", "partition", "treaty",
    "colonialism", "imperialism", "renaissance", "industrial revolution",
    "biography", "leader", "king", "queen", "president", "prime minister",
    "emperor", "ruler", "founder",
    "shivaji", "maharaj", "mughal", "tipu", "sultan", "ashoka", "akbar", "gandhi",
    "nehru", "ambedkar", "bose", "rani", "chandragupta", "maratha", "rajput",
    "napoleon", "caesar", "cleopatra", "churchill", "washington", "lincoln",
    "geography", "country", "continent", "capital", "map", "river", "mountain",
    "himalaya", "amazon", "nile", "sahara",
    "culture", "heritage", "monument", "temple", "palace", "fort", "architecture",
    "religion", "festival", "tradition", "mythology", "folklore",
    "economy", "government", "democracy", "constitution", "law", "rights",
}


def _has_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    """Check if any keyword is in text as a whole word or phrase."""
    for kw in keywords:
        if " " in kw or "-" in kw:
            if kw in text:
                return True
        else:
            if re.search(r"\b" + re.escape(kw) + r"\b", text):
                return True
    return False


def classify_topic(topic: str) -> dict:
    """Classify any educational topic and return rendering strategy."""
    text = topic.lower().strip()
    words = set(re.findall(r"[a-z0-9_]+", text))

    doc_matches = _DOCUMENTARY_KEYWORDS & words
    doc_phrase_match = any(phrase in text for phrase in (
        "world war", "civil war", "cold war", "life of", "the story of",
        "biography of", "history of", "map of", "culture of",
    ))

    if doc_matches or doc_phrase_match:
        logger.info("DOCUMENTARY topic: %s", topic)
        return {
            "category": "DOCUMENTARY",
            "motion": "documentary",
            "animation_style": "Educational Slide with Authentic Photo",
            "use_images": True,
            "equation": None,
        }

    # ── Blockchain / Crypto / Web3 ──
    if _has_keyword(text, (
        "blockchain", "bitcoin", "ethereum", "crypto", "cryptocurrency",
        "smart contract", "smart contracts", "distributed ledger", "web3",
        "mining", "consensus", "decentralized", "proof of work", "proof of stake",
        "nft", "tokenomics", "hash function", "sha-256", "cryptographic",
    )):
        return {
            "category": "ANIMATED",
            "motion": "blockchain",
            "animation_style": "Decentralized Blockchain & Distributed Network Animation",
            "use_images": False,
            "equation": "SHA-256(Block Data + Nonce) < Target Hash",
        }

    # ── Astronomy / Space ──
    if _has_keyword(text, (
        "solar system", "planet", "galaxy", "black hole", "orbit", "nebula",
        "comet", "asteroid", "telescope", "star", "universe", "big bang",
        "space exploration", "cosmos", "astronomy",
    )):
        return {
            "category": "ANIMATED",
            "motion": "space",
            "animation_style": "Cinematic Space & Orbital Animation",
            "use_images": False,
            "equation": "F = G * m1 * m2 / r^2  (Newton's Gravitation)",
        }

    # ── Photosynthesis / Botany ──
    if _has_keyword(text, (
        "photosynthesis", "chlorophyll", "chloroplast", "plant", "plants",
        "leaf", "leaves", "stomata", "botany", "algae", "food chain",
    )):
        return {
            "category": "ANIMATED",
            "motion": "photosynthesis",
            "animation_style": "Biological Process Animation (Sunlight + CO2 + O2)",
            "use_images": False,
            "equation": "6CO2 + 6H2O + Sunlight -> C6H12O6 + 6O2",
        }

    # ── Water Cycle / Earth Science ──
    if _has_keyword(text, (
        "water cycle", "water", "rain", "evaporation", "condensation",
        "precipitation", "weather", "climate", "hydrological",
    )):
        return {
            "category": "ANIMATED",
            "motion": "photosynthesis",
            "animation_style": "Earth Science & Water Cycle Animation",
            "use_images": False,
            "equation": "Evaporation -> Condensation -> Precipitation  (Water Cycle)",
        }

    # ── Cell Biology / DNA / Genetics ──
    if _has_keyword(text, (
        "dna", "rna", "gene", "genetics", "chromosome", "mitosis",
        "meiosis", "cell", "heredity", "evolution", "mutation", "protein",
    )):
        return {
            "category": "ANIMATED",
            "motion": "dna",
            "animation_style": "DNA Double Helix & Cell Biology Animation",
            "use_images": False,
            "equation": "DNA -> mRNA -> Protein  (Central Dogma)",
        }

    # ── Human Anatomy ──
    if _has_keyword(text, (
        "heart", "blood", "circulatory", "digestive", "respiratory",
        "nervous system", "brain", "kidney", "lungs", "anatomy", "organ",
        "muscle", "bone", "skeleton",
    )):
        return {
            "category": "ANIMATED",
            "motion": "dna",
            "animation_style": "Human Anatomy Animation",
            "use_images": False,
            "equation": None,
        }

    # ── Chemistry ──
    if _has_keyword(text, (
        "periodic table", "element", "chemical reaction", "acid", "base",
        "molecule", "atom", "compound", "oxidation", "combustion", "titration", "chemistry",
    )):
        return {
            "category": "ANIMATED",
            "motion": "photosynthesis",
            "animation_style": "Chemistry & Molecular Reaction Animation",
            "use_images": False,
            "equation": None,
        }

    # ── Physics / Mechanics / Motion ──
    if _has_keyword(text, (
        "newton", "inertia", "force", "momentum", "velocity", "acceleration", "friction",
        "mechanics", "motion", "gravity", "kinematics", "dynamics", "action reaction",
        "law of motion", "laws of motion",
    )):
        return {
            "category": "ANIMATED",
            "motion": "physics",
            "animation_style": "Physics & Mechanics Dynamic Animation",
            "use_images": False,
            "equation": "F = m * a  (Newton's Second Law)",
        }

    # ── Physics / General / Mathematics ──
    if _has_keyword(text, (
        "quantum", "relativity", "wave", "electricity", "circuit", "thermodynamics",
        "optics", "physics", "mathematics", "calculus", "algebra",
    )):
        return {
            "category": "ANIMATED",
            "motion": "space",
            "animation_style": "Physics & Mathematics Animation",
            "use_images": False,
            "equation": None,
        }

    # ── Volcano / Earthquake / Earth ──
    if _has_keyword(text, (
        "volcano", "earthquake", "tectonic", "erosion", "ecosystem",
        "food chain", "nitrogen cycle", "carbon cycle",
    )):
        return {
            "category": "ANIMATED",
            "motion": "photosynthesis",
            "animation_style": "Earth Science Animation",
            "use_images": False,
            "equation": None,
        }

    # ── Computer Science / AI / Circuits ──
    if _has_keyword(text, (
        "algorithm", "neural network", "machine learning", "deep learning", "ai",
        "computer science", "programming", "data structure", "sorting", "cpu", "chip", "circuits",
    )):
        return {
            "category": "ANIMATED",
            "motion": "circuits",
            "animation_style": "Computer Science & Neural Circuits Diagram",
            "use_images": False,
            "equation": None,
        }

    # ── General ANIMATED keyword match ──
    anim_matches = _ANIMATED_KEYWORDS & words
    if anim_matches:
        logger.info("ANIMATED (Science) topic: %s", topic)
        return {
            "category": "ANIMATED",
            "motion": "photosynthesis",
            "animation_style": "Scientific Process Animation",
            "use_images": False,
            "equation": None,
        }

    # ── Default: DOCUMENTARY ──
    logger.info("DOCUMENTARY (default) topic: %s", topic)
    return {
        "category": "DOCUMENTARY",
        "motion": "documentary",
        "animation_style": "Educational Slide with Authentic Photo",
        "use_images": True,
        "equation": None,
    }


def get_scene_motion(scene: dict, topic_category: str, topic_motion: str, scene_idx: int = 0, total_scenes: int = 1) -> str:
    """
    Get the visual_animation motion string for a single scene.
    DOCUMENTARY topics always use 'documentary'.
    ANIMATED topics route by scene content to ensure every scene has a unique, focused visual.
    """
    if topic_category == "DOCUMENTARY":
        return "documentary"

    text = " ".join(
        str(scene.get(k, ""))
        for k in ("title", "narration", "visual_description", "visual_prompt")
    ).lower()

    # ── Blockchain Stage Routing ──
    if topic_motion in ("blockchain", "blockchain_network", "crypto", "bitcoin", "ethereum", "web3", "ledger"):
        # 1. Mining & Proof of Work / Consensus
        if _has_keyword(text, ("mine", "mining", "proof of work", "pow", "pos", "consensus", "validator", "nonce", "target", "solve", "reward")):
            return "blockchain_mining"
        # 2. Smart Contracts & Decentralized Execution
        elif _has_keyword(text, ("contract", "smart contract", "smart contracts", "code", "execute", "condition", "dapp", "ethereum", "agreement", "solidity")):
            return "blockchain_smart_contracts"
        # 3. Distributed P2P Network / Nodes / Introduction / Bank comparison
        elif _has_keyword(text, ("p2p", "peer", "node", "nodes", "decentralized", "distributed", "network", "bank", "centralized", "trustless", "intermediary", "middleman", "introduction", "overview")):
            return "blockchain_network"
        # 4. Blocks & Cryptographic Hash Chain
        elif _has_keyword(text, ("block", "blocks", "hash", "hashes", "sha-256", "sha256", "cryptography", "chain", "immutable", "tamper")):
            return "blockchain_blocks"

        # Fallback progression by scene index to guarantee every scene looks unique
        cycle = ["blockchain_network", "blockchain_blocks", "blockchain_mining", "blockchain_smart_contracts"]
        return cycle[scene_idx % len(cycle)]

    # ── Physics / Newton's Laws Stage Routing ──
    if topic_motion in ("physics", "newton", "force", "momentum", "mechanics") or any(k in text for k in ("newton", "inertia", "velocity", "acceleration", "force")):
        cycle = [
            "physics_inertia",
            "physics_inertia",
            "physics_force_acceleration",
            "physics_action_reaction",
            "physics_force_acceleration",
            "physics_action_reaction",
        ]
        if any(k in text for k in ("third law", "action", "reaction", "rocket", "recoil")):
            return "physics_action_reaction"
        if any(k in text for k in ("second law", "f=ma", "f = m", "acceleration")):
            return "physics_force_acceleration"
        if any(k in text for k in ("first law", "inertia")):
            return "physics_inertia"
        return cycle[scene_idx % len(cycle)]

    # ── Biology / Photosynthesis Stage Routing ──
    if topic_motion in ("photosynthesis", "photo_sunlight", "botany", "plant"):
        # The pedagogical order of photosynthesis for animated video scenes:
        #   Scene 1 → Sunlight / Photons Absorption
        #   Scene 2 → Roots absorbing Water (H2O) & Xylem transport
        #   Scene 3 → Stomata pore opening & CO2 gas intake
        #   Scene 4 → Chloroplast thylakoids converting energy
        #   Scene 5 → Oxygen (O2) release & Glucose (C6H12O6) storage
        #   Final   → Chemical equation / summary

        # Scene 0: Always the Sunlight hook
        if scene_idx == 0:
            return "plant_sunlight"

        # Final scene or explicit equation/summary scene
        if scene_idx >= total_scenes - 1 and total_scenes >= 4:
            return "photo_equation"

        if any(k in text for k in ("equation", "summary", "formula", "chemical formula", "chemical reaction", "reaction formula", "recap")):
            return "photo_equation"

        # Middle scene routing by specific concept keywords
        if any(k in text for k in ("root", "roots", "water", "h2o", "soil", "xylem", "absorb water", "ground", "stem")):
            return "photo_roots"

        if any(k in text for k in ("stomata", "stoma", "pore", "pores", "underside", "guard cell", "co2", "carbon dioxide", "intake")):
            return "photo_stomata"

        if any(k in text for k in ("chloroplast", "chlorophyll", "thylakoid", "grana", "calvin", "chemical conversion", "inside the leaf")):
            return "photo_chloroplast"

        if any(k in text for k in ("oxygen", "glucose", "sugar", "o2", "c6h12o6", "release", "emit", "stored", "produce oxygen", "output")):
            return "photo_oxygen"

        if any(k in text for k in ("sunlight", "photon", "photons", "solar energy", "absorb sunlight")):
            return "plant_sunlight"

        # Priority 4: Index-based strict cycle ensures no two adjacent scenes look the same
        cycle = ["plant_sunlight", "photo_roots", "photo_stomata", "photo_chloroplast", "photo_oxygen", "photo_equation"]
        return cycle[scene_idx % len(cycle)]

    # ── DNA Replication Stage Routing ──
    if topic_motion == "dna" or any(k in text for k in ("dna", "gene", "chromosome", "replication", "polymerase", "helicase")):
        cycle = ["dna_helix", "dna_unwind", "dna_primers", "dna_polymerase", "dna_fork", "dna_daughters"]
        if any(k in text for k in ("unwind", "helicase", "unzip", "origin", "fork")) and "okazaki" not in text:
            return "dna_unwind"
        if any(k in text for k in ("primer", "primase", "rna primer")):
            return "dna_primers"
        if any(k in text for k in ("polymerase", "nucleotide", "base pair", "complementary")):
            return "dna_polymerase"
        if any(k in text for k in ("okazaki", "lagging", "leading")):
            return "dna_fork"
        if any(k in text for k in ("daughter", "semi-conservative", "two copies", "identical")):
            return "dna_daughters"
        return cycle[scene_idx % len(cycle)]

    # ── Astronomy / Space ──
    if any(k in text for k in ("space", "planet", "orbit", "galaxy", "star", "moon", "solar")):
        return "space"

    # ── Computer Science / Circuits ──
    if any(k in text for k in ("circuit", "cpu", "chip", "neural", "binary", "logic", "code")):
        return "circuits"

    return topic_motion
