import re
from typing import List
from ..models.schemas import EntityExtraction

def extract_entities(text: str) -> EntityExtraction:
    """Extract entities from text using regex patterns."""
    # Simple regex-based extraction for MVP
    # In production, would use spaCy or similar

    # Names: Proper names (Dr. Lee, John Smith, etc.) - exclude common words
    names = re.findall(r'\b(?:Dr\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', text)
    # Filter out common words that might match the pattern
    common_words = {'The', 'This', 'Your', 'Please', 'Call', 'Can', 'Room', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'}
    names = [name for name in names if name not in common_words]

    # Dates: Various date patterns
    date_patterns = [
        r'\b\d{1,2}/\d{1,2}/\d{2,4}\b',  # MM/DD/YYYY
        r'\b\d{1,2}-\d{1,2}-\d{2,4}\b',  # MM-DD-YYYY
        r'\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b',  # Days
        r'\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}\b',  # Month DD
        r'\bnext\s+(?:week|month|year|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b',  # Relative dates
    ]
    dates = []
    for pattern in date_patterns:
        dates.extend(re.findall(pattern, text, re.IGNORECASE))

    # Times: Time patterns
    time_patterns = [
        r'\b\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?\b',  # HH:MM AM/PM
        r'\b\d{1,2}\s*(?:AM|PM|am|pm)\b',  # HH AM/PM
        r'\bnoon\b|\bmidnight\b',  # noon/midnight
    ]
    times = []
    for pattern in time_patterns:
        times.extend(re.findall(pattern, text, re.IGNORECASE))

    # Locations: Common location indicators
    location_patterns = [
        r'\b(?:Room|Suite|Building|Floor|Office)\s+[A-Z0-9]+\b',  # Room 214, Building A
        r'\b(?:front desk|south entrance|north entrance|main entrance)\b',  # Specific locations
    ]
    locations = []
    for pattern in location_patterns:
        locations.extend(re.findall(pattern, text, re.IGNORECASE))

    # Action items: Sentences starting with verbs
    action_patterns = [
        r'\b(?:bring|call|go to|come to|meet|see|visit|pick up|drop off|bring)\b.*?(?:\.|$)',  # Action verbs
    ]
    action_items = []
    for pattern in action_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        action_items.extend([match.strip() for match in matches if match.strip()])

    # Remove duplicates and clean
    names = list(set(names))
    dates = list(set(dates))
    times = list(set(times))
    locations = list(set(locations))
    action_items = list(set(action_items))

    return EntityExtraction(
        names=names,
        dates=dates,
        times=times,
        locations=locations,
        action_items=action_items
    )