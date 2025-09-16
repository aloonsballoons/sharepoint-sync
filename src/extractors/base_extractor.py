"""
Base extractor class providing common functionality for all extractors.
"""

import logging
import time
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from urllib.parse import urlparse

try:
    from ..utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )
except ImportError:
    # Fallback for when running tests or direct execution
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).parent.parent))
    from utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )

logger = logging.getLogger(__name__)

class BaseExtractor(ABC):
    """Base class for all document extractors."""
    
    def __init__(self, access_token: str = None, authenticator=None, rate_limit_delay: float = 0.1):
        """
        Initialize the base extractor.
        
        Args:
            access_token: Microsoft Graph API access token (deprecated, use authenticator)
            authenticator: GraphAuthenticator instance for token management
            rate_limit_delay: Delay between API calls to respect rate limits
        """
        self.authenticator = authenticator
        self.access_token = access_token
        self.rate_limit_delay = rate_limit_delay
        
        # Use token from authenticator if available, otherwise use provided token
        if authenticator:
            current_token = authenticator.get_access_token()
        else:
            current_token = access_token
            
        self.headers = {
            'Authorization': f'Bearer {current_token}',
            'Content-Type': 'application/json'
        }
        self.base_url = 'https://graph.microsoft.com/v1.0'
    
    def _refresh_authorization_header(self) -> bool:
        """
        Refresh the authorization header with a new token.
        
        Returns:
            True if token was refreshed successfully, False otherwise
        """
        if not self.authenticator:
            logger.warning("No authenticator available for token refresh")
            return False
        
        try:
            new_token = self.authenticator.get_access_token(force_refresh=True)
            if new_token:
                self.access_token = new_token
                self.headers['Authorization'] = f'Bearer {new_token}'
                
                # Also update the HTTP client headers if it exists (for SharePoint extractor)
                if hasattr(self, 'http_client') and self.http_client:
                    self.http_client.session.headers.update({
                        'Authorization': f'Bearer {new_token}'
                    })
                    
                logger.info("Authorization header refreshed with new token")
                return True
            else:
                logger.error("Failed to get new access token during refresh")
                return False
        except Exception as e:
            logger.error(f"Error refreshing authorization header: {e}")
            return False
        
    def parse_sharepoint_url(self, site_url: str) -> Dict[str, str]:
        """
        Parse SharePoint URL to extract hostname and site path.
        
        Args:
            site_url: Full SharePoint site URL
            
        Returns:
            Dictionary with 'hostname' and 'site_path' keys
            
        Raises:
            ConfigurationError: If URL format is invalid
        """
        try:
            parsed = urlparse(site_url)
            if not parsed.hostname:
                error_msg = "Invalid SharePoint URL format - no hostname"
                logger.error(error_msg)
                raise ConfigurationError(error_msg)
                
            hostname = parsed.hostname
            site_path = parsed.path.rstrip('/') if parsed.path else ''
            
            # Handle different SharePoint URL patterns
            if not site_path:
                # Root site URL (e.g., https://company.sharepoint.com)
                site_path = ''
            elif site_path.startswith('/sites/') or site_path.startswith('/teams/'):
                # Standard site collection URLs
                pass
            else:
                # For URLs that don't follow standard patterns, treat as root-level site
                # This handles cases like "Knowledge Hub" which might be at root level
                logger.info(f"Non-standard site path detected: {site_path} - treating as root-level site")
            
            return {
                'hostname': hostname,
                'site_path': site_path
            }
            
        except Exception as e:
            logger.error(f"Failed to parse SharePoint URL '{site_url}': {e}")
            raise ConfigurationError(f"Invalid SharePoint URL: {site_url}") from e
    
    def respect_rate_limits(self):
        """Add delay to respect API rate limits."""
        if self.rate_limit_delay > 0:
            time.sleep(self.rate_limit_delay)
    
    def handle_api_error(self, response, operation: str, retry_on_auth_failure: bool = True) -> Optional[Dict[str, Any]]:
        """
        Handle API response errors with logging and token refresh on auth failures.
        
        Args:
            response: requests.Response object
            operation: Description of the operation that failed
            retry_on_auth_failure: Whether to attempt token refresh on 401 errors
            
        Returns:
            None if error occurred, otherwise would return parsed JSON
            For 401 errors with retry enabled, returns 'RETRY_WITH_NEW_TOKEN' to indicate retry needed
        """
        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as e:
                logger.error(f"Invalid JSON response for {operation}: {e}")
                return None
        
        # Log specific error types
        if response.status_code == 401:
            if retry_on_auth_failure and self.authenticator:
                logger.warning(f"Authentication failed for {operation}, attempting token refresh")
                if self._refresh_authorization_header():
                    # Return special value to indicate retry is needed
                    return 'RETRY_WITH_NEW_TOKEN'
                else:
                    error_msg = f"Authentication failed for {operation} and token refresh failed."
                    logger.error(error_msg)
                    raise AuthenticationError(error_msg)
            else:
                error_msg = f"Authentication failed for {operation}. Check access token."
                logger.error(error_msg)
                raise AuthenticationError(error_msg)
        elif response.status_code == 403:
            error_msg = f"Access forbidden for {operation}. Check permissions."
            logger.error(error_msg)
            raise SiteAccessError(error_msg)
        elif response.status_code == 404:
            error_msg = f"Resource not found for {operation}. Check URL/path."
            logger.error(error_msg)
            raise SiteAccessError(error_msg)
        elif response.status_code == 429:
            error_msg = f"Rate limit hit for {operation}. Consider increasing delays."
            logger.warning(error_msg)
            raise RateLimitError(error_msg)
        else:
            error_msg = f"API error for {operation}: {response.status_code} - {response.text}"
            logger.error(error_msg)
            raise SharePointExtractionError(error_msg)
        
        return None
    
    @abstractmethod
    def extract(self, *args, **kwargs) -> Any:
        """Abstract method for extraction - must be implemented by subclasses."""
        pass 