"""
Microsoft Graph API authentication handler.
"""

import requests
import logging
from typing import Optional
from urllib.parse import urlencode
from datetime import datetime, timedelta
import time

logger = logging.getLogger(__name__)

class GraphAuthenticator:
    """Handles authentication with Microsoft Graph API using client credentials flow."""
    
    def __init__(self, tenant_id: str, client_id: str, client_secret: str):
        """
        Initialize the authenticator.
        
        Args:
            tenant_id: Azure tenant ID
            client_id: Azure application client ID  
            client_secret: Azure application client secret
        """
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
        self._access_token = None
        self._token_expires_at = None
        
    def get_access_token(self, force_refresh: bool = False) -> Optional[str]:
        """
        Get access token using client credentials flow.
        
        Args:
            force_refresh: Force getting a new token even if one exists
            
        Returns:
            Access token string or None if authentication failed
        """
        # Check if we have a valid token that hasn't expired
        if (self._access_token and not force_refresh and 
            self._token_expires_at and datetime.now() < self._token_expires_at):
            return self._access_token
            
        logger.info("Requesting new access token from Microsoft Graph")
        
        data = {
            'grant_type': 'client_credentials',
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'scope': 'https://graph.microsoft.com/.default'
        }
        
        try:
            response = requests.post(self.token_url, data=data)
            response.raise_for_status()
            
            token_data = response.json()
            self._access_token = token_data.get('access_token')
            expires_in = token_data.get('expires_in', 3600)  # Default to 1 hour
            
            if self._access_token:
                # Set expiration time with 5-minute buffer to avoid edge cases
                self._token_expires_at = datetime.now() + timedelta(seconds=expires_in - 300)
                logger.info(f"Successfully obtained access token, expires at {self._token_expires_at}")
                return self._access_token
            else:
                logger.error("Access token not found in response")
                return None
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get access token: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting access token: {e}")
            return None
    
    def is_token_expired(self) -> bool:
        """
        Check if the current token is expired or about to expire.
        
        Returns:
            True if token is expired or expires within 5 minutes
        """
        if not self._access_token or not self._token_expires_at:
            return True
        
        return datetime.now() >= self._token_expires_at
    
    def refresh_token_if_needed(self) -> Optional[str]:
        """
        Refresh the token if it's expired or about to expire.
        
        Returns:
            Access token string or None if refresh failed
        """
        if self.is_token_expired():
            return self.get_access_token(force_refresh=True)
        return self._access_token
    
    def get_authorization_url(self, redirect_uri: str, scopes: list) -> str:
        """
        Generate authorization URL for interactive flow (if needed for future use).
        
        Args:
            redirect_uri: The redirect URI registered with the app
            scopes: List of required scopes
            
        Returns:
            Authorization URL string
        """
        params = {
            'client_id': self.client_id,
            'response_type': 'code',
            'redirect_uri': redirect_uri,
            'scope': ' '.join(scopes),
            'response_mode': 'query'
        }
        
        auth_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/authorize"
        return f"{auth_url}?{urlencode(params)}"
    
    def test_authentication(self) -> bool:
        """
        Test if authentication is working by making a simple Graph API call.
        
        Returns:
            True if authentication is successful, False otherwise
        """
        token = self.get_access_token()
        if not token:
            return False
            
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
        
        try:
            # Test with a simple call to get the service root
            response = requests.get(
                'https://graph.microsoft.com/v1.0/$metadata',
                headers=headers,
                timeout=30
            )
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Authentication test failed: {e}")
            return False 