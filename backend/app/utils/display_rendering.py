from typing import Dict, Any

def render_display_output(text: str, tone: Dict[str, Any], speaker: Dict[str, Any], options) -> str:
    """Render the final display output for screen reader/braille display."""
    parts = []

    # Add speaker prefix if enabled and should display
    if options.speaker_enabled and speaker["should_display"] and speaker["display_prefix"]:
        parts.append(speaker["display_prefix"])

    # Add tone prefix if enabled and should display
    if options.tone_enabled and tone["should_display"] and tone["display_prefix"]:
        parts.append(tone["display_prefix"])

    # Add text
    parts.append(text)

    # Join with appropriate separators
    if len(parts) > 1:
        # Speaker and tone: SPEAKER/TONE: text
        return "/".join(parts[:-1]) + ": " + parts[-1]
    else:
        return text