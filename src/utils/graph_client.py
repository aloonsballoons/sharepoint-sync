"""
Microsoft Graph API client with webhook subscription support.

This module provides a comprehensive Graph client for SharePoint operations
including webhook subscription management for real-time notifications.
"""

import json
import requests
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
import sys
from pathlib import Path

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from auth.graph_auth import GraphAuthenticator
from .rate_limiter import graph_client as rate_limited_client

logger = logging.getLogger(__name__)

class GraphClient:
    """Microsoft Graph API client with webhook subscription support."""
    
    def __init__(self):
        """Initialize Graph client with authentication."""
        load_dotenv()
        
        self.client_id = os.getenv('AZURE_CLIENT_ID')
        self.client_secret = os.getenv('AZURE_CLIENT_SECRET')
        self.tenant_id = os.getenv('AZURE_TENANT_ID')
        
        if not all([self.client_id, self.client_secret, self.tenant_id]):
            error_msg = "Missing required Azure credentials in environment variables"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # Initialize authenticator
        self.auth = GraphAuthenticator(
            tenant_id=self.tenant_id,
            client_id=self.client_id,
            client_secret=self.client_secret
        )
        
        self.base_url = "https://graph.microsoft.com/v1.0"
        
        logger.info("Graph client initialized")
    
    def _get_headers(self) -> Dict[str, str]:
        """Get headers with authentication token."""
        token = self.auth.get_access_token()
        if not token:
            error_msg = "Failed to get access token"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        return {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
    
    async def get(self, resource: str, params: Optional[Dict] = None) -> Optional[Dict]:
        """
        Make rate-limited GET request to Graph API.
        
        Args:
            resource: Graph API resource path
            params: Query parameters
            
        Returns:
            Response data or None if failed
        """
        try:
            url = f"{self.base_url}/{resource}"
            headers = self._get_headers()
            
            response = rate_limited_client.get(url, headers=headers, params=params, timeout=30)
            
            if response and response.status_code == 200:
                return response.json()
            elif response:
                logger.warning(f"Graph API GET {resource} returned {response.status_code}")
                return None
            else:
                logger.error(f"Graph API GET {resource} failed (no response)")
                return None
            
        except Exception as e:
            logger.error(f"Unexpected error in GET {resource}: {e}")
            return None
    
    async def post(self, resource: str, data: Dict) -> Optional[Dict]:
        """
        Make rate-limited POST request to Graph API.
        
        Args:
            resource: Graph API resource path
            data: Request body data
            
        Returns:
            Response data or None if failed
        """
        try:
            url = f"{self.base_url}/{resource}"
            headers = self._get_headers()
            
            response = rate_limited_client.post(
                url, 
                headers=headers, 
                json=data,  # Use json parameter instead of data+json.dumps
                timeout=30
            )
            
            if response and response.status_code in [200, 201]:
                return response.json()
            elif response:
                logger.warning(f"Graph API POST {resource} returned {response.status_code}: {response.text}")
                return None
            else:
                logger.error(f"Graph API POST {resource} failed (no response)")
                return None
            
        except Exception as e:
            logger.error(f"Unexpected error in POST {resource}: {e}")
            return None
    
    async def patch(self, resource: str, data: Dict) -> Optional[Dict]:
        """
        Make rate-limited PATCH request to Graph API.
        
        Args:
            resource: Graph API resource path
            data: Request body data
            
        Returns:
            Response data or None if failed
        """
        try:
            url = f"{self.base_url}/{resource}"
            headers = self._get_headers()
            
            response = rate_limited_client.patch(
                url,
                headers=headers,
                json=data,
                timeout=30
            )
            
            if response and response.status_code in [200, 201, 204]:
                # PATCH might return empty body for 204 No Content
                if response.status_code == 204:
                    return {}
                return response.json()
            elif response:
                logger.warning(f"Graph API PATCH {resource} returned {response.status_code}: {response.text}")
                return None
            else:
                logger.error(f"Graph API PATCH {resource} failed (no response)")
                return None
            
        except Exception as e:
            logger.error(f"Unexpected error in PATCH {resource}: {e}")
            return None
    
    async def delete(self, resource: str) -> bool:
        """
        Make rate-limited DELETE request to Graph API.
        
        Args:
            resource: Graph API resource path
            
        Returns:
            True if successful, False otherwise
        """
        try:
            url = f"{self.base_url}/{resource}"
            headers = self._get_headers()
            
            response = rate_limited_client.delete(url, headers=headers, timeout=30)
            
            if response and response.status_code in [200, 204]:
                return True
            elif response:
                logger.warning(f"Graph API DELETE {resource} returned {response.status_code}: {response.text}")
                return False
            else:
                logger.error(f"Graph API DELETE {resource} failed (no response)")
                return False
            
        except Exception as e:
            logger.error(f"Unexpected error in DELETE {resource}: {e}")
            return False
    
    # Webhook Subscription Methods
    
    async def create_subscription(self, subscription_data: Dict) -> Optional[Dict]:
        """
        Create a new webhook subscription.
        
        Args:
            subscription_data: Subscription configuration
            
        Returns:
            Subscription response or None if failed
        """
        try:
            logger.info(f"Creating subscription for resource: {subscription_data.get('resource')}")
            
            # Validate required fields
            required_fields = ['changeType', 'notificationUrl', 'resource', 'expirationDateTime']
            for field in required_fields:
                if field not in subscription_data:
                    logger.error(f"Missing required field: {field}")
                    return None
            
            logger.debug(f"Subscription data: {subscription_data}")
            response = await self.post('subscriptions', subscription_data)
            
            if response and response.get('id'):
                logger.info(f"Created subscription: {response['id']}")
                return response
            else:
                logger.error(f"Failed to create subscription - no ID in response. Response: {response}")
                return None
                
        except Exception as e:
            logger.error(f"Error creating subscription: {e}")
            return None
    
    async def update_subscription(self, subscription_id: str, update_data: Dict) -> Optional[Dict]:
        """
        Update an existing subscription.
        
        Args:
            subscription_id: ID of subscription to update
            update_data: Data to update
            
        Returns:
            Updated subscription data or None if failed
        """
        try:
            logger.info(f"Updating subscription: {subscription_id}")
            
            response = await self.patch(f'subscriptions/{subscription_id}', update_data)
            
            if response:
                logger.info(f"Updated subscription: {subscription_id}")
                return response
            else:
                logger.error(f"Failed to update subscription: {subscription_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error updating subscription {subscription_id}: {e}")
            return None
    
    async def delete_subscription(self, subscription_id: str) -> bool:
        """
        Delete a subscription.
        
        Args:
            subscription_id: ID of subscription to delete
            
        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Deleting subscription: {subscription_id}")
            
            success = await self.delete(f'subscriptions/{subscription_id}')
            
            if success:
                logger.info(f"Deleted subscription: {subscription_id}")
                return True
            else:
                logger.error(f"Failed to delete subscription: {subscription_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error deleting subscription {subscription_id}: {e}")
            return False
    
    async def get_subscription(self, subscription_id: str) -> Optional[Dict]:
        """
        Get subscription details.
        
        Args:
            subscription_id: ID of subscription to retrieve
            
        Returns:
            Subscription data or None if not found
        """
        try:
            response = await self.get(f'subscriptions/{subscription_id}')
            return response
            
        except Exception as e:
            logger.error(f"Error getting subscription {subscription_id}: {e}")
            return None
    
    async def list_subscriptions(self) -> List[Dict]:
        """
        List all subscriptions for the application.
        
        Returns:
            List of subscription data
        """
        try:
            response = await self.get('subscriptions')
            
            if response and 'value' in response:
                return response['value']
            else:
                logger.warning("No subscriptions found or invalid response")
                return []
                
        except Exception as e:
            logger.error(f"Error listing subscriptions: {e}")
            return []
    
    # SharePoint Site Methods
    
    async def get_site_by_url(self, site_url: str) -> Optional[Dict]:
        """
        Get SharePoint site information by URL.
        
        Args:
            site_url: SharePoint site URL
            
        Returns:
            Site information or None if not found
        """
        try:
            from urllib.parse import urlparse
            parsed = urlparse(site_url)
            hostname = parsed.netloc
            site_path = parsed.path.strip('/')
            
            if site_path:
                # For site collections: /sites/{site-name}
                resource = f"sites/{hostname}:/{site_path}"
            else:
                # For root site
                resource = f"sites/{hostname}"
            
            response = await self.get(resource)
            return response
            
        except Exception as e:
            logger.error(f"Error getting site {site_url}: {e}")
            return None
    
    async def get_site_drives(self, site_id: str) -> List[Dict]:
        """
        Get drives for a SharePoint site.
        
        Args:
            site_id: SharePoint site ID
            
        Returns:
            List of drive information
        """
        try:
            response = await self.get(f'sites/{site_id}/drives')
            
            if response and 'value' in response:
                return response['value']
            else:
                return []
                
        except Exception as e:
            logger.error(f"Error getting drives for site {site_id}: {e}")
            return []
    
    async def get_drive_items(self, site_id: str, drive_id: str, path: str = None) -> List[Dict]:
        """
        Get items from a SharePoint drive.
        
        Args:
            site_id: SharePoint site ID
            drive_id: Drive ID
            path: Optional path within the drive
            
        Returns:
            List of drive items
        """
        try:
            if path:
                resource = f'sites/{site_id}/drives/{drive_id}/root:/{path}:/children'
            else:
                resource = f'sites/{site_id}/drives/{drive_id}/root/children'
            
            response = await self.get(resource)
            
            if response and 'value' in response:
                return response['value']
            else:
                return []
                
        except Exception as e:
            logger.error(f"Error getting drive items: {e}")
            return []
    
    # Health and Utility Methods
    
    async def test_connection(self) -> bool:
        """
        Test Graph API connection using application permissions.
        
        Returns:
            True if connection is working, False otherwise
        """
        try:
            # Use subscriptions endpoint which works with client credentials
            response = await self.get('subscriptions')
            return response is not None
            
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    async def get_application_info(self) -> Optional[Dict]:
        """
        Get information about the current application.
        
        Returns:
            Application information or None if failed
        """
        try:
            # Get app info using the client credentials token
            response = await self.get('applications')
            return response
            
        except Exception as e:
            logger.error(f"Error getting application info: {e}")
            return None
    
    def get_rate_limit_stats(self) -> Dict[str, Any]:
        """
        Get rate limiting statistics for Graph API calls.
        
        Returns:
            Statistics dictionary
        """
        return rate_limited_client.get_stats()

# Convenience functions for common operations

async def create_sharepoint_subscription(site_url: str, 
                                       resource_path: str,
                                       notification_url: str,
                                       client_state: str = None) -> Optional[str]:
    """
    Create a SharePoint subscription for document changes.
    
    Args:
        site_url: SharePoint site URL
        resource_path: Path to monitor (e.g., "/Newsletters")
        notification_url: Webhook notification URL
        client_state: Optional client state for validation
        
    Returns:
        Subscription ID if successful, None otherwise
    """
    try:
        client = GraphClient()
        
        # Get site information
        site_info = await client.get_site_by_url(site_url)
        if not site_info:
            logger.error(f"Could not get site info for: {site_url}")
            return None
        
        site_id = site_info['id']
        
        # Build resource path for subscription
        if resource_path and resource_path != '/':
            graph_resource = f"sites/{site_id}/drive/root:/{resource_path.strip('/')}"
        else:
            graph_resource = f"sites/{site_id}/drive/root"
        
        # Create subscription
        subscription_data = {
            "changeType": "created,updated,deleted",
            "notificationUrl": notification_url,
            "resource": graph_resource,
            "expirationDateTime": (datetime.now() + timedelta(days=1)).isoformat() + "Z"
        }
        
        if client_state:
            subscription_data["clientState"] = client_state
        
        response = await client.create_subscription(subscription_data)
        
        if response and response.get('id'):
            return response['id']
        else:
            return None
            
    except Exception as e:
        logger.error(f"Error creating SharePoint subscription: {e}")
        return None

async def test_graph_connectivity() -> Dict[str, Any]:
    """
    Test Graph API connectivity and permissions.
    
    Returns:
        Test results dictionary
    """
    try:
        client = GraphClient()
        
        results = {
            'connection_test': False,
            'subscription_test': False,
            'existing_subscriptions': 0,
            'error': None,
            'timestamp': datetime.now().isoformat()
        }
        
        # Test basic connection
        connection_ok = await client.test_connection()
        results['connection_test'] = connection_ok
        
        if connection_ok:
            # Test subscription listing (requires appropriate permissions)
            subscriptions = await client.list_subscriptions()
            results['subscription_test'] = isinstance(subscriptions, list)
            results['existing_subscriptions'] = len(subscriptions)
        
        return results
        
    except Exception as e:
        return {
            'connection_test': False,
            'subscription_test': False,
            'existing_subscriptions': 0,
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }