"""Custom exceptions for SharePoint extraction pipeline."""

class SharePointExtractionError(Exception):
    """Base exception for SharePoint extraction errors."""
    pass

class AuthenticationError(SharePointExtractionError):
    """Raised when authentication fails."""
    pass

class SiteAccessError(SharePointExtractionError):
    """Raised when site access is denied."""
    pass

class ContentExtractionError(SharePointExtractionError):
    """Raised when content extraction fails."""
    pass

class ConfigurationError(SharePointExtractionError):
    """Raised when configuration is invalid."""
    pass

class RateLimitError(SharePointExtractionError):
    """Raised when API rate limits are exceeded."""
    pass

class OCRError(SharePointExtractionError):
    """Base exception for OCR-related errors."""
    pass

class OCRConfigurationError(OCRError):
    """Raised when OCR configuration is invalid."""
    pass

class OCRExtractionError(OCRError):
    """Raised when OCR text extraction fails."""
    pass