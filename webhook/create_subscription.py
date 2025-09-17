#!/usr/bin/env python3
"""
Create and manage Microsoft Graph API subscriptions for SharePoint document changes.
"""

import json
import requests
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse, quote
from pathlib import Path
import logging
from dotenv import load_dotenv

# Add parent directory to path to import existing modules
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator
from src.utils.timezone_utils import get_aest_now, get_aest_expiration_time, format_for_graph_api

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)



class SubscriptionManager:
    """Manages Microsoft Graph API subscriptions for SharePoint changes."""
    
    def __init__(self, authenticator, webhook_url, client_state=None, config_path='config/sites_config.json'):
        """
        Initialize subscription manager.
        
        Args:
            authenticator: GraphAuthenticator instance for token management
            webhook_url: Public URL where webhook server is listening (required)
            client_state: Optional secret for validating notifications
            config_path: Path to sites configuration file
        """
        self.authenticator = authenticator
        self.webhook_url = webhook_url
        self.client_state = client_state
        self.graph_url = "https://graph.microsoft.com/v1.0"
        
        self.config = self._load_config(config_path)
        
        # Webhook URL is only required for creating subscriptions
        # For list/delete operations, it can be empty
        if not webhook_url and self.config:
            # Only raise error if we're likely creating subscriptions
            pass  # Allow empty webhook_url for list/delete operations
    
    def _get_headers(self):
        """Get headers with current access token."""
        access_token = self.authenticator.get_access_token()
        if not access_token:
            raise ValueError("Failed to get access token")
        return {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
    
    def _load_config(self, config_path):
        """Load sites configuration from JSON file."""
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config from {config_path}: {e}")
            return None
    
    def create_subscriptions_from_config(self):
        """
        Create subscriptions for all sites and paths defined in the configuration file.
        
        Returns:
            List of created subscriptions
        """
        if not self.config or 'sites' not in self.config:
            logger.error("No sites found in configuration")
            return []
        
        subscriptions = []
        
        for site_config in self.config['sites']:
            site_url = site_config.get('url')
            paths = site_config.get('paths', ['/'])
            site_name = site_config.get('name', 'Unknown')
            
            if not site_url:
                logger.warning(f"Site configuration missing URL: {site_config}")
                continue
            
            logger.info(f"Processing site: {site_name} ({site_url})")
            
            site_id = self._get_site_id_from_url(site_url)
            if not site_id:
                logger.error(f"Failed to get site ID for: {site_url}")
                continue
            
            for path in paths:
                logger.info(f"Creating subscription for path: {path}")
                
                if path == '/':
                    subscription = self.create_site_subscription(site_id)
                else:
                    subscription = self.create_site_path_subscription(site_id, path)
                
                if subscription:
                    subscription['site_name'] = site_name
                    subscription['site_url'] = site_url
                    subscription['path'] = path
                    subscriptions.append(subscription)
                    logger.info(f"Successfully created subscription for {site_name}{path}")
                else:
                    logger.error(f"Failed to create subscription for {site_name}{path}")
        
        return subscriptions
    
    def _get_site_id_from_url(self, site_url):
        """
        Get SharePoint site ID from site URL.
        
        Args:
            site_url: Full SharePoint site URL
        
        Returns:
            Site ID or None if not found
        """
        try:
            parsed = urlparse(site_url)
            hostname = parsed.hostname
            # Keep the leading slash, only strip trailing slashes
            site_path = parsed.path.rstrip('/') if parsed.path else ''
            
            # Use same logic as document extraction for consistency
            if not site_path:
                # Root site URL (e.g., https://company.sharepoint.com)
                resource = hostname
            elif site_path.startswith('/sites/'):
                # Standard site collection URLs
                # Need trailing colon for subsite resolution
                resource = f"{hostname}:{site_path}:"
            elif site_path.startswith('/teams/'):
                # Teams site URLs
                # Need trailing colon for teams site resolution
                resource = f"{hostname}:{site_path}:"
            else:
                # Other paths - treat as root site
                resource = hostname
            
            response = requests.get(
                f"{self.graph_url}/sites/{resource}",
                headers=self._get_headers()
            )
            
            if response.status_code == 200:
                site = response.json()
                return site.get('id')
            else:
                logger.error(f"Failed to get site ID: {response.status_code}")
                logger.error(f"Response: {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting site ID from URL: {e}")
            return None
    
    def create_site_subscription(self, site_id):
        """
        Create subscription for all document changes in a SharePoint site.
        
        Args:
            site_id: ID of the SharePoint site
        
        Returns:
            Subscription details or None on failure
        """
        resource = f"/sites/{site_id}/drive/root"
        return self._create_subscription(
            resource=resource,
            change_types=["updated"]  # Drive root only supports 'updated' changeType
        )
    
    def create_site_path_subscription(self, site_id, path):
        """
        Create subscription for a specific path within a SharePoint site.
        
        Args:
            site_id: ID of the SharePoint site
            path: Path within the site (e.g., '/Documents/Projects')
        
        Returns:
            Subscription details or None on failure
        """
        path = path.strip('/')
        if path:
            resource = f"/sites/{site_id}/drive/root:/{path}"
        else:
            resource = f"/sites/{site_id}/drive/root"
        
        return self._create_subscription(
            resource=resource,
            change_types=["updated"]  # Drive root only supports 'updated' changeType
        )
    
    def create_drive_subscription(self, drive_id):
        """
        Create subscription for all changes in a SharePoint drive.
        
        Args:
            drive_id: ID of the SharePoint drive
        
        Returns:
            Subscription details or None on failure
        """
        resource = f"/drives/{drive_id}/root"
        return self._create_subscription(
            resource=resource,
            change_types=["updated"]  # Drive root only supports 'updated' changeType
        )
    
    def _create_subscription(self, resource, change_types):
        """
        Create a subscription for the specified resource.
        Note: Maximum expiration for drive/driveItem is 4230 hours (~6 months)
        
        Args:
            resource: Graph API resource path
            change_types: List of change types to monitor
        
        Returns:
            Subscription details or None on failure
        """
        # Maximum expiration for driveItem subscriptions is 30 days (43200 minutes)
        expiration_time = get_aest_expiration_time(30)
        
        subscription_data = {
            "changeType": ",".join(change_types),
            "notificationUrl": self.webhook_url,
            "resource": resource,
            "expirationDateTime": format_for_graph_api(expiration_time)
        }
        
        if self.client_state:
            subscription_data["clientState"] = self.client_state
        
        try:
            response = requests.post(
                f"{self.graph_url}/subscriptions",
                headers=self._get_headers(),
                json=subscription_data
            )
            
            if response.status_code == 201:
                subscription = response.json()
                logger.info(f"Subscription created successfully")
                logger.info(f"  ID: {subscription.get('id')}")
                logger.info(f"  Resource: {resource}")
                logger.info(f"  Expires: {subscription.get('expirationDateTime')}")
                return subscription
            else:
                logger.error(f"Failed to create subscription: {response.status_code}")
                logger.error(f"Response: {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Error creating subscription: {e}")
            return None
    
    def get_all_sites(self, tenant_name):
        """
        Get all SharePoint sites in the tenant.
        
        Args:
            tenant_name: Name of the tenant
        
        Returns:
            List of sites
        """
        sites = []
        
        try:
            response = requests.get(
                f"{self.graph_url}/sites?search=*",
                headers=self._get_headers()
            )
            
            if response.status_code == 200:
                data = response.json()
                sites = data.get('value', [])
                
                while '@odata.nextLink' in data:
                    response = requests.get(data['@odata.nextLink'], headers=self._get_headers())
                    if response.status_code == 200:
                        data = response.json()
                        sites.extend(data.get('value', []))
                    else:
                        break
                
                logger.info(f"Found {len(sites)} sites")
            else:
                logger.error(f"Failed to get sites: {response.status_code}")
                logger.error(f"Response: {response.text}")
                
        except Exception as e:
            logger.error(f"Error getting sites: {e}")
        
        return sites
    
    def get_site_drives(self, site_id):
        """
        Get all drives (document libraries) for a specific site.
        
        Args:
            site_id: ID of the SharePoint site
        
        Returns:
            List of drives
        """
        drives = []
        
        try:
            response = requests.get(
                f"{self.graph_url}/sites/{site_id}/drives",
                headers=self._get_headers()
            )
            
            if response.status_code == 200:
                data = response.json()
                drives = data.get('value', [])
                logger.info(f"Found {len(drives)} drives for site")
            else:
                logger.error(f"Failed to get drives: {response.status_code}")
                logger.error(f"Response: {response.text}")
                
        except Exception as e:
            logger.error(f"Error getting drives: {e}")
        
        return drives
    
    def list_subscriptions(self):
        """
        List all active subscriptions.
        
        Returns:
            List of active subscriptions
        """
        try:
            response = requests.get(
                f"{self.graph_url}/subscriptions",
                headers=self._get_headers()
            )
            
            if response.status_code == 200:
                subscriptions = response.json().get('value', [])
                logger.info(f"Found {len(subscriptions)} active subscriptions")
                return subscriptions
            else:
                logger.error(f"Failed to list subscriptions: {response.status_code}")
                return []
                
        except Exception as e:
            logger.error(f"Error listing subscriptions: {e}")
            return []
    
    def renew_subscription(self, subscription_id):
        """
        Renew an existing subscription for maximum allowed duration.
        
        Args:
            subscription_id: ID of the subscription to renew
        
        Returns:
            Updated subscription or None on failure
        """
        # Maximum expiration for driveItem subscriptions is 30 days (43200 minutes)
        expiration_time = get_aest_expiration_time(30)
        
        update_data = {
            "expirationDateTime": format_for_graph_api(expiration_time)
        }
        
        try:
            response = requests.patch(
                f"{self.graph_url}/subscriptions/{subscription_id}",
                headers=self._get_headers(),
                json=update_data
            )
            
            if response.status_code == 200:
                subscription = response.json()
                logger.info(f"Subscription renewed: {subscription_id}")
                logger.info(f"New expiration: {subscription.get('expirationDateTime')}")
                return subscription
            else:
                logger.error(f"Failed to renew subscription: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Error renewing subscription: {e}")
            return None
    
    def delete_subscription(self, subscription_id):
        """
        Delete a subscription.
        
        Args:
            subscription_id: ID of the subscription to delete
        
        Returns:
            True if successful, False otherwise
        """
        try:
            response = requests.delete(
                f"{self.graph_url}/subscriptions/{subscription_id}",
                headers=self._get_headers()
            )
            
            if response.status_code == 204:
                logger.info(f"Subscription deleted: {subscription_id}")
                return True
            else:
                logger.error(f"Failed to delete subscription: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"Error deleting subscription: {e}")
            return False


def main():
    """Main entry point for creating subscriptions."""
    # Load environment variables from .env file
    env_path = Path(__file__).parent.parent / '.env'
    load_dotenv(env_path)
    
    webhook_url = os.environ.get('WEBHOOK_NOTIFICATION_URL')
    client_state = os.environ.get('WEBHOOK_CLIENT_STATE')
    config_path = os.environ.get('CONFIG_PATH', 'config/sites_config.json')
    action = os.environ.get('ACTION', 'create')
    
    # Load Azure credentials
    tenant_id = os.environ.get('AZURE_TENANT_ID')
    client_id = os.environ.get('AZURE_CLIENT_ID')
    client_secret = os.environ.get('AZURE_CLIENT_SECRET')
    
    if not all([tenant_id, client_id, client_secret]):
        logger.error("Missing Azure credentials in environment variables")
        return
    
    if not webhook_url:
        logger.error("WEBHOOK_NOTIFICATION_URL environment variable not set")
        return
    
    try:
        # Initialize authenticator
        authenticator = GraphAuthenticator(
            tenant_id=tenant_id,
            client_id=client_id,
            client_secret=client_secret
        )
        
        manager = SubscriptionManager(
            authenticator=authenticator,
            webhook_url=webhook_url,
            client_state=client_state,
            config_path=config_path
        )
    except ValueError as e:
        logger.error(str(e))
        return
    
    if action == 'create':
        logger.info("Creating subscriptions from configuration file")
        subscriptions = manager.create_subscriptions_from_config()
        
        if subscriptions:
            logger.info(f"Successfully created {len(subscriptions)} subscriptions")
            with open('webhook/subscriptions.json', 'w') as f:
                json.dump(subscriptions, f, indent=2)
            
            for sub in subscriptions:
                logger.info(f"  - {sub.get('site_name')}{sub.get('path')}: {sub.get('id')}")
        else:
            logger.error("No subscriptions were created")
    
    elif action == 'list':
        logger.info("Listing current subscriptions")
        subscriptions = manager.list_subscriptions()
        for sub in subscriptions:
            logger.info(f"Subscription: {sub.get('id')}")
            logger.info(f"  Resource: {sub.get('resource')}")
            logger.info(f"  Expires: {sub.get('expirationDateTime')}")
    
    elif action == 'renew':
        logger.info("Renewing all subscriptions")
        subscriptions = manager.list_subscriptions()
        renewed = 0
        for sub in subscriptions:
            sub_id = sub.get('id')
            if manager.renew_subscription(sub_id):
                renewed += 1
        logger.info(f"Renewed {renewed} of {len(subscriptions)} subscriptions")
    
    else:
        logger.error(f"Unknown action: {action}. Use ACTION=create|list|renew")


if __name__ == '__main__':
    main()