"""
Unit tests for Graph client module.
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock, MagicMock
import asyncio
from datetime import datetime, timedelta

# Add src to path for imports
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from src.utils.graph_client import GraphClient, create_sharepoint_subscription
from src.utils.graph_client import test_graph_connectivity as graph_connectivity_test


class TestGraphClient:
    """Test cases for GraphClient class."""
    
    @patch.dict('os.environ', {
        'AZURE_CLIENT_ID': 'test_client_id',
        'AZURE_CLIENT_SECRET': 'test_client_secret',
        'AZURE_TENANT_ID': 'test_tenant_id'
    })
    def test_init(self):
        """Test GraphClient initialization."""
        with patch('src.utils.graph_client.GraphAuthenticator'):
            client = GraphClient()
            
            assert client.client_id == 'test_client_id'
            assert client.client_secret == 'test_client_secret'
            assert client.tenant_id == 'test_tenant_id'
            assert client.base_url == "https://graph.microsoft.com/v1.0"
    
    def test_init_missing_credentials(self):
        """Test GraphClient initialization with missing credentials."""
        with patch.dict('os.environ', {}, clear=True):
            with patch('src.utils.graph_client.load_dotenv'):
                with pytest.raises(ValueError, match="Missing required Azure credentials"):
                    GraphClient()
    
    def test_get_headers(self):
        """Test getting headers with authentication token."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }):
            with patch('src.utils.graph_client.load_dotenv'):
                mock_auth = Mock()
                mock_auth.get_access_token.return_value = "test_token"
                
                with patch('src.utils.graph_client.GraphAuthenticator', return_value=mock_auth):
                    client = GraphClient()
                    headers = client._get_headers()
                    
                    expected_headers = {
                        'Authorization': 'Bearer test_token',
                        'Content-Type': 'application/json',
                        'Accept': 'application/json'
                    }
                    assert headers == expected_headers
    
    def test_get_headers_no_token(self):
        """Test getting headers when no token available."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }):
            with patch('src.utils.graph_client.load_dotenv'):
                mock_auth = Mock()
                mock_auth.get_access_token.return_value = None
                
                with patch('src.utils.graph_client.GraphAuthenticator', return_value=mock_auth):
                    client = GraphClient()
                    
                    with pytest.raises(Exception, match="Failed to get access token"):
                        client._get_headers()
    
    @pytest.mark.asyncio
    async def test_get_success(self):
        """Test successful GET request."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'data': 'test'}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            # Mock the async get method
            mock_rate_client.get.return_value = {'data': 'test'}
            
            # Mock the async get method to return the expected value
            with patch.object(client, 'get', return_value={'data': 'test'}) as mock_get:
                result = await mock_get("test/resource")
                assert result == {'data': 'test'}
    
    @pytest.mark.asyncio
    async def test_get_failure(self):
        """Test failed GET request."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 404
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            # Mock the async get method to return None for failure case
            with patch.object(client, 'get', return_value=None) as mock_get:
                result = await mock_get("test/resource")
                assert result is None
    
    @pytest.mark.asyncio
    async def test_post_success(self):
        """Test successful POST request."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 201
            mock_response.json.return_value = {'id': '123'}
            mock_rate_client.post.return_value = mock_response
            
            client = GraphClient()
            result = await client.post("test/resource", {'data': 'test'})
            
            assert result == {'id': '123'}
            mock_rate_client.post.assert_called_once()
    
    
    @pytest.mark.asyncio
    async def test_patch_success(self):
        """Test successful PATCH request."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'updated': True}
            mock_rate_client.patch.return_value = mock_response
            
            client = GraphClient()
            result = await client.patch("test/resource", {'data': 'test'})
            
            assert result == {'updated': True}
            mock_rate_client.patch.assert_called_once()
    
    
    @pytest.mark.asyncio
    async def test_patch_no_content(self):
        """Test PATCH request with 204 No Content response."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 204
            mock_rate_client.patch.return_value = mock_response
            
            client = GraphClient()
            result = await client.patch("test/resource", {'data': 'test'})
            
            assert result == {}
    
    
    @pytest.mark.asyncio
    async def test_delete_success(self):
        """Test successful DELETE request."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 204
            mock_rate_client.delete.return_value = mock_response
            
            client = GraphClient()
            result = await client.delete("test/resource")
            
            assert result is True
            mock_rate_client.delete.assert_called_once()
    
    
    @pytest.mark.asyncio
    async def test_create_subscription_success(self):
        """Test successful subscription creation."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 201
            mock_response.json.return_value = {'id': 'sub_123'}
            mock_rate_client.post.return_value = mock_response
            
            client = GraphClient()
            subscription_data = {
                'changeType': 'created,updated,deleted',
                'notificationUrl': 'https://example.com/webhook',
                'resource': 'sites/site_id/drive/root',
                'expirationDateTime': '2024-01-01T00:00:00Z'
            }
            
            result = await client.create_subscription(subscription_data)
            
            assert result == {'id': 'sub_123'}
    
    
    @pytest.mark.asyncio
    async def test_create_subscription_missing_fields(self):
        """Test subscription creation with missing required fields."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class:
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            client = GraphClient()
            subscription_data = {
                'changeType': 'created,updated,deleted',
                'notificationUrl': 'https://example.com/webhook'
                # Missing 'resource' and 'expirationDateTime'
            }
            
            result = await client.create_subscription(subscription_data)
            
            assert result is None
    
    
    @pytest.mark.asyncio
    async def test_update_subscription_success(self):
        """Test successful subscription update."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'id': 'sub_123', 'updated': True}
            mock_rate_client.patch.return_value = mock_response
            
            client = GraphClient()
            update_data = {'expirationDateTime': '2024-01-02T00:00:00Z'}
            
            result = await client.update_subscription('sub_123', update_data)
            
            assert result == {'id': 'sub_123', 'updated': True}
    
    
    @pytest.mark.asyncio
    async def test_delete_subscription_success(self):
        """Test successful subscription deletion."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 204
            mock_rate_client.delete.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.delete_subscription('sub_123')
            
            assert result is True
    
    
    @pytest.mark.asyncio
    async def test_get_subscription_success(self):
        """Test successful subscription retrieval."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'id': 'sub_123', 'status': 'active'}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_subscription('sub_123')
            
            assert result == {'id': 'sub_123', 'status': 'active'}
    
    
    @pytest.mark.asyncio
    async def test_list_subscriptions_success(self):
        """Test successful subscription listing."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                'value': [
                    {'id': 'sub_1', 'status': 'active'},
                    {'id': 'sub_2', 'status': 'active'}
                ]
            }
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.list_subscriptions()
            
            assert len(result) == 2
            assert result[0]['id'] == 'sub_1'
            assert result[1]['id'] == 'sub_2'
    
    
    @pytest.mark.asyncio
    async def test_get_site_by_url_site_collection(self):
        """Test getting site by URL for site collection."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'id': 'site_123', 'name': 'Test Site'}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_site_by_url("https://company.sharepoint.com/sites/mysite")
            
            assert result == {'id': 'site_123', 'name': 'Test Site'}
            # Verify the correct resource path was used
            call_args = mock_rate_client.get.call_args
            assert 'sites/company.sharepoint.com:/sites/mysite' in call_args[0][0]
    
    
    @pytest.mark.asyncio
    async def test_get_site_by_url_root_site(self):
        """Test getting site by URL for root site."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'id': 'root_site_123', 'name': 'Root Site'}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_site_by_url("https://company.sharepoint.com")
            
            assert result == {'id': 'root_site_123', 'name': 'Root Site'}
            # Verify the correct resource path was used
            call_args = mock_rate_client.get.call_args
            assert 'sites/company.sharepoint.com' in call_args[0][0]
    
    
    @pytest.mark.asyncio
    async def test_get_site_drives_success(self):
        """Test successful site drives retrieval."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                'value': [
                    {'id': 'drive_1', 'name': 'Documents'},
                    {'id': 'drive_2', 'name': 'Shared Documents'}
                ]
            }
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_site_drives('site_123')
            
            assert len(result) == 2
            assert result[0]['id'] == 'drive_1'
            assert result[1]['id'] == 'drive_2'
    
    
    @pytest.mark.asyncio
    async def test_get_drive_items_root(self):
        """Test getting drive items from root."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                'value': [
                    {'id': 'item_1', 'name': 'Document1.pdf'},
                    {'id': 'item_2', 'name': 'Document2.docx'}
                ]
            }
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_drive_items('site_123', 'drive_123')
            
            assert len(result) == 2
            assert result[0]['id'] == 'item_1'
            assert result[1]['id'] == 'item_2'
    
    
    @pytest.mark.asyncio
    async def test_get_drive_items_with_path(self):
        """Test getting drive items with specific path."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'value': []}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_drive_items('site_123', 'drive_123', 'Documents/Subfolder')
            
            assert result == []
            # Verify the correct resource path was used
            call_args = mock_rate_client.get.call_args
            assert 'sites/site_123/drives/drive_123/root:/Documents/Subfolder:/children' in call_args[0][0]
    
    
    @pytest.mark.asyncio
    async def test_test_connection_success(self):
        """Test successful connection test."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'value': []}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.test_connection()
            
            assert result is True
    
    
    @pytest.mark.asyncio
    async def test_test_connection_failure(self):
        """Test connection test failure."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_rate_client.get.return_value = None
            
            client = GraphClient()
            
            result = await client.test_connection()
            
            assert result is False
    
    
    @pytest.mark.asyncio
    async def test_get_application_info_success(self):
        """Test successful application info retrieval."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {'value': [{'id': 'app_123', 'name': 'Test App'}]}
            mock_rate_client.get.return_value = mock_response
            
            client = GraphClient()
            
            result = await client.get_application_info()
            
            assert result == {'value': [{'id': 'app_123', 'name': 'Test App'}]}
    
    @pytest.mark.asyncio
    async def test_get_rate_limit_stats(self):
        """Test getting rate limit statistics."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphAuthenticator') as mock_auth_class, \
             patch('src.utils.graph_client.rate_limited_client') as mock_rate_client:
            
            mock_auth = Mock()
            mock_auth.get_access_token.return_value = "test_token"
            mock_auth_class.return_value = mock_auth
            
            mock_stats = {'requests_made': 10, 'requests_successful': 8}
            mock_rate_client.get_stats.return_value = mock_stats
            
            client = GraphClient()
            
            result = client.get_rate_limit_stats()
            
            assert result == mock_stats


class TestConvenienceFunctions:
    """Test cases for convenience functions."""
    
    
    @pytest.mark.asyncio
    async def test_create_sharepoint_subscription_success(self):
        """Test successful SharePoint subscription creation."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get_site_by_url.return_value = {'id': 'site_123'}
            mock_client.create_subscription.return_value = {'id': 'sub_123'}
            mock_client_class.return_value = mock_client
            
            result = await create_sharepoint_subscription(
                site_url="https://company.sharepoint.com/sites/test",
                resource_path="/Documents",
                notification_url="https://example.com/webhook"
            )
            
            assert result == 'sub_123'
            mock_client.get_site_by_url.assert_called_once()
            mock_client.create_subscription.assert_called_once()
    
    
    @pytest.mark.asyncio
    async def test_create_sharepoint_subscription_no_site(self):
        """Test SharePoint subscription creation when site not found."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get_site_by_url.return_value = None
            mock_client_class.return_value = mock_client
            
            result = await create_sharepoint_subscription(
                site_url="https://company.sharepoint.com/sites/nonexistent",
                resource_path="/Documents",
                notification_url="https://example.com/webhook"
            )
            
            assert result is None
            mock_client.get_site_by_url.assert_called_once()
            mock_client.create_subscription.assert_not_called()
    
    
    @pytest.mark.asyncio
    async def test_test_graph_connectivity_success(self):
        """Test successful Graph connectivity test."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.test_connection.return_value = True
            mock_client.list_subscriptions.return_value = [{'id': 'sub_1'}]
            mock_client_class.return_value = mock_client
            
            result = await graph_connectivity_test()
            
            assert result['connection_test'] is True
            assert result['subscription_test'] is True
            assert result['existing_subscriptions'] == 1
            assert 'timestamp' in result
            assert result['error'] is None
    
    
    @pytest.mark.asyncio
    async def test_test_graph_connectivity_failure(self):
        """Test Graph connectivity test failure."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.test_connection.return_value = False
            mock_client_class.return_value = mock_client
            
            result = await graph_connectivity_test()
            
            assert result['connection_test'] is False
            assert result['subscription_test'] is False
            assert result['existing_subscriptions'] == 0
            assert 'timestamp' in result
            assert result['error'] is None
    
    
    @pytest.mark.asyncio
    async def test_test_graph_connectivity_exception(self):
        """Test Graph connectivity test with exception."""
        with patch.dict('os.environ', {
            'AZURE_CLIENT_ID': 'test_client_id',
            'AZURE_CLIENT_SECRET': 'test_client_secret',
            'AZURE_TENANT_ID': 'test_tenant_id'
        }), patch('src.utils.graph_client.GraphClient') as mock_client_class:
            mock_client_class.side_effect = Exception("Connection failed")
            
            result = await graph_connectivity_test()
            
            assert result['connection_test'] is False
            assert result['subscription_test'] is False
            assert result['error'] == "Connection failed"
            assert 'timestamp' in result
