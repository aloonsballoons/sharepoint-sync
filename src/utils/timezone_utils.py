#!/usr/bin/env python3
"""
Timezone utilities for the SharePoint sync system.
Provides consistent AEST timezone handling across all components.
"""

from datetime import datetime, timezone, timedelta

# AEST timezone (UTC+10, no daylight saving adjustment for simplicity)
# Note: This is a fixed offset and doesn't account for daylight saving time
# If you need to handle daylight saving time, consider using pytz or zoneinfo
AEST = timezone(timedelta(hours=10))


def get_aest_now():
    """
    Get current time in AEST timezone.
    
    Returns:
        datetime: Current time in AEST timezone
    """
    return datetime.now(AEST)


def parse_sharepoint_timestamp(timestamp_str: str) -> datetime:
    """
    Parse a SharePoint timestamp (UTC) and convert to AEST.
    
    Args:
        timestamp_str: SharePoint timestamp string (e.g., "2024-01-15T10:30:00Z")
        
    Returns:
        datetime: Timestamp converted to AEST timezone
    """
    # Parse UTC timestamp and convert to AEST
    utc_dt = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
    return utc_dt.astimezone(AEST)


def format_for_graph_api(aest_dt: datetime) -> str:
    """
    Format an AEST datetime for Microsoft Graph API (requires UTC).
    
    Args:
        aest_dt: Datetime in AEST timezone
        
    Returns:
        str: ISO format string in UTC with 'Z' suffix for Graph API
    """
    utc_dt = aest_dt.astimezone(timezone.utc)
    return utc_dt.isoformat().replace('+00:00', 'Z')


def get_aest_timestamp_for_deletion() -> datetime:
    """
    Get current AEST timestamp for document deletion events.
    
    Returns:
        datetime: Current time in AEST for deletion timestamps
    """
    return get_aest_now()


def get_aest_expiration_time(days_ahead: int = 30) -> datetime:
    """
    Get AEST timestamp for subscription expiration.
    
    Args:
        days_ahead: Number of days to add to current time
        
    Returns:
        datetime: Expiration time in AEST timezone
    """
    return get_aest_now() + timedelta(days=days_ahead)


def format_for_database(aest_dt: datetime) -> str:
    """
    Format an AEST datetime for database storage (space-separated format).
    
    Args:
        aest_dt: Datetime in AEST timezone
        
    Returns:
        str: Database format string "YYYY-MM-DD HH:MM:SS"
    """
    return aest_dt.replace(tzinfo=None).replace(microsecond=0).strftime('%Y-%m-%d %H:%M:%S')


def get_aest_now_for_database() -> str:
    """
    Get current AEST time formatted for database storage.
    
    Returns:
        str: Current time in database format "YYYY-MM-DD HH:MM:SS"
    """
    return format_for_database(get_aest_now())


def convert_sharepoint_to_database_format(sharepoint_timestamp: str) -> str:
    """
    Convert SharePoint UTC timestamp to database format (AEST).
    
    Args:
        sharepoint_timestamp: SharePoint timestamp string (e.g., "2024-01-15T10:30:00Z")
        
    Returns:
        str: Database format string "YYYY-MM-DD HH:MM:SS" in AEST
    """
    aest_dt = parse_sharepoint_timestamp(sharepoint_timestamp)
    return format_for_database(aest_dt)


def ensure_database_format(timestamp) -> str:
    """
    Ensure a timestamp is in database format, converting if necessary.
    
    Args:
        timestamp: Can be string, datetime, or None
        
    Returns:
        str: Database format string "YYYY-MM-DD HH:MM:SS" in AEST
    """
    if timestamp is None:
        return get_aest_now_for_database()
    
    if isinstance(timestamp, str):
        # Check if already in database format
        if ' ' in timestamp and 'T' not in timestamp and '+' not in timestamp:
            return timestamp
        
        # Check if it's a SharePoint timestamp
        if 'T' in timestamp or timestamp.endswith('Z'):
            return convert_sharepoint_to_database_format(timestamp)
        
        # Try to parse as datetime and convert
        try:
            parsed_dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            if parsed_dt.tzinfo is None:
                # Assume UTC if no timezone
                parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
            return format_for_database(parsed_dt.astimezone(AEST))
        except ValueError:
            # Fallback to current time
            return get_aest_now_for_database()
    
    elif isinstance(timestamp, datetime):
        # Convert datetime to database format
        if timestamp.tzinfo is None:
            # Assume UTC if no timezone
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return format_for_database(timestamp.astimezone(AEST))
    
    else:
        # Fallback to current time
        return get_aest_now_for_database()
