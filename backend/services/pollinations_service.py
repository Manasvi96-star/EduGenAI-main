"""
EduGenAI - Pollinations AI Video & Visual Generation Service

Uses Pollinations authenticated Gen API (gen.pollinations.ai) with your secret key
to generate custom, polished 3D educational visuals. Dynamically styles prompts
based on the educational topic so science, physics, biology, and history all look
accurate and beautiful.
"""

import logging
import os
import re
import urllib.parse
import tempfile
import asyncio
import requests
from typing import Optional

logger = logging.getLogger(__name__)

POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()


def _sanitize_for_prompt(text: str) -> str:
    """Strip non-ASCII characters to ensure clean English prompts for the image model."""
    cleaned = re.sub(r"[^\x00-\x7F]+", " ", str(text or ""))
    cleaned = re.sub(r"[\.,;:!?()\[\]{}_\"'\\/|<>@#$%^&*~`+=]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _build_topic_aware_prompt(clean_text: str, motion_name: str = "", scene_idx: int = 0) -> str:
    """Dynamically craft high-end 3D animated film prompts tailored to the specific educational process step."""
    mn = (motion_name or "").lower().strip()
    lower = clean_text.lower()

    # ── 1. Direct Motion-Name Mapping (Guarantees every stage has a completely distinct visual) ──
    if mn in ("photo_roots", "photo_water", "roots", "water_uptake", "xylem"):
        return (
            f"cinematic 3D animation cross-section of {clean_text}, plant roots deep in rich soil absorbing glowing bioluminescent blue water molecules traveling up the xylem vessels, "
            f"Pixar 3D educational science animation, vibrant water flow, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("photo_stomata", "photo_co2", "stomata", "carbon_dioxide", "guard_cells"):
        return (
            f"cinematic 3D microscopic animation of {clean_text}, green leaf epidermis surface showing open breathing stomata pores taking in glowing carbon dioxide particles from the atmosphere, "
            f"Pixar 3D science animation, vibrant cellular details, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("photo_chloroplast", "chloroplast", "chlorophyll", "thylakoid", "light_reaction"):
        return (
            f"cinematic 3D animation inside a plant cell of {clean_text}, glowing green chloroplast organelle with thylakoid grana discs converting light into sparkling golden ATP chemical energy, "
            f"Pixar 3D animated film aesthetic, vivid microscopic detail, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("photo_oxygen", "oxygen_glucose", "photo_glucose", "oxygen", "release"):
        return (
            f"cinematic 3D animation of {clean_text}, lush green plant leaves releasing sparkling oxygen bubbles floating upward into the clean blue atmosphere with planet Earth in cosmic view, "
            f"Pixar 3D animation aesthetic, life-giving fresh air, vibrant glowing atmosphere, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("photo_equation", "glucose", "nourish", "energy_storage", "sugar"):
        return (
            f"cinematic 3D animation of {clean_text}, glowing golden glucose sugar molecules synthesized and nourishing plant cells for growth, "
            f"Pixar 3D educational animation, sparkling molecular structure, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("plant_sunlight", "photo_sunlight", "sunlight", "light_energy", "photons"):
        return (
            f"cinematic 3D animation clip of {clean_text}, brilliant golden sunlight beams streaming from a glowing radiant sun onto vibrant green plant leaves, "
            f"Pixar 3D animated documentary aesthetic, luminous volumetric light, crystal clear, 8k render, unreal engine 5, zero text, no words, no watermark"
        )

    # ── 2. Physics Motions (Newton's Laws) ──
    if mn in ("physics_inertia", "inertia"):
        return (
            f"cinematic 3D animation of {clean_text}, sleek glowing metallic sphere gliding effortlessly along a frictionless track in zero-gravity space at constant velocity, "
            f"Newton's First Law of Inertia, Pixar 3D physics laboratory visual, dynamic motion, vibrant lighting, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("physics_force_acceleration", "force", "acceleration"):
        return (
            f"cinematic 3D animation of {clean_text}, dynamic mechanical force pushing a mass cart with accelerating velocity energy trails across coordinate track, "
            f"Newton's Second Law F=ma, Pixar 3D physics animation, vivid colors, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("physics_action_reaction", "action_reaction"):
        return (
            f"cinematic 3D animation of {clean_text}, powerful space rocket engine blasting fiery exhaust plumes downward while propelling the rocket upward into space, "
            f"Newton's Third Law of Action and Reaction, equal and opposite forces, Pixar 3D cinematic space visual, 8k render, unreal engine 5, zero text, no words, no watermark"
        )

    # ── 3. DNA Replication Stages ──
    if mn in ("dna_helix", "dna_structure"):
        return (
            f"cinematic 3D animation of {clean_text}, glowing DNA double helix structure with major and minor grooves rotating in bioluminescent cellular nucleoplasm, "
            f"crystal clear nucleotide base pairs A T G C, Pixar 3D scientific visualization, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("dna_unwind", "helicase"):
        return (
            f"cinematic 3D animation of {clean_text}, DNA helicase enzyme binding and unwinding the double helix, unzipping hydrogen bonds into two glowing single strands forming replication bubble, "
            f"Pixar 3D molecular biology visual, vivid cellular details, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("dna_primers", "primase"):
        return (
            f"cinematic 3D animation of {clean_text}, RNA primase enzyme synthesizing complementary RNA primer sequences onto single-strand DNA template, initiating replication fork, "
            f"Pixar 3D science visual, sparkling biochemical synthesis, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("dna_polymerase", "polymerase"):
        return (
            f"cinematic 3D animation of {clean_text}, DNA polymerase enzyme actively adding complementary nucleotides to build the leading strand in 5 to 3 direction with high fidelity, "
            f"Pixar 3D educational science animation, glowing nucleotide bonds, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("dna_fork", "okazaki", "ligase"):
        return (
            f"cinematic 3D animation of {clean_text}, lagging strand replication showing Okazaki fragments joined seamlessly by DNA ligase enzyme at the replication fork, "
            f"Pixar 3D molecular documentary aesthetic, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("dna_daughters", "dna_semi_conservative", "dna_replication"):
        return (
            f"cinematic 3D animation of {clean_text}, two complete identical daughter DNA double helices formed semi-conservatively, ready for cell division and mitosis, "
            f"Pixar 3D animated film aesthetic, life-giving genetics visual, 8k render, unreal engine 5, zero text, no words, no watermark"
        )

    # ── 4. Blockchain & Decentralized Technology Stages ──
    if mn in ("blockchain_network", "p2p_network"):
        return (
            f"cinematic 3D animation of {clean_text}, global decentralized peer-to-peer network with glowing interconnected nodes transmitting cryptographic data pulses across a digital globe, "
            f"Pixar 3D futuristic technology visual, vibrant cyan and gold lighting, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("blockchain_blocks", "crypto_blocks", "hash_chain"):
        return (
            f"cinematic 3D animation of {clean_text}, transparent glowing digital blocks containing transaction records cryptographically chained together with SHA-256 hash links, immutable ledger, "
            f"Pixar 3D cyber visual, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("blockchain_mining", "proof_of_work", "mining"):
        return (
            f"cinematic 3D animation of {clean_text}, proof-of-work cryptocurrency mining visualization, computing nodes solving complex cryptographic mathematical puzzles with shimmering consensus validation, "
            f"Pixar 3D animation aesthetic, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("blockchain_smart_contracts", "smart_contracts"):
        return (
            f"cinematic 3D animation of {clean_text}, self-executing smart contract code glowing like an automated holographic agreement executing conditions instantly across the decentralized network, "
            f"Pixar 3D futuristic tech visual, 8k render, unreal engine 5, zero text, no words, no watermark"
        )

    if mn in ("space", "orbits"):
        return (
            f"breathtaking 3D space animation of {clean_text}, celestial planets orbiting a glowing central sun in deep space, "
            f"cinematic cosmic lighting, Pixar 3D aesthetic, 8k resolution render, zero text, no words, no watermark"
        )
    if mn in ("dna", "genetics"):
        return (
            f"cinematic 3D animation of {clean_text}, glowing DNA double helix unzipping with molecular base pairs in microscopic bioluminescent cell, "
            f"Pixar 3D scientific animation, vibrant colors, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    if mn in ("circuits", "blockchain"):
        return (
            f"cinematic 3D animation of {clean_text}, futuristic glowing holographic data nodes and interconnected digital network, "
            f"Pixar 3D aesthetic, volumetric cyber lighting, 8k render, unreal engine 5, zero text, no words, no watermark"
        )

    # ── 3. Keyword-Based Fallback (Specific concepts checked BEFORE generic sunlight/plant) ──
    if any(k in lower for k in ("root", "roots", "water", "xylem", "soil", "h2o", "ground")):
        return (
            f"cinematic 3D animation cross-section of {clean_text}, plant roots in rich soil absorbing glowing blue water molecules traveling up the stem xylem vessels, "
            f"Pixar 3D educational science animation, vibrant bioluminescent blue water flow, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("stomata", "stoma", "pore", "co2", "carbon dioxide", "guard cell")):
        return (
            f"cinematic 3D microscopic animation of {clean_text}, green leaf surface showing open breathing stomata pore taking in glowing carbon dioxide particles from the air, "
            f"Pixar 3D science animation, vibrant cellular details, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("chloroplast", "chlorophyll", "thylakoid", "calvin", "light-dependent", "plant cell")):
        return (
            f"cinematic 3D animation inside a plant cell of {clean_text}, glowing green chloroplast organelle with thylakoid grana discs converting sunlight into sparkling ATP energy, "
            f"Pixar 3D animated film aesthetic, vivid microscopic detail, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("oxygen", "release", "bubble", "o2", "earth", "atmosphere")):
        return (
            f"cinematic 3D animation of {clean_text}, green plant leaves releasing sparkling oxygen bubbles floating into the blue atmosphere with planet Earth in cosmic view, "
            f"Pixar 3D animation aesthetic, life-giving fresh air, vibrant glowing atmosphere, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("glucose", "sugar", "starch", "nourish", "feed", "food", "energy storage")):
        return (
            f"cinematic 3D animation of {clean_text}, glowing golden glucose sugar molecules synthesized and stored inside plant cells for food and energy, "
            f"Pixar 3D educational animation, sparkling molecular structure, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("sun", "sunlight", "photon", "solar", "light energy")):
        return (
            f"cinematic 3D animation clip of {clean_text}, golden sunlight beams streaming from a glowing sun onto vibrant green plant leaves, "
            f"Pixar 3D animated documentary aesthetic, luminous volumetric light, crystal clear, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("plant", "leaf", "photosynthesis", "botany", "biology")):
        return (
            f"cinematic 3D animation of {clean_text}, flourishing green plant leaves in nature absorbing sunlight and air, "
            f"Pixar 3D animated film style, vibrant natural lighting, 8k render, unreal engine 5, zero text, no words, no watermark"
        )

    # Physics / Mechanics
    elif any(k in lower for k in ("inertia", "first law", "rest", "constant velocity")):
        return (
            f"cinematic 3D animation of {clean_text}, sleek glowing sphere gliding effortlessly along a frictionless track in space at constant velocity, "
            f"Pixar 3D physics laboratory visual, dynamic motion, vibrant lighting, 8k render, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("second law", "f=ma", "force", "acceleration", "mass")):
        return (
            f"cinematic 3D animation of {clean_text}, dynamic force pushing a mass object with glowing acceleration energy trails across a coordinate track, "
            f"Pixar 3D physics animation, vivid colors, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("third law", "action", "reaction", "rocket", "thrust", "propulsion")):
        return (
            f"cinematic 3D animation of {clean_text}, rocket engines blasting powerful fiery exhaust backward and propelling forward, equal and opposite forces, "
            f"Pixar 3D cinematic space visual, dynamic action, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("dna", "gene", "chromosome", "cell", "mitosis", "replication")):
        return (
            f"cinematic 3D animation of {clean_text}, glowing DNA double helix unzipping with molecular base pairs in microscopic bioluminescent cell, "
            f"Pixar 3D scientific animation, vibrant colors, 8k render, unreal engine 5, zero text, no words, no watermark"
        )
    elif any(k in lower for k in ("space", "planet", "solar", "orbit", "galaxy", "moon", "star", "astronomy", "universe", "mars")):
        return (
            f"breathtaking 3D space animation of {clean_text}, celestial planets orbiting a glowing central sun in deep space, "
            f"cinematic cosmic lighting, Pixar 3D aesthetic, 8k resolution render, zero text, no words, no watermark"
        )

    return (
        f"cinematic 3D animation of {clean_text}, clear educational process demonstration, "
        f"Pixar Disney 3D animation aesthetic, vibrant colorful lighting, 8k render, unreal engine 5, zero text, no words, no watermark"
    )


import time

def _fetch_pollinations_media_sync(
    prompt: str,
    output_path: str,
    motion_name: str = "",
    scene_idx: int = 0,
) -> Optional[str]:
    """Generate image using authenticated Pollinations API with clean English prompts and FLUX model."""
    try:
        clean_text = _sanitize_for_prompt(prompt)
        if len(clean_text) < 4:
            clean_text = "educational scientific demonstration 3D concept"

        full_prompt = _build_topic_aware_prompt(clean_text, motion_name=motion_name, scene_idx=scene_idx)
        encoded_prompt = urllib.parse.quote(full_prompt)
        seed = abs(hash(f"{full_prompt}_{scene_idx}_{int(time.time())}")) % 999999

        # Primary: gen.pollinations.ai with FLUX model and auth key
        url = f"https://gen.pollinations.ai/image/{encoded_prompt}?width=854&height=480&nologo=true&model=flux&seed={seed}"
        headers = {}
        if POLLINATIONS_API_KEY:
            headers["Authorization"] = f"Bearer {POLLINATIONS_API_KEY}"

        logger.info("🎨 Requesting Pollinations Gen AI visual: '%s'...", full_prompt[:70])
        resp = requests.get(url, headers=headers, timeout=12)
        if resp.status_code == 200 and len(resp.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(resp.content)
            logger.info("✅ Pollinations AI visual saved: %s (%d bytes)", output_path, len(resp.content))
            return output_path
        else:
            logger.warning("Pollinations primary returned status %d. Trying public fallback...", resp.status_code)
            fallback_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=854&height=480&nologo=true&model=flux&seed={seed}"
            resp2 = requests.get(fallback_url, timeout=8)
            if resp2.status_code == 200 and len(resp2.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(resp2.content)
                logger.info("✅ Pollinations AI fallback visual saved: %s (%d bytes)", output_path, len(resp2.content))
                return output_path
    except Exception as e:
        logger.warning("Pollinations generation error: %s", e)
    return None


async def generate_pollinations_scene_image(
    prompt: str,
    output_path: Optional[str] = None,
    motion_name: str = "",
    scene_idx: int = 0,
) -> Optional[str]:
    """Asynchronously generates an educational visual using Pollinations AI."""
    out = output_path or tempfile.mktemp(suffix=".jpg")
    return await asyncio.to_thread(_fetch_pollinations_media_sync, prompt, out, motion_name, scene_idx)
