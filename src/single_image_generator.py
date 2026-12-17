"""===============================================================================
Module: single_image_generator.py
Description: Generates standalone Instagram image posts (single frame or multi-panel
             stacked layouts) with optimized curiosity pacing and clean visual framing.
==============================================================================="""
from datetime import datetime
import io
from pathlib import Path
import random
from google import genai
from google.genai import types
from PIL import Image
import time

from .prompt_config import (
    IMAGE_MODEL,
    POSE_CONSTRAINT,
    TARGET_HEIGHT,
    TARGET_WIDTH,
    TEXT_MODEL,
    TYPOGRAPHY_CONSTRAINT,
    get_random_theme,
    get_style_and_modifier_for_theme,
    get_subject_and_instructions,
    draw_quote_on_image,
)

def _generate_text_with_retry(
    client: genai.Client, model: str, prompt: str, attempts: int = 3
) -> str:
    """Calls generate_content with retries to guard against empty/None candidate responses."""
    last_finish_reasons = None
    last_error = None

    for attempt in range(1, attempts + 1):
        try:
            response = client.models.generate_content(model=model, contents=prompt)
            text = (response.text or "").strip()
            if text:
                return text
            last_finish_reasons = [
                getattr(c, "finish_reason", None) for c in (response.candidates or [])
            ]
        except Exception as exc:
            last_error = exc

        if attempt < attempts:
            time.sleep(1.5 * attempt)

    raise RuntimeError(
        f"Gemini returned empty text after {attempts} attempts "
        f"(finish_reasons={last_finish_reasons}, last_error={last_error})."
    )
    
def generate_single_image_post(
    theme: str = None, force_panels: int = None
) -> tuple[str, str, str, str, str, str]:
    """Generates an Instagram post image, quote, explanation, hashtags, and music recommendation."""
    client = genai.Client()

    active_theme = theme if theme else get_random_theme()
    num_panels = (
        force_panels
        if force_panels in [1, 2, 3]
        else random.choice([1, 2, 3])
    )
    
    character_desc, subject_instruction = get_subject_and_instructions(active_theme)
    chosen_style, emotional_modifier = get_style_and_modifier_for_theme(active_theme)

    if num_panels == 1:
        text_prompt = (
            f"Write an Instagram post caption package for the theme '{active_theme}'.\n"
            f"1. A single complete, clear, punchy statement or core truth (7-12 words) in sentence case.\n"
            f"2. A concrete, literal visual metaphor scene description (1-2 sentences) that unmistakably "
            f"illustrates the quote using tangible objects, actions, or body language on a clean, "
            f"uncluttered background with generous open space for text.\n"
            f"3. A grounded, clear 2-3 sentence explanation expanding on the quote and why the metaphor matters.\n"
            f"4. 5 relevant Instagram hashtags (always include #thisisdailywhisper).\n"
            f"5. A suggested song title and viral audio genre keyword available on Instagram Audio.\n\n"
            f"Format strictly as:\n"
            f"QUOTE: <your complete quote without quotation marks>\n"
            f"VISUAL: <concrete, literal visual metaphor scene with no text or borders>\n"
            f"EXPLANATION: <your clear explanation>\n"
            f"HASHTAGS: <your hashtags separated by spaces>\n"
            f"MUSIC: <song name - artist name | genre mood>"
        )

        raw_text = _generate_text_with_retry(client, TEXT_MODEL, text_prompt)

        short_sentence = ""
        explanation = ""
        hashtags = "#thisisdailywhisper #inspiration #motivation"
        music_recommendation = ""
        visual_concept = ""

        for line in raw_text.splitlines():
            clean_line = line.replace("*", "").strip()
            if clean_line.startswith("QUOTE:"):
                short_sentence = clean_line.replace("QUOTE:", "", 1).strip().replace('"', "")
            elif clean_line.startswith("EXPLANATION:"):
                explanation = clean_line.replace("EXPLANATION:", "", 1).strip()
            elif clean_line.startswith("HASHTAGS:"):
                hashtags = clean_line.replace("HASHTAGS:", "", 1).strip()
            elif clean_line.startswith("MUSIC:"):
                music_recommendation = clean_line.replace("MUSIC:", "", 1).strip()
            elif clean_line.startswith("VISUAL:"):
                visual_concept = clean_line.replace("VISUAL:", "", 1).strip()

        if not short_sentence:
            short_sentence = raw_text.splitlines()[0].replace('"', "")

        image_prompt = (
            f"{chosen_style}. {visual_concept} "
            f"Subject: {character_desc}, {emotional_modifier}. "
            f"Composition: Full-bleed vertical 1080x1350 scene with generous clean open space "
            f"and no black bars, letterboxes, or dark banners. "
            f"{POSE_CONSTRAINT} {subject_instruction} {TYPOGRAPHY_CONSTRAINT}"
        )

    else:
        format_example = " | ".join([f"<complete panel {i+1}>" for i in range(num_panels)])
        visual_example = " | ".join([f"<clear visual action for panel {i+1}>" for i in range(num_panels)])
        arc_rule = (
            "Panel 1 states a clear situation; Panel 2 shows an obvious, everyday contrast "
            "using the exact same people and setting. Every object in the image must literally "
            "match the words—never show something that contradicts the sentence (for example, "
            "do not show a house structure if the text says nothing was built)."
            if num_panels == 2
            else "Panel 1 sets up a clear situation, Panel 2 shows a concrete shift, and Panel 3 "
            "shows a clear, literal outcome with consistent people and objects."
        )
        text_prompt = (
            f"Write an Instagram multi-panel story post for the theme '{active_theme}'.\n"
            f"1. A {num_panels}-part sequence separated strictly by '|'. Each segment must be 5-7 words, "
            f"simple, direct, and easy to grasp in 1 second with no trailing ellipses. {arc_rule}\n"
            f"2. A {num_panels}-part concrete visual description separated strictly by '|', describing "
            f"simple, literal human actions and everyday objects that match each panel's exact words.\n"
            f"3. A 1-2 sentence clear, grounded explanation tying the full sequence together.\n"
            f"4. 5 relevant, high-engagement Instagram hashtags tailored specifically to '{active_theme}' "
            f"(always include #thisisdailywhisper).\n"
            f"5. A suggested song title and viral audio genre keyword available on Instagram Audio.\n\n"
            f"Format strictly as:\n"
            f"QUOTE: {format_example}\n"
            f"PANEL_VISUALS: {visual_example}\n"
            f"EXPLANATION: <your explanation>\n"
            f"HASHTAGS: <your hashtags separated by spaces>\n"
            f"MUSIC: <song name - artist name | genre mood>"
        )

        raw_text = _generate_text_with_retry(client, TEXT_MODEL, text_prompt)

        quote_raw = ""
        visuals_raw = ""
        explanation = ""
        hashtags = "#thisisdailywhisper #inspiration #motivation"
        music_recommendation = ""

        for line in raw_text.splitlines():
            clean_line = line.replace("*", "").strip()
            if clean_line.startswith("QUOTE:"):
                quote_raw = clean_line.replace("QUOTE:", "", 1).strip().replace('"', "")
            elif clean_line.startswith("PANEL_VISUALS:"):
                visuals_raw = clean_line.replace("PANEL_VISUALS:", "", 1).strip().replace('"', "")
            elif clean_line.startswith("EXPLANATION:"):
                explanation = clean_line.replace("EXPLANATION:", "", 1).strip()
            elif clean_line.startswith("HASHTAGS:"):
                hashtags = clean_line.replace("HASHTAGS:", "", 1).strip()
            elif clean_line.startswith("MUSIC:"):
                music_recommendation = clean_line.replace("MUSIC:", "", 1).strip()

        parts = [p.strip() for p in quote_raw.split("|") if p.strip()]
        visual_parts = [v.strip() for v in visuals_raw.split("|") if v.strip()]

        if len(parts) > num_panels:
            parts = parts[:num_panels]
        elif len(parts) < num_panels:
            raise ValueError(f"Expected {num_panels} parts, got {len(parts)}: {quote_raw!r}")

        if len(visual_parts) < num_panels:
            visual_parts.extend([f"clear visual scene for '{p}'" for p in parts[len(visual_parts):]])
        elif len(visual_parts) > num_panels:
            visual_parts = visual_parts[:num_panels]

        short_sentence = " / ".join(parts)

        panel_descriptions = " - ".join(
            [
                f"Panel {idx} (meaning: '{part}'): {vis}"
                for idx, (part, vis) in enumerate(zip(parts, visual_parts), 1)
            ]
        )

        image_prompt = (
            f"{chosen_style}. {num_panels}-row full-bleed vertically stacked layout on a 1080x1350 canvas "
            f"with no outer black bars, no letterboxes, and no dark text banners. Theme: {active_theme}. "
            f"Subject: {character_desc}, {emotional_modifier}. "
            f"Panels: {panel_descriptions}. "
            f"{POSE_CONSTRAINT} {subject_instruction} {TYPOGRAPHY_CONSTRAINT} "
            f"Use subtle natural row separation without thick black borders."
        )

    response = client.models.generate_content(
        model="gemini-2.5-flash-image",
        contents=image_prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(
                aspect_ratio="4:5",
            ),
        ),
    )

    output_dir = Path("output") / "Single_Image"
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output_path = output_dir / f"single_image_post_{timestamp}.png"

    image_saved = False
    if response.candidates and response.candidates[0].content.parts:
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                raw_image = Image.open(io.BytesIO(part.inline_data.data)).convert("RGB")
                if raw_image.size != (TARGET_WIDTH, TARGET_HEIGHT):
                    raw_image = raw_image.resize(
                        (TARGET_WIDTH, TARGET_HEIGHT), Image.Resampling.LANCZOS
                    )
                raw_image.save(output_path, "PNG")
                image_saved = True
                if image_saved and short_sentence:
                    draw_quote_on_image(
                        image_path=str(output_path),
                        quote=short_sentence,
                        output_path=str(output_path),
                    )
                break

    if not image_saved:
        raise RuntimeError("Gemini failed to return an image in the response.")

    return str(output_path), short_sentence, explanation, hashtags, music_recommendation, image_prompt