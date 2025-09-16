"""
Unit tests for authentication module.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import requests
from requests.exceptions import RequestException

# Add src to path for imports
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from src.auth.graph_auth import GraphAuthenticator


class TestGraphAuthenticator:
    """Test cases for GraphAuthenticator class."""
    
    def test_init(self):
        """Test GraphAuthenticator initialization."""
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client", 
            client_secret="test_secret"
        )
        
        assert auth.tenant_id == "test_tenant"
        assert auth.client_id == "test_client"
        assert auth.client_secret == "test_secret"
        assert auth.token_url == "https://login.microsoftonline.com/test_tenant/oauth2/v2.0/token"
        assert auth._access_token is None
    
    @patch('requests.post')
    def test_get_access_token_success(self, mock_post, mock_requests_response):
        """Test successful access token retrieval."""
        mock_post.return_value = mock_requests_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        token = auth.get_access_token()
        
        assert token == "test_token"
        assert auth._access_token == "test_token"
        
        # Verify request was made correctly
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[1]['data']['grant_type'] == 'client_credentials'
        assert call_args[1]['data']['client_id'] == 'test_client'
        assert call_args[1]['data']['client_secret'] == 'test_secret'
        assert call_args[1]['data']['scope'] == 'https://graph.microsoft.com/.default'
    
    @patch('requests.post')
    def test_get_access_token_cached(self, mock_post, mock_requests_response):
        """Test that cached token is returned without new request."""
        mock_post.return_value = mock_requests_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        # First call
        token1 = auth.get_access_token()
        # Second call should use cache
        token2 = auth.get_access_token()
        
        assert token1 == token2 == "test_token"
        # Should only make one request
        assert mock_post.call_count == 1
    
    @patch('requests.post')
    def test_get_access_token_force_refresh(self, mock_post, mock_requests_response):
        """Test force refresh of access token."""
        mock_post.return_value = mock_requests_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        # First call
        auth.get_access_token()
        # Force refresh
        auth.get_access_token(force_refresh=True)
        
        # Should make two requests
        assert mock_post.call_count == 2
    
    @patch('requests.post')
    def test_get_access_token_no_token_in_response(self, mock_post):
        """Test handling when no access token in response."""
        mock_response = Mock()
        mock_response.json.return_value = {'error': 'invalid_client'}
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        token = auth.get_access_token()
        
        assert token is None
        assert auth._access_token is None
    
    @patch('requests.post')
    def test_get_access_token_request_exception(self, mock_post):
        """Test handling of request exceptions."""
        mock_post.side_effect = RequestException("Network error")
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        token = auth.get_access_token()
        
        assert token is None
        assert auth._access_token is None
    
    @patch('requests.post')
    def test_get_access_token_http_error(self, mock_post):
        """Test handling of HTTP errors."""
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")
        mock_response.text = "Invalid credentials"
        mock_post.return_value = mock_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        token = auth.get_access_token()
        
        assert token is None
        assert auth._access_token is None
    
    def test_get_authorization_url(self):
        """Test authorization URL generation."""
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        url = auth.get_authorization_url(
            redirect_uri="https://app.com/callback",
            scopes=["https://graph.microsoft.com/User.Read"]
        )
        
        assert "login.microsoftonline.com/test_tenant/oauth2/v2.0/authorize" in url
        assert "client_id=test_client" in url
        assert "response_type=code" in url
        assert "redirect_uri=https%3A%2F%2Fapp.com%2Fcallback" in url
        assert "scope=https%3A%2F%2Fgraph.microsoft.com%2FUser.Read" in url
    
    @patch('requests.get')
    def test_test_authentication_success(self, mock_get):
        """Test successful authentication test."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        # Mock the get_access_token method
        with patch.object(auth, 'get_access_token', return_value="test_token"):
            result = auth.test_authentication()
        
        assert result is True
        mock_get.assert_called_once_with(
            'https://graph.microsoft.com/v1.0/$metadata',
            headers={
                'Authorization': 'Bearer test_token',
                'Content-Type': 'application/json'
            },
            timeout=30
        )
    
    @patch('requests.get')
    def test_test_authentication_failure(self, mock_get):
        """Test authentication test failure."""
        mock_response = Mock()
        mock_response.status_code = 401
        mock_get.return_value = mock_response
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        with patch.object(auth, 'get_access_token', return_value="test_token"):
            result = auth.test_authentication()
        
        assert result is False
    
    @patch('requests.get')
    def test_test_authentication_no_token(self, mock_get):
        """Test authentication test when no token available."""
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        with patch.object(auth, 'get_access_token', return_value=None):
            result = auth.test_authentication()
        
        assert result is False
        mock_get.assert_not_called()
    
    @patch('requests.get')
    def test_test_authentication_exception(self, mock_get):
        """Test authentication test with exception."""
        mock_get.side_effect = Exception("Network error")
        
        auth = GraphAuthenticator(
            tenant_id="test_tenant",
            client_id="test_client",
            client_secret="test_secret"
        )
        
        with patch.object(auth, 'get_access_token', return_value="test_token"):
            result = auth.test_authentication()
        
        assert result is False
